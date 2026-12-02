---
id: TASK-31
title: >-
  implement-tasks: avoid false CI failures and premature no-checks in runner.py
  ship
status: In Progress
assignee:
  - worker-task-31
created_date: '2026-12-02T14:24:53Z'
updated_date: '2026-12-02T14:36:58Z'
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
- [ ] #1 runner.py ship polls briefly (bounded grace window) when gh pr checks initially reports no checks on a freshly opened PR before recording ci_status=no-checks
- [ ] #2 When gh pr checks --watch exits non-zero, runner.py ship inspects statusCheckRollup and continues watching if checks are still QUEUED or IN_PROGRESS instead of calling ci_failed()
- [ ] #3 ci_failed() is only triggered when at least one check on the target SHA has a failing conclusion
- [ ] #4 Unit tests in test_runner.py cover delayed check registration, transient --watch exit while IN_PROGRESS, genuine check failure, and genuine zero-check repos
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Trace the ship command's handling of check discovery, watch failures, and target SHA. 2. Add regression tests and implement bounded polling and failure classification. 3. Run Runner tests and the repository checks.
<!-- SECTION:PLAN:END -->
