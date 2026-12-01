"""Exercise post-PR sync against real Git history and a local bare remote."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name('sync_pr.py')
CARD = 'backlog/tasks/task-20 - PR sync.md'


class SyncPrTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.primary = root / 'primary'
        self.server = root / 'server'
        remote = root / 'origin.git'
        self.git(root, 'init', '--bare', '--initial-branch=main', str(remote))
        self.git(root, 'clone', str(remote), str(self.primary))
        self.configure(self.primary)
        self.commit(self.primary, 'Create task card', {CARD: 'To Do\n'})
        self.git(self.primary, 'push', 'origin', 'main')
        self.git(root, 'clone', str(remote), str(self.server))
        self.configure(self.server)

    def git(self, cwd, *args, check=True):
        result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8')
        if check:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result

    def configure(self, repo):
        self.git(repo, 'config', 'user.name', 'Test')
        self.git(repo, 'config', 'user.email', 'test@example.com')
        self.git(repo, 'config', 'commit.gpgsign', 'false')

    def commit(self, repo, subject, files):
        for name, content in files.items():
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
            self.git(repo, 'add', '--', name)
        self.git(repo, 'commit', '-m', subject)
        return self.git(repo, 'rev-parse', 'HEAD').stdout.strip()

    def merge_pr(self, files):
        self.git(self.server, 'switch', '-c', 'task')
        target = self.commit(self.server, 'Implement task', files)
        self.git(self.server, 'switch', 'main')
        self.git(self.server, 'merge', '--no-ff', '--no-edit', 'task')
        self.git(self.server, 'push', 'origin', 'main')
        return target

    def sync(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.primary), 'main'],
            capture_output=True, text=True, encoding='utf-8',
        )

    def test_replays_local_cards_when_fast_forward_fails(self):
        initial = self.commit(self.primary, 'TASK-20: In Progress', {CARD: 'In Progress\n'})
        next_card = 'backlog/tasks/task-21 - Other task.md'
        self.commit(self.primary, 'TASK-21: In Progress', {next_card: 'In Progress\n'})
        self.git(self.primary, 'branch', 'saved-card', initial)
        self.git(self.primary, 'config', 'rebase.updateRefs', 'true')
        approved = self.merge_pr({'feature.txt': 'Implementation\n'})
        old_sync = self.git(self.primary, 'pull', '--ff-only', 'origin', 'main', check=False)
        self.assertNotEqual(old_sync.returncode, 0)
        result = self.sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git(self.primary, 'merge-base', '--is-ancestor', approved, 'HEAD')
        self.assertEqual(self.git(self.primary, 'rev-parse', 'saved-card').stdout.strip(), initial)
        self.assertEqual((self.primary / CARD).read_text(encoding='utf-8'), 'In Progress\n')
        self.assertEqual((self.primary / next_card).read_text(encoding='utf-8'), 'In Progress\n')
        self.assertEqual((self.primary / 'feature.txt').read_text(encoding='utf-8'), 'Implementation\n')
        self.assertEqual(self.git(self.primary, 'status', '--porcelain').stdout, '')
        self.git(self.primary, 'push', 'origin', 'main')

    def test_fast_forwards_without_pending_cards(self):
        self.merge_pr({'feature.txt': 'Implementation\n'})
        result = self.sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.primary, 'rev-parse', 'HEAD').stdout,
                         self.git(self.primary, 'rev-parse', 'origin/main').stdout)

    def test_replays_an_archived_task_card_after_remote_advances(self):
        archived = CARD.replace('backlog/tasks/', 'backlog/archive/tasks/')
        (self.primary / archived).parent.mkdir(parents=True)
        self.git(self.primary, 'mv', CARD, archived)
        self.git(self.primary, 'commit', '-m', 'TASK-20: Archive already satisfied task')
        approved = self.merge_pr({'feature.txt': 'Implementation\n'})

        result = self.sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git(self.primary, 'merge-base', '--is-ancestor', approved, 'HEAD')
        self.assertTrue((self.primary / archived).is_file())
        self.assertFalse((self.primary / CARD).exists())

    def test_replays_local_commits_confined_to_backlog(self):
        self.commit(self.primary, 'TASK-20: In Progress', {CARD: 'In Progress\n'})
        root_file, doc = 'backlog/config.yml', 'backlog/docs/design.md'
        self.commit(self.primary, 'Record Backlog state', {root_file: 'status: draft\n', doc: 'Decision: use JSON.\n'})
        approved = self.merge_pr({'feature.txt': 'Implementation\n'})

        result = self.sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git(self.primary, 'merge-base', '--is-ancestor', approved, 'HEAD')
        self.assertEqual((self.primary / root_file).read_text(encoding='utf-8'), 'status: draft\n')
        self.assertEqual((self.primary / doc).read_text(encoding='utf-8'), 'Decision: use JSON.\n')
        self.assertEqual((self.primary / CARD).read_text(encoding='utf-8'), 'In Progress\n')

    def test_rejects_mixed_commit_without_rewriting_local_history(self):
        head = self.commit(self.primary, 'Mixed local commit', {CARD: 'In Progress\n', 'local.txt': 'Code\n'})
        self.merge_pr({'feature.txt': 'Implementation\n'})
        result = self.sync()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('outside backlog/', result.stderr)
        self.assertEqual(self.git(self.primary, 'rev-parse', 'HEAD').stdout.strip(), head)

    def test_aborts_conflicting_card_rebase(self):
        head = self.commit(self.primary, 'TASK-20: In Progress', {CARD: 'In Progress\n'})
        self.merge_pr({CARD: 'Updated remotely\n'})
        result = self.sync()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('could not apply', result.stderr)
        self.assertEqual(self.git(self.primary, 'rev-parse', 'HEAD').stdout.strip(), head)
        self.assertEqual(self.git(self.primary, 'status', '--porcelain').stdout, '')


if __name__ == '__main__':
    unittest.main()
