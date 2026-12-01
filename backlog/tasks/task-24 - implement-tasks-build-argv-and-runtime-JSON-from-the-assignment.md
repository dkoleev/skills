---
id: TASK-24
title: 'implement-tasks: build argv and runtime JSON from the assignment'
status: Done
assignee:
  - worker-task-24
created_date: '2026-12-01T10:54:41Z'
updated_date: '2026-12-01T12:10:05Z'
labels: []
dependencies: []
priority: low
ordinal: 29000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). Hand-written --argv JSON broke twice for Codex (quoting of model_reasoning_effort), and every dispatch needed a hand-built runtime JSON with active counts that are already in the Run Records. dispatch should take harness, model and effort and build argv from the launch matrix (including the PowerShell wrapper), and select should compute active counts from the Run Records itself.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 dispatch with worker_harness, worker_model and worker_effort launches claude, codex and pi Workers without a hand-written --argv
- [x] #2 routing.py select reports the same active counts as the Run Records without a --runtime payload for them
- [x] #3 An explicit --argv still overrides the generated one
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
dispatch and review build the launch argv from harness, model and effort (claude, codex, pi; PowerShell-wrapped on Windows); explicit --argv still overrides; routing.py select reads active counts from the Run Records, with --runtime as an optional overlay. 64 runner tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
