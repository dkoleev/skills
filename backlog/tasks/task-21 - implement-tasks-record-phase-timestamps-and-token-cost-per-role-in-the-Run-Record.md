---
id: TASK-21
title: >-
  implement-tasks: record phase timestamps and token/cost per role in the Run
  Record
status: To Do
assignee: []
created_date: '2026-12-01T10:54:27Z'
labels: []
dependencies: []
priority: low
ordinal: 26000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). run.json only has worker_assigned_at and reviewer_assigned_at, so durations per phase and token spend cannot be compared across runs (the retro had to use git and PR timestamps; Worker panes show cost, for example the Claude Worker of TASK-51 about 0.30 USD in 7 min and the Codex Worker of TASK-35 7.45M input tokens, but nothing is stored). Append {phase, ts} on every run_state set that changes phase, capture each Worker and Reviewer pane's token and cost line before closing it, and print both in summary.md and the Status Pane.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Run Record of a run that goes dispatch, review, ship, finish contains a timestamp for each phase it passed through
- [ ] #2 The Run Record contains per-role input and output tokens or cost when the harness pane exposes them, and records unavailable otherwise
- [ ] #3 summary.md lists phase durations and token or cost per role
<!-- AC:END -->
