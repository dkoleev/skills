---
id: TASK-28
title: >-
  implement-tasks: Reviewer must write a report; Runner rejects a pass without
  one
status: Done
assignee:
  - worker-task-28
created_date: '2026-12-01T10:54:58Z'
updated_date: '2026-12-01T13:04:12Z'
labels: []
dependencies: []
priority: low
ordinal: 33000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). The TASK-51 Reviewer reported pass after about 30 seconds with only review-state.json (no review-report.md), no findings and no reason for approval=human. The TASK-33 Reviewer gave a wrong reason (no configured auto-merge rules, while rules are configured). Make the report file, one section per axis (Spec, Standards, Correctness), the files or commands checked, and the approval reason a completion criterion in the Reviewer template, and have the Runner check them.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The Reviewer template ends with a completion criterion that names review-report.md with the three axis sections and the approval reason
- [x] #2 verify-report or the Runner rejects a pass with no review-report.md, or with approval=human and no reason
- [x] #3 A pass that lists no checked files or commands is rejected
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Reviewer template requires review-report.md (Spec, Standards, Correctness, Checks, approval reason); verify-report rejects incomplete passes. 83 script tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
