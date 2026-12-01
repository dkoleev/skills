---
id: TASK-27
title: 'implement-tasks: finish and sync_pr edge cases seen in three merges'
status: Done
assignee:
  - worker-task-27
created_date: '2026-12-01T10:54:54Z'
updated_date: '2026-12-01T13:12:29Z'
labels: []
dependencies: []
priority: low
ordinal: 32000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). (a) finish printed cleanup incomplete for TASK-33, TASK-35 and TASK-51 because herdr-app space.close answered no space, although the space was already gone. (b) sync_pr.py refuses any local commit that is not a backlog/tasks/*.md card, so a local backlog/archive rename commit blocked finish twice and had to be moved aside. (c) A PR conflict (PlayerSettings.cs after TASK-45) showed up only inside finish, after the owner had approved. Inputs in scope: these three cases.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A space.close answer of no space is treated as already closed and does not mark cleanup incomplete
- [x] #2 sync_pr.py replays local commits that only touch files under backlog/ (cards and archive) and still refuses commits that touch anything else
- [x] #3 After CI turns green the Runner checks the PR mergeStateStatus and, on a conflict, reports it and routes the conflict fix to the Worker before asking for approve
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
finish treats no-space close as closed; sync_pr replays backlog/-only commits; ship checks mergeStateStatus after green CI and routes conflicts to the Worker. 54 runner and 6 sync_pr tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
