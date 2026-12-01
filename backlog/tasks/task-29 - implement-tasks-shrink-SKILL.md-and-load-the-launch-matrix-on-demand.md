---
id: TASK-29
title: 'implement-tasks: shrink SKILL.md and load the launch matrix on demand'
status: Done
assignee:
  - worker-task-29
created_date: '2026-12-01T10:55:01Z'
updated_date: '2026-12-01T13:42:50Z'
labels: []
dependencies: []
priority: low
ordinal: 34000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). SKILL.md is 20.5 KB loaded on every invocation, and the three mode axes (delivery, integration, review) are described in the intro and again in the sections below. harnesses.md (17 KB) was read in full for one launch row. Keep each meaning in one place, move the launch matrix behind a pointer that names the harness it is needed for, and keep the intro to navigation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Each of the three mode axes is described once in SKILL.md
- [x] #2 SKILL.md is at least 25 percent smaller in bytes with no step removed (checked by comparing the list of runner.py commands and gates before and after)
- [x] #3 The launch matrix is reached through a pointer and the rest of harnesses.md is not needed for a normal dispatch
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
SKILL.md 22731 -> 16822 bytes (26 percent smaller); each mode axis described once; launch matrix moved to references/launch-matrix.md; all runner commands and gates kept.
<!-- SECTION:FINAL_SUMMARY:END -->
