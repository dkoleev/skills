---
id: TASK-11
title: Review Depth `none` per Routing Rule skips review entirely
status: Done
assignee: []
created_date: '2026-11-30T07:43:03Z'
updated_date: '2026-11-30T07:57:25Z'
labels:
  - implement-tasks
dependencies: []
ordinal: 16000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Review can only be skipped globally (`--no-review`) or for trivial diffs in the Review Gate. Some task categories (Routing Rules) never need a Reviewer, so the user wants to mark a rule so its tasks run with no review at all. Decisions from the grilling session: `none` is a fourth Review Depth value (not a separate field); it is absolute, so risky diffs never raise it and the Approval Gate alone decides human approval; the rule needs no reviewer-capable Candidate and no Reviewer Assignment is resolved; execution reuses the existing skip-review path with a rule-specific `review_skip_reason`. GLOSSARY.md (Review Depth, Review Gate) is already updated.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 routing.py accepts `none` in REVIEW_DEPTHS and rejects other unknown values; the Routing Rule markdown preview shows `review none`
- [x] #2 The routing editor Review Depth dropdown offers `none` and saves it; its hint text explains `none`
- [x] #3 A rule with `none` validates without any reviewer-capable Candidate and raises no missing-Reviewer or independent-Reviewer warning
- [x] #4 Reviewer selection is not performed for a task matched by a `none` rule
- [x] #5 implement-tasks docs (SKILL.md, harnesses.md, herdr-dispatch.md, auto-merge-rules.md) describe `none`: absolute, not raised for risky diffs, review_skipped true with a rule-specific review_skip_reason, Approval Gate and --handle unchanged
- [x] #6 Tests cover validation, preview output and Reviewer-selection skip for `none`
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added 'none' to REVIEW_DEPTHS in routing.py: validation, preview ('review none'), no reviewer warnings, Reviewer select returns status skipped. Editor hint and implement-tasks docs updated. Tests: scripts/test_routing.py 16 pass, incl. new none test. Editor dropdown checked manually by user.
<!-- SECTION:FINAL_SUMMARY:END -->
