---
id: TASK-14
title: Verify On-Demand and Scheduled Checks in a live Runner run
status: To Do
assignee: []
created_date: '2026-11-30T14:05:09Z'
labels:
  - ready-for-agent
dependencies:
  - TASK-12
ordinal: 19000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-12 specified On-Demand and Scheduled Checks as Runner instructions (auto-merge-rules.md) and added the check phase to run_state.py, but the Runner is an agent-prompt skill, so the offer, dispatch, green/red and startup behavior was never exercised. It was closed on the spec and docs with live verification deferred here.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 In a repo with a workflow_dispatch workflow and both rules-file sections, a task at the Approval Gate gets the check offered in chat and the Summary Pane, and an auto-merge task is not delayed
- [ ] #2 The check command dispatches the workflow on the task branch, sets the Run Record phase to check, and a green run is recorded in summary.md with the run link and the task returns to awaiting approval
- [ ] #3 A red run reaches the Worker as a blocking Correction Round with failed logs and artifact list, re-runs after the fix, and escalates after the 5-round cap
- [ ] #4 approve over a red check is accepted and recorded in summary.md
- [ ] #5 A red Scheduled Check at startup is reported with a proposed Task Source task and does not block the queue
- [ ] #6 Any gap between auto-merge-rules.md and observed Runner behavior is fixed in the docs
<!-- AC:END -->
