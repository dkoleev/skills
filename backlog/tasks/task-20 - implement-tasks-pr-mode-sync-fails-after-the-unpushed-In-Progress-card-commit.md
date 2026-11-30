---
id: TASK-20
title: 'implement-tasks: pr mode sync fails after the unpushed In Progress card commit'
status: Done
assignee:
  - '@codex'
created_date: '2026-11-30T19:06:50Z'
updated_date: '2026-11-30T19:31:28Z'
labels: []
dependencies: []
references:
  - skills/implement-tasks/references/integration.md
priority: medium
ordinal: 25000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In pr delivery mode, dispatch commits the In Progress card to the primary branch locally and pins base_sha to origin/<primary_branch> without pushing that commit. After `gh pr merge`, integration.md requires `git pull --ff-only origin <primary_branch>`. That fails because local main now has the card commit and origin has the merge commit, so the branches have diverged. Reproduced in unity-mobile-game-template TASK-42; the Runner had to fall back to `git pull --rebase`, which rewrites the local card commit.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Dispatch and integration agree on one approach: either push the In Progress card commit at dispatch in pr mode, or sync with a rebase limited to unpushed tracker-only commits
- [x] #2 integration.md and herdr-dispatch.md describe the chosen approach and no longer require a sync that cannot succeed
- [x] #3 A test or scripted check reproduces the divergence and passes with the fix
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Keep PR dispatch card commits local and fork task worktrees from the fetched remote primary branch.
2. Share a post-merge sync command between the Runner and the manual workflow. Fast-forward when possible, and rebase only when every local-only commit touches Backlog task cards exclusively.
3. Reproduce the divergence with local Git repositories and verify tracker replay and rejection of mixed code and tracker commits.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Kept dispatch card commits local and shared sync_pr.py between the GUI Runner and documented integration. The sync fetches and fast-forwards or replays a verified range of local task-card commits. Real Git tests reproduced the old fast-forward failure and verified successful replay and push, refusal of a mixed commit, and rollback of a conflicting rebase. The 51 implement-tasks tests and documentation checks passed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
PR delivery now rebases only unpushed Backlog task card commits after a GitHub merge, keeping task branches based on origin. Dispatch and integration documentation use the same workflow. A replay requires a clean tracked checkout, and a conflicting replay is aborted. Verified with the local Git divergence regression and the implement-tasks suite.
<!-- SECTION:FINAL_SUMMARY:END -->
