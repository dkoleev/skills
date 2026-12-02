---
id: TASK-31
title: >-
  implement-tasks: avoid false CI failures and premature no-checks in runner.py
  ship
status: Done
assignee:
  - worker-task-31
created_date: '2026-12-02T14:24:53Z'
updated_date: '2026-12-02T15:54:44Z'
labels: []
dependencies: []
priority: high
ordinal: 36000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Based on 2026-12-02 session in unity-mobile-game-template: (a) on TASK-69 PR #48, gh pr checks --watch exited non-zero while PR Tests was still IN_PROGRESS, causing runner.py ship to write an empty ci-failure.log and send ci-failure.md to the Worker; (b) on TASK-63 PR #51, gh pr checks --watch ran 3 seconds before GitHub registered the PR Tests check run and recorded ci_status=no-checks, skipping CI. Scope: skills/implement-tasks/scripts/runner.py and test_runner.py.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 runner.py ship polls briefly (bounded grace window) when gh pr checks initially reports no checks on a freshly opened PR before recording ci_status=no-checks
- [x] #2 When gh pr checks --watch exits non-zero, runner.py ship inspects statusCheckRollup and continues watching if checks are still QUEUED or IN_PROGRESS instead of calling ci_failed()
- [x] #3 ci_failed() is only triggered when at least one check on the target SHA has a failing conclusion
- [x] #4 Unit tests in test_runner.py cover delayed check registration, transient --watch exit while IN_PROGRESS, genuine check failure, and genuine zero-check repos
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Trace the ship command's handling of check discovery, watch failures, and target SHA. 2. Add regression tests and implement bounded polling and failure classification. 3. Run Runner tests and the repository checks.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Allowed time for new PR checks to register and verified pending and failing checks against the reviewed SHA. The 75 Runner tests, 33 neighboring tests, live watch_ci smoke, and GitHub checks passed. https://github.com/dkoleev/skills/pull/10
<!-- SECTION:FINAL_SUMMARY:END -->
