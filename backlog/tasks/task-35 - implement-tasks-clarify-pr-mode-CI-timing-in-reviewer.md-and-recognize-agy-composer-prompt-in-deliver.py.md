---
id: TASK-35
title: >-
  implement-tasks: clarify pr-mode CI timing in reviewer.md and recognize agy
  composer prompt in deliver.py
status: Done
assignee:
  - worker-task-35
created_date: '2026-12-02T14:25:16Z'
updated_date: '2026-12-02T15:50:43Z'
labels: []
dependencies: []
priority: medium
ordinal: 40000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Based on 2026-12-02 session in unity-mobile-game-template: (a) on TASK-63 and TASK-64, Reviewers cited 'PR Tests have not run yet' as a reason for approval=human, even though in pr delivery mode PRs and CI only run after review passes; (b) runner.py send on agy (TASK-69 t1jy) reported submission still unsent even though agy received and executed the message, because COMPOSER_PROMPT in deliver.py only matches › and ❯ and misses agy > composer prompt. Scope: skills/implement-tasks/templates/reviewer.md, skills/implement-tasks/scripts/deliver.py, and their tests.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 templates/reviewer.md states that in pr delivery mode, PR CI checks run after review and the Runner blocks merge on red CI, so not-yet-run PR checks are not a verification gap or reason for approval=human
- [x] #2 deliver.py peer_input recognizes agy > composer prompt (anchored to the bottom input box, not transcript lines) so already-consumed messages in agy history do not trigger false unsent failures
- [x] #3 Unit tests in test_deliver.py and test_render_prompt.py cover agy transcript+composer parsing and the updated reviewer prompt text
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Trace composer detection and the reviewer prompt's CI wording. 2. Add regression cases for agy transcript and composer lines and post-review CI timing. 3. Run delivery, prompt, and repository checks.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Recognized the agy composer prompt and documented that PR CI runs after peer review. Composer and prompt regressions passed along with all 95 script tests and GitHub checks. https://github.com/dkoleev/skills/pull/6
<!-- SECTION:FINAL_SUMMARY:END -->
