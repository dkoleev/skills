#!/usr/bin/env python3
"""Runner state: update Session and Run Records atomically, render status.md from them, and redraw the Status Pane."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

APPROVAL_PHASES = {'awaiting_approval'}
ATTENTION_PHASES = {'escalated', 'blocked', 'needs_attention'}
ACTIVE_PHASES = {'starting', 'implementing', 'review_starting', 'reviewing', 'publishing_pr', 'ci_running', 'check'}


def state_dir():
    common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common) / 'implement-tasks'


def parse_pairs(pairs):
    values = {}
    for pair in pairs:
        key, sep, raw = pair.partition('=')
        if not sep or not key:
            raise SystemExit(f'expected key=value, got {pair!r}')
        try:
            values[key] = json.loads(raw)
        except json.JSONDecodeError:
            values[key] = raw
    return values


def read(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, indent=2)
        handle.write('\n')
    os.replace(tmp, path)


def short(sha):
    return f'`{sha[:7]}`' if sha else '—'


def role(run, prefix):
    harness = run.get(f'{prefix}_harness')
    if not harness:
        return None
    model = run.get(f'{prefix}_model') or 'default'
    effort = run.get(f'{prefix}_effort') or 'default'
    return f'{prefix.capitalize()}: {harness}/{model} ({effort})'


def row(run):
    harness = ' · '.join(filter(None, (role(run, 'worker'), role(run, 'reviewer')))) or '—'
    if run.get('review_skipped'):
        rounds = f"skipped ({run.get('review_skip_reason') or 'review'})"
    else:
        rounds = f"{run.get('round', 0)}/5"
    sha = short(run.get('reviewed_sha') or run.get('submitted_sha'))
    pr = f"[PR #{run['pr_number']}]({run['pr_url']})" if run.get('pr_url') else '—'
    if run.get('pr_url') and run.get('ci_status'):
        pr += f" · CI {run['ci_status']}"
    notes = run.get('notes') or ''
    if run.get('phase') == 'done':
        notes = f"merged {short(run.get('merge_sha'))} · `Done` {short(run.get('done_commit_sha'))}"
    return f"| {run['task_id']} | {run.get('phase', '—')} | {harness} | {rounds} | {sha} | {pr} | {notes} |"


def metrics(run):
    """Markdown bullets: time spent per phase and the usage line captured from each role's pane."""
    log = run.get('phase_log', [])
    lines = []
    for a, b in zip(log, log[1:]):
        seconds = (datetime.fromisoformat(b['ts']) - datetime.fromisoformat(a['ts'])).total_seconds()
        lines.append(f"- **{a['phase']}:** {int(seconds // 60)}m {int(seconds % 60):02d}s")
    if log:
        lines.append(f"- **{log[-1]['phase']}:** since {log[-1]['ts']}")
    for prefix in ('worker', 'reviewer'):
        if run.get(f'{prefix}_harness'):
            lines.append(f"- **{prefix.capitalize()} usage:** {run.get(f'{prefix}_usage') or 'unavailable'}")
    return lines


def render(base):
    session = read(base / 'session.json')
    runs = [read(base / task / 'run.json') for task in session.get('tasks', [])]
    runs = [run for run in runs if run]
    active = sum(run.get('phase') in ACTIVE_PHASES for run in runs)
    mode = '`--handle`' if session.get('mode') == 'handle' else 'risk-gated auto-merge'
    rules = 'configured' if session.get('rules_configured') else 'not configured'
    throttled = ', '.join(f'`{h}`' for h in session.get('throttled_harnesses', [])) or 'none'
    lines = [
        '# implement-tasks — Status', '',
        f"- **Delivery mode:** `{session.get('delivery_mode', 'local')}`",
        f'- **Integration mode:** {mode} (rules {rules})',
        f"- **Review mode:** `{session.get('review_mode', 'default')}`",
        f"- **Primary branch / base_sha:** `{session.get('primary_branch', '?')}` @ {short(session.get('base_sha'))}",
        f'- **Active slots:** `{active}/10`',
        f"- **Last updated:** {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %z}",
        f'- **Throttled harnesses:** {throttled}', '',
        '## Queue Status', '',
        '| Task ID | Phase / Status | Harness / Model | Round | SHA | PR / CI | Notes / Next Action |',
        '| :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
        *map(row, runs),
    ]
    for title, phases in (('Awaiting Human Approval', APPROVAL_PHASES), ('Needs Attention', ATTENTION_PHASES)):
        waiting = [run for run in runs if run.get('phase') in phases]
        if waiting:
            lines += ['', f'## {title}', '']
            for run in waiting:
                summary = (base / run['task_id'] / 'summary.md').as_uri()
                lines.append(f"- **{run['task_id']}:** {run.get('approval_reason') or run.get('notes') or 'see summary'}"
                             f" · [summary.md]({summary}) · `approve {run['task_id']}`")
    noops = [run for run in runs if run.get('phase') in ('noop', 'noop_closed')]
    if noops:
        lines += ['', '## Already Satisfied', '']
        for run in noops:
            task_id = run['task_id']
            report = (base / task_id / 'noop-report.md').as_uri()
            action = (f' · `close {task_id}` or `archive {task_id}` and clean up the worktree'
                      if run['phase'] == 'noop' else '')
            lines.append(f'- **{task_id}** · [noop-report.md]({report}){action}')
    timed = [run for run in runs if run.get('phase_log')]
    if timed:
        lines += ['', '## Run Metrics']
        for run in timed:
            lines += ['', f"**{run['task_id']}**", *metrics(run)]
    if session.get('skipped'):
        lines += ['', '## Skipped & Deferred', '', *(f'- {reason}' for reason in session['skipped'])]
    path = base / 'status.md'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def viewer_command(path):
    """Self-terminating clear + render command for the Status Pane shell (PowerShell on Windows, sh elsewhere)."""
    target = path.as_posix()
    windows = os.name == 'nt'
    if shutil.which('glow'):
        view = f'glow "{target}"'
    elif shutil.which('bat'):
        view = f'bat --paging=never --language=markdown "{target}"'
    else:
        view = f"Get-Content -Raw '{target}'" if windows else f"cat '{target}'"
    return f"{'Clear-Host' if windows else 'clear'}; {view}"


