#!/usr/bin/env python3
"""Deterministic Runner phases for the Herdr GUI backend (hc + herdr-app): open the Status Pane,
dispatch a Worker, start a Reviewer, ship a PR and watch CI, and finish (archive, merge, Done, cleanup).
Every step is recorded through run_state.py, which redraws the Status Pane after each write."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import deliver as delivery
import render_prompt
import run_state

SCRIPTS = Path(__file__).resolve().parent
READY_CI = ('pass', 'no-checks')
USAGE = re.compile(
    r'\b(?:tokens?(?:\s+(?:usage|used))?|tok)\s*:\s*(?:total=\s*)?\d'
    r'|\b\d[\d,.]*[kmb]?\s+tokens?\b'
    r'|\bcost\s*:\s*\$\s*\d',
    re.I,
)
USAGE_NOISE = re.compile(r'\bIMPLEMENT_TASKS_REPORT\b|\btoken\s*=|/clear\b', re.I)
NOOP_EVIDENCE = re.compile(r'- (#\d+|Task) `(file|commit):([^`]+)` \S.*')
COMMIT_ID = re.compile(r'[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?')


class RunnerError(Exception):
    pass


def ps_quote(value):
    """One PowerShell 5.1 single-quoted literal that reaches a native program as exactly `value`."""
    value = re.sub(r'(\\*)"', lambda m: m[1] * 2 + '\\"', value)  # 5.1 does not escape embedded quotes itself
    if re.search(r'\s', value):
        value = re.sub(r'(\\+)$', lambda m: m[1] * 2, value)  # 5.1 wraps it in quotes; a final backslash would eat the closer
    # Typographic quotes are syntax to an outer PowerShell too, so the script stays ASCII and builds them with [char].
    pieces = [f'[char]{ord(piece)}' if piece in '\u2018\u2019\u201a\u201b' else "'" + piece.replace("'", "''") + "'"
              for piece in re.split('([\u2018\u2019\u201a\u201b])', value) if piece]
    return pieces[0] if len(pieces) == 1 and pieces[0][0] == "'" else '(' + '+'.join(["''", *pieces]) + ')'


# harness -> (leading flags, model flag, effort flag or codex -c template); see references/launch-matrix.md
LAUNCH = {
    'codex': (['--dangerously-bypass-approvals-and-sandbox', '--no-daemon'], '-m', ['-c', 'model_reasoning_effort="{}"']),
    'claude': (['--dangerously-skip-permissions'], '--model', ['--effort', '{}']),
    'pi': (['--approve'], '--model', ['--thinking', '{}']),
    'agy': (['--dangerously-skip-permissions'], '--model', ['--effort', '{}']),
}


def build_argv(harness, model, effort, windows=os.name == 'nt'):
    """Launch argv for a Worker or Reviewer from the launch matrix; Windows goes through PowerShell for .ps1 shims."""
    if harness not in LAUNCH:
        raise RunnerError(f'no launch recipe for harness {harness!r}; pass --argv')
    flags, model_flag, effort_flag = LAUNCH[harness]
    dynamic = [] if model is None else [(model_flag, str(model))]
    if effort not in (None, 'default'):
        dynamic.append((effort_flag[0], effort_flag[1].format(effort)))
    if not windows:
        return [harness, *(part for pair in dynamic for part in pair), *flags]
    # Dynamic values are always quoted so PowerShell treats them as data, never syntax.
    quoted = [part for flag, value in dynamic for part in (flag, ps_quote(value))]
    return ['powershell', '-NoLogo', '-Command', ' '.join([harness, *quoted, *flags])]


def command(argv, cwd=None):
    """Default injectable runner: (returncode, stdout, stderr). Resolves Windows .cmd shims such as gh or backlog."""
    try:
        done = subprocess.run([shutil.which(argv[0]) or argv[0], *argv[1:]], cwd=cwd, capture_output=True,
                              text=True, encoding='utf-8', errors='replace')
    except OSError as error:
        return 127, '', f'{argv[0]}: {error}'
    return done.returncode, done.stdout, done.stderr


def slug(task_id):
    return re.sub(r'[^a-z0-9]+', '-', task_id.lower()).strip('-')


def worktrees_dir():
    home = Path(os.environ.get('HERDR_APP_HOME') or Path.home() / '.config/herdr-app')
    settings = run_state.read(home / 'settings.json')
    path = Path(os.path.expanduser((settings.get('worktrees') or {}).get('directory') or '~/.herdr/worktrees'))
    if not path.is_absolute():
        raise RunnerError(f'worktrees.directory in {home / "settings.json"} is not absolute: {path}')
    return path


class Runner:
    def __init__(self, base, run=command, delivery_options=None, poll_interval=15.0, no_checks_grace_polls=8):
        self.base, self.run = Path(base), run
        self.delivery_options = delivery_options or {}
        self.poll_interval = poll_interval
        self.no_checks_grace_polls = no_checks_grace_polls
        self.session = run_state.read(self.base / 'session.json')
        missing = [k for k in ('backend', 'delivery_mode', 'primary_checkout', 'primary_branch')
                   if not self.session.get(k)]
        if missing:
            raise RunnerError(f"session.json lacks {', '.join(missing)}: record them with run_state.py start")
        self.repo = Path(self.session['primary_checkout'])

    # -- plumbing ---------------------------------------------------------------------------------

    def sh(self, *argv, cwd=None):
        code, out, err = self.run(list(argv), str(cwd or self.repo))
        if code != 0:
            detail = (err or out).strip()[:400] or f'exit {code}'
            hint = ' (Windows long paths: ask the user to run `git config --global core.longpaths true`)' \
                if 'Filename too long' in detail else ''
            raise RunnerError(f"`{' '.join(map(str, argv[:4]))}` failed: {detail}{hint}")
        return out.strip()

    def ok(self, *argv, cwd=None):
        return self.run(list(argv), str(cwd or self.repo))[0] == 0

    def git(self, *args, cwd=None):
        return self.sh('git', '-C', str(cwd or self.repo), *args)

    def herdr(self, method, payload):
        out = self.sh('herdr-app', 'do', method, json.dumps(payload))
        return json.loads(out) if out else {}

    def pane_of(self, terminal):
        try:
            return run_state.pane_of(json.loads(self.sh('herdr-app', 'ls')), terminal)
        except SystemExit as error:
            raise RunnerError(str(error)) from None

    def live(self, terminal):
        code, out, _ = self.run(['hc', 'get', '--json', terminal], str(self.repo))
        try:
            return code == 0 and json.loads(out).get('state') == 'live'
        except ValueError:
            return False

    def record(self, task_id, **values):
        run_state.set_run(self.base, task_id, values)
        return self.load(task_id)

    def load(self, task_id):
        return run_state.read(self.base / task_id / 'run.json')

    def card(self, task_id):
        return json.loads(self.sh('backlog', 'task', 'view', task_id, '--json'))['task']

    def deliver_prompt(self, task_id, template, terminal, name):
        """Render a template, copy it into the worktree artifact dir and deliver a pointer to it."""
        try:
            source = render_prompt.write_prompt(template, task_id, self.base, {},
                                                lambda t, cwd: self.card(t))
        except SystemExit as error:
            raise RunnerError(f'{template} prompt: {error}') from None
        dest = Path(self.load(task_id)['worktree_path']) / '.implement-tasks' / task_id / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        message = delivery.POINTER_TEMPLATE.format(path=dest.as_posix())
        initial = template in ('worker', 'reviewer')
        options = {'startup_polls': delivery.STARTUP_POLLS, **self.delivery_options} if initial else self.delivery_options
        result = delivery.deliver(self.run, terminal, message, **options)
        if result['outcome'] == 'blocked' and self.trust_prompt(terminal):
            result = delivery.deliver(self.run, terminal, message, **options)
        if result['outcome'] != 'submitted':
            run_path = self.base / task_id / 'run.json'
            resume = f' --resume-run "{run_path.as_posix()}"' if initial else ''
            raise RunnerError(
                f"{template} prompt not delivered to {terminal} ({result['outcome']}): {result['detail']}. "
                f'Retry: python "{(SCRIPTS / "deliver.py").as_posix()}" {terminal} --prompt-file "{dest.as_posix()}" '
                f'--dest-dir "{dest.parent.as_posix()}" --name {name}{resume}')
        if initial:
            update = run_state.initial_prompt_update(self.load(task_id), terminal)
            if update is not None:
                return self.record(task_id, **update)
            return self.load(task_id)

    def send(self, task_id, role, text, verify_polls=6, interval=1.0, read_lines=40):
        """Send a verified peer message to the task's Worker or Reviewer."""
        run = self.load(task_id)
        key = 'review_terminal_id' if role == 'reviewer' else 'worker_terminal_id'
        terminal = run.get(key)
        if not terminal:
            raise RunnerError(f'{task_id}: {key} is unset; start the {role} first')
        result = delivery.send_peer(self.run, terminal, text, verify_polls=verify_polls,
                                    interval=interval, read_lines=read_lines)
        if result['outcome'] != 'submitted':
            raise RunnerError(f"message to {terminal} ({role}): {result['detail']}")
        return result

    def capture_usage(self, task_id):
        """Save the last token/cost line on each role's pane before it is closed; 'unavailable' when none shows."""
        run, found = self.load(task_id), {}
        for prefix, key in (('worker', 'worker_terminal_id'), ('reviewer', 'review_terminal_id')):
            if not run.get(key):
                continue
            try:
                text = delivery.read_screen(self.run, run[key], 300)
            except delivery.DeliveryFailure:
                text = ''
            hits = [line.strip() for line in text.splitlines()
                    if not USAGE_NOISE.search(line) and USAGE.search(line)]
            found[f'{prefix}_usage'] = hits[-1] if hits else 'unavailable'
        return found

    def trust_prompt(self, terminal):
        """Confirm a workspace trust dialog (agy and others ask on first launch); False for any other block."""
        try:
            if 'trust' not in delivery.read_screen(self.run, terminal, 40).casefold():
                return False
            delivery.press_enter(self.run, terminal)
        except delivery.DeliveryFailure:
            return False
        return True

    def target_sha(self, run):
        sha = run.get('submitted_sha') if run.get('review_skipped') else run.get('reviewed_sha')
        if not sha:
            raise RunnerError(f"{run['task_id']}: no verified target commit "
                              f"({'submitted_sha' if run.get('review_skipped') else 'reviewed_sha'} is unset)")
        return sha

    # -- status pane ------------------------------------------------------------------------------

    def status_pane(self):
        terminal = self.session.get('status_terminal_id')
        if not (terminal and self.live(terminal)):
            runner_terminal = os.environ.get('HC_TERMINAL_ID')
            if not runner_terminal:
                raise RunnerError('HC_TERMINAL_ID is unset; run inside a Herdr GUI terminal')
            shell = ['powershell', '-NoLogo'] if os.name == 'nt' else ['sh']
            split = self.herdr('pane.split', {'direction': 'right', 'pane': self.pane_of(runner_terminal),
                                              'argv': shell})
            self.herdr('pane.rename', {'pane': split['pane'], 'name': 'implement-tasks-status'})
            terminal = split['terminal']
            run_state.merge_session(self.base, {'status_pane_id': split['pane'], 'status_terminal_id': terminal})
        else:
            run_state.publish(self.base)
        return {'status_terminal_id': terminal, 'status': str(self.base / 'status.md')}

    # -- dispatch ---------------------------------------------------------------------------------

    def dispatch(self, task_id, argv, assignment):
        if not assignment.get('worker_harness'):
            raise RunnerError('the assignment needs worker_harness=<harness> (plus worker_model, worker_effort)')
        if self.load(task_id).get('worktree_path'):
            raise RunnerError(f'{task_id} already has a worktree in its Run Record; reconcile it instead')
        card = self.card(task_id)
        card_path = Path(os.path.relpath(card['path'], self.repo)).as_posix() \
            if Path(card['path']).is_absolute() else card['path']
        if self.git('status', '--porcelain', '--', card_path):
            raise RunnerError(f'{card_path} has uncommitted changes; commit or revert them before dispatch')
        worker_name = assignment.pop('worker_name', None) or f'worker-{slug(task_id)}'
        edit = ['backlog', 'task', 'edit', task_id, '-s', 'In Progress']
        if not card.get('assignees'):
            edit += ['-a', worker_name]
        self.sh(*edit)
        self.git('commit', '--only', '-m', f'{task_id}: In Progress', '--', card_path)
        card_commit = self.git('rev-parse', 'HEAD')
        self.record(task_id, **assignment, phase='starting', task_card_path=card_path, worker_name=worker_name,
                    backend='gui', delivery_mode=self.session['delivery_mode'],
                    primary_checkout=self.repo.as_posix(), primary_branch=self.session['primary_branch'])
        created = {}
        try:
            branch = self.session['primary_branch']
            if self.session['delivery_mode'] == 'pr':
                self.git('fetch', 'origin', branch)
                base_sha = self.git('rev-parse', f'origin/{branch}')
            else:
                base_sha = self.git('rev-parse', 'HEAD')
            task_branch = f'tasks/{slug(task_id)}'
            worktree = worktrees_dir() / self.repo.name / task_branch.replace('/', '-')
            self.git('worktree', 'add', '-b', task_branch, str(worktree), base_sha)
            created.update(worktree=worktree, branch=task_branch, base_sha=base_sha)
            self.exclude_artifacts()
            self.record(task_id, base_sha=base_sha, task_branch=task_branch, worktree_path=worktree.as_posix(),
                        impl_token=f'impl-{secrets.token_hex(4)}')
            try:
                render_prompt.write_prompt('worker', task_id, self.base, {}, lambda t, cwd: card)
            except SystemExit as error:
                raise RunnerError(f'worker prompt: {error}') from None
            space = self.herdr('space.new', {'name': task_id, 'folder': worktree.as_posix(), 'tab': task_id,
                                             'argv': argv, 'focus': False})
            created['space'] = space['space']
            self.record(task_id, space_id=space['space'], tab_id=space.get('tab'),
                        worker_terminal_id=space['terminal'], worker_pane_id=self.pane_of(space['terminal']))
        except RunnerError as error:
            raise RunnerError(f'dispatch failed: {error}; {self.rollback(task_id, created, card_commit)}') from None
        run = self.load(task_id)
        try:
            return self.deliver_prompt(task_id, 'worker', run['worker_terminal_id'], 'prompt.md')
        except RunnerError as error:
            self.record(task_id, notes=f'worker prompt undelivered: {error}')
            raise

    def exclude_artifacts(self):
        exclude = Path(self.git('rev-parse', '--path-format=absolute', '--git-common-dir')) / 'info' / 'exclude'
        exclude.parent.mkdir(parents=True, exist_ok=True)
        text = exclude.read_text(encoding='utf-8') if exclude.exists() else ''
        if '.implement-tasks/' not in text.split():
            exclude.write_text(text + ('' if text.endswith('\n') or not text else '\n') + '.implement-tasks/\n',
                               encoding='utf-8')

    def rollback(self, task_id, created, card_commit):
        """Undo a dispatch that failed before prompt delivery; returns what was and was not undone."""
        done, left, cleared = [], [], {}
        steps = []
        if 'space' in created:
            steps.append(('closed the space', lambda: self.herdr('space.close', {'id': created['space'],
                                                                                 'confirmed': True})))
        if 'worktree' in created:
            def remove_worktree():
                self.git('worktree', 'remove', str(created['worktree']))
                cleared.update(worktree_path=None, space_id=None, worker_terminal_id=None, worker_pane_id=None)
                if self.git('rev-parse', created['branch']) == created['base_sha']:
                    self.git('branch', '-D', created['branch'])  # no commits of its own yet
                    cleared['task_branch'] = None
            steps.append(('removed the worktree and branch', remove_worktree))
        steps.append(('reverted the card to To Do', lambda: self.git('revert', '--no-edit', card_commit)))
        for label, step in steps:
            try:
                step()
                done.append(label)
            except RunnerError as error:
                left.append(f'{label} FAILED ({error})')
        self.record(task_id, **cleared, phase='needs_attention',
                    notes=f"dispatch rolled back: {', '.join(done) or 'nothing'}"
                          + (f"; {'; '.join(left)}" if left else ''))
        return 'rollback: ' + ', '.join(done + left)

    # -- review -----------------------------------------------------------------------------------

    def review(self, task_id, argv, assignment):
        run = self.load(task_id)
        for key in ('worker_pane_id', 'submitted_sha', 'worktree_path'):
            if not run.get(key):
                raise RunnerError(f'{task_id}: {key} is unset; verify the ready report and record submitted_sha')
        self.record(task_id, **assignment, phase='review_starting', review_skipped=False,
                    review_token=f'review-{secrets.token_hex(4)}')
        try:  # render before splitting so a missing field (review_depth) spawns nothing
            render_prompt.write_prompt('reviewer', task_id, self.base, {}, lambda t, cwd: self.card(t))
        except SystemExit as error:
            raise RunnerError(f'reviewer prompt: {error}') from None
        split = self.herdr('pane.split', {'direction': 'right', 'pane': run['worker_pane_id'], 'argv': argv})
        self.record(task_id, review_pane_id=split['pane'], review_terminal_id=split['terminal'])
        try:
            return self.deliver_prompt(task_id, 'reviewer', split['terminal'], 'review-prompt.md')
        except RunnerError as error:
            self.record(task_id, notes=f'review prompt undelivered: {error}')
            raise

    def verify_report(self, task_id, role, sha, token, verdict=None):
        """Verify the report against the Run Record and preserve the accepted result."""
        default = {'worker': 'ready', 'reviewer': 'pass'}[role]
        verdict = verdict or default
        noop = role == 'worker' and verdict == 'noop'
        if verdict != default and not noop:
            raise RunnerError(f'{task_id}: {role} cannot report {verdict}')
        run = self.load(task_id)
        key, report, field = (('impl_token', 'ready-report.md', 'submitted_sha') if role == 'worker'
                              else ('review_token', 'review-report.md', 'reviewed_sha'))
        if noop:
            report = 'noop-report.md'
        for need in (key, 'worktree_path', 'base_sha'):
            if not run.get(need):
                raise RunnerError(f'{task_id}: {need} is unset in the Run Record')
        if token != run[key]:
            raise RunnerError(f'{task_id}: token {token} does not match the recorded {key}')
        worktree = Path(run['worktree_path'])
        head = self.git('rev-parse', 'HEAD', cwd=worktree)
        if noop:
            if sha != 'none' or head != run['base_sha']:
                raise RunnerError(f'{task_id}: noop requires sha=none and worktree HEAD must match the dispatch base')
            if any(run.get(key) for key in ('submitted_sha', 'reviewed_sha', 'pr_url')) or run.get('phase') == 'noop_closed':
                raise RunnerError(f'{task_id}: noop requires a task without a prior submission, PR, or closure')
        elif head != sha:
            raise RunnerError(f'{task_id}: worktree HEAD {head[:7]} differs from the reported sha {sha[:7]}')
        if self.git('status', '--porcelain', cwd=worktree):
            raise RunnerError(f'{task_id}: {worktree} has uncommitted changes')
        path = worktree / '.implement-tasks' / task_id / report
        if not path.is_file():
            raise RunnerError(f'{task_id}: {report} is missing from {path.parent}')
        if noop:
            return self.verify_noop(task_id, head, worktree, path)
        changes = {'phase': 'implementing', 'notes': 'ready; next: Review Gate'} if run.get('phase') == 'noop' else {}
        if role == 'reviewer':
            self.verify_review_report(task_id, path)
            review_round = self.read_review_round(path.with_name('review-state.json'))
            if review_round is not None:
                changes['round'] = review_round
        elif not self.git('rev-list', '-n', '1', f"{run['base_sha']}..{head}", cwd=worktree):
            raise RunnerError(f'{task_id}: no new commit for ready; report noop with evidence if already satisfied')
        stat = self.git('diff', '--stat', f"{run['base_sha']}...{sha}", cwd=worktree)
        print(stat)
        return self.record(task_id, **{field: sha}, **changes)

    @staticmethod
    def read_review_round(path):
        try:
            state = json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            return None
        review_round = state.get('round') if isinstance(state, dict) else None
        return review_round if type(review_round) is int and review_round >= 0 else None

    def verify_review_report(self, task_id, path):
        try:
            report = path.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as error:
            raise RunnerError(f'{task_id}: could not read {path}: {error}') from error
        parts = re.split(r'(?m)^(#{1,2} [^\n]+)\n?', report)
        sections = {heading.rstrip(): body.strip() for heading, body in zip(parts[1::2], parts[2::2])}
        for title in ('Spec', 'Standards', 'Correctness', 'Approval reason'):
            if not sections.get(f'## {title}'):
                raise RunnerError(f'{task_id}: {path.name} requires a nonempty ## {title} section')
        checks = sections.get('## Checks', '')
        if not re.search(r'(?m)^- (?:File|Command) `[^\S\n]*[^\s`][^`\n]*`', checks):
            raise RunnerError(f'{task_id}: {path.name} requires a checked file or command in ## Checks')

    def verify_noop(self, task_id, head, worktree, path):
        try:
            evidence = path.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as error:
            raise RunnerError(f'{task_id}: could not read {path}: {error}') from error
        card = self.card(task_id)
        required = {f"#{item['index']}" for item in card.get('acceptanceCriteria') or []} or {'Task'}
        covered = set()
        for line in evidence.splitlines():
            match = NOOP_EVIDENCE.fullmatch(line.strip())
            if not match:
                continue
            criterion, kind, reference = match.groups()
            if criterion not in required:
                raise RunnerError(f'{task_id}: unexpected evidence for {criterion}')
            if kind == 'file':
                code, object_type, _ = self.run(['git', '-C', str(worktree), 'cat-file', '-t', f'{head}:{reference}'],
                                                str(worktree))
                if code != 0 or object_type.strip() != 'blob':
                    raise RunnerError(f'{task_id}: {criterion} references {reference}, which is not a tracked file at {head[:7]}')
            elif not COMMIT_ID.fullmatch(reference) or not self.ok(
                    'git', '-C', str(worktree), 'merge-base', '--is-ancestor', reference, head):
                raise RunnerError(f'{task_id}: {criterion} requires a full commit SHA from the dispatch base history')
            covered.add(criterion)
        if required - covered:
            raise RunnerError(f"{task_id}: missing evidence for {', '.join(sorted(required - covered))} in {path.name}")
        (self.base / task_id / path.name).write_text(evidence, encoding='utf-8')
        return self.record(task_id, phase='noop', notes='already satisfied; awaiting closure decision')

    # -- ship -------------------------------------------------------------------------------------

    def ship(self, task_id, watch_only=False, timeout=900.0):
        if self.session['delivery_mode'] != 'pr':
            raise RunnerError('ship runs only in pr delivery mode')
        run = self.load(task_id)
        target = self.target_sha(run)
        if not watch_only:
            self.record(task_id, phase='publishing_pr', ship_token=f'ship-{secrets.token_hex(4)}',
                        notes='SHIP_PR sent; waiting for the PR')
            self.deliver_prompt(task_id, 'ship_pr', run['worker_terminal_id'], 'ship-pr.md')
        pr = self.wait_for_pr(run['task_branch'], target, timeout)
        self.record(task_id, pr_url=pr['url'], pr_number=pr['number'], ci_status='running', phase='ci_running',
                    notes='watching CI')
        status = self.watch_ci(pr['url'], target, timeout)
        if status == 'fail':
            return self.ci_failed(task_id, run, target)
        state = self.pr_merge_state(pr['url'])
        if state == 'DIRTY':
            return self.pr_conflict(task_id, run, pr)
        return self.record(task_id, ci_status=status, notes=f'CI {status}; next: Approval Gate')

    # Bucketing mirrors gh pr checks' aggregateChecks: fail = FAILURE/TIMED_OUT/ACTION_REQUIRED conclusions
    # (CANCELLED has its own bucket; SKIPPED/NEUTRAL/STALE/STARTUP_FAILURE are not failures); anything not
    # completed is pending. StatusContext states map to the same fail/pending buckets.
    FAILING_CONCLUSIONS = frozenset({'FAILURE', 'TIMED_OUT', 'ACTION_REQUIRED'})
    FAILING_STATUS_STATES = frozenset({'FAILURE', 'ERROR'})
    PENDING_CHECK_STATUSES = frozenset({'QUEUED', 'IN_PROGRESS', 'PENDING', 'EXPECTED', 'REQUESTED', 'WAITING'})
    PENDING_CHECK_CONCLUSIONS = frozenset({'STALE', 'STARTUP_FAILURE'})
    PENDING_STATUS_STATES = frozenset({'EXPECTED', 'PENDING'})

    @classmethod
    def classify_checks(cls, rollup):
        """(failing, pending) from a statusCheckRollup snapshot, which mixes CheckRun and StatusContext entries.
        Mirrors gh pr checks' eliminateDuplicates: reruns are keyed by name/workflow/app and superseded by
        startedAt, so same-named jobs from different workflows stay distinct; external StatusContext entries
        are keyed by context."""
        latest = {}
        for check in rollup:
            if check.get('__typename') == 'StatusContext':
                key = ('status', check.get('context'))
            else:  # CheckRun: keep the most recently started attempt of this name/workflow/app combination
                suite = check.get('checkSuite') or {}
                run = suite.get('workflowRun') or {}
                key = ('check', check.get('name'), (run.get('workflow') or {}).get('name'),
                       (suite.get('app') or {}).get('slug'))
                if key in latest and (latest[key].get('startedAt') or '') > (check.get('startedAt') or ''):
                    continue
            latest[key] = check
        checks = list(latest.values())
        failing = [c for c in checks if c.get('conclusion') in cls.FAILING_CONCLUSIONS
                   or (c.get('__typename') == 'StatusContext' and c.get('state') in cls.FAILING_STATUS_STATES)]
        pending = [c for c in checks if c.get('status') in cls.PENDING_CHECK_STATUSES
                   or c.get('conclusion') in cls.PENDING_CHECK_CONCLUSIONS
                   or (c.get('__typename') == 'StatusContext' and c.get('state') in cls.PENDING_STATUS_STATES)]
        return failing, pending

    ROLLUP_QUERY = ('query($o:String!,$n:String!,$num:Int!){repository(owner:$o,name:$n){pullRequest(number:$num){'
                    'commits(last:1){nodes{commit{oid statusCheckRollup{contexts(first:100){pageInfo{hasNextPage} '
                    'nodes{__typename ... on CheckRun{name status conclusion startedAt '
                    'checkSuite{app{slug} workflowRun{workflow{name}}}} '
                    '... on StatusContext{context state}}}}}}}}}}')

    def pr_rollup(self, url):
        """(head, rollup, failing, pending) from one SHA-consistent GraphQL snapshot of the PR's tip commit.
        gh pr view's preload paginates check contexts across separate per-commit queries, so a push
        mid-pagination can return pages from different heads under one headRefOid; querying the tip commit's
        statusCheckRollup keeps head and checks on one snapshot, and the commit OID is still compared to the
        verified target before any verdict."""
        match = re.search(r'(?i)/([^/]+)/([^/]+)/(?:pull/)?(\d+)/?$', url)
        owner, name, number = match.group(1), match.group(2), match.group(3)
        data = json.loads(self.sh('gh', 'api', 'graphql', '-f', f'query={self.ROLLUP_QUERY}',
                                  '-f', f'o={owner}', '-f', f'n={name}', '-F', f'num={number}'))
        commit = data['data']['repository']['pullRequest']['commits']['nodes'][0]['commit']
        # Commit.statusCheckRollup is null before GitHub registers any checks (fresh PRs, zero-check repos).
        contexts = (commit['statusCheckRollup'] or {'contexts': {'pageInfo': {'hasNextPage': False}, 'nodes': []}})['contexts']
        if contexts['pageInfo']['hasNextPage']:  # a truncated snapshot can hide failures; never judge it
            raise RunnerError(f'statusCheckRollup for {url} has more than 100 contexts; re-run ship --watch-only '
                              'once the check count shrinks or filter the required checks')
        rollup = contexts['nodes']
        failing, pending = self.classify_checks(rollup)
        return commit['oid'], rollup, failing, pending

    def watch_ci(self, url, target, timeout):
        """Watch PR checks to a verdict. `gh pr checks --watch` can exit non-zero while checks are still running,
        and a freshly opened PR may report no checks before GitHub registers them, so every verdict is confirmed
        against statusCheckRollup on the verified head: pending checks are observed before any verdict, only a
        confirmed failing conclusion reaches ci_failed, pass requires positive watch evidence, and a watch error
        that the rollup cannot explain keeps the gate closed."""
        deadline, grace_polls = time.monotonic() + timeout, self.no_checks_grace_polls
        while True:
            code, out, err = self.run(['gh', 'pr', 'checks', url, '--watch'], str(self.repo))
            head, rollup, failing, pending = self.pr_rollup(url)
            if head != target:  # a push moved the PR off the verified commit; never judge the old SHA
                raise RunnerError(f'PR {url} head {head[:7]} does not match the verified commit {target[:7]}; '
                                  're-run the Review Gate on the pushed commit')
            if pending:  # observe QUEUED/IN_PROGRESS checks (alongside any failures) before issuing a verdict
                if time.monotonic() >= deadline:
                    raise RunnerError(f'checks on {url} were still QUEUED/IN_PROGRESS for {int(timeout)}s; '
                                      're-run ship --watch-only once CI settles')
                time.sleep(self.poll_interval)
                continue
            if failing:
                return 'fail'
            if code == 0:  # positive watch evidence: gh pr checks --watch reported every check green
                return 'pass'
            if not rollup and 'no checks reported' in (out + err).casefold():
                if grace_polls > 0 and time.monotonic() < deadline:  # GitHub may register checks a moment later
                    grace_polls -= 1
                    time.sleep(self.poll_interval)
                    continue
                return 'no-checks'
            # inconclusive: the watch errored and the rollup proves neither a failure nor completion
            if time.monotonic() >= deadline:
                raise RunnerError(f'gh pr checks for {url} exited {code} with no conclusive checks for '
                                  f'{int(timeout)}s: {(err or out).strip()[:200]}; re-run ship --watch-only')
            time.sleep(self.poll_interval)
            continue

    def pr_merge_state(self, url, polls=30):
        """mergeStateStatus, waiting out a transient UNKNOWN while GitHub recomputes after the base advances."""
        for _ in range(polls):
            state = json.loads(self.sh('gh', 'pr', 'view', url, '--json', 'mergeStateStatus'))['mergeStateStatus']
            if state != 'UNKNOWN':
                return state
            time.sleep(self.poll_interval)
        raise RunnerError(f'PR {url} mergeStateStatus stayed UNKNOWN for {polls} polls; '
                          're-run ship --watch-only once GitHub settles')

    def wait_for_pr(self, branch, target, timeout):
        deadline, seen = time.monotonic() + timeout, None
        while True:
            prs = json.loads(self.sh('gh', 'pr', 'list', '--head', branch, '--state', 'open',
                                     '--json', 'url,number,headRefOid') or '[]')
            if prs:
                seen = prs[0]
                if seen['headRefOid'] == target:
                    return seen
            if time.monotonic() >= deadline:
                break
            time.sleep(self.poll_interval)
        if seen:
            raise RunnerError(f"PR {seen['url']} head {seen['headRefOid'][:7]} does not match the verified "
                              f'commit {target[:7]}; re-run the Review Gate on the pushed commit')
        raise RunnerError(f'no open PR for {branch} within {int(timeout)}s; check the Worker report, '
                          f'then re-run with --watch-only')

    def ci_failed(self, task_id, run, target):
        runs = json.loads(self.sh('gh', 'run', 'list', '--branch', run['task_branch'], '--limit', '5',
                                  '--json', 'databaseId,conclusion,headSha') or '[]')
        logs = [f"## gh run {r['databaseId']}\n\n" + self.run(['gh', 'run', 'view', str(r['databaseId']),
                                                              '--log-failed'], str(self.repo))[1]
                for r in runs if r.get('conclusion') == 'failure' and r.get('headSha') == target]
        log = Path(run['worktree_path']) / '.implement-tasks' / task_id / 'ci-failure.log'
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text('\n\n'.join(logs) or 'No failed run logs found; see the PR checks page.\n', encoding='utf-8')
        failures = (run.get('ci_failures') or 0) + 1
        self.record(task_id, ci_status='fail', ci_failures=failures, notes=f'CI failed ({failures}x); fix sent')
        self.deliver_prompt(task_id, 'ci_failure', run['worker_terminal_id'], 'ci-failure.md')
        raise RunnerError(f'CI failed for {task_id} (failure {failures}); logs at {log} were sent to the Worker. '
                          'After the fix (and delta review), record the new SHA and re-run ship --watch-only')

    def pr_conflict(self, task_id, run, pr):
        conflicts = (run.get('pr_conflicts') or 0) + 1
        self.record(task_id, ci_status='pass', pr_conflicts=conflicts,
                    notes=f'PR has a merge conflict with {self.session["primary_branch"]} '
                          f'({conflicts}x); fix sent')
        self.deliver_prompt(task_id, 'pr_conflict', run['worker_terminal_id'], 'pr-conflict.md')
        raise RunnerError(f'PR {pr["url"]} for {task_id} has a merge conflict with '
                          f'{self.session["primary_branch"]}; the fix request was sent to the Worker. '
                          'After the update (and delta review when non-trivial), record the new SHA and '
                          're-run ship --watch-only')

    # -- finish -----------------------------------------------------------------------------------

    # Windows keeps the last worktree-directory handle for a few seconds after hc kill / space.close
    # (TASK-69, TASK-64); five attempts 1.5s apart (~7.5s) cover it before reporting cleanup incomplete.
    CLEANUP_ATTEMPTS = 5
    CLEANUP_BACKOFF = 1.5

    def finish(self, task_id, verify=(), keep=False, check_ac=(), final_summary=None):
        run = self.load(task_id)
        target = self.target_sha(run)
        worktree = Path(run['worktree_path'])
        pr_mode = self.session['delivery_mode'] == 'pr'
        if not (self.base / task_id / 'summary.md').exists():
            raise RunnerError(f'write {self.base / task_id / "summary.md"} before finish')
        if self.git('status', '--porcelain', cwd=worktree):
            raise RunnerError(f'{worktree} has uncommitted changes')
        if self.git('status', '--porcelain', '--', run['task_card_path']):
            raise RunnerError(f"{run['task_card_path']} has uncommitted edits; commit them or pass the acceptance "
                              'criteria and final summary through finish --check-ac / --final-summary')
        if self.git('rev-parse', 'HEAD', cwd=worktree) != target:
            raise RunnerError(f'{worktree} HEAD moved past the verified commit {target[:7]}; '
                              're-run the Review Gate')
        if self.git('rev-parse', '--abbrev-ref', 'HEAD') != self.session['primary_branch']:
            raise RunnerError(f"primary checkout is not on {self.session['primary_branch']}")
        if self.ok('git', '-C', str(self.repo), 'rev-parse', '-q', '--verify', 'MERGE_HEAD'):
            raise RunnerError('primary checkout has a merge in progress')
        if not self.ok('git', '-C', str(self.repo), 'diff', '--cached', '--quiet'):
            raise RunnerError('primary checkout has staged changes; commit or unstage them first')
        pr = None
        if pr_mode:
            pr = json.loads(self.sh('gh', 'pr', 'view', run['pr_url'], '--json', 'state,headRefOid'))
            if pr['state'] != 'MERGED' and (pr['headRefOid'] != target or run.get('ci_status') not in READY_CI):
                raise RunnerError(f"PR head {pr['headRefOid'][:7]} / CI {run.get('ci_status')} is not the verified "
                                  f'green commit {target[:7]}; re-run ship --watch-only')

        usage = self.capture_usage(task_id)
        archived = self.archive(task_id, worktree)
        try:
            merge_sha = self.merge_pr(run, pr, target) if pr_mode else self.merge_local(target, verify)
        except RunnerError as error:
            self.record(task_id, phase='needs_attention', notes=f'merge failed: {error}')
            raise

        done = ['backlog', 'task', 'edit', task_id, '-s', 'Done']
        for index in check_ac:
            done += ['--check-ac', str(index)]
        if final_summary:
            done += ['--final-summary', final_summary]
        self.sh(*done)
        self.git('commit', '--only', '-m', f'{task_id}: Done', '--', run['task_card_path'])
        done_sha = self.git('rev-parse', 'HEAD')
        if pr_mode:
            self.git('push', 'origin', self.session['primary_branch'])
        run_state.merge_session(self.base, {'base_sha': done_sha})
        self.session['base_sha'] = done_sha
        self.record(task_id, phase='done', merge_sha=merge_sha, done_commit_sha=done_sha,
                    archived_files=archived, notes='merged; cleaning up', **usage)
        with (self.base / task_id / 'summary.md').open('a', encoding='utf-8') as summary:
            summary.write('\n## Run Metrics\n\n' + '\n'.join(run_state.metrics(self.load(task_id))) + '\n')
        if keep:
            return self.record(task_id, notes='merged; workspace kept open on request')
        return self.cleanup(task_id)

    # -- pause ------------------------------------------------------------------------------------

    def pause(self, task_id, reason, windows=os.name == 'nt'):
        """Park a task for the human Approval Gate: archive artifacts, open or redraw the Summary Pane,
        and record the approval fields so the task frees its concurrency slot until `approve <task-id>`."""
        run = self.load(task_id)
        worktree = Path(run['worktree_path'])
        space = run.get('space_id')
        if not space:
            raise RunnerError(f'{task_id}: space_id is unset; dispatch the task first')
        summary = self.base / task_id / 'summary.md'
        if not summary.exists():
            raise RunnerError(f'write {summary} before pause')
        archived = self.archive(task_id, worktree)
        name = f'summary-{task_id}'
        viewer = run_state.viewer_command(summary)
        terminal, tab = run.get('summary_terminal_id'), run.get('summary_tab_id')
        if terminal and self.live(terminal):
            self.sh('hc', 'send', terminal, viewer)  # re-render the updated summary in the live pane
        else:
            # -NoExit / `exec sh` keep the shell interactive after rendering so hc send can redraw the pane.
            shell = ['powershell', '-NoLogo', '-NoExit', '-Command', viewer] if windows else ['sh', '-lc', f'{viewer}; exec sh']
            opened = self.herdr('tab.new', {'space': space, 'name': name, 'folder': worktree.as_posix(),
                                            'argv': shell, 'focus': False})
            tab, terminal = opened.get('tab'), opened['terminal']
            pane = self.pane_of(terminal)
            self.herdr('pane.rename', {'pane': pane, 'name': name})
        pane = run.get('summary_pane_id') if terminal == run.get('summary_terminal_id') else self.pane_of(terminal)
        return self.record(task_id, phase='awaiting_approval', approval_gate='human', approval_reason=reason,
                           summary_tab_id=tab, summary_terminal_id=terminal, summary_pane_id=pane,
                           archived_files=archived, notes=f'awaiting approval: {reason}')

    def archive(self, task_id, worktree):
        source = worktree / '.implement-tasks' / task_id
        dest = self.base / task_id / 'artifacts'
        if not source.is_dir():
            return 0
        shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)
        return sum(1 for p in source.rglob('*') if p.is_file())

    def merge_local(self, target, verify):
        try:
            self.git('merge', '--no-ff', '--no-commit', target)
            if verify:
                self.sh(*verify)
        except RunnerError:
            self.run(['git', '-C', str(self.repo), 'merge', '--abort'], str(self.repo))
            raise
        self.git('commit', '--no-edit')
        self.ancestor(target)
        return self.git('rev-parse', 'HEAD')

    def merge_pr(self, run, pr, target):
        branch = self.session['primary_branch']
        if pr['state'] != 'MERGED':
            self.sh('gh', 'pr', 'merge', run['pr_url'], '--merge')
            # no --delete-branch: beside a linked worktree it half-deletes the worktree on Windows long paths
            self.run(['git', '-C', str(self.repo), 'push', 'origin', '--delete', run['task_branch']], str(self.repo))
        self.sh(sys.executable, str(SCRIPTS / 'sync_pr.py'), str(self.repo), branch)
        self.ancestor(target)
        return json.loads(self.sh('gh', 'pr', 'view', run['pr_url'], '--json', 'mergeCommit'))['mergeCommit']['oid']

    def ancestor(self, target):
        if not self.ok('git', '-C', str(self.repo), 'merge-base', '--is-ancestor', target, 'HEAD'):
            raise RunnerError(f'{target[:7]} is not in {self.session["primary_branch"]} after the merge')

    def cleanup(self, task_id):
        run = self.load(task_id)
        worktree = Path(run['worktree_path'])
        problems = []
        for key in ('worker_terminal_id', 'review_terminal_id', 'summary_terminal_id'):
            if run.get(key):
                for verb in ('kill', 'rm'):
                    self.run(['hc', verb, run[key]], str(self.repo))  # not_found is fine
        if run.get('space_id'):
            try:
                self.herdr('space.close', {'id': run['space_id'], 'confirmed': True})
            except RunnerError as error:
                if 'no space' not in str(error).casefold():
                    problems.append(str(error))  # already gone (no space) counts as closed
        problems += self.remove_worktree(worktree)
        try:
            self.git('branch', '-d', run['task_branch'])
        except RunnerError as error:
            problems.append(str(error))
        if problems:
            self.record(task_id, notes='cleanup incomplete: ' + '; '.join(problems))
            raise RunnerError(f'{task_id} merged and Done, cleanup incomplete:\n- ' + '\n- '.join(problems))
        return self.record(task_id, notes='', cleanup='complete')

    def registered(self, worktree):
        """Whether `git worktree list --porcelain -z` still lists this exact worktree path. NUL-delimited
        fields are compared whole, so sibling worktrees whose task IDs share a prefix (TASK-33 vs
        TASK-330) never match."""
        out = self.git('worktree', 'list', '--porcelain', '-z')
        return any(field.startswith('worktree ') and Path(field[9:]).as_posix().casefold()
                   == worktree.as_posix().casefold() for field in out.split('\0') if field)

    def remove_worktree(self, worktree):
        """Unregister the worktree and delete its folder, retrying both with a short backoff: Windows often
        still holds the directory handle right after the terminals and space close (TASK-69, TASK-64).
        A worktree that stays registered keeps its last Git error; once unregistered, deletion is retried."""
        failure = None
        for attempt in range(self.CLEANUP_ATTEMPTS):
            try:
                self.git('worktree', 'remove', str(worktree))
                return self.remove_leftover(worktree) if worktree.exists() else []
            except RunnerError as error:
                failure = error
            if self.registered(worktree):
                if attempt < self.CLEANUP_ATTEMPTS - 1:
                    time.sleep(self.CLEANUP_BACKOFF)
                continue
            return self.remove_leftover(worktree) if worktree.exists() else []
        return [str(failure)]

    def remove_leftover(self, worktree):
        """Delete an unregistered leftover checkout; stop Unity processes bound to it, report every other holder."""
        for proc in self.holders(worktree):
            if 'unity' in proc['name'].casefold():
                kill = ['taskkill', '/PID', str(proc['pid']), '/T', '/F'] if os.name == 'nt' \
                    else ['kill', str(proc['pid'])]
                self.run(kill, str(self.repo))
        for attempt in range(self.CLEANUP_ATTEMPTS):
            shutil.rmtree(worktree, ignore_errors=True)
            if not worktree.exists():
                return []
            if attempt < self.CLEANUP_ATTEMPTS - 1:
                time.sleep(self.CLEANUP_BACKOFF)
        holders = self.holders(worktree)
        found = ', '.join(f"{p['name']} (pid {p['pid']}: {p['detail']})" for p in holders)
        return [f'{worktree} still exists and could not be deleted; holding processes: '
                + (found or 'none found by command line or open handle (install Sysinternals handle to see '
                            'Windows directory handles)')]

    def holders(self, path):
        """Processes whose command line, executable, working directory or open handles reference `path`."""
        needle = str(path).replace('\\', '/').casefold()
        found = {}
        if os.name == 'nt':
            script = ('Get-CimInstance Win32_Process | Select-Object ProcessId,Name,CommandLine,ExecutablePath '
                      '| ConvertTo-Json -Compress')
            code, out, _ = self.run(['powershell', '-NoProfile', '-Command', script], str(self.repo))
            rows = json.loads(out) if code == 0 and out.strip() else []
            for row in rows if isinstance(rows, list) else [rows]:
                text = f"{row.get('CommandLine') or ''} {row.get('ExecutablePath') or ''}"
                if needle in text.replace('\\', '/').casefold():
                    found[row['ProcessId']] = {'pid': row['ProcessId'], 'name': row.get('Name') or '?',
                                               'detail': 'command line'}
            tool = shutil.which('handle64') or shutil.which('handle')
            if tool:
                code, out, _ = self.run([tool, '-nobanner', '-accepteula', str(path)], str(self.repo))
                for name, pid in re.findall(r'^(\S+)\s+pid:\s*(\d+)', out, re.MULTILINE):
                    found.setdefault(int(pid), {'pid': int(pid), 'name': name, 'detail': 'open handle'})
        elif Path('/proc').is_dir():
            for entry in Path('/proc').iterdir():
                if not entry.name.isdigit():
                    continue
                try:
                    cwd = os.readlink(entry / 'cwd')
                    cmdline = (entry / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
                    name = (entry / 'comm').read_text().strip()
                except OSError:
                    continue
                if cwd.casefold().startswith(needle) or needle in cmdline.casefold():
                    found[int(entry.name)] = {'pid': int(entry.name), 'name': name,
                                              'detail': 'working directory' if cwd.casefold().startswith(needle)
                                              else 'command line'}
        else:
            code, out, _ = self.run(['lsof', '-F', 'pc', '+D', str(path)], str(self.repo))
            for pid, name in re.findall(r'^p(\d+)\nc(.+)$', out, re.MULTILINE):
                found[int(pid)] = {'pid': int(pid), 'name': name, 'detail': 'open file'}
        return list(found.values())


def main(argv=None, run=command):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('status-pane', help='open or reuse the Status Pane beside the Runner and redraw it')
    send = commands.add_parser('send', help='send a short peer message to the task Worker or Reviewer, verify '
                                            'it was submitted, and press Enter once on unsent input')
    send.add_argument('task_id')
    send.add_argument('role', choices=('worker', 'reviewer'))
    send.add_argument('text')
    for name, role in (('dispatch', 'worker'), ('review', 'reviewer')):
        sub = commands.add_parser(name, help=f'launch the {role} for a task and deliver its prompt')
        sub.add_argument('task_id')
        sub.add_argument('--argv', help=f'JSON launch argv for the {role} harness; default: built from {role}_harness, '
                         f'{role}_model and {role}_effort')
        sub.add_argument('pairs', nargs='*', help=f'assignment fields, e.g. {role}_harness=codex {role}_model=...')
    verify = commands.add_parser('verify-report', help='verify a Worker ready/noop or Reviewer pass report')
    verify.add_argument('task_id')
    verify.add_argument('--role', required=True, choices=('worker', 'reviewer'))
    verify.add_argument('--verdict', choices=('ready', 'noop', 'pass'), help='defaults to ready for Worker or pass for Reviewer')
    verify.add_argument('--sha', required=True)
    verify.add_argument('--token', required=True)
    ship = commands.add_parser('ship', help='send SHIP_PR, verify the PR head against the verified SHA, watch CI')
    ship.add_argument('task_id')
    ship.add_argument('--watch-only', action='store_true', help='skip the handoff; re-verify the PR and watch CI')
    ship.add_argument('--timeout', type=float, default=900, help='seconds to wait for the PR (default: 900)')
    finish = commands.add_parser('finish', help='archive, merge, commit Done, clean up')
    finish.add_argument('task_id')
    finish.add_argument('--keep', action='store_true', help='keep terminals, space, worktree and branch')
    finish.add_argument('--check-ac', type=int, action='append', default=[], metavar='N',
                        help='acceptance criterion to check on the card with Done (repeatable)')
    finish.add_argument('--final-summary', help='final summary written to the card with Done')
    finish.add_argument('verify', nargs=argparse.REMAINDER,
                        help='local mode: `-- <command>` combined verification run before the merge commit')
    pause = commands.add_parser('pause', help='archive artifacts, open the Summary Pane, and wait for approve')
    pause.add_argument('task_id')
    pause.add_argument('--reason', required=True, help='why the task needs human approval')
    args = parser.parse_args(argv)

    try:
        runner = Runner(run_state.state_dir(), run)
        allowed_backends = ('gui', 'tui') if args.command == 'verify-report' else ('gui',)
        if runner.session['backend'] not in allowed_backends:
            raise RunnerError('runner.py drives Herdr GUI only; under Herdr TUI follow references/herdr-dispatch.md')
        if args.command == 'status-pane':
            result = runner.status_pane()
        elif args.command == 'send':
            result = runner.send(args.task_id, args.role, args.text)
        elif args.command in ('dispatch', 'review'):
            assignment = run_state.parse_pairs(args.pairs)
            for pair in args.pairs:  # model and effort are text; parse_pairs would turn `123` into an integer
                key, _, raw = pair.partition('=')
                if key.endswith(('_model', '_effort')) and not isinstance(assignment[key], (str, type(None))):
                    assignment[key] = raw
            if args.argv is None:
                role = 'worker' if args.command == 'dispatch' else 'reviewer'
                if not assignment.get(f'{role}_harness'):
                    raise RunnerError(f'pass --argv or {role}_harness=<harness> to build it')
                launch = build_argv(assignment[f'{role}_harness'], assignment.get(f'{role}_model'),
                                    assignment.get(f'{role}_effort'))
            else:
                launch = json.loads(args.argv)
            if not (isinstance(launch, list) and launch):
                raise RunnerError('--argv must be a non-empty JSON list')
            result = getattr(runner, args.command)(args.task_id, launch, assignment)
        elif args.command == 'verify-report':
            result = runner.verify_report(args.task_id, args.role, args.sha, args.token, args.verdict)
        elif args.command == 'ship':
            result = runner.ship(args.task_id, args.watch_only, args.timeout)
        elif args.command == 'pause':
            result = runner.pause(args.task_id, args.reason)
        else:
            verify = args.verify[1:] if args.verify[:1] == ['--'] else args.verify
            result = runner.finish(args.task_id, verify, args.keep, args.check_ac, args.final_summary)
    except (RunnerError, ValueError) as error:
        print(f'runner.py {args.command}: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
