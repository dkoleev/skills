#!/usr/bin/env python3
"""Local editor and Runner interface for a project's Harness Pool & Routing."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import webbrowser

sys.dont_write_bytecode = True

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from routing_catalog import EFFORTS, catalog, detected_family
from routing_runtime import Runtime, pair
from run_state import ACTIVE_PHASES


CONFIG = Path('.agents/implement-tasks-routing.json')
POLICY = Path('.agents/implement-tasks-auto-merge.md')
HEADING = '## Harness Pool & Routing'
ASSETS = Path(__file__).with_name('routing_editor')
HARNESSES = ('codex', 'claude', 'agy', 'kimi', 'opencode', 'crush', 'gemini', 'cursor', 'copilot', 'grok', 'pi')
HARNESS_EFFORTS = {'opencode': EFFORTS[:1]}
DEFAULT_EFFORTS = EFFORTS[:-1]
EFFORT_VARIANT = re.compile(r'-(?:low|medium|high|xhigh|max|ultra)$')
ROLES = ('both', 'worker', 'reviewer')
REVIEW_DEPTHS = ('none', 'light', 'standard', 'deep')
DEFAULT_REVIEW_DEPTH = 'standard'
HISTORY_DAYS = 7


def default_config():
    return {
        'version': 1,
        'harnesses': [],
        'pool': [],
        'prefer_independent_reviewer': True,
        'rules': [
            {'name': 'High-risk / architectural',
             'description': 'Security, migrations, concurrency, and cross-cutting or high-risk changes.',
             'review_depth': 'deep',
             'candidates': []},
            {'name': 'Typical / mechanical',
             'description': 'Routine features, bug fixes, tests, and small mechanical changes.',
             'review_depth': DEFAULT_REVIEW_DEPTH,
             'candidates': []},
        ],
    }


def review_depth(rule):
    return rule.get('review_depth', DEFAULT_REVIEW_DEPTH)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def line(value):
    return isinstance(value, str) and bool(value.strip()) and not any(ord(char) < 32 for char in value)


def model_id(value):
    return value is None or (line(value) and value == value.strip())


def efforts(harness):
    return HARNESS_EFFORTS.get(harness, DEFAULT_EFFORTS)


def model_efforts(entry):
    if entry.get('efforts'):
        return ('default', *entry['efforts'])
    if entry['harness'] == 'agy' and entry['model'] and EFFORT_VARIANT.search(entry['model']):
        return EFFORTS[:1]
    return efforts(entry['harness'])


class Conflict(ValueError):
    pass


def validate(config):
    require(isinstance(config, dict) and type(config.get('version')) is int and config['version'] == 1,
            'Unsupported routing configuration version.')
    require(isinstance(config.get('pool'), list) and isinstance(config.get('rules'), list),
            'Routing requires a pool and an ordered list of rules.')
    harnesses = config.get('harnesses', HARNESSES)
    require(isinstance(harnesses, (list, tuple)) and all(harness in HARNESSES for harness in harnesses)
            and len(set(harnesses)) == len(harnesses), 'The pool needs distinct supported Harnesses.')
    pool = {}
    for model in config['pool']:
        require(isinstance(model, dict) and model.get('harness') in harnesses
                and 'model' in model and model_id(model['model']),
                'Each pool entry needs a supported Harness and a model ID.')
        require(model.get('family') is None or line(model['family']), 'Model family must be a single line.')
        listed = model.get('efforts')
        require(listed is None or (isinstance(listed, list) and listed and len(set(listed)) == len(listed)
                                   and all(effort in EFFORTS[1:] for effort in listed)),
                'Model efforts must be distinct supported reasoning efforts.')
        pair = (model['harness'], model['model'])
        require(pair not in pool, 'Duplicate Harness and model in the pool.')
        pool[pair] = model
    for rule in config['rules']:
        require(isinstance(rule, dict) and line(rule.get('name')) and isinstance(rule.get('description'), str)
                and all(line(part) for part in rule['description'].splitlines() if part.strip())
                and bool(rule['description'].strip())
                and isinstance(rule.get('candidates'), list), 'Each rule needs a name and task description.')
        require(review_depth(rule) in REVIEW_DEPTHS,
                f"Rule {rule['name']!r}: Review Depth must be one of {', '.join(REVIEW_DEPTHS)}.")
        seen = set()
        for candidate in rule['candidates']:
            require(isinstance(candidate, dict) and line(candidate.get('harness'))
                    and 'model' in candidate and model_id(candidate['model'])
                    and (candidate['harness'], candidate['model']) in pool and candidate.get('effort') in EFFORTS
                    and candidate.get('role', 'both') in ROLES and type(candidate.get('active', True)) is bool,
                    'Each candidate needs a pool model, supported effort, and eligible role.')
            entry = pool[candidate['harness'], candidate['model']]
            require(candidate['effort'] in model_efforts(entry),
                    f"{candidate['harness']} · {model_label(candidate['model'])} does not support"
                    f" {candidate['effort']} reasoning effort.")
            escalate = candidate.get('escalate_to')
            require(escalate is None or (escalate in model_efforts(entry)
                                         and EFFORTS.index(escalate) > EFFORTS.index(candidate['effort'])),
                    f"{candidate['harness']} · {model_label(candidate['model'])} cannot escalate"
                    f" from {candidate['effort']} to {escalate}.")
            require(escalate is None or candidate.get('role', 'both') != 'reviewer',
                    'Effort escalation applies to Workers only.')
            key = (candidate['harness'], candidate['model'], candidate['effort'], candidate.get('role', 'both'))
            require(key not in seen, f"Rule {rule['name']!r} lists the same candidate twice.")
            seen.add(key)
    notes = config.get('launch_notes', {})
    require(isinstance(notes, dict) and isinstance(notes.get('project', ''), str)
            and isinstance(notes.get('harnesses', {}), dict), 'Invalid launch notes.')
    require(all(harness in HARNESSES and isinstance(note, str)
                for harness, note in notes.get('harnesses', {}).items()), 'Invalid per-Harness launch notes.')
    require(type(config.get('prefer_independent_reviewer', True)) is bool, 'Invalid Reviewer preference.')
    return config


def inline(value):
    longest = max((len(run) for run in re.findall(r'`+', value)), default=0)
    fence = '`' * (longest + 1)
    pad = ' ' if value[:1] == '`' or value[-1:] == '`' or (value[:1] == value[-1:] == ' ' and value.strip()) else ''
    return f'{fence}{pad}{value}{pad}{fence}'


CUSTOM_ENDPOINT = re.compile(r'ANTHROPIC_BASE_URL|endpoint|https?://', re.IGNORECASE)


def warnings(config):
    found = []
    samples = {rule['description'] for rule in default_config()['rules']}
    for rule in config['rules']:
        name = rule['name']
        if rule['description'].strip() in samples:
            found.append(f'Rule {name!r} keeps the sample description. The Runner picks rules by description,'
                         " so describe this project's tasks.")
        for part in ROLES[1:]:
            if part == 'reviewer' and review_depth(rule) == 'none':
                continue
            fits = [row for row in rule['candidates'] if row.get('role', 'both') in ('both', part)]
            if fits and not any(row.get('active', True) for row in fits):
                found.append(f'Rule {name!r} has no active {part} candidate left, so its tasks stay queued.')
        live = [row for row in rule['candidates'] if row.get('active', True)]
        for index, candidate in enumerate(live):
            role = candidate.get('role', 'both')
            dead = [part for part in ROLES[1:] if role in ('both', part) and any(
                pair(earlier) == pair(candidate) and earlier.get('role', 'both') in ('both', part)
                for earlier in live[:index])]
            if dead:
                found.append(f"Rule {name!r}: {candidate['harness']} · {model_label(candidate['model'])}"
                             f" · {candidate['effort']} is never selected as {' or '.join(dead)} because an earlier"
                             ' Candidate uses the same model. Set a retry effort on that Candidate instead.')
    note = config.get('launch_notes', {}).get('harnesses', {}).get('claude', '')
    if os.environ.get('ANTHROPIC_BASE_URL') or CUSTOM_ENDPOINT.search(note):
        unset = [model_label(entry['model']) for entry in config['pool']
                 if entry['harness'] == 'claude' and not entry.get('family')]
        if unset:
            found.append(f"claude may use a custom endpoint, so the detected Model Family of {', '.join(unset)}"
                         ' may be wrong. Set the family on the pool model.')
    return found


def model_label(model):
    return 'Harness default' if model is None else model


def show_model(model):
    return 'Harness default' if model is None else inline(model)


def effective_family(entry):
    return entry.get('family') or detected_family(entry['model'])


def markdown(config, newline):
    lines = [HEADING, '', '### Harness Pool', '']
    harnesses = config.get('harnesses', dict.fromkeys(model['harness'] for model in config['pool']))
    for harness in harnesses:
        lines.append(f'- {inline(harness)}')
        models = [model for model in config['pool'] if model['harness'] == harness]
        for entry in models:
            family = effective_family(entry)
            suffix = f' · family {inline(family)}' if family else ''
            if entry.get('efforts'):
                suffix += f" · efforts {', '.join(entry['efforts'])}"
            lines.append(f"  - {show_model(entry['model'])}{suffix}")
        if not models:
            lines.append('  - No models configured.')
    if not harnesses:
        lines.append('No Harnesses configured.')
    lines.extend(['', '### Routing Rules', ''])
    for index, rule in enumerate(config['rules'], 1):
        description = ' '.join(part.strip() for part in rule['description'].splitlines() if part.strip())
        lines.append(f"{index}. {inline(rule['name'])} · {inline(description)} · review {review_depth(rule)}")
        lines.extend(f"   - {inline(row['harness'])} · {show_model(row['model'])} · effort {row['effort']}"
                     f"{' · escalate to ' + row['escalate_to'] if row.get('escalate_to') else ''}"
                     f" · {row.get('role', 'both')}{'' if row.get('active', True) else ' · disabled'}"
                     for row in rule['candidates'])
        if not rule['candidates']:
            lines.append('   - No eligible candidates configured.')
    preference = 'enabled' if config.get('prefer_independent_reviewer', True) else 'disabled'
    lines.extend(['', '### Reviewer Preference', '', f'Preference for a different Harness and model family is {preference}.'])
    notes = config.get('launch_notes', {})
    launch_notes = [('Project-wide', notes.get('project', '')), *notes.get('harnesses', {}).items()]
    if any(note.strip() for _, note in launch_notes):
        lines.extend(['', '### Launch Notes'])
        for label, note in launch_notes:
            if note.strip():
                lines.extend(['', f'#### {label}', ''])
                lines.extend(f'> {part}' if part else '>' for part in note.strip('\r\n').splitlines())
    return newline.join(lines).rstrip() + newline


def reviewer_rank(candidate, family, worker, worker_family):
    if worker is None:
        return 0
    different_harness = candidate['harness'] != worker['harness']
    if family and worker_family:
        if family.strip().casefold() != worker_family.strip().casefold():
            return 0 if different_harness else 1
    elif different_harness:
        return 2
    return 3


def assignments(common_dir, now=None):
    # shortcut: counts only this repository's Run Records, not other repos sharing the subscription; upgrade with a shared usage ledger.
    since = (now or datetime.now(timezone.utc)) - timedelta(days=HISTORY_DAYS)
    found = []
    for path in Path(common_dir, 'implement-tasks').glob('*/run.json'):
        try:
            run = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for prefix in ('worker', 'reviewer'):
            stamp = run.get(f'{prefix}_assigned_at')
            try:
                when = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            except (AttributeError, ValueError):
                continue
            if when.tzinfo and when >= since and run.get(f'{prefix}_harness'):
                found.append((run[f'{prefix}_harness'], run.get(f'{prefix}_model'), when))
    return found


def active_usage(common_dir):
    """Active Harness and model counts from the Run Records of in-flight tasks, in runtime-payload shape."""
    harnesses, models = {}, {}
    for path in Path(common_dir, 'implement-tasks').glob('*/run.json'):
        try:
            run = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        phase = run.get('phase')
        roles = ('worker', 'reviewer') if phase in ('review_starting', 'reviewing') else ('worker',)
        for role in roles if phase in ACTIVE_PHASES else ():
            harness = run.get(f'{role}_harness')
            if harness:
                model = run.get(f'{role}_model')
                key = (harness, None if model is None else str(model))
                harnesses[harness] = harnesses.get(harness, 0) + 1
                models[key] = models.get(key, 0) + 1
    return {'harnesses': {name: {'active': count} for name, count in harnesses.items()},
            'models': [{'harness': h, 'model': m, 'active': count} for (h, m), count in models.items()]}


def with_active(observed, runtime):
    """Overlay the explicit runtime payload on observed counts; explicit entries win per Harness and model."""
    harnesses = {**observed['harnesses'], **{name: {**observed['harnesses'].get(name, {}), **usage}
                                             for name, usage in runtime.get('harnesses', {}).items()}}
    seen = {(entry.get('harness'), entry.get('model')): entry for entry in observed['models']}
    for entry in runtime.get('models', []):
        key = (entry.get('harness'), entry.get('model'))
        seen[key] = {**seen.get(key, {}), **entry}
    return {**runtime, 'harnesses': harnesses, 'models': list(seen.values())}


def select(config, matches, role, runtime, history=()):
    if config is None:
        return {'status': 'legacy'}
    if not matches:
        return {'status': 'queued', 'reason': 'No routing rule matches the task.'}
    require(all(1 <= index <= len(config['rules']) for index in matches), 'Invalid routing rule position.')
    position = min(matches)
    rule = config['rules'][position - 1]
    decision = {'rule': rule['name'], 'position': position, 'review_depth': review_depth(rule)}
    if role == 'reviewer' and decision['review_depth'] == 'none':
        return {**decision, 'status': 'skipped', 'reason': f"Rule {rule['name']!r} has Review Depth none."}
    eligible = [row for row in rule['candidates'] if row.get('role', 'both') in ('both', role)]
    if not eligible:
        return {**decision, 'status': 'queued', 'reason': f"Rule {rule['name']!r} has no {role}-eligible candidate."}
    eligible = [row for row in eligible if row.get('active', True)]
    if not eligible:
        return {**decision, 'status': 'queued', 'reason': f"Rule {rule['name']!r} has no active {role} candidate."}
    runtime = Runtime(runtime)
    eligible, reason = runtime.candidates(eligible)
    if not eligible:
        return {**decision, 'status': 'queued', 'reason': f"Rule {rule['name']!r}: {reason}."}
    families = {pair(entry): effective_family(entry) for entry in config['pool']}
    worker = runtime.worker if role == 'reviewer' and config.get('prefer_independent_reviewer', True) else None
    worker_family = worker and (worker.get('family') or families.get(pair(worker)) or detected_family(worker['model']))

    def priority(candidate):
        harness, model = pair(candidate)
        # shortcut: every Assignment weighs the same regardless of model or effort; upgrade with per-model weights.
        by_harness = sum(item[0] == harness for item in history)
        used = [item[2] for item in history if item[:2] == (harness, model)]
        return (reviewer_rank(candidate, families[pair(candidate)], worker, worker_family), *runtime.load(candidate),
                runtime.quota(candidate), by_harness, len(used), max(used).timestamp() if used else 0)

    candidate = min(eligible, key=priority)
    assignment = {**candidate, 'family': families[pair(candidate)]}
    return {**decision, 'status': 'selected', 'assignment': assignment}


def policy_section(text):
    """Return the offsets of the routing section, skipping headings in fenced examples."""
    start = end = None
    fence = ''
    offset = 0
    for row in text.splitlines(keepends=True):
        content = row.rstrip('\r\n')
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', content)
        if marker:
            run, suffix = marker.groups()
            if not fence:
                fence = run
            elif run.startswith(fence) and not suffix.strip():
                fence = ''
        elif not fence and re.match(r'^ {0,3}#{1,2}(?:[ \t]|$)', content):
            title = re.sub(r'[ \t]+#+[ \t]*$', '', content).strip()
            if start is not None:
                end = offset
                break
            if title == HEADING:
                start = offset
        offset += len(row)
    return start, end if end is not None else len(text)


def read_bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def decode_config(data):
    return None if data is None else validate(json.loads(data))


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(data)
    try:
        if path.exists():
            temporary.chmod(path.stat().st_mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def repository_lock(path):
    with path.open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


class Project:
    def __init__(self, root, policy, git_dir):
        self.root = root
        self.config = (root / CONFIG).resolve()
        self.policy = (root / policy).resolve()
        self.lock = threading.Lock()
        self.stopping = False
        self.lock_path = git_dir / 'implement-tasks-routing.lock'
        require(self.config.is_relative_to(root) and self.policy.is_relative_to(root)
                and self.config != self.policy, 'Choose a policy file inside the project.')

    def snapshot(self):
        config = read_bytes(self.config)
        policy = read_bytes(self.policy)
        revision = hashlib.sha256(repr((config, policy)).encode()).hexdigest()
        return config, policy, revision

    def state(self):
        with self.lock, repository_lock(self.lock_path):
            config, policy, revision = self.snapshot()
        handwritten = ''
        if config is None and policy:
            text = policy.decode('utf-8-sig')
            start, end = policy_section(text)
            if start is not None:
                handwritten = text[start:end]
        config = decode_config(config) or default_config()
        families = {entry['model']: detected_family(entry['model']) for entry in config['pool'] if entry['model']}
        return {'project': self.root.name, 'config': config, 'families': families,
                'revision': revision, 'harnesses': HARNESSES, 'review_depths': REVIEW_DEPTHS,
                'efforts': {harness: efforts(harness) for harness in HARNESSES},
                'policy': self.policy.relative_to(self.root).as_posix(), 'handwritten': handwritten}

    def render(self, config, policy):
        has_bom = bool(policy and policy.startswith(b'\xef\xbb\xbf'))
        text = policy.decode('utf-8-sig') if policy else ''
        first_break = re.search(r'\r\n|\n', text)
        newline = first_break[0] if first_break else '\n'
        start, end = policy_section(text)
        preview = markdown(config, newline)
        if start is None:
            if not text:
                text = '# Implement Tasks' + newline * 2
            elif not text.endswith(newline * 2):
                text += newline if text.endswith(newline) else newline * 2
            updated = text + preview
        else:
            section = text[start:end]
            separator = re.search(r'(?:[\t ]*\r?\n)+\Z', section)
            trailing = separator[0].split('\n', 1)[1] if separator else ''
            updated = text[:start] + preview + trailing + text[end:]
        return preview, updated.encode('utf-8-sig' if has_bom else 'utf-8')

    def edit(self, payload, save):
        require(isinstance(payload, dict), 'Expected a routing form.')
        config = validate(payload.get('config'))
        with self.lock, repository_lock(self.lock_path):
            require(not self.stopping, 'The editor has stopped.')
            _, old_policy, revision = self.snapshot()
            if payload.get('revision') != revision:
                raise Conflict('Project files changed since the editor loaded them.')
            preview, updated = self.render(config, old_policy)
            if save:
                encoded = (json.dumps(config, indent=2, ensure_ascii=False) + '\n').encode()
                atomic_write(self.policy, updated)
                try:
                    atomic_write(self.config, encoded)
                except OSError:
                    if old_policy is None:
                        self.policy.unlink()
                    else:
                        atomic_write(self.policy, old_policy)
                    raise
                _, _, revision = self.snapshot()
        return {'markdown': preview, 'revision': revision, 'warnings': warnings(config)}


def serve(project, open_browser, background=False):
    prefix = '/' + secrets.token_urlsafe(24) + '/'

    class Editor(BaseHTTPRequestHandler):
        def authorized(self):
            return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}' and self.path.startswith(prefix)

        def respond(self, body, content_type, status=200):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def respond_json(self, value, status=200):
            self.respond(json.dumps(value).encode(), 'application/json', status)

        def do_GET(self):
            if self.path == '/favicon.ico':
                self.respond(b'', 'image/x-icon', 204)
                return
            if not self.authorized():
                self.send_error(404)
                return
            route = self.path[len(prefix):]
            if route == 'state':
                try:
                    self.respond_json({**project.state(), 'background': background})
                except (OSError, ValueError) as error:
                    self.respond_json({'error': str(error), 'background': background}, 400)
                return
            if route.startswith('catalog/'):
                harness = route.removeprefix('catalog/')
                try:
                    require(harness in HARNESSES, 'Unknown Harness.')
                    models = catalog(harness, project.root)
                    self.respond_json({'models': list(models),
                                       'families': {model: detected_family(model) for model in models},
                                       'efforts': {model: levels for model, levels in models.items() if levels}})
                except ValueError as error:
                    self.respond_json({'error': str(error)}, 400)
                return
            files = {'': ('index.html', 'text/html'), 'style.css': ('style.css', 'text/css'),
                     'editor.js': ('editor.js', 'text/javascript')}
            if route not in files:
                self.send_error(404)
                return
            filename, content_type = files[route]
            self.respond((ASSETS / filename).read_bytes(), content_type + '; charset=utf-8')

        def do_POST(self):
            route = self.path[len(prefix):]
            routes = ('preview', 'save', 'family', 'close') if background else ('preview', 'save', 'family')
            if not self.authorized() or route not in routes:
                self.send_error(404)
                return
            try:
                require(self.headers.get_content_type() == 'application/json', 'Expected JSON.')
                length = int(self.headers.get('Content-Length', '0'))
                require(0 < length <= 1024 * 1024, 'Invalid form size.')
                payload = json.loads(self.rfile.read(length))
                if route == 'close':
                    with project.lock:
                        project.stopping = True
                    try:
                        self.respond_json({'closed': True})
                    finally:
                        self.server.shutdown()
                elif route == 'family':
                    require(isinstance(payload, dict) and 'model' in payload and model_id(payload['model']),
                            'Expected a model ID.')
                    self.respond_json({'family': detected_family(payload['model'])})
                else:
                    self.respond_json(project.edit(payload, save=route == 'save'))
            except (OSError, ValueError) as error:
                self.respond_json({'error': str(error)}, 409 if isinstance(error, Conflict) else 400)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Editor) as server:
        url = f'http://127.0.0.1:{server.server_port}{prefix}'
        print(url, flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def open_editor(project, open_browser):
    command = [sys.executable, str(Path(__file__).resolve()), '--policy', str(project.policy),
               'edit', '--no-browser', '--background-server']
    if os.name == 'nt':
        detached = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        detached = {'start_new_session': True}
    child = subprocess.Popen(command, cwd=project.root, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, **detached)
    with child.stdout:
        url = child.stdout.readline().strip()
    if not url.startswith('http://127.0.0.1:'):
        child.wait()
        raise ValueError('The routing editor could not start.')
    print(url, flush=True)
    if open_browser:
        webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy', type=Path, default=POLICY, help='Project-relative Markdown policy path.')
    commands = parser.add_subparsers(dest='command', required=True)
    editor = commands.add_parser('edit', help='Open the local routing editor.')
    editor.add_argument('--no-browser', action='store_true', help='Print the editor URL for manual opening.')
    editor.add_argument('--background-server', action='store_true', help=argparse.SUPPRESS)
    opener = commands.add_parser('open', help='Open the local routing editor in the background.')
    opener.add_argument('--no-browser', action='store_true', help='Print the editor URL for manual opening.')
    commands.add_parser('rules', help='Print settings as JSON, or null for legacy routing.')
    selector = commands.add_parser('select', help='Select a candidate from the first rule matching the task.')
    selector.add_argument('--matches', type=int, nargs='*', default=[], help='Matching rules by 1-based position.')
    selector.add_argument('--role', choices=ROLES[1:], required=True)
    selector.add_argument('--runtime', action='store_true', help='Read invocation restrictions and usage as JSON from stdin.')
    arguments = parser.parse_args()
    try:
        result = subprocess.run(['git', 'rev-parse', '--show-toplevel', '--absolute-git-dir'], capture_output=True, check=True)
        root, git_dir = (Path(part).resolve() for part in os.fsdecode(result.stdout).splitlines())
        project = Project(root, arguments.policy, git_dir)
        if arguments.command == 'edit':
            if arguments.background_server:
                # Windows keeps a process's working directory locked until it exits.
                os.chdir(tempfile.gettempdir())
            serve(project, not arguments.no_browser, arguments.background_server)
        elif arguments.command == 'open':
            open_editor(project, not arguments.no_browser)
        else:
            config = decode_config(read_bytes(project.config))
            result = config
            if arguments.command == 'select':
                runtime = json.load(sys.stdin) if arguments.runtime else {}
                common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                                        capture_output=True, text=True, check=True).stdout.strip()
                if not isinstance(runtime, dict):
                    raise ValueError('Expected a runtime routing object.')
                Runtime(runtime)
                runtime = with_active(active_usage(common), runtime)
                result = select(config, arguments.matches, arguments.role, runtime, assignments(common))
            print(json.dumps(result))
    except subprocess.CalledProcessError:
        parser.exit(2, 'Run the routing command from a Git project.\n')
    except (OSError, ValueError) as error:
        parser.exit(2, f'{error}\n')


if __name__ == '__main__':
    main()
