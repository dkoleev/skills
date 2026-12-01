---
id: TASK-26
title: 'implement-tasks: Worker verdict noop for tasks already satisfied'
status: In Progress
assignee:
  - worker-task-26
created_date: '2026-12-01T10:54:49Z'
updated_date: '2026-12-01T12:18:41Z'
labels: []
dependencies: []
priority: low
ordinal: 31000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). TASK-34 was already fixed on main by TASK-28. The Worker spent about 10 minutes and 2.6M input tokens, reported ready without a commit, and the Runner rejected the report as false. The Worker template has no way to say nothing to change. Add verdict=noop with required evidence (the commit or file that already satisfies each acceptance criterion), and let the Runner close or archive such a task without a PR.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A Worker that finds every acceptance criterion already met can report noop with evidence per criterion
- [ ] #2 The Runner accepts noop without a commit, shows it in the Status Pane, and offers closing the task and cleaning the worktree
- [ ] #3 A ready report with no new commit and no noop evidence is still rejected
<!-- AC:END -->
