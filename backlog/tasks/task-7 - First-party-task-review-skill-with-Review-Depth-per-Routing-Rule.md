---
id: TASK-7
title: First-party task-review skill with Review Depth per Routing Rule
status: Done
assignee:
  - '@claude'
created_date: '2026-11-29T11:31:06Z'
updated_date: '2026-11-29T11:36:33Z'
labels:
  - feature
dependencies: []
ordinal: 13000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
implement-tasks Reviewers follow the two-axis protocol of the external mattpocock/skills code-review skill. That protocol has no correctness axis (bugs, security, missing tests on risky logic), applies the same review cost to every task regardless of risk, lets judgement-call smells open Correction Rounds, and couples implement-tasks to a third-party file layout and headings that can change on upstream update. A first-party skill combining the Spec/Standards axes with a correctness axis (concrete failure scenario per finding, as in ponytail-review), plus a Review Depth chosen per Routing Rule, keeps review contract and cost under this repository's control.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 skills/task-review/SKILL.md defines Spec, Standards, and Correctness axes, the light/standard/deep Review Depth table, blocking vs note findings, delta re-review, and a report format the implement-tasks Review Loop can consume
- [x] #2 Routing Rules accept an optional review_depth (light, standard, deep; missing means standard), validated on preview/save, rendered in the Markdown section, and returned by routing.py select
- [x] #3 The routing editor shows and edits Review Depth per rule; new rules and the default High-risk rule get sensible defaults
- [x] #4 implement-tasks passes review_depth to the Reviewer, may only raise it for sensitive or high-risk diffs, records it in the Run Record and summary.md, and points Reviewers at .agents/skills/task-review/SKILL.md with a built-in three-axis fallback
- [x] #5 scripts/test_routing.py covers review_depth defaults, rejection of invalid values, Markdown rendering, and select output; all CI checks pass
- [x] #6 README documents task-review and its use with implement-tasks; ADR-0009 and a GLOSSARY Review Depth entry record the decision
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. routing.py: REVIEW_DEPTHS, validate optional review_depth, defaults in default_config, render in markdown, return in select decision, expose in editor state.
2. Routing editor: per-rule Review Depth select, default for new rules, hint text.
3. Tests in scripts/test_routing.py.
4. skills/task-review/SKILL.md + agents/openai.yaml (user-invoked).
5. implement-tasks SKILL.md, herdr-dispatch.md, harnesses.md: pass/raise/record review_depth, point to task-review with built-in fallback, blocking-only Correction Rounds.
6. README, ADR-0009 (+ pointer in ADR-0006), GLOSSARY Review Depth.
7. Run check_docs.py, test_routing.py, test_run_state.py.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Verified: test_routing.py 13/13 (new test_review_depth_defaults_validation_markdown_and_selection), test_run_state.py 2/2, check_docs.py all PASS. Editor checked against a copy of a real project config: HTTP state/preview, headless Chrome DOM dump shows a light/standard/deep select per rule and preview from JS state renders saved deep and defaulted standard. Interactive select change not exercised in a live browser (same connectField binding as rule name). No separate verification level per rule: projects already own required checks in AGENTS.md and implement-tasks-auto-merge.md.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added first-party skills/task-review (user-invoked): Spec, Standards, Correctness axes; light/standard/deep Review Depth; blocking vs note findings (only blocking opens Correction Rounds); delta re-review; parallel sub-agent axes when the harness supports them. Routing Rules gain optional review_depth (default standard; default config uses deep for High-risk), validated, rendered as "· review <depth>", returned by select, editable in the routing editor. implement-tasks resolves depth from the Reviewer decision, raises it to deep for sensitive/high-risk diffs, records it in run.json, review-state.json and summary.md, and points Reviewers at task-review with a built-in three-axis fallback. README guide, ADR-0009 (ADR-0006 pointer) and GLOSSARY Review Depth added. Follow-up for consumers: install task-review next to implement-tasks after this is pushed.
<!-- SECTION:FINAL_SUMMARY:END -->
