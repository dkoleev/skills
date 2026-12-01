---
id: TASK-14
title: Verify On-Demand and Scheduled Checks in a live Runner run
status: Done
assignee:
  - '@codex'
created_date: '2026-11-30T14:05:09Z'
updated_date: '2026-12-01T06:39:27Z'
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
- [x] #1 In a repo with a workflow_dispatch workflow and both rules-file sections, a task at the Approval Gate gets the check offered in chat and the Summary Pane, and an auto-merge task is not delayed
- [x] #2 The check command dispatches the workflow on the task branch, sets the Run Record phase to check, and a green run is recorded in summary.md with the run link and the task returns to awaiting approval
- [x] #3 A red run reaches the Worker as a blocking Correction Round with failed logs and artifact list, re-runs after the fix, and escalates after the 5-round cap
- [x] #4 approve over a red check is accepted and recorded in summary.md
- [x] #5 A red Scheduled Check at startup is reported with a proposed Task Source task and does not block the queue
- [x] #6 Any gap between auto-merge-rules.md and observed Runner behavior is fixed in the docs
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Identify a live Herdr session and a GitHub Actions fixture with both check sections and controlled outcomes.
2. Exercise approval, green/red on-demand checks, retry/escalation and startup reporting; capture run links and Runner evidence.
3. Correct documentation against observed behavior and verify each criterion.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Herdr GUI is reachable. The current skills and unity-mobile-game-template repositories have no controlled workflow_dispatch fixture. Reproduced the unsupported artifacts field in gh run view and verified the replacement GitHub Actions REST API command. Updated auto-merge-rules.md with the corrected command and the default-branch prerequisite. Documentation checks and all 7 Run Record tests pass. End-to-end run awaits selection or authorization of a test repository.

Created the approved private fixture dkoleev/runner-checks-fixture. Seeded the expected failing Scheduled Check (run 46588721956) and a successful On-Demand workflow on main (run 46588759596), and confirmed the artifact endpoint lists fixture-result. Started the live Runner in Herdr terminal t1d5 with two fixture tasks.

Live startup: Runner terminal t1d5 reported the failed scheduled workflow (run 46588721956), proposed a Backlog follow-up and proceeded to dispatch both fixture tasks. Its Status Pane showed both tasks implementing.

Approval Gate: terminal t1d5 and the actual Herdr Summary Pane (summary-TASK-1, t1db) offered the three command modes on fixture PR #2. Fixture TASK-2 auto-merged PR #1 (merge a7a0a7a, Backlog Done 6cba48c) without running the On-Demand Check.

Green check: sent fixture-check TASK-1 green to the live Runner. Observed phase=check with run link, verified GitHub dispatch on tasks/task-1 run 46589807532, and saw the link/pass in summary.md and phase=awaiting_approval afterward.

The repair run 46589943147 failed at de8e184. The Worker received the failed log and artifact list as a blocking correction, committed repair-ok at 08a7ddf, and pushed via the PR handoff. Re-dispatch on 08a7ddf succeeded (run 46590302062), and the task returned to awaiting approval with round=1. Started persistent red to test the remaining rounds and explicit approval.

Persistent red: observed blocking deliveries and real reruns on each corrected remote head. Round 1 was the real repair; rounds 2–5 used fixture-only marker commits that preserve intentional failure. Run 46591838091 failed on round-5 head 5c416c2, and the Runner recorded phase=escalated, round=5 and the final log/artifact list in summary.md. Sent approve TASK-1 to verify the documented override.

Explicit approval was recorded in the fixture summary against red run 46591838091; PR #2 merged as 9d668b5 and the card reached Done. Verified the live Herdr task space, branch and worktree were gone despite a cleanup warning that the space was already absent. Code and tracker changes are in the skills working tree. Documentation checks and 75 local tests passed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Verified all six criteria against a live Herdr GUI Runner using dkoleev/runner-checks-fixture. Startup reported the red scheduled workflow, proposed a follow-up, and dispatched the queue. PR #1 auto-merged. PR #2 offered checks in chat and the Summary Pane, recorded green, processed a blocking repair, reran on the corrected SHA, and escalated after five total correction rounds. Explicit approval over the last red result was recorded and PR #2 merged. Updated the instructions for default-branch workflow availability, artifact retrieval, watching and dispatching the pushed ref, PR handoff, and the correction cap. Docs checks and 75 tests passed.
<!-- SECTION:FINAL_SUMMARY:END -->
