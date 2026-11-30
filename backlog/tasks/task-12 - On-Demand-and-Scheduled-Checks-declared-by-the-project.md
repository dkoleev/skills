---
id: TASK-12
title: On-Demand and Scheduled Checks declared by the project
status: Done
assignee:
  - '@claude'
created_date: '2026-11-30T12:39:50Z'
updated_date: '2026-11-30T14:05:16Z'
labels:
  - ready-for-agent
dependencies: []
type: feature
ordinal: 17000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Projects need verification the Runner cannot run inside a worktree, for example an Android phone checked by a project GitHub workflow that serializes on one device. Today the Runner knows only PR CI. Add a project-declared, project-agnostic mechanism with two parts.

**On-Demand Checks.** The project rules file (`.agents/implement-tasks-auto-merge.md`) gets a `## On-Demand Checks` section. Each entry names:
- a chat command (for example `device`);
- a GitHub workflow file;
- its `workflow_dispatch` inputs, with optional user-selectable values (for example `modes: 2d|3d|both`);
- when the Runner offers it (`awaiting-approval`).

Runner behavior:
- When a task reaches the **Approval Gate** awaiting `approve <task-id>`, the Runner offers each matching check in the Runner chat and the **Summary Pane**. It never starts one unprompted and never holds an auto-merge task.
- `<command> <task-id> [values]` dispatches the workflow on the task branch (or on the merge commit on the primary branch when the task is already merged) and moves the **Run Record** to a `check` phase. The Runner watches the run with `gh run watch`.
- Green: the result and run link go into `summary.md`, and the task returns to awaiting approval.
- Red: the result is a `blocking` finding. The Runner feeds the run's failed logs and artifact list to the **Worker** as a **Correction Round** within the existing 5-round cap, re-runs the check after the fix is pushed, and escalates on exhaustion.
- `approve <task-id>` stays valid over a red check and is recorded in `summary.md`.

**Scheduled Checks.** A `## Scheduled Checks` section lists workflows (for example a nightly). At startup, next to the existing primary-branch CI conclusion, the Runner reads each one's latest conclusion. When it is red, the Runner tells the user and proposes a task in the **Task Source** (or names an existing one). It never blocks the queue.

Requested by the unity-mobile-game-template on-device verification spec (its ADR-0006: Device Smoke via `device-smoke.yml`, Nightly Extended via `device-nightly.yml`).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The rules-file format documents On-Demand Checks (command, workflow, inputs with selectable values, offer point) and Scheduled Checks (workflow list), and a missing section means the feature is off
- [x] #2 At the Approval Gate the Runner offers each declared On-Demand Check in chat and the Summary Pane, never auto-starts one, and never delays auto-merge tasks
- [x] #3 The check command dispatches the workflow on the task branch (or on the merge commit when merged), sets the Run Record phase to check, and watches the run
- [x] #4 A green check is recorded in summary.md and the task returns to awaiting approval
- [x] #5 A red check is a blocking finding fed to the Worker as a Correction Round within the 5-round cap, the check re-runs after the fix, and exhaustion escalates
- [x] #6 approve <task-id> over a red check is allowed and recorded in summary.md
- [x] #7 run_state.py renders the check phase among active tasks in the Status Pane, covered by a test
- [x] #8 At startup the Runner reports each red Scheduled Check and proposes a Task Source task without blocking the queue
- [x] #9 GLOSSARY.md defines On-Demand Check and Scheduled Check, and README/skill docs describe the sections with one generic example
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Docs-only behavior for AC2-6,8 (Runner is an agent-prompt skill); phase 'check' added to run_state.py with test.

AC2-6,8 checked against the spec in auto-merge-rules.md (On-Demand and Scheduled Checks), not a live run; live verification tracked in TASK-14.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added On-Demand/Scheduled Checks to the implement-tasks docs: rules template and Runner behavior in auto-merge-rules.md, check phase in run_state.py with a test, SKILL.md hooks, README example, GLOSSARY terms. Runner behavior (AC2-6,8) is specified but not exercised live; that is deferred to TASK-14.
<!-- SECTION:FINAL_SUMMARY:END -->
