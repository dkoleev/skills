---
id: TASK-18
title: 'implement-tasks: build Worker and Reviewer prompts from templates'
status: To Do
assignee: []
created_date: '2026-11-30T19:06:23Z'
updated_date: '2026-11-30T19:06:47Z'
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
- [ ] #1 Worker, Reviewer, SHIP_PR and CI-failure prompt templates ship with the skill, with placeholders for task ID, paths, SHAs, tokens, terminals, acceptance criteria and review depth
- [ ] #2 A script renders a template from the Run Record and the Backlog task card; the Runner passes no prompt prose of its own
- [ ] #3 The Reviewer template carries the task, the Worker evidence and a pointer to the review protocol; an optional Runner notes field holds only facts (such as verification gaps), never suspected bugs
- [ ] #4 Mandatory guardrails are rendered from one source instead of being retyped per prompt
- [ ] #5 Unit tests cover rendering, including a missing placeholder value
<!-- AC:END -->
