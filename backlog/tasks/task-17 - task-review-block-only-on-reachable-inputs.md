---
id: TASK-17
title: 'task-review: block only on reachable inputs'
status: To Do
assignee: []
created_date: '2026-11-30T19:06:19Z'
updated_date: '2026-11-30T19:06:46Z'
labels: []
dependencies: []
priority: high
ordinal: 22000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Observed in unity-mobile-game-template TASK-42 (PR #26), a refactor of save serialization onto typed Newtonsoft models. Review correction rounds 2 and 3 blocked on hand-crafted save payloads that the app's own writer has never produced, such as `{"version":2,"level":4,"coins":75,"LEVEL":"bad"}` and duplicate keys. Fixing them grew the diff from 126 to 266 changed lines, added key-alias handling to the migration pipeline and the settings reader that the task never asked for, and cost about 10 minutes of two agents. The task's goal was readability, so the extra code worked against it.

Cause: `skills/task-review/SKILL.md` (Findings section) requires every finding to carry a concrete case but does not require the case to be reachable. A loose criterion such as "v1 and v2 files load as before" then expands to bit-for-bit compatibility with any JSON a person could type.

State the target positively: a blocking case is an input or situation that can occur in production.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Findings section defines a reachable case: an input produced by the code's own writer (current or any shipped version), by a documented external producer, or by a real user or runtime action
- [ ] #2 A Spec or Correctness finding whose case is not reachable is reported as a note, never as blocking
- [ ] #3 When a criterion is phrased loosely (for example 'as before'), the Reviewer judges it against reachable inputs and records the ambiguity as a note instead of widening the criterion
- [ ] #4 Each blocking Correctness finding names who or what produces its input
- [ ] #5 All skill mirrors in the repo are updated consistently
<!-- AC:END -->
