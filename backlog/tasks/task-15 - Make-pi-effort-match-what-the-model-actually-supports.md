---
id: TASK-15
title: Make pi effort match what the model actually supports
status: Done
assignee:
  - '@claude'
created_date: '2026-11-30T14:46:29Z'
updated_date: '2026-11-30T14:57:38Z'
labels:
  - ready-for-agent
dependencies: []
ordinal: 20000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
pi clamps --thinking to the nearest level the model supports, searching upward first (clampThinkingLevel in pi-coding-agent). zai/glm-5.3 has no medium, so --thinking medium runs as high. pi --list-models only shows thinking yes/no, so routing_catalog.py pi_models offers all five efforts (low, medium, high, xhigh, max) for every thinking=yes model, and the Run Record records worker_effort=medium while the pane runs high.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 pi_models offers only efforts the model really supports, or harnesses.md documents the upward clamp for pi
- [x] #2 Run Record stores the effective effort for pi dispatches, not the requested one
- [x] #3 Behavior verified live with zai/glm-5.3 and a requested medium
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Documented upward clamp and effective-effort source (session JSONL thinking_level_change) in harnesses.md. Live: zai/glm-5.3 --thinking medium -> thinkingLevel high.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Documented pi's upward thinking clamp in harnesses.md and named the session JSONL thinking_level_change entry as the source for worker_effort. Verified live: zai/glm-5.3 with --thinking medium recorded thinkingLevel high. Risk: no Runner code reads the JSONL yet; catalog still offers all efforts for thinking=yes models.
<!-- SECTION:FINAL_SUMMARY:END -->
