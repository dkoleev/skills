---
id: TASK-22
title: 'implement-tasks: one verify-report command for Worker and Reviewer reports'
status: In Progress
assignee:
  - worker-task-22
created_date: '2026-12-01T10:54:31Z'
updated_date: '2026-12-01T11:30:05Z'
labels: []
dependencies: []
priority: low
ordinal: 27000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). Each ready or pass report was checked by hand with 3 to 5 commands (token in the prompt file, HEAD equals the reported SHA, git status, diff stat, report file), 8 times in the session, and reviewed_sha was once recorded before the Reviewer verdict. Add runner.py verify-report <task-id> --role worker|reviewer --sha --token that checks token, HEAD, clean worktree and review-report presence, prints the diff stat, and on a Reviewer pass records reviewed_sha.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The command fails with the reason for a wrong token, a HEAD different from the reported SHA, a dirty worktree, and a Reviewer pass without a report file
- [ ] #2 On success it prints the diff stat and records submitted_sha or reviewed_sha
- [ ] #3 reviewed_sha cannot be recorded through it before a Reviewer pass report exists
<!-- AC:END -->
