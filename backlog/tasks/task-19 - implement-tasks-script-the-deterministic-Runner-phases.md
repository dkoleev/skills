---
id: TASK-19
title: 'implement-tasks: script the deterministic Runner phases'
status: To Do
assignee: []
created_date: '2026-11-30T19:06:47Z'
labels: []
dependencies:
  - TASK-18
references:
  - skills/implement-tasks/SKILL.md
  - skills/implement-tasks/scripts/run_state.py
priority: medium
ordinal: 24000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Measured in unity-mobile-game-template TASK-42 (a single-task pr-mode run): the Runner read about 97 KB of skill text (SKILL.md 19 KB plus references 78 KB, of which herdr-dispatch.md is 33 KB) and made about 45 tool calls of mechanical plumbing (run_state set, status-pane redraws, hc send, worktree and space setup, archive copies, merge and cleanup). The Runner runs on the most expensive model, and every tool call re-sends its whole context.

Move the deterministic sequences into scripts so the Runner reads a short SKILL.md and spends its turns on decisions: routing, verifying reports, the Approval Gate.

Also observed: archiving was inconsistent across tasks (some runs kept no review-round files), and worktree cleanup failed because an adb server started from inside the worktree held the directory. The cleanup rule only names Unity processes.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A dispatch command takes a task ID and a selected assignment and performs: card to In Progress and commit, base pin, branch and worktree, Herdr space and Worker launch, prompt render and delivery, Run Record and status redraw
- [ ] #2 A ship command performs: ship token, SHIP_PR delivery, PR head verification against the reviewed SHA, and CI watch with the result recorded
- [ ] #3 A finish command performs: archive of every review-round, worker-response, report and evidence file, merge and sync, Done commit and push, cleanup of terminals, space, worktree and branch, then reports any process (not only Unity) that still holds the worktree directory
- [ ] #4 run_state.py redraws the Status Pane itself after each write
- [ ] #5 On the happy path of a single-task run the Runner does not need to read herdr-dispatch.md or integration.md; SKILL.md points to them for failures only
- [ ] #6 Each command fails with a clear message and leaves state recoverable; unit tests cover the commands with hc, herdr-app, git and gh stubbed
<!-- AC:END -->
