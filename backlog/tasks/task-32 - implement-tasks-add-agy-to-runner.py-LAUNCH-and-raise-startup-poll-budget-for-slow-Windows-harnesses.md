---
id: TASK-32
title: >-
  implement-tasks: add agy to runner.py LAUNCH and raise startup poll budget for
  slow Windows harnesses
status: Done
assignee:
  - worker-task-32
created_date: '2026-12-02T14:24:58Z'
updated_date: '2026-12-02T15:53:25Z'
labels: []
dependencies: []
priority: high
ordinal: 37000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Based on 2026-12-02 session in unity-mobile-game-template: (a) runner.py LAUNCH has recipes for codex, claude, and pi but not agy, forcing callers to pass --argv JSON manually (which breaks on Windows PowerShell 5.1 quoting); (b) both codex launches on Windows (TASK-65 worker t1k1 90s, TASK-63 reviewer t1k2 52s) failed initial prompt delivery at STARTUP_POLLS=31 even though Codex booted cleanly seconds later. Scope: skills/implement-tasks/scripts/runner.py, deliver.py, and their tests.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 runner.py build_argv supports agy (--dangerously-skip-permissions, --model <model>, --effort <effort> when effort is not default) on Windows and POSIX without requiring --argv
- [x] #2 deliver.py uses a larger startup poll budget (at least 75 polls, or platform-aware) so slow Windows pwsh + codex startups complete initial delivery without failing at 31 polls
- [x] #3 Unit tests in test_runner.py and test_deliver.py cover agy argv generation (with and without explicit effort) and extended startup polling
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Compare the launch matrix with build_argv and trace the initial prompt timeout. 2. Add agy argv and extended startup regression cases. 3. Run Runner and delivery tests and the repository checks.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added direct agy argv generation and extended the Windows startup budget. All 82 targeted tests, argv and delayed readiness smoke checks, and GitHub checks passed. https://github.com/dkoleev/skills/pull/8
<!-- SECTION:FINAL_SUMMARY:END -->
