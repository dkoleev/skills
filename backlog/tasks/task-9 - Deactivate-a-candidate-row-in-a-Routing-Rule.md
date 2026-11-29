---
id: TASK-9
title: Deactivate a candidate row in a Routing Rule
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T17:08:15Z'
updated_date: '2026-11-29T17:09:58Z'
labels:
  - ready-for-agent
dependencies: []
type: feature
ordinal: 15000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Maintainers want to temporarily take a model out of a Routing Rule (quota exhausted, flaky model) without deleting its row and losing its effort, role and escalation settings. Today the only option is removing the candidate row.

Scope is the candidate row inside one rule, not the model in the Harness Pool: the same model in other rules is unaffected.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Each candidate row in the routing editor has an active/deactivated toggle; the state is saved and survives reopening the editor
- [x] #2 The Runner skips deactivated rows when selecting a Worker or Reviewer; if the first matching rule has no active candidate for the role, the task stays queued with a clear reason
- [x] #3 The Markdown policy keeps a deactivated row and marks it as disabled
- [x] #4 The editor warns when a rule has no active candidate left for a role
- [x] #5 A deactivated row does not trigger or satisfy the never-selected duplicate-candidate warning for other rows
- [x] #6 Existing configs without the new field load as fully active
- [x] #7 Tests cover selection, Markdown output and save/reload
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Optional per-candidate 'active' bool (default true) validated in routing.py. 2. select() skips inactive, queues with reason. 3. Markdown adds '· disabled'. 4. Warnings: no active candidate left per role; inactive rows ignored by duplicate check. 5. Editor checkbox per row. 6. Test.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented; test_routing.py passes (14). Editor checkbox not exercised in a browser (AC1 UI part).
<!-- SECTION:NOTES:END -->
