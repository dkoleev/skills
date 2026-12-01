---
id: TASK-23
title: >-
  implement-tasks: dispatch and review wait for the harness before delivering
  the prompt
status: Done
assignee:
  - worker-task-23
created_date: '2026-12-01T10:54:37Z'
updated_date: '2026-12-01T11:51:05Z'
labels: []
dependencies: []
priority: low
ordinal: 28000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). The first prompt delivery failed 7 of 7 times (reports no agent status, plain shell) because the harness had not started. Each time the Runner waited by hand, ran deliver.py, then ran run_state set phase. The Status Pane kept showing 'worker prompt undelivered' for TASK-34 after delivery. dispatch and review should poll for an agent status with a timeout, deliver, set the phase, and clear the undelivered note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 When the harness needs several seconds to start, dispatch and review deliver the prompt without a manual retry and set the phase
- [x] #2 A harness that never reports a status within the timeout leaves the Worker open and prints the deliver.py retry command, as today
- [x] #3 After a successful retry the Status Pane no longer shows the undelivered note
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
dispatch and review poll ~30s for the harness agent status before delivering the prompt and setting the phase; on timeout the Worker stays open with the deliver.py retry command; a successful retry advances the phase and clears the undelivered note in the Status Pane. 59 skill tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
