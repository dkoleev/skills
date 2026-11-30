---
id: TASK-17
title: 'task-review: block only on reachable inputs'
status: Done
assignee:
  - '@claude'
created_date: '2026-11-30T19:06:19Z'
updated_date: '2026-11-30T19:13:05Z'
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
- [x] #1 The Findings section defines a reachable case: an input produced by the code's own writer (current or any shipped version), by a documented external producer, or by a real user or runtime action
- [x] #2 A Spec or Correctness finding whose case is not reachable is reported as a note, never as blocking
- [x] #3 When a criterion is phrased loosely (for example 'as before'), the Reviewer judges it against reachable inputs and records the ambiguity as a note instead of widening the criterion
- [x] #4 Each blocking Correctness finding names who or what produces its input
- [x] #5 All skill mirrors in the repo are updated consistently
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. skills/task-review/SKILL.md §4 Findings: define a reachable case (own writer current/shipped, documented external producer, real user/runtime action); unreachable Spec/Correctness cases are notes; loose criteria judged against reachable inputs with ambiguity as a note; blocking Correctness names its producer.
2. §6 Report template: Correctness case shows the producer.
3. implement-tasks/references/herdr-dispatch.md Correctness summary: "concrete failing scenario" -> reachable one (the only mirror of the rule; no installed task-review copies exist).
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
task-review now blocks only on cases that can occur in production.

- skills/task-review/SKILL.md §4: defines a reachable case (own current/shipped writer, documented external producer, real user/runtime action). Unreachable Spec/Correctness cases and ambiguous loose criteria ("as before") become notes. A blocking Correctness finding must name its producer.
- §6 report template: the Correctness case reads "<producer> sends <input> → <wrong result>".
- implement-tasks/references/herdr-dispatch.md: the Reviewer's Correctness summary carries the same reachability rule. No installed task-review mirrors exist (.agents/.claude/.crush hold only code-review).

Verification: check_docs.py, test_routing.py, and test_run_state.py all pass. Wording only, no behaviour test possible; the real check is the next implement-tasks review run.
<!-- SECTION:FINAL_SUMMARY:END -->
