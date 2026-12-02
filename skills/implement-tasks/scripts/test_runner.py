#!/usr/bin/env python3
"""Unit tests for runner.py with hc, herdr-app, git, gh and backlog stubbed by a scripted fake."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import shlex
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import runner

BASE_SHA, WORK_SHA, CARD_SHA, MERGE_SHA, DONE_SHA = 'b' * 40, 'w' * 40, 'c' * 40, 'm' * 40, 'd' * 40
CARD = {'title': 'Add login', 'description': 'Users log in.', 'path': 'backlog/tasks/task-7 - Add-login.md',
        'assignees': [], 'acceptanceCriteria': [{'index': 1, 'text': 'Login works', 'checked': False}],
        'documentation': [], 'references': []}


class Fake:
    """Command runner stub: `fail` maps an argv prefix to (code, stdout, stderr); everything else succeeds."""

    def __init__(self, test):
        self.test, self.calls, self.fail, self.sends = test, [], {}, 0
        self.ci = (0, 'All checks passed', '')
        self.rollup = []
        self.pr_head = WORK_SHA
        self.merge_state = 'CLEAN'
        self.startup_polls = {}
        self.agent_script, self.screen = {}, {}
        self.enters, self.enter_fixes = 0, True
        self.send_receipt = {}

    def __call__(self, argv, cwd=None):
        argv = [str(a) for a in argv]
        words = argv[3:] if argv[:2] == ['git', '-C'] else argv
        tool = argv[0]
        self.calls.append(argv)
        for prefix, result in self.fail.items():
            if tuple(([tool] + words if tool == 'git' else words)[:len(prefix)]) == prefix:
                return result
        if tool == 'git':
            if words[:3] == ['rev-parse', '-q', '--verify']:
                return 1, '', ''  # no MERGE_HEAD
            return 0, self.git(words, Path(argv[2])), ''
        if tool == 'hc':
            if words[1] == 'send':
                self.sends += 1
                return 0, json.dumps(self.send_receipt), ''
            if words[1] == 'keys':
                self.enters += 1
                if self.enter_fixes:
                    self.agent_script[words[2]] = [('working', self.sends)]
            if words[1] == 'get':
                terminal = words[-1]
                if self.startup_polls.get(terminal, 0) > 0:
                    self.startup_polls[terminal] -= 1
                    return 0, '{"state": "live", "status": null}', ''
                if terminal in self.agent_script:
                    script = self.agent_script[terminal]
                    if len(script) > 1:  # consume scripted polls; the last one is sticky
                        self.agent_script[terminal] = script[1:]
                    state, turn = script[0]
                    return 0, json.dumps({'state': 'live', 'status': {'state': state}, 'turn': turn}), ''
                return 0, json.dumps({'state': 'live', 'status': {'state': 'idle'}, 'turn': self.sends}), ''
            if words[1] == 'read':
                terminal = words[-1]
                if terminal in self.screen:
                    return 0, json.dumps({'text': self.screen[terminal]}), ''
                if terminal == 't-worker':
                    return 0, json.dumps({'text': 'working\nTokens: 7.45M in / 12k out'}), ''
            return 0, '{}', ''
        if tool == 'herdr-app':
            return 0, self.herdr(argv[1:]), ''
        if tool == 'sh':
            return 0, '', ''
        if tool == 'backlog':
            return 0, json.dumps({'task': CARD}) if words[1:3] == ['task', 'view'] else '', ''
        if tool == 'gh':
            return self.gh(argv[1:])
        return 0, '', ''

    def git(self, words, where):
        if words[:2] == ['rev-parse', 'HEAD']:
            return WORK_SHA if where == self.test.worktree else DONE_SHA
        if words[:2] == ['rev-parse', 'origin/main']:
            return BASE_SHA
        if words[:2] == ['rev-list', '-n']:
            return '' if words[-1] == f'{BASE_SHA}..{BASE_SHA}' else WORK_SHA
        if words[:2] == ['cat-file', '-t']:
            return 'blob' if words[-1].endswith(':src/login.py') else ''
        if words[:2] == ['rev-parse', '--abbrev-ref']:
            return 'main'
        if words[:2] == ['rev-parse', '--path-format=absolute']:
            return str(self.test.common)
        if words[:1] == ['rev-parse']:
            return DONE_SHA
        if words[:2] == ['worktree', 'remove']:
            Path(words[2]).exists() and __import__('shutil').rmtree(words[2])
        if words[:2] == ['worktree', 'add']:
            Path(words[4]).mkdir(parents=True)
        return ''

    def herdr(self, words):
        if words[0] == 'ls':
            terminals = [{'terminal': t, 'pane': f'p-{t}'}
                         for t in ('t-runner', 't-worker', 't-review', 't-sum')]
            return json.dumps({'spaces': [{'tabs': [{'terminals': terminals}]}]})
        method = words[1]
        if method == 'space.new':
            return json.dumps({'space': 's-7', 'tab': 'tab-7', 'terminal': 't-worker'})
        if method == 'pane.split':
            return json.dumps({'pane': 'p-new', 'terminal': 't-review'})
        if method == 'tab.new':
            return json.dumps({'space': 's-7', 'tab': 'tab-sum', 'terminal': 't-sum'})
        return '{}'

    def current_head(self, advance=False):
        head = self.pr_head
        if isinstance(head, list):  # scripted polls; the last one is sticky
            head = head[0]
            if advance and len(self.pr_head) > 1:
                self.pr_head = self.pr_head[1:]
        return head

    def gh(self, words):
        if words[:2] == ['pr', 'list']:
            return 0, json.dumps([{'url': 'https://gh/pr/9', 'number': 9, 'headRefOid': self.current_head()}]), ''
        if words[:2] == ['pr', 'checks']:
            ci = self.ci
            if isinstance(ci, list) and ci and isinstance(ci[0], tuple):  # scripted polls; the last one is sticky
                if len(ci) > 1:
                    self.ci = ci[1:]
                ci = ci[0]
            return ci
        if words[:2] == ['repo', 'view']:
            return 0, 'owner/repo', ''
        if words[:2] == ['api', 'graphql']:
            rollup = self.rollup
            if rollup and (isinstance(rollup[0], list) or rollup[0] is None):  # scripted polls; last is sticky
                if len(rollup) > 1:
                    self.rollup = rollup[1:]
                rollup = rollup[0]
            if rollup is None:
                rollup_block = None  # Commit.statusCheckRollup is null before GitHub registers checks
            else:
                rollup_block = {'contexts': {'pageInfo': {'hasNextPage': False}, 'nodes': rollup}}
            return 0, json.dumps({'data': {'repository': {'pullRequest': {'commits': {'nodes': [{'commit': {
                'oid': self.current_head(advance=True),
                'statusCheckRollup': rollup_block,
            }}]}}}}}), ''
        if words[:2] == ['pr', 'view']:
            state = self.merge_state
            if isinstance(state, list) and len(state) > 1:  # scripted polls; the last one is sticky
                self.merge_state, state = state[1:], state[0]
            elif isinstance(state, list):
                state, self.merge_state = state[0], state[0]
            return 0, json.dumps({'state': 'OPEN', 'headRefOid': self.current_head(advance=True),
                                  'mergeCommit': {'oid': MERGE_SHA}, 'mergeStateStatus': state}), ''
        if words[:2] == ['run', 'list']:
            return 0, json.dumps([{'databaseId': 41, 'conclusion': 'failure', 'headSha': WORK_SHA}]), ''
        if words[:2] == ['run', 'view']:
            return 0, 'test_login FAILED', ''
        return 0, '', ''

    def has(self, *prefix):
        return any(tuple(c[3:] if c[:2] == ['git', '-C'] else c)[:len(prefix)] == prefix for c in self.calls)


class RunnerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.common, self.base, self.repo = root / 'repo/.git', root / 'repo/.git/implement-tasks', root / 'repo'
        self.base.mkdir(parents=True)
        (root / 'herdr').mkdir()
        (root / 'herdr/settings.json').write_text(json.dumps({'worktrees': {'directory': str(root / 'wt')}}))
        self.worktree = root / 'wt/repo/tasks-task-7'
        env = mock.patch.dict(os.environ, {'HERDR_APP_HOME': str(root / 'herdr'), 'HC_TERMINAL_ID': 't-runner'})
        env.start()
        self.addCleanup(env.stop)
        self.fake = Fake(self)
        self.session()

    def session(self, **values):
        data = {'backend': 'gui', 'delivery_mode': 'local', 'primary_checkout': str(self.repo),
                'primary_branch': 'main', 'tasks': [], **values}
        (self.base / 'session.json').write_text(json.dumps(data))

    def runner(self):
        return runner.Runner(self.base, self.fake, {'interval': 0, 'idle_polls': 3, 'verify_polls': 2}, 0)

    def run_record(self):
        return json.loads((self.base / 'TASK-7/run.json').read_text())

    def set_run(self, **values):
        (self.base / 'TASK-7').mkdir(exist_ok=True)
        self.worktree.mkdir(parents=True, exist_ok=True)
        data = {'task_id': 'TASK-7', 'worktree_path': self.worktree.as_posix(), 'task_branch': 'tasks/task-7',
                'base_sha': BASE_SHA, 'submitted_sha': WORK_SHA, 'reviewed_sha': WORK_SHA,
                'task_card_path': CARD['path'], 'worker_terminal_id': 't-worker', 'worker_pane_id': 'p-t-worker',
                'impl_token': 'impl-1', 'worker_name': 'worker-task-7', 'review_depth': 'standard',
                'space_id': 's-7', 'review_terminal_id': 't-review', 'ship_token': 'ship-1', **values}
        (self.base / 'TASK-7/run.json').write_text(json.dumps(data))

    def dispatch(self):
        return self.runner().dispatch('TASK-7', ['codex', '--no-daemon'],
                                      {'worker_harness': 'codex', 'worker_model': 'gpt', 'worker_effort': 'high'})

    def review(self):
        return self.runner().review('TASK-7', ['claude'], {'reviewer_harness': 'claude'})

    def assert_delivery_retry(self, launch, terminal, phase, next_phase, note):
        self.fake.startup_polls[terminal] = 1000
        with self.assertRaisesRegex(runner.RunnerError, r'no agent status.*Retry: python .*deliver\.py') as caught:
            launch()
        self.assertEqual(self.fake.sends, 0)
        self.assertEqual(self.run_record()['phase'], phase)
        self.assertFalse(self.fake.has('herdr-app', 'do', 'space.close'))
        self.assertFalse(self.fake.has('herdr-app', 'do', 'pane.close'))
        self.assertFalse(self.fake.has('worktree', 'remove'))
        status = self.base / 'status.md'
        self.assertIn('prompt undelivered', status.read_text(encoding='utf-8'))

        self.fake.startup_polls[terminal] = 4
        args = shlex.split(str(caught.exception).split('Retry: ', 1)[1])[2:]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(runner.delivery.main([*args, '--interval', '0'], run=self.fake), 0)
        self.assertEqual(self.fake.sends, 1)
        run = self.run_record()
        self.assertEqual((run['phase'], run['notes']), (next_phase, note))
        rendered = status.read_text(encoding='utf-8')
        self.assertIn(f'| TASK-7 | {next_phase} |', rendered)
        self.assertIn(note, rendered)
        self.assertNotIn('prompt undelivered', rendered)
        return run


class DispatchTest(RunnerTest):
    def test_dispatch_waits_for_the_worker_harness(self):
        self.fake.startup_polls['t-worker'] = 4
        self.assertEqual(self.dispatch()['phase'], 'implementing')
        self.assertEqual(self.fake.sends, 1)

    def test_worker_startup_timeout_leaves_the_worktree_open_and_retry_refreshes_status(self):
        self.assert_delivery_retry(self.dispatch, 't-worker', 'starting', 'implementing',
                                   'waiting for the ready report')

    def test_dispatch_commits_the_card_creates_the_worktree_and_delivers_the_prompt(self):
        run = self.dispatch()

        self.assertTrue(self.fake.has('backlog', 'task', 'edit', 'TASK-7', '-s', 'In Progress', '-a', 'worker-task-7'))
        self.assertTrue(self.fake.has('commit', '--only', '-m', 'TASK-7: In Progress', '--', CARD['path']))
        self.assertTrue(self.fake.has('worktree', 'add', '-b', 'tasks/task-7', str(self.worktree), DONE_SHA))
        space = next(json.loads(c[3]) for c in self.fake.calls if c[:3] == ['herdr-app', 'do', 'space.new'])
        self.assertEqual(space['folder'], self.worktree.as_posix())
        self.assertIs(space['focus'], False)
        self.assertEqual(space['argv'], ['codex', '--no-daemon'])
        prompt = self.worktree / '.implement-tasks/TASK-7/prompt.md'
        self.assertIn('Read and follow ' + prompt.as_posix(), [c[-1] for c in self.fake.calls if c[:2] == ['hc', 'send']])
        self.assertIn(run['impl_token'], prompt.read_text(encoding='utf-8'))
        self.assertEqual((run['phase'], run['worker_pane_id'], run['base_sha']), ('implementing', 'p-t-worker', DONE_SHA))
        self.assertEqual(run['worker_harness'], 'codex')
        self.assertIn('.implement-tasks/', (self.common / 'info/exclude').read_text())
        self.assertIn('| TASK-7 | implementing |', (self.base / 'status.md').read_text(encoding='utf-8'))

    def test_pr_mode_pins_the_base_to_origin(self):
        self.session(delivery_mode='pr')
        run = self.dispatch()
        self.assertTrue(self.fake.has('fetch', 'origin', 'main'))
        self.assertEqual(run['base_sha'], BASE_SHA)

    def test_a_dirty_card_stops_before_any_change(self):
        self.fake.fail[('git', 'status')] = (0, ' M card', '')
        with self.assertRaisesRegex(runner.RunnerError, 'uncommitted changes'):
            self.dispatch()
        self.assertFalse(self.fake.has('backlog', 'task', 'edit'))

    def test_failed_worker_launch_rolls_back_space_worktree_branch_and_card(self):
        self.fake.fail[('herdr-app', 'do', 'space.new')] = (1, '', 'space.new: boom')
        with self.assertRaisesRegex(runner.RunnerError, 'boom.*rollback: removed the worktree'):
            self.dispatch()
        self.assertTrue(self.fake.has('worktree', 'remove', str(self.worktree)))
        self.assertTrue(self.fake.has('branch', '-D', 'tasks/task-7'))
        self.assertTrue(self.fake.has('revert', '--no-edit', DONE_SHA))
        run = self.run_record()
        self.assertEqual(run['phase'], 'needs_attention')
        self.assertIsNone(run['worktree_path'])

    def test_failed_delivery_keeps_the_worker_and_prints_a_retry_command(self):
        self.fake.fail[('hc', 'get')] = (1, '{"error": {"kind": "not_found", "message": "gone"}}', '')
        with self.assertRaisesRegex(runner.RunnerError, r'not delivered.*\(gone\).*Retry: python .*deliver\.py'):
            self.dispatch()
        self.assertFalse(self.fake.has('revert'))
        self.assertEqual(self.run_record()['phase'], 'starting')

    def test_a_second_dispatch_is_refused(self):
        self.set_run()
        with self.assertRaisesRegex(runner.RunnerError, 'already has a worktree'):
            self.dispatch()


class LaunchTest(RunnerTest):
    def space_argv(self):
        return next(json.loads(c[3])['argv'] for c in self.fake.calls if c[:3] == ['herdr-app', 'do', 'space.new'])

    def dispatch_cli(self, *args):
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base):
            self.assertEqual(runner.main(['dispatch', 'TASK-7', *args], self.fake), 0)

    def test_argv_follows_the_launch_matrix(self):
        self.assertEqual(runner.build_argv('claude', 'opus', 'max', windows=False),
                         ['claude', '--model', 'opus', '--effort', 'max', '--dangerously-skip-permissions'])
        self.assertEqual(runner.build_argv('pi', 'zai/glm-5.3', 'default', windows=False),
                         ['pi', '--model', 'zai/glm-5.3', '--approve'])
        self.assertEqual(runner.build_argv('codex', None, None, windows=False)[0], 'codex')
        self.assertEqual(runner.build_argv('codex', 'gpt-5', 'high', windows=True)[-1],
                         "codex -m 'gpt-5' -c 'model_reasoning_effort=\\\"high\\\"' "
                         "--dangerously-bypass-approvals-and-sandbox --no-daemon")
        self.assertEqual(runner.build_argv('agy', 'glm-5', None, windows=False),
                         ['agy', '--model', 'glm-5', '--dangerously-skip-permissions'])
        self.assertEqual(runner.build_argv('agy', None, 'high', windows=False),
                         ['agy', '--effort', 'high', '--dangerously-skip-permissions'])
        self.assertEqual(runner.build_argv('pi', "Claude O'Sonnet", None, windows=True)[-1],
                         "pi --model 'Claude O''Sonnet' --approve")
        self.assertEqual(runner.build_argv('pi', None, 'low', windows=True)[-1], "pi --thinking 'low' --approve")
        with self.assertRaises(runner.RunnerError):
            runner.build_argv('crush', None, None)

    @unittest.skipUnless(os.name == 'nt', 'Windows PowerShell native argument passing')
    def test_powershell_passes_values_to_a_native_program_unchanged(self):
        code = 'import sys,json;print(json.dumps(sys.argv[1:], ensure_ascii=True))'
        for value in ('Claude Sonnet', '@alias', 'it’s', "it's", 'a"b', 'a "b c" d', 'x\\', 'x y\\', '$x `y', '%PATH%'):
            inner = ['powershell', '-NoLogo', '-Command', f'& "{sys.executable}" -c "{code}" ' + runner.ps_quote(value)]
            # Herdr Desktop wraps the argv in single-quoted literals inside an outer pwsh.
            outer = ['pwsh', '-NoProfile', '-Command', '& ' + ' '.join("'" + p.replace("'", "''") + "'" for p in inner)]
            for argv in (inner, *([outer] if shutil.which('pwsh') else [])):
                done = subprocess.run(argv, capture_output=True, text=True)
                self.assertEqual(json.loads(done.stdout), [value], f'{argv[0]}: {done.stderr}')

    def test_a_json_quoted_model_keeps_its_parsed_text(self):
        self.dispatch_cli('worker_harness=pi', 'worker_model="123"')
        self.assertEqual(self.run_record()['worker_model'], '123')

    def test_numeric_model_text_is_recorded_as_text(self):
        self.dispatch_cli('worker_harness=pi', 'worker_model=123', 'worker_effort=high')
        self.assertEqual(self.run_record()['worker_model'], '123')

    def test_dispatch_builds_argv_from_the_assignment_unless_overridden(self):
        self.dispatch_cli('worker_harness=claude', 'worker_model=opus', 'worker_effort=high')
        self.assertEqual(self.space_argv(), runner.build_argv('claude', 'opus', 'high'))
        self.fake.calls.clear()
        (self.base / 'TASK-7/run.json').unlink()
        __import__('shutil').rmtree(self.worktree)
        self.dispatch_cli('--argv', '["my","cmd"]', 'worker_harness=claude')
        self.assertEqual(self.space_argv(), ['my', 'cmd'])


class ReviewTest(RunnerTest):
    def test_review_waits_for_the_reviewer_harness(self):
        self.set_run(reviewed_sha=None)
        self.fake.startup_polls['t-review'] = 4
        self.assertEqual(self.review()['phase'], 'reviewing')
        self.assertEqual(self.fake.sends, 1)

    def test_reviewer_startup_timeout_leaves_the_pane_open_and_retry_starts_round_zero(self):
        self.set_run(reviewed_sha=None, round=3)
        run = self.assert_delivery_retry(self.review, 't-review', 'review_starting', 'reviewing',
                                         'waiting for the Reviewer verdict')
        self.assertEqual(run['round'], 0)

    def test_review_splits_the_worker_pane_and_delivers_the_review_prompt(self):
        self.set_run(reviewed_sha=None)
        run = self.runner().review('TASK-7', ['claude'], {'reviewer_harness': 'claude'})
        split = next(json.loads(c[3]) for c in self.fake.calls if c[:3] == ['herdr-app', 'do', 'pane.split'])
        self.assertEqual(split['pane'], 'p-t-worker')
        self.assertEqual((run['phase'], run['review_terminal_id']), ('reviewing', 't-review'))
        self.assertTrue((self.worktree / '.implement-tasks/TASK-7/review-prompt.md').exists())

    def test_missing_review_depth_spawns_nothing(self):
        self.set_run(review_depth=None)
        with self.assertRaisesRegex(runner.RunnerError, 'review_depth'):
            self.runner().review('TASK-7', ['claude'], {'reviewer_harness': 'claude'})
        self.assertFalse(self.fake.has('herdr-app', 'do', 'pane.split'))


class VerifyReportTest(RunnerTest):
    REVIEW_SECTIONS = {
        'Spec': 'No findings.',
        'Standards': 'No findings.',
        'Correctness': 'No findings.',
        'Checks': '- File `src/login.py`',
        'Approval reason': 'The diff touches a path that requires human approval.',
    }

    def verify(self, role='reviewer', sha=WORK_SHA, token='rev-1', verdict=None):
        return self.runner().verify_report('TASK-7', role, sha, token, verdict)

    def report(self, name, contents='report'):
        artifacts = self.worktree / '.implement-tasks/TASK-7'
        artifacts.mkdir(parents=True, exist_ok=True)
        (artifacts / name).write_text(contents, encoding='utf-8')

    def review_report(self, **sections):
        report = ''.join(f'## {heading}\n\n{body}\n\n' for heading, body in (self.REVIEW_SECTIONS | sections).items()
                         if body is not None)
        self.report('review-report.md', report)

    def setUp(self):
        super().setUp()
        self.set_run(submitted_sha=None, reviewed_sha=None, review_token='rev-1')

    def test_a_reviewer_pass_records_reviewed_sha_and_prints_the_diff_stat(self):
        self.review_report()
        self.fake.git = lambda words, where, base=self.fake.git: ' 1 file changed' if words[:2] == ['diff', '--stat']             else base(words, where)
        run = self.verify()
        self.assertEqual((run['reviewed_sha'], run['submitted_sha']), (WORK_SHA, None))
        self.assertTrue(self.fake.has('diff', '--stat', f'{BASE_SHA}...{WORK_SHA}'))

    def test_reviewer_pass_syncs_the_correction_round(self):
        self.review_report()
        for previous, current in ((0, 3), (0, 1), (2, 0)):
            with self.subTest(previous=previous, current=current):
                self.set_run(review_token='rev-1', round=previous)
                self.report('review-state.json', json.dumps({'task_id': 'TASK-7', 'round': current}))
                with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), redirect_stdout(io.StringIO()):
                    self.assertEqual(runner.main(['verify-report', 'TASK-7', '--role', 'reviewer', '--sha', WORK_SHA,
                                                  '--token', 'rev-1'], self.fake), 0)
                self.assertEqual(self.run_record()['round'], current)

    def test_reviewer_pass_preserves_the_round_without_usable_review_state(self):
        self.set_run(review_token='rev-1', round=2)
        self.review_report()
        for state in (None, '{', '[]', '{}', '{"round": "3"}', '{"round": true}', '{"round": 1.5}', '{"round": -1}'):
            with self.subTest(state=state):
                if state is not None:
                    self.report('review-state.json', state)
                self.verify()
                self.assertEqual(self.run_record()['round'], 2)

    def test_reviewer_pass_requires_findings_or_an_explicit_clear_result_on_each_axis(self):
        for axis in ('Spec', 'Standards', 'Correctness'):
            for body in (None, ' '):
                with self.subTest(axis=axis, body=body):
                    self.review_report(**{axis: body})
                    self.assertRefused(f'## {axis}')

    def test_reviewer_pass_requires_an_approval_reason(self):
        for reason in (None, '  '):
            with self.subTest(reason=reason):
                self.review_report(**{'Approval reason': reason})
                self.assertRefused('## Approval reason')

    def test_reviewer_pass_requires_a_checked_file_or_command(self):
        for checks in (None, '', '- Tests passed.', '- Command `  `'):
            with self.subTest(checks=checks):
                self.review_report(Checks=checks)
                self.assertRefused('## Checks')

    def test_reviewer_pass_accepts_a_command_without_a_file_on_tui(self):
        self.session(backend='tui')
        self.review_report(Checks='- Command `python -m unittest` passed.',
                           **{'Approval reason': 'The change satisfies the routine change rule.'})
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(['verify-report', 'TASK-7', '--role', 'reviewer', '--verdict', 'pass',
                                          '--sha', WORK_SHA, '--token', 'rev-1'], self.fake), 0)
        self.assertEqual(self.run_record()['reviewed_sha'], WORK_SHA)

    def test_a_worker_ready_records_submitted_sha(self):
        self.report('ready-report.md')
        self.report('review-state.json', '{"round": 3}')
        run = self.verify('worker', token='impl-1')
        self.assertEqual((run['submitted_sha'], run['reviewed_sha']), (WORK_SHA, None))
        self.assertIsNone(run.get('round'))

    def test_worker_ready_at_base_is_rejected_even_with_a_ready_report(self):
        self.fake.fail[('git', 'rev-parse', 'HEAD')] = (0, BASE_SHA, '')
        self.report('ready-report.md')
        with self.assertRaisesRegex(runner.RunnerError, 'no new commit'):
            self.verify('worker', sha=BASE_SHA, token='impl-1')
        self.assertIsNone(self.run_record()['submitted_sha'])

    def test_worker_noop_archives_evidence_and_offers_closure_in_status(self):
        self.session(backend='tui', delivery_mode='pr')
        self.fake.fail[('git', 'rev-parse', 'HEAD')] = (0, BASE_SHA, '')
        evidence = '- #1 `file:src/login.py` The login handler validates the submitted credentials.\n'
        self.report('noop-report.md', evidence)
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(['verify-report', 'TASK-7', '--role', 'worker', '--verdict', 'noop',
                                          '--sha', 'none', '--token', 'impl-1'], self.fake), 0)
        run = self.run_record()
        self.assertEqual((run['phase'], run['submitted_sha'], run['reviewed_sha']), ('noop', None, None))
        self.assertEqual((self.base / 'TASK-7/noop-report.md').read_text(encoding='utf-8'), evidence)
        status = (self.base / 'status.md').read_text(encoding='utf-8')
        for fragment in ('| TASK-7 | noop |', '`close TASK-7`', '`archive TASK-7`',
                         '[noop-report.md]', '**Active slots:** `0/10`'):
            self.assertIn(fragment, status)
        self.assertFalse(self.fake.has('backlog', 'task', 'edit'))
        self.assertFalse(self.fake.has('worktree', 'remove'))

    def test_worker_noop_requires_a_resolvable_reference_for_every_criterion(self):
        self.fake.fail[('git', 'rev-parse', 'HEAD')] = (0, BASE_SHA, '')
        card = {**CARD, 'acceptanceCriteria': [*CARD['acceptanceCriteria'], {'index': 4, 'text': 'Session expires'}]}
        self.fake.fail[('backlog', 'task', 'view')] = (0, json.dumps({'task': card}), '')
        evidence = f'- #1 `commit:{BASE_SHA}` The login change is already present.\n'
        for contents, error in ((evidence, 'missing evidence for #4'),
                                (evidence + '- #4 `file:missing.py` The session expires.\n', 'not a tracked file')):
            with self.subTest(error=error):
                self.report('noop-report.md', contents)
                self.assertRefused(error, role='worker', sha='none', token='impl-1', verdict='noop')
                self.assertNotEqual(self.run_record().get('phase'), 'noop')

    def test_worker_noop_rejects_changed_head_or_dirty_worktree(self):
        args = dict(role='worker', sha='none', token='impl-1', verdict='noop')
        self.assertRefused('HEAD must match', **args)
        self.fake.fail[('git', 'rev-parse', 'HEAD')] = (0, BASE_SHA, '')
        self.fake.fail[('git', 'status')] = (0, ' M file', '')
        self.assertRefused('uncommitted changes', **args)

    def assertRefused(self, pattern, **kwargs):
        with self.assertRaisesRegex(runner.RunnerError, pattern):
            self.verify(**kwargs)
        self.assertIsNone(self.run_record()['reviewed_sha'])

    def test_refusals_record_nothing(self):
        self.assertRefused('review-report.md is missing')
        self.review_report()
        self.assertRefused('token wrong', token='wrong')
        self.assertRefused('differs from the reported sha', sha='x' * 40)
        self.fake.fail[('git', 'status')] = (0, ' M file', '')
        self.assertRefused('uncommitted changes')


class CaptureUsageTest(RunnerTest):
    def test_capture_usage_returns_the_last_usage_summary_from_each_pane(self):
        summaries = {
            'claude': 'Total cost: $0.0412',
            'codex': 'Token usage: total=12,345 input=11,000 (+ 2,000 cached) output=1,345',
            'agy': 'Gemini 3 Pro | ctx: 22% | tok: 34.7k in / 1.2k out',
        }
        report = 'IMPLEMENT_TASKS_REPORT task=TASK-7 token=impl-1 role=worker verdict=ready'
        review_report = 'IMPLEMENT_TASKS_REPORT task=TASK-7 token=rev-1 role=reviewer verdict=pass'
        hint = 'Use /clear to save 18.5k tokens'
        for harness, summary in summaries.items():
            with self.subTest(harness=harness):
                self.set_run(worker_harness=harness, reviewer_harness=harness)
                self.fake.screen['t-worker'] = '\n'.join((report, 'Tokens: 100 in / 20 out', summary, hint, report))
                self.fake.screen['t-review'] = '\n'.join(('The report mentions cost.', 'token=rev-1', review_report))
                self.assertEqual(self.runner().capture_usage('TASK-7'),
                                 {'worker_usage': summary, 'reviewer_usage': 'unavailable'})


class ShipTest(RunnerTest):
    def setUp(self):
        super().setUp()
        self.session(delivery_mode='pr')
        self.set_run()

    def test_ship_hands_off_verifies_the_head_and_records_green_ci(self):
        run = self.runner().ship('TASK-7')
        self.assertTrue((self.worktree / '.implement-tasks/TASK-7/ship-pr.md').exists())
        self.assertEqual((run['pr_url'], run['pr_number'], run['ci_status']), ('https://gh/pr/9', 9, 'pass'))

    def test_no_checks_is_recorded(self):
        self.fake.ci = (1, '', 'no checks reported on the tasks/task-7 branch')
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'no-checks')

    def test_checks_registered_late_after_a_no_checks_report_become_pass(self):
        self.fake.ci = [(1, '', 'no checks reported on the tasks/task-7 branch'), (0, 'All checks passed', '')]
        self.fake.rollup = [[], [{'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')

    def test_a_transient_watch_exit_while_checks_are_in_progress_keeps_watching(self):
        self.fake.ci = [(1, '', 'some internal error'), (0, 'All checks passed', '')]
        self.fake.rollup = [[{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                              'status': 'IN_PROGRESS', 'conclusion': None}],
                            [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')
        self.assertFalse((self.worktree / '.implement-tasks/TASK-7/ci-failure.md').exists())

    def test_a_watch_exit_with_checks_stuck_in_progress_halts_instead_of_failing(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                             'status': 'IN_PROGRESS', 'conclusion': None}]
        with self.assertRaisesRegex(runner.RunnerError, 'still QUEUED/IN_PROGRESS'):
            self.runner().ship('TASK-7', watch_only=True, timeout=0)
        self.assertNotIn('fail', self.run_record()['ci_status'])

    def test_a_push_after_wait_for_pr_stops_the_watch_before_any_verdict(self):
        self.fake.pr_head = [WORK_SHA, 'x' * 40]
        self.fake.rollup = [[{'status': 'IN_PROGRESS', 'conclusion': None}],
                            [{'status': 'COMPLETED', 'conclusion': 'FAILURE'}]]
        with self.assertRaisesRegex(runner.RunnerError, 'does not match the verified commit'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertFalse((self.worktree / '.implement-tasks/TASK-7/ci-failure.md').exists())
        self.assertEqual(self.run_record()['ci_status'], 'running')

    def test_a_mixed_rollup_watches_pending_checks_before_the_failure_verdict(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [[{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'FAILURE'},
                             {'__typename': 'CheckRun', 'name': 'Lint', 'startedAt': '2026-12-02T10:01:00Z',
                              'status': 'IN_PROGRESS', 'conclusion': None}],
                            [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'FAILURE'},
                             {'__typename': 'CheckRun', 'name': 'Lint', 'startedAt': '2026-12-02T10:01:00Z',
                              'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]]
        with self.assertRaisesRegex(runner.RunnerError, 'CI failed'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertEqual((self.run_record()['ci_status'], self.run_record()['ci_failures']), ('fail', 1))

    def test_a_failed_external_status_context_triggers_the_fix_request(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [{'__typename': 'StatusContext', 'context': 'deploy', 'state': 'FAILURE'}]
        with self.assertRaisesRegex(runner.RunnerError, 'CI failed'):
            self.runner().ship('TASK-7', watch_only=True, timeout=30)
        self.assertEqual(self.run_record()['ci_status'], 'fail')

    def test_a_watch_error_with_an_inconclusive_nonempty_rollup_keeps_the_gate_closed(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [{'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]
        with self.assertRaisesRegex(runner.RunnerError, 'no conclusive checks'):
            self.runner().ship('TASK-7', watch_only=True, timeout=0)
        self.assertEqual(self.run_record()['ci_status'], 'running')
        self.assertFalse((self.worktree / '.implement-tasks/TASK-7/ci-failure.md').exists())

    def test_an_inconclusive_watch_error_with_no_checks_never_records_pass(self):
        self.fake.ci = (1, '', 'gh: an api error occurred')
        with self.assertRaisesRegex(runner.RunnerError, 'no conclusive checks'):
            self.runner().ship('TASK-7', watch_only=True, timeout=0)
        self.assertEqual(self.run_record()['ci_status'], 'running')

    def test_an_inconclusive_watch_error_retries_within_the_deadline_then_passes(self):
        self.fake.ci = [(1, '', 'gh: an api error occurred'), (0, 'All checks passed', '')]
        self.fake.rollup = [[], [{'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')

    def test_a_failing_run_superseded_by_a_successful_rerun_is_not_a_failure(self):
        self.fake.rollup = [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'FAILURE'},
                            {'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T11:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')

    def test_a_failing_rerun_supersedes_an_older_success_for_the_same_check(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'SUCCESS'},
                            {'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T11:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'FAILURE'}]
        with self.assertRaisesRegex(runner.RunnerError, 'CI failed'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertEqual(self.run_record()['ci_status'], 'fail')

    def test_a_cancelled_check_does_not_fail_the_watch(self):
        self.fake.rollup = [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'CANCELLED'}]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')

    def test_rollup_evidence_is_fetched_as_one_sha_consistent_snapshot(self):
        self.runner().ship('TASK-7', watch_only=True)
        self.assertTrue(self.fake.has('gh', 'api', 'graphql'))
        self.assertFalse(self.fake.has('gh', 'pr', 'view', 'https://gh/pr/9', '--json',
                                       'headRefOid,statusCheckRollup'))

    def test_a_null_rollup_on_a_fresh_head_enters_the_no_checks_grace_window(self):
        self.fake.ci = [(1, '', 'no checks reported on the tasks/task-7 branch'), (0, 'All checks passed', '')]
        self.fake.rollup = [None, [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                                    'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]]
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'pass')

    def test_a_persistent_null_rollup_records_no_checks(self):
        self.fake.ci = (1, '', 'no checks reported on the tasks/task-7 branch')
        self.fake.rollup = None
        self.assertEqual(self.runner().ship('TASK-7', watch_only=True)['ci_status'], 'no-checks')

    def test_identically_named_checks_in_different_workflows_stay_distinct(self):
        self.fake.ci = (1, '', 'some internal error')
        self.fake.rollup = [[{'__typename': 'CheckRun', 'name': 'test', 'startedAt': '2026-12-02T10:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'FAILURE',
                              'checkSuite': {'app': {'slug': 'github-actions'},
                                             'workflowRun': {'workflow': {'name': 'CI'}}}},
                             {'__typename': 'CheckRun', 'name': 'test', 'startedAt': '2026-12-02T11:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'SUCCESS',
                              'checkSuite': {'app': {'slug': 'github-actions'},
                                             'workflowRun': {'workflow': {'name': 'Release'}}}}],
                            [{'__typename': 'CheckRun', 'name': 'test', 'startedAt': '2026-12-02T11:30:00Z',
                              'status': 'COMPLETED', 'conclusion': 'SUCCESS',
                              'checkSuite': {'app': {'slug': 'github-actions'},
                                             'workflowRun': {'workflow': {'name': 'CI'}}}},
                             {'__typename': 'CheckRun', 'name': 'test', 'startedAt': '2026-12-02T11:00:00Z',
                              'status': 'COMPLETED', 'conclusion': 'SUCCESS',
                              'checkSuite': {'app': {'slug': 'github-actions'},
                                             'workflowRun': {'workflow': {'name': 'Release'}}}}]]
        with self.assertRaisesRegex(runner.RunnerError, 'CI failed'):
            self.runner().ship('TASK-7', watch_only=True, timeout=30)
        self.assertEqual(self.run_record()['ci_status'], 'fail')

    def test_a_pr_head_other_than_the_verified_sha_is_refused(self):
        self.fake.pr_head = 'x' * 40
        with self.assertRaisesRegex(runner.RunnerError, 'does not match the verified commit'):
            self.runner().ship('TASK-7', watch_only=True, timeout=0)
        self.assertFalse(self.fake.has('gh', 'pr', 'checks'))

    def test_failed_ci_saves_the_logs_and_sends_the_fix_request(self):
        self.fake.ci = (1, 'test  fail', '')
        self.fake.rollup = [{'__typename': 'CheckRun', 'name': 'Tests', 'startedAt': '2026-12-02T10:00:00Z',
                             'status': 'COMPLETED', 'conclusion': 'FAILURE'}]
        with self.assertRaisesRegex(runner.RunnerError, 'CI failed'):
            self.runner().ship('TASK-7', watch_only=True, timeout=30)
        self.assertIn('test_login FAILED', (self.worktree / '.implement-tasks/TASK-7/ci-failure.log').read_text())
        self.assertTrue((self.worktree / '.implement-tasks/TASK-7/ci-failure.md').exists())
        self.assertEqual((self.run_record()['ci_status'], self.run_record()['ci_failures']), ('fail', 1))

    def test_a_pr_conflict_after_green_ci_is_routed_to_the_worker_before_approval(self):
        self.fake.merge_state = 'DIRTY'
        with self.assertRaisesRegex(runner.RunnerError, 'merge conflict'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertTrue((self.worktree / '.implement-tasks/TASK-7/pr-conflict.md').exists())
        run = self.run_record()
        self.assertEqual((run['ci_status'], run['phase']), ('pass', 'ci_running'))
        self.assertIn('conflict', run['notes'])
        self.assertNotIn('Approval Gate', run['notes'])

    def test_a_transient_unknown_merge_state_is_polled_before_the_conflict_check(self):
        self.fake.merge_state = ['UNKNOWN', 'DIRTY']
        with self.assertRaisesRegex(runner.RunnerError, 'merge conflict'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertTrue((self.worktree / '.implement-tasks/TASK-7/pr-conflict.md').exists())
        self.assertIn('conflict', self.run_record()['notes'])
        self.assertNotIn('Approval Gate', self.run_record()['notes'])

    def test_a_persistently_unknown_merge_state_halts_before_the_approval_gate(self):
        self.fake.merge_state = 'UNKNOWN'
        with self.assertRaisesRegex(runner.RunnerError, 'stayed UNKNOWN'):
            self.runner().ship('TASK-7', watch_only=True)
        self.assertNotIn('Approval Gate', self.run_record()['notes'])

    def test_local_mode_is_refused(self):
        self.session()
        with self.assertRaisesRegex(runner.RunnerError, 'pr delivery mode'):
            self.runner().ship('TASK-7')


class FinishTest(RunnerTest):
    def setUp(self):
        super().setUp()
        self.set_run()
        sleep = mock.patch.object(runner.time, 'sleep')
        sleep.start()
        self.addCleanup(sleep.stop)
        (self.base / 'TASK-7/summary.md').write_text('# TASK-7')
        evidence = self.worktree / '.implement-tasks/TASK-7'
        (evidence / 'rounds').mkdir(parents=True)
        for name in ('review-state.json', 'ready-report.md', 'rounds/review-round-1.md', 'rounds/worker-response-1.md',
                     'shot.png'):
            (evidence / name).write_text(name)

    def test_local_finish_archives_merges_marks_done_and_cleans_up(self):
        run = self.runner().finish('TASK-7', ['make', 'test'], check_ac=[1], final_summary='Login added.')

        archive = self.base / 'TASK-7/artifacts'
        self.assertEqual(sorted(p.relative_to(archive).as_posix() for p in archive.rglob('*') if p.is_file()),
                         ['ready-report.md', 'review-state.json', 'rounds/review-round-1.md',
                          'rounds/worker-response-1.md', 'shot.png'])
        self.assertTrue(self.fake.has('merge', '--no-ff', '--no-commit', WORK_SHA))
        self.assertTrue(self.fake.has('make', 'test'))
        self.assertTrue(self.fake.has('backlog', 'task', 'edit', 'TASK-7', '-s', 'Done', '--check-ac', '1',
                                      '--final-summary', 'Login added.'))
        self.assertTrue(self.fake.has('commit', '--only', '-m', 'TASK-7: Done', '--', CARD['path']))
        self.assertFalse(self.fake.has('push'))
        for terminal in ('t-worker', 't-review'):
            self.assertTrue(self.fake.has('hc', 'kill', terminal) and self.fake.has('hc', 'rm', terminal))
        self.assertTrue(self.fake.has('herdr-app', 'do', 'space.close'))
        self.assertTrue(self.fake.has('branch', '-d', 'tasks/task-7'))
        self.assertTrue(self.fake.has('worktree', 'remove'))
        self.assertFalse(self.worktree.exists())
        self.assertEqual((run['phase'], run['done_commit_sha'], run['archived_files']), ('done', DONE_SHA, 5))
        self.assertEqual(json.loads((self.base / 'session.json').read_text())['base_sha'], DONE_SHA)

    def test_failed_verification_aborts_the_merge_and_keeps_everything(self):
        self.fake.fail[('make',)] = (2, '', 'tests failed')
        with self.assertRaisesRegex(runner.RunnerError, 'tests failed'):
            self.runner().finish('TASK-7', ['make', 'test'])
        self.assertTrue(self.fake.has('merge', '--abort'))
        self.assertFalse(self.fake.has('backlog', 'task', 'edit'))
        self.assertTrue(self.worktree.exists())
        self.assertEqual(self.run_record()['phase'], 'needs_attention')

    def test_pr_finish_merges_on_github_syncs_and_pushes_done(self):
        self.session(delivery_mode='pr')
        self.set_run(pr_url='https://gh/pr/9', pr_number=9, ci_status='pass')
        run = self.runner().finish('TASK-7')
        self.assertTrue(self.fake.has('gh', 'pr', 'merge', 'https://gh/pr/9', '--merge'))
        self.assertTrue(self.fake.has('push', 'origin', '--delete', 'tasks/task-7'))
        self.assertTrue(self.fake.has(sys.executable, str(runner.SCRIPTS / 'sync_pr.py'), str(self.repo), 'main'))
        self.assertTrue(self.fake.has('push', 'origin', 'main'))
        self.assertEqual(run['merge_sha'], MERGE_SHA)

    def test_finish_records_phase_timestamps_and_usage_in_run_and_summary(self):
        self.set_run(worker_harness='codex', reviewer_harness='codex')
        runner.run_state.set_run(self.base, 'TASK-7', {'phase': 'implementing'})
        runner.run_state.set_run(self.base, 'TASK-7', {'phase': 'reviewing'})
        run = self.runner().finish('TASK-7')
        self.assertEqual([e['phase'] for e in run['phase_log']], ['implementing', 'reviewing', 'done'])
        self.assertEqual(run['worker_usage'], 'Tokens: 7.45M in / 12k out')
        self.assertEqual(run['reviewer_usage'], 'unavailable')
        summary = (self.base / 'TASK-7/summary.md').read_text()
        self.assertIn('**implementing:**', summary)
        self.assertIn('**Worker usage:** Tokens: 7.45M in / 12k out', summary)
        self.assertIn('**Reviewer usage:** unavailable', summary)

    def test_a_dirty_card_blocks_finish_before_the_merge(self):
        self.fake.fail[('git', 'status', '--porcelain', '--')] = (0, ' M card', '')
        with self.assertRaisesRegex(runner.RunnerError, 'finish --check-ac'):
            self.runner().finish('TASK-7')
        self.assertFalse(self.fake.has('merge'))

    def test_red_ci_blocks_a_pr_finish(self):
        self.session(delivery_mode='pr')
        self.set_run(pr_url='https://gh/pr/9', pr_number=9, ci_status='fail')
        with self.assertRaisesRegex(runner.RunnerError, 'not the verified green commit'):
            self.runner().finish('TASK-7')
        self.assertFalse((self.base / 'TASK-7/artifacts').exists())

    def test_finish_needs_summary_and_the_verified_head(self):
        (self.base / 'TASK-7/summary.md').unlink()
        with self.assertRaisesRegex(runner.RunnerError, 'summary.md'):
            self.runner().finish('TASK-7')
        (self.base / 'TASK-7/summary.md').write_text('# TASK-7')
        self.set_run(reviewed_sha='e' * 40)
        with self.assertRaisesRegex(runner.RunnerError, 'HEAD moved'):
            self.runner().finish('TASK-7')

    def test_a_gone_space_is_already_closed_and_not_a_cleanup_problem(self):
        self.fake.fail[('herdr-app', 'do', 'space.close')] = (1, '{"error": "no space \"s-7\""}', '')
        run = self.runner().finish('TASK-7')
        self.assertTrue(self.fake.has('herdr-app', 'do', 'space.close'))
        self.assertEqual((run['phase'], run['notes'], run.get('cleanup')), ('done', '', 'complete'))

    def test_an_unexpected_space_close_error_still_marks_cleanup_incomplete(self):
        self.fake.fail[('herdr-app', 'do', 'space.close')] = (1, '', 'space.close: boom')
        with self.assertRaisesRegex(runner.RunnerError, r'(?s)cleanup incomplete.*space.close'):
            self.runner().finish('TASK-7')

    def test_cleanup_retries_the_worktree_removal_until_windows_releases_the_handle(self):
        attempts = {'removes': 0}
        fake = self.fake

        def flaky(argv, cwd=None):
            argv = [str(a) for a in argv]
            if argv[:2] == ['git', '-C']:
                if argv[3:5] == ['worktree', 'remove']:
                    attempts['removes'] += 1
                    if attempts['removes'] <= 2:
                        return 1, '', f'worktree locked (attempt {attempts["removes"]})'
                if argv[3:6] == ['worktree', 'list', '--porcelain'] and attempts['removes'] <= 2:
                    return 0, f'worktree {self.worktree.as_posix()}\n', ''  # still registered
            return fake(argv, cwd)

        run = runner.Runner(self.base, flaky, {'interval': 0, 'idle_polls': 3, 'verify_polls': 2}, 0) \
            .finish('TASK-7')
        self.assertEqual(attempts['removes'], 3)
        self.assertFalse(self.worktree.exists())
        removes = [c for c in self.fake.calls if c[:2] == ['git', '-C'] and c[3:5] == ['worktree', 'remove']]
        self.assertEqual(len(removes), 1)  # the fake only saw the attempt after Windows released the handle
        self.assertEqual((run['phase'], run.get('cleanup')), ('done', 'complete'))

    def test_a_still_registered_worktree_reports_its_last_git_error_at_exhaustion(self):
        self.fake.fail[('git', 'worktree', 'remove')] = (1, '', 'worktree locked')
        self.fake.fail[('git', 'worktree', 'list', '--porcelain')] = \
            (0, f'worktree {self.worktree.as_posix()}\n', '')
        with self.assertRaisesRegex(runner.RunnerError, r'(?s)cleanup incomplete.*worktree locked'):
            self.runner().finish('TASK-7')
        removes = [c for c in self.fake.calls if c[:2] == ['git', '-C'] and c[3:5] == ['worktree', 'remove']]
        self.assertEqual(len(removes), runner.Runner.CLEANUP_ATTEMPTS)
        self.assertEqual(self.run_record()['phase'], 'done')

    def test_a_successfully_removed_worktree_is_not_confused_with_a_shared_prefix_sibling(self):
        self.fake.fail[('git', 'worktree', 'list', '--porcelain', '-z')] = \
            (0, f'worktree {self.worktree}0\0branch refs/heads/tasks/task-330\0\0', '')  # TASK-330 stays
        self.fake.fail[('git', 'worktree', 'remove')] = (1, '', 'worktree locked once')
        flaky = self.fake
        calls = {'n': 0}

        def wrapper(argv, cwd=None):
            argv = [str(a) for a in argv]
            if argv[:2] == ['git', '-C'] and argv[3:5] == ['worktree', 'remove']:
                calls['n'] += 1
                if calls['n'] == 1:
                    return 1, '', 'worktree locked once'
            return flaky(argv, cwd)

        run = runner.Runner(self.base, wrapper, {'interval': 0, 'idle_polls': 3, 'verify_polls': 2}, 0) \
            .finish('TASK-7')
        self.assertEqual(calls['n'], 1)  # the sibling's registration never masked TASK-7's removal
        self.assertEqual((run['phase'], run.get('cleanup')), ('done', 'complete'))

    def test_a_held_leftover_directory_reports_every_holder(self):
        self.fake.fail[('git', 'worktree', 'remove')] = (0, '', '')  # unregisters but leaves the folder
        held = runner.Runner.holders
        holders = [{'pid': 11, 'name': 'adb.exe', 'detail': 'open handle'},
                   {'pid': 12, 'name': 'Unity.exe', 'detail': 'command line'}]
        with mock.patch.object(runner.Runner, 'holders', lambda self, path: holders), \
                mock.patch.object(runner.shutil, 'rmtree'):
            with self.assertRaisesRegex(runner.RunnerError, r'(?s)cleanup incomplete.*adb\.exe \(pid 11'):
                self.runner().finish('TASK-7')
        self.assertIs(runner.Runner.holders, held)
        self.assertTrue(any('12' in c for c in self.fake.calls if c[0] in ('taskkill', 'kill')))
        self.assertFalse(any('11' in c for c in self.fake.calls if c[0] in ('taskkill', 'kill')))
        self.assertEqual(self.run_record()['phase'], 'done')

    def test_a_transiently_held_leftover_is_deleted_on_a_later_attempt(self):
        self.fake.fail[('git', 'worktree', 'remove')] = (0, '', '')  # unregisters but leaves the folder
        real = shutil.rmtree
        attempts = {'n': 0}

        def flaky(path, **kwargs):
            attempts['n'] += 1
            if attempts['n'] >= 3:
                real(path, **kwargs)

        with mock.patch.object(runner.shutil, 'rmtree', side_effect=flaky):
            run = self.runner().finish('TASK-7')
        self.assertEqual(attempts['n'], 3)
        self.assertFalse(self.worktree.exists())
        self.assertEqual((run['phase'], run.get('cleanup')), ('done', 'complete'))


class PauseTest(RunnerTest):
    def setUp(self):
        super().setUp()
        self.set_run()
        (self.base / 'TASK-7/summary.md').write_text('# TASK-7\n\n## Why approval is needed\n')
        evidence = self.worktree / '.implement-tasks/TASK-7'
        evidence.mkdir(parents=True)
        (evidence / 'ready-report.md').write_text('ready')
        self.sleep = mock.patch.object(runner.time, 'sleep')
        self.sleep.start()
        self.addCleanup(self.sleep.stop)

    def pause(self, reason='the user must judge the schema change'):
        return self.runner().pause('TASK-7', reason)

    def test_pause_archives_opens_the_summary_tab_and_records_the_approval_gate(self):
        run = self.pause()
        self.assertTrue((self.base / 'TASK-7/artifacts/ready-report.md').is_file())
        self.assertTrue(self.fake.has('herdr-app', 'do', 'tab.new'))
        call = next(c for c in self.fake.calls if 'tab.new' in c)
        payload = json.loads(call[-1])
        self.assertEqual(payload['space'], 's-7')
        self.assertFalse(payload['focus'])
        self.assertEqual(payload['name'], 'summary-TASK-7')
        if os.name == 'nt':
            self.assertEqual(payload['argv'][:4], ['powershell', '-NoLogo', '-NoExit', '-Command'])
            self.assertIn('summary.md', payload['argv'][4])
        else:
            self.assertEqual(payload['argv'][:2], ['sh', '-lc'])
            self.assertTrue(payload['argv'][2].endswith('; exec sh'))
        self.assertTrue(self.fake.has('herdr-app', 'do', 'pane.rename'))
        rename = next(c for c in self.fake.calls if 'pane.rename' in c)
        self.assertEqual(json.loads(rename[-1]), {'pane': 'p-t-sum', 'name': 'summary-TASK-7'})
        self.assertEqual((run['phase'], run['approval_gate'], run['approval_reason']),
                         ('awaiting_approval', 'human', 'the user must judge the schema change'))
        self.assertEqual((run['summary_tab_id'], run['summary_terminal_id'], run['summary_pane_id']),
                         ('tab-sum', 't-sum', 'p-t-sum'))
        self.assertIn('## Awaiting Human Approval', (self.base / 'status.md').read_text(encoding='utf-8'))

    def test_pause_launch_keeps_the_shell_open_on_posix(self):
        r = self.runner()
        r.pause('TASK-7', 'posix shell', windows=False)
        payload = json.loads(next(c for c in self.fake.calls if 'tab.new' in c)[-1])
        self.assertEqual(payload['argv'][:2], ['sh', '-lc'])
        self.assertIn('exec sh', payload['argv'][2])

    def test_pause_redraws_a_live_summary_pane_instead_of_a_new_tab(self):
        self.set_run(summary_terminal_id='t-sum', summary_pane_id='p-t-sum', summary_tab_id='tab-sum')
        run = self.pause('gaps in verification')
        self.assertFalse(self.fake.has('herdr-app', 'do', 'tab.new'))
        self.assertTrue(self.fake.has('hc', 'send', 't-sum'))
        self.assertEqual((run['phase'], run['approval_reason']), ('awaiting_approval', 'gaps in verification'))
        self.assertEqual(self.run_record()['summary_pane_id'], 'p-t-sum')

    def test_pause_needs_a_summary_and_a_space(self):
        (self.base / 'TASK-7/summary.md').unlink()
        with self.assertRaisesRegex(runner.RunnerError, 'summary.md'):
            self.pause()
        (self.base / 'TASK-7/summary.md').write_text('# TASK-7')
        self.set_run(space_id=None)
        with self.assertRaisesRegex(runner.RunnerError, 'space_id'):
            self.pause()
        self.assertEqual(self.run_record().get('phase'), None)


class SendTest(RunnerTest):
    def setUp(self):
        super().setUp()
        self.set_run()

    def send(self, role='worker', text='fix the login', **kwargs):
        return self.runner().send('TASK-7', role, text, interval=0, verify_polls=1, read_lines=40, **kwargs)

    def test_waits_for_a_working_pane_before_recovering_leftover_input(self):
        self.fake.agent_script['t-worker'] = [('working', 3), ('working', 3), ('done', 4)]
        self.fake.screen['t-worker'] = '› fix the login'
        result = self.send()
        self.assertEqual((result['outcome'], result['terminal'], result['detail']),
                         ('submitted', 't-worker', 'fix the login'))
        self.assertEqual((self.fake.sends, self.fake.enters), (1, 1))
        calls = [c[1] for c in self.fake.calls if c[0] == 'hc']
        self.assertEqual(calls[:6], ['get', 'send', 'get', 'get', 'read', 'keys'])

    def test_unsent_input_is_submitted_with_one_enter(self):
        self.fake.agent_script['t-worker'] = [('idle', 0)]
        self.fake.screen['t-worker'] = 'fix the login'
        result = self.send()
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(self.fake.sends, 1)  # never re-pasted
        self.assertEqual(self.fake.enters, 1)
        self.assertTrue(self.fake.has('hc', 'keys', 't-worker', 'enter'))

    def test_a_message_still_unsent_after_one_enter_is_reported(self):
        self.fake.agent_script['t-worker'] = [('idle', 0)]
        self.fake.screen['t-worker'] = 'fix the login'
        self.fake.enter_fixes = False
        with self.assertRaisesRegex(runner.RunnerError, 'still unsent after one Enter'):
            self.send()
        self.assertEqual((self.fake.sends, self.fake.enters), (1, 1))

    def test_no_unsent_input_and_not_working_is_reported_as_unverified(self):
        self.fake.agent_script['t-worker'] = [('idle', 0)]
        self.fake.screen['t-worker'] = 'nothing relevant'
        with self.assertRaisesRegex(runner.RunnerError, 'unverified'):
            self.send()
        self.assertEqual(self.fake.enters, 0)

    def test_the_role_picks_the_terminal_and_a_missing_one_is_refused(self):
        self.fake.agent_script['t-review'] = [('idle', 1), ('working', 1)]
        self.assertEqual(self.send(role='reviewer')['terminal'], 't-review')
        self.set_run(review_terminal_id=None)
        with self.assertRaisesRegex(runner.RunnerError, 'review_terminal_id is unset'):
            self.send(role='reviewer')

    def test_the_send_receipt_is_the_turn_baseline_not_the_pre_send_snapshot(self):
        # hc send can wait behind a person's draft: the pane starts done at N, that unrelated
        # turn finishes before our text goes in, and the receipt reports done at N+1 — while
        # our message is still unsent. The pre-send snapshot would count N+1 as success.
        self.fake.agent_script['t-worker'] = [('done', 5), ('done', 6)]
        self.fake.send_receipt = {'started': False, 'status': 'done', 'turn': 6}
        self.fake.screen['t-worker'] = 'fix the login'
        result = self.send()
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(self.fake.sends, 1)
        self.assertEqual(self.fake.enters, 1)

    def test_the_cli_returns_zero_only_on_a_submitted_message(self):
        self.fake.agent_script['t-worker'] = [('idle', 0), ('working', 0)]
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(['send', 'TASK-7', 'worker', 'go'], self.fake), 0)
        self.fake.agent_script['t-worker'] = [('idle', 0)]
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(['send', 'TASK-7', 'worker', 'go'], self.fake), 1)

    def test_a_busy_panes_own_turn_increment_is_not_submission_evidence(self):
        # The turn counter goes up when status leaves working: the pane's own turn can
        # finish while hc send drops the Enter, leaving the message unsent at turn N+1.
        self.fake.agent_script['t-worker'] = [('working', 3), ('done', 4)]
        self.fake.screen['t-worker'] = 'fix the login'
        result = self.send()
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(self.fake.sends, 1)
        self.assertEqual(self.fake.enters, 1)  # the unsent message was submitted with Enter

    def test_a_busy_pane_whose_next_turn_ran_confirms_without_enter(self):
        # Turn N+2 means a turn beyond the pane's own finishing one consumed the message.
        self.fake.agent_script['t-worker'] = [('working', 3), ('done', 5)]
        self.fake.screen['t-worker'] = '› fix the login\n\n• Fixed.\n\n› '
        result = self.send()
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(self.fake.enters, 0)
        self.assertTrue(self.fake.has('hc', 'read'))

    def test_a_new_working_turn_with_an_empty_composer_confirms_submission(self):
        self.fake.agent_script['t-worker'] = [('working', 3), ('working', 4)]
        self.fake.screen['t-worker'] = '› fix the login\n\n• Working\n\n› '
        self.assertEqual(self.send()['outcome'], 'submitted')
        self.assertTrue(self.fake.has('hc', 'read'))
        self.assertEqual(self.fake.enters, 0)

    def test_a_busy_pane_finishing_without_unsent_input_is_reported(self):
        self.fake.agent_script['t-worker'] = [('working', 3), ('done', 4)]
        self.fake.screen['t-worker'] = 'nothing relevant'
        with self.assertRaisesRegex(runner.RunnerError, 'unverified'):
            self.send()
        self.assertEqual(self.fake.enters, 0)


class StatusPaneTest(RunnerTest):
    def test_opens_a_status_pane_beside_the_runner_and_saves_its_ids(self):
        with mock.patch.object(runner.run_state, 'redraw') as redraw:
            result = self.runner().status_pane()
        split = next(json.loads(c[3]) for c in self.fake.calls if c[:3] == ['herdr-app', 'do', 'pane.split'])
        self.assertEqual(split['pane'], 'p-t-runner')
        self.assertTrue(self.fake.has('herdr-app', 'do', 'pane.rename'))
        self.assertEqual(result['status_terminal_id'], 't-review')
        self.assertEqual(json.loads((self.base / 'session.json').read_text())['status_pane_id'], 'p-new')
        redraw.assert_called()

    def test_gui_status_command_is_refused_in_tui(self):
        self.session(backend='tui')
        with mock.patch.object(runner.run_state, 'state_dir', return_value=self.base), \
                mock.patch('sys.stderr', new=io.StringIO()) as err:
            self.assertEqual(runner.main(['status-pane'], self.fake), 1)
        self.assertIn('Herdr GUI only', err.getvalue())


if __name__ == '__main__':
    unittest.main()
