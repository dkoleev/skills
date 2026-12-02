---
id: TASK-33
title: >-
  implement-tasks: retry Windows worktree removal in finish and add runner.py
  pause for Summary Pane
status: In Progress
assignee:
  - worker-task-33
created_date: '2026-12-02T14:25:04Z'
updated_date: '2026-12-02T14:37:02Z'
labels: []
dependencies: []
priority: medium
ordinal: 38000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Based on 2026-12-02 session in unity-mobile-game-template: (a) on TASK-69 and TASK-64, runner.py finish merged and marked Done but failed cleanup because Windows had not yet released the worktree directory handle milliseconds after hc kill/space.close (removing the folder 2s later succeeded immediately); (b) pausing a task for human approval required ad-hoc scripts to archive artifacts, open/rename the summary-<task-id> tab, and update run.json. Scope: skills/implement-tasks/scripts/runner.py, SKILL.md, and test_runner.py.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 runner.py finish retries git worktree remove and leftover directory deletion with a short bounded backoff (e.g. 4-5 attempts over ~5-8s) after closing terminals/space before reporting cleanup incomplete
- [ ] #2 runner.py provides a pause <task-id> subcommand that archives .implement-tasks/<task-id>/ artifacts, opens or redraws the summary-<task-id> tab in the task space without stealing focus, renames the pane, and records phase=awaiting_approval, approval_gate=human, approval_reason, and summary pane IDs via run_state.py
- [ ] #3 SKILL.md documents the new subcommand and unit tests in test_runner.py cover the cleanup retry and pause flow
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Trace worktree teardown and the existing summary pane procedure. 2. Add bounded cleanup retry and a pause command using the existing archive and status mechanisms. 3. Test both flows and verify the skill documentation.
<!-- SECTION:PLAN:END -->
