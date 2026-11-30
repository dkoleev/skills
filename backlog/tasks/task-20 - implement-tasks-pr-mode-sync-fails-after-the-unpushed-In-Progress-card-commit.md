---
id: TASK-20
title: 'implement-tasks: pr mode sync fails after the unpushed In Progress card commit'
status: To Do
assignee: []
created_date: '2026-11-30T19:06:50Z'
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
- [ ] #1 Dispatch and integration agree on one approach: either push the In Progress card commit at dispatch in pr mode, or sync with a rebase limited to unpushed tracker-only commits
- [ ] #2 integration.md and herdr-dispatch.md describe the chosen approach and no longer require a sync that cannot succeed
- [ ] #3 A test or scripted check reproduces the divergence and passes with the fix
<!-- AC:END -->
