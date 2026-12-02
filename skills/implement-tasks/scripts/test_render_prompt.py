#!/usr/bin/env python3
"""Unit tests for render_prompt.py: templates render from Run Record + task card values."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_prompt

CARD = {
    'title': 'Add login',
    'description': 'Users log in with {{email}}.',
    'acceptanceCriteria': [{'index': 1, 'text': 'Login works', 'checked': False},
                           {'index': 2, 'text': 'Logout works', 'checked': True}],
    'documentation': ['docs/auth.md'],
    'references': [],
}
SESSION = {'backend': 'gui', 'primary_checkout': 'C:/repo', 'primary_branch': 'main',
           'rules_file': 'C:/repo/.agents/implement-tasks-auto-merge.md'}
RUN = {'task_card_path': 'backlog/tasks/task-7.md', 'worktree_path': 'C:/wt/task-7', 'task_branch': 'tasks/task-7',
       'base_sha': 'b' * 40, 'submitted_sha': 's' * 40, 'impl_token': 'impl-1', 'review_token': 'rev-1',
       'ship_token': 'ship-1', 'review_depth': 'standard', 'worker_name': 'worker-7', 'worker_terminal_id': 't7',
       'worker_pane_id': 'p7', 'pr_url': 'https://example.test/pr/7'}


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / 'TASK-7').mkdir()
        (self.base / 'session.json').write_text(json.dumps(SESSION), encoding='utf-8')
        (self.base / 'TASK-7' / 'run.json').write_text(json.dumps(RUN), encoding='utf-8')
        self.cards = []

    def tearDown(self):
        self.tmp.cleanup()

    def values(self, **overrides):
        def loader(task_id, cwd):
            self.cards.append((task_id, cwd))
            return CARD
        return render_prompt.collect('TASK-7', self.base, {'runner_terminal_id': 'r1', **overrides}, loader)

    def test_every_template_renders_without_leftover_placeholders(self):
        for template in ('worker', 'reviewer', 'ship_pr', 'ci_failure'):
            with self.subTest(template=template):
                text = render_prompt.render(template, self.values())
                self.assertNotIn('{{', text.replace('{{email}}', ''))
                self.assertIn('TASK-7', text)
                if template in ('worker', 'reviewer'):
                    self.assertIn('/scripts/deliver.py" <peer_terminal_id> --peer --message', text)
        self.assertEqual(self.cards[0], ('TASK-7', 'C:/repo'))

    def test_worker_carries_card_run_record_and_guardrails(self):
        text = render_prompt.render('worker', self.values())
        self.assertIn('- [ ] #1 Login works\n- [x] #2 Logout works', text)
        self.assertIn('- docs/auth.md', text)
        self.assertIn('Users log in with {{email}}.', text)
        self.assertIn('token=impl-1', text)
        self.assertIn('`hc send`', text)
        self.assertIn('## Mandatory guardrails', text)
        self.assertIn('ONLY inside `C:/wt/task-7`', text)
        self.assertIn('## Runner notes\n\nNone.', text)
        self.assertIn('role=worker verdict=noop sha=none approval=none', text)
        self.assertIn('- #1 `file:path/to/file`', text)

    def test_reviewer_carries_evidence_protocol_depth_and_notes(self):
        text = render_prompt.render('reviewer', self.values(runner_notes='Verification gap: no device run.'))
        self.assertIn(f"git diff {'b' * 40}...{'s' * 40}", text)
        self.assertIn('Review Depth: `standard`', text)
        self.assertIn('.implement-tasks/TASK-7/ready-report.md', text)
        self.assertIn('.agents/skills/task-review/SKILL.md', text)
        self.assertIn('Verification gap: no device run.', text)
        self.assertEqual(text.count('## Mandatory guardrails'), 1)
        completion = text.split('## Completion criterion\n', 1)[1]
        for fragment in ('.implement-tasks/TASK-7/review-report.md', '## Spec', '## Standards',
                         '## Correctness', '## Checks', '## Approval reason'):
            self.assertIn(fragment, completion)

    def test_tui_backend_uses_herdr_agent_prompt(self):
        text = render_prompt.render('worker', self.values(backend='tui'))
        self.assertIn('`herdr agent prompt`', text)

    def test_reviewer_explains_pr_ci_timing_and_approval(self):
        text = render_prompt.render('reviewer', self.values(delivery_mode='pr'))
        self.assertIn('In `pr` delivery mode, PR CI checks run after review passes.', text)
        self.assertIn('The Runner blocks merge on red CI.', text)
        self.assertIn('Exclude pending post-review PR checks from verification gaps '
                      'and from the reasons for `approval=human`.', text)

    def test_missing_placeholder_value_fails_and_names_it(self):
        values = self.values()
        del values['review_token']
        values['review_depth'] = None
        with self.assertRaises(SystemExit) as error:
            render_prompt.render('reviewer', values)
        self.assertIn('review_depth, review_token', str(error.exception))

    def test_guardrails_not_required_by_templates_without_them(self):
        values = self.values()
        del values['primary_checkout']
        render_prompt.render('ship_pr', values)


if __name__ == '__main__':
    unittest.main()
