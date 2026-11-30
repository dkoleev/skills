"""Exercise the Runner state commands in a disposable Git project."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

RUN_STATE = Path(__file__).resolve().parents[1] / 'skills/implement-tasks/scripts/run_state.py'


class RunStateWorkflow(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        subprocess.run(['git', 'init', '--quiet'], cwd=self.repo, check=True)
        self.base = self.repo / '.git/implement-tasks'

    def command(self, *args):
        return subprocess.run([sys.executable, str(RUN_STATE), *args], cwd=self.repo, check=True,
                              capture_output=True, text=True, encoding='utf-8')

    def status(self):
        return (self.base / 'status.md').read_text(encoding='utf-8')

    def test_status_lists_only_tasks_from_the_current_invocation(self):
        self.command('start', 'delivery_mode=pr', 'status_terminal_id=t1')
        self.command('set', 'TASK-1', 'phase=done', 'merge_sha=aaaaaaa1', 'done_commit_sha=bbbbbbb2')
        self.command('start', 'delivery_mode=pr')
        self.command('set', 'TASK-2', 'phase=implementing', 'worker_harness=agy', 'worker_model=neon')

        status = self.status()
        self.assertIn('| TASK-2 | implementing | Worker: agy/neon (default)', status)
        self.assertNotIn('TASK-1', status)
        self.assertEqual(json.loads((self.base / 'session.json').read_text())['status_terminal_id'], 't1')

    def test_check_phase_counts_as_an_active_task(self):
        self.command('start')
        self.command('set', 'TASK-4', 'phase=check', 'notes=device run 123')

        status = self.status()
        self.assertIn('| TASK-4 | check |', status)
        self.assertIn('**Active slots:** `1/10`', status)

    def test_set_merges_fields_and_keeps_windows_paths_and_json_values(self):
        self.command('start')
        self.command('set', 'TASK-3', r'worktree_path=C:\Users\me\wt\task-3', 'review_skipped=false')
        self.command('set', 'TASK-3', 'phase=awaiting_approval', 'approval_reason=touches scenes', 'pr_number=6',
                     'pr_url=https://example.test/pull/6', 'ci_status=pass')

        run = json.loads((self.base / 'TASK-3/run.json').read_text(encoding='utf-8'))
        self.assertEqual(run['worktree_path'], r'C:\Users\me\wt\task-3')
        self.assertIs(run['review_skipped'], False)
        self.assertEqual(run['pr_number'], 6)
        status = self.status()
        self.assertIn('[PR #6](https://example.test/pull/6) · CI pass', status)
        self.assertIn('## Awaiting Human Approval', status)
        self.assertIn('**TASK-3:** touches scenes', status)
        self.assertIn('`approve TASK-3`', status)

    def test_run_keeps_routing_details_and_escalation_through_resolution(self):
        run_path = self.base / 'TASK-5/run.json'
        self.command('set', 'TASK-5', 'phase=starting', 'worker_harness=codex', 'worker_model=sol',
                     'routing_rule=Typical', 'routing_reason=Scoped fix with focused checks.')
        self.command('set', 'TASK-5', 'phase=awaiting_approval', 'approval_gate=human')
        self.assertIs(json.loads(run_path.read_text())['review_escalated'], False)

        self.command('set', 'TASK-5', 'phase=escalated')
        self.command('set', 'TASK-5', 'phase=implementing', 'worker_harness=claude', 'worker_model=sonnet')
        self.command('set', 'TASK-5', 'phase=done', 'review_escalated=false')
        run = json.loads(run_path.read_text())
        self.assertEqual(run['routing_rule'], 'Typical')
        self.assertEqual(run['routing_reason'], 'Scoped fix with focused checks.')
        self.assertIs(run['review_escalated'], True)

    def test_resolving_an_older_escalated_record_keeps_the_escalation(self):
        run_path = self.base / 'TASK-6/run.json'
        run_path.parent.mkdir(parents=True)
        run_path.write_text(json.dumps({'task_id': 'TASK-6', 'phase': 'escalated'}), encoding='utf-8')

        self.command('set', 'TASK-6', 'phase=done')

        self.assertIs(json.loads(run_path.read_text())['review_escalated'], True)

    def test_pane_resolves_the_gui_pane_hosting_a_terminal(self):
        sys.path.insert(0, str(RUN_STATE.parent))
        import run_state
        layout = {'spaces': [{'tabs': [{'terminals': [{'terminal': 't1', 'pane': 'p1'}]},
                                       {'terminals': [{'terminal': 't2', 'pane': 'p7'}]}]}]}
        listed = subprocess.CompletedProcess(['herdr-app', 'ls'], 0, stdout=json.dumps(layout))
        with mock.patch.object(run_state.subprocess, 'run', return_value=listed) as run, \
                mock.patch('sys.stdout', new=io.StringIO()) as out:
            run_state.main(['pane', 't2'])
            self.assertEqual(out.getvalue().strip(), 'p7')
            with self.assertRaises(SystemExit) as missing:
                run_state.main(['pane', 't9'])
        self.assertIn('t9', str(missing.exception))
        self.assertEqual(run.call_args.args[0], ['herdr-app', 'ls'])

    def test_every_write_redraws_the_status_pane_and_a_closed_pane_never_fails_it(self):
        sys.path.insert(0, str(RUN_STATE.parent))
        import run_state
        self.base.mkdir(parents=True)
        (self.base / 'session.json').write_text(json.dumps({'backend': 'gui', 'status_terminal_id': 't5'}))
        closed = subprocess.CalledProcessError(1, 'hc')
        with mock.patch.object(run_state.subprocess, 'run', side_effect=[None, closed]) as run, \
                mock.patch('sys.stderr', new=io.StringIO()) as err:
            run_state.set_run(self.base, 'TASK-8', {'phase': 'implementing'})
            run_state.merge_session(self.base, {'base_sha': 'abc'})
        sends = [call.args[0] for call in run.call_args_list]
        self.assertEqual([argv[1:3] for argv in sends], [['send', 't5'], ['send', 't5']])
        self.assertIn((self.base / 'status.md').as_posix(), sends[0][3])
        self.assertIn('redraw skipped', err.getvalue())
        self.assertIn('| TASK-8 | implementing |', self.status())


if __name__ == '__main__':
    unittest.main()