def redraw(base, path):
    """Show status.md in the Status Pane; a missing or closed pane never fails the write."""
    session = read(base / 'session.json')
    backend = session.get('backend')
    target = session.get({'gui': 'status_terminal_id', 'tui': 'status_pane_id'}.get(backend, ''))
    if not target:
        return
    tool = ['hc', 'send'] if backend == 'gui' else ['herdr', 'pane', 'run']
    argv = [shutil.which(tool[0]) or tool[0], *tool[1:], target, viewer_command(path)]
    try:
        subprocess.run(argv, capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'status pane redraw skipped: {error}', file=sys.stderr)


def publish(base):
    path = render(base)
    redraw(base, path)
    return path


def merge_session(base, values):
    path = base / 'session.json'
    write(path, {**read(path), **values})
    return publish(base)


def initial_prompt_update(run, terminal):
    """State changes for verified delivery to the terminal currently starting."""
    phase = run.get('phase')
    if phase == 'starting' and terminal == run.get('worker_terminal_id'):
        return {'phase': 'implementing', 'notes': 'waiting for the ready report'}
    if phase == 'review_starting' and terminal == run.get('review_terminal_id'):
        return {'phase': 'reviewing', 'round': 0, 'notes': 'waiting for the Reviewer verdict'}
    return None


def set_run(base, task_id, values):
    run_path = base / task_id / 'run.json'
    old = read(run_path)
    new = {**old, **values, 'task_id': task_id}
    new['review_escalated'] = (
        old.get('review_escalated') is True
        or new.get('review_escalated') is True
        or 'escalated' in (old.get('phase'), new.get('phase'))
    )
    now = datetime.now(timezone.utc).isoformat()
    if new.get('phase') != old.get('phase'):
        new['phase_log'] = [*old.get('phase_log', []), {'phase': new.get('phase'), 'ts': now}]
    for prefix in ('worker', 'reviewer'):
        if any(new.get(f'{prefix}_{key}') != old.get(f'{prefix}_{key}') for key in ('harness', 'model')):
            new[f'{prefix}_assigned_at'] = now
    write(run_path, new)
    session_path = base / 'session.json'
    data = read(session_path)
    if task_id not in data.setdefault('tasks', []):
        data['tasks'].append(task_id)
        write(session_path, data)
    return publish(base)


def pane_of(layout, terminal):
    panes = [t['pane'] for s in layout['spaces'] for tab in s['tabs'] for t in tab['terminals']
             if t['terminal'] == terminal]
    if not panes:
        raise SystemExit(f'terminal {terminal} not found in herdr-app ls')
    return panes[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('start', help='begin an invocation: reset session.json to the given fields')
    start.add_argument('pairs', nargs='*')
    session = commands.add_parser('session', help='merge fields into session.json')
    session.add_argument('pairs', nargs='+')
    task = commands.add_parser('set', help='merge fields into <task>/run.json and add the task to this invocation')
    task.add_argument('task_id')
    task.add_argument('pairs', nargs='*')
    commands.add_parser('render', help='rewrite status.md from session.json and its Run Records and redraw the Status Pane')
    pane = commands.add_parser('pane', help='print the Herdr GUI pane ID hosting a terminal')
    pane.add_argument('terminal')
    args = parser.parse_args(argv)

    if args.command == 'pane':
        print(pane_of(json.loads(subprocess.run(['herdr-app', 'ls'], capture_output=True, text=True,
                                                check=True).stdout), args.terminal))
        return

    base = state_dir()
    session_path = base / 'session.json'
    if args.command == 'start':
        old = read(session_path)
        keep = {k: old[k] for k in ('status_pane_id', 'status_terminal_id') if k in old}
        write(session_path, {**keep, **parse_pairs(args.pairs), 'tasks': [], 'skipped': []})
        print(publish(base))
    elif args.command == 'session':
        print(merge_session(base, parse_pairs(args.pairs)))
    elif args.command == 'set':
        print(set_run(base, args.task_id, parse_pairs(args.pairs)))
    else:
        print(publish(base))


if __name__ == '__main__':
    main()
