#!/usr/bin/env python3
"""Sync the primary checkout after a PR merge, replaying only local Backlog task card commits."""

import argparse
import re
import subprocess
import sys
from pathlib import Path


def sync(repo, branch):
    def git(*args):
        result = subprocess.run(
            ['git', *args], cwd=repo, capture_output=True, text=True, encoding='utf-8', errors='replace',
        )
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip() or f'git {args[0]} failed')
        return result.stdout.strip()

    if git('symbolic-ref', 'HEAD') != f'refs/heads/{branch}':
        raise RuntimeError(f'primary checkout must be on {branch}')
    for state in ('MERGE_HEAD', 'rebase-merge', 'rebase-apply'):
        if (repo / git('rev-parse', '--git-path', state)).exists():
            raise RuntimeError('finish the existing merge or rebase before syncing')

    git('fetch', 'origin', branch)
    upstream = git('rev-parse', 'FETCH_HEAD')
    head = git('rev-parse', 'HEAD')
    fork = git('merge-base', head, upstream)
    if head == fork:
        git('merge', '--ff-only', '--no-autostash', upstream)
        return

    for entry in git('rev-list', '--parents', f'{upstream}..{head}').splitlines():
        commit, *parents = entry.split()
        if len(parents) != 1:
            raise RuntimeError(f'local commit {commit} is not a single-parent Backlog task card commit')
        paths = git('diff-tree', '--no-commit-id', '--name-only', '--no-renames', '-r', '-z', commit)
        if not paths or any(not re.fullmatch(r'backlog/(?:archive/)?tasks/[^/]+\.md', path)
                            for path in paths.rstrip('\0').split('\0')):
            raise RuntimeError(f'local commit {commit} changes files outside Backlog task cards or is empty')

    # Replay exactly the inspected range, even if rebase preferences are set in Git config.
    try:
        git('rebase', '--merge', '--no-autostash', '--no-update-refs', '--no-rebase-merges',
            '--no-fork-point', '--onto', upstream, fork)
    except RuntimeError as error:
        if (repo / git('rev-parse', '--git-path', 'rebase-merge')).exists():
            try:
                git('rebase', '--abort')
            except RuntimeError as abort_error:
                raise RuntimeError(f'{error}\nRebase abort failed: {abort_error}') from error
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('branch')
    args = parser.parse_args()
    try:
        sync(args.checkout, args.branch)
    except (OSError, RuntimeError) as error:
        print(f'sync_pr.py: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
