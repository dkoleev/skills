---
id: TASK-34
title: >-
  implement-tasks: sync review round from review-state.json and fix usage
  capture regex
status: Done
assignee:
  - worker-task-34
created_date: '2026-12-02T14:25:12Z'
updated_date: '2026-12-02T15:51:47Z'
labels: []
dependencies: []
priority: medium
ordinal: 39000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Based on 2026-12-02 session in unity-mobile-game-template: (a) TASK-63 had 3 correction rounds and TASK-64 had 1 in review-state.json, yet run.json kept round=0 for both, distorting Routing Pilot metrics; (b) USAGE regex in runner.py matched token= inside IMPLEMENT_TASKS_REPORT lines and Claude /clear hints instead of real usage lines (and missed agy tok: status line). Scope: skills/implement-tasks/scripts/runner.py and test_runner.py.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 runner.py verify-report --role reviewer reads round from <worktree>/.implement-tasks/<task-id>/review-state.json (when present and valid integer) and records it in run.json
- [x] #2 runner.py capture_usage ignores IMPLEMENT_TASKS_REPORT / token= lines and /clear to save hints, while capturing real token/cost summary lines including agy (tok:)
- [x] #3 Unit tests in test_runner.py verify round syncing from review-state.json and usage extraction against Claude, Codex, and agy screen samples including IMPLEMENT_TASKS_REPORT lines
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Trace Reviewer report recording and the usage formats from each harness. 2. Cover correction round synchronization and usage extraction with fixtures. 3. Run Runner tests and the repository checks.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Synced review correction rounds into run.json and filtered usage capture to keep real Claude, Codex, and agy summaries. Runner regressions and GitHub checks passed. https://github.com/dkoleev/skills/pull/7
<!-- SECTION:FINAL_SUMMARY:END -->
