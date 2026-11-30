---
id: TASK-18
title: 'implement-tasks: build Worker and Reviewer prompts from templates'
status: Done
assignee:
  - '@claude'
created_date: '2026-11-30T19:06:23Z'
updated_date: '2026-11-30T19:18:18Z'
labels: []
dependencies: []
priority: high
ordinal: 23000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Runner writes every Worker and Reviewer prompt by hand (about 6 KB each in unity-mobile-game-template TASK-42). This costs Runner tokens on every dispatch and lets the Runner add ad-hoc content. In TASK-42 the Runner added suspected-bug hints to the Reviewer prompt ("case-insensitive member matching, duplicate keys"). They primed the Reviewer into two correction rounds on synthetic inputs (see the task-review reachability task).

Ship the prompts as templates with the skill and render them from the Run Record and the task card, so the Runner supplies values instead of prose.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Worker, Reviewer, SHIP_PR and CI-failure prompt templates ship with the skill, with placeholders for task ID, paths, SHAs, tokens, terminals, acceptance criteria and review depth
- [x] #2 A script renders a template from the Run Record and the Backlog task card; the Runner passes no prompt prose of its own
- [x] #3 The Reviewer template carries the task, the Worker evidence and a pointer to the review protocol; an optional Runner notes field holds only facts (such as verification gaps), never suspected bugs
- [x] #4 Mandatory guardrails are rendered from one source instead of being retyped per prompt
- [x] #5 Unit tests cover rendering, including a missing placeholder value
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Add templates/{worker,reviewer,ship_pr,ci_failure,guardrails}.md with {{placeholder}} values.
2. Add scripts/render_prompt.py: merge session.json, run.json, the backlog --json task card and key=value overrides; fail listing missing placeholders; write <git-common-dir>/implement-tasks/<task>/<template>.md for deliver.py.
3. Move guardrail text from harnesses.md into templates/guardrails.md (single source).
4. Point herdr-dispatch.md and SKILL.md at the renderer instead of hand-written prompts.
5. Unit tests in scripts/test_render_prompt.py.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
render_prompt.py resolves backlog via shutil.which so the Windows .cmd shim works. Worker now writes ready-report.md, which the Reviewer template points to as Worker evidence. ci_failure expects logs at .implement-tasks/<task>/ci-failure.log. check_docs.py all PASS; 25 unit tests (render + deliver) OK; smoke-rendered TASK-18's real card (5.4 KB worker prompt).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Runner prompts are now rendered from templates instead of being written by hand.

- templates/{worker,reviewer,ship_pr,ci_failure}.md with {{placeholder}} values; templates/guardrails.md is the single source for the mandatory guardrails (harnesses.md now points to it).
- scripts/render_prompt.py merges session.json, run.json, the backlog --json task card and the Runner terminal, fails on any missing placeholder value (naming it), and writes <git-common-dir>/implement-tasks/<task>/<template>-prompt.md for deliver.py.
- The Reviewer prompt carries the task, a pointer to the Worker ready-report.md and the review protocol; runner_notes is the only free-text field and is documented as facts only.
- SKILL.md and herdr-dispatch.md updated; SHIP_PR now ships as a rendered prompt file.

Verification: test_render_prompt.py (6 tests incl. missing placeholder) plus test_deliver.py pass; check_docs.py passes.
Risk: runner_notes cannot be enforced as facts-only by code, only by documentation.
<!-- SECTION:FINAL_SUMMARY:END -->
