---
id: TASK-25
title: 'implement-tasks: verified send of peer messages from the Runner'
status: Done
assignee:
  - worker-task-25
created_date: '2026-12-01T10:54:46Z'
updated_date: '2026-12-01T12:41:53Z'
labels: []
dependencies: []
priority: low
ordinal: 30000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: retro of the 2026-12-01 implement-tasks session in dkoleev/unity-mobile-game-template (its tasks TASK-33, 34, 35, 51). Two hc send messages (TASK-35 correction round and TASK-34) stayed unsent in the Worker's input field while the Worker was idle, about 15 minutes lost on TASK-35. The guardrails cover this for Worker and Reviewer but not for the Runner. Add runner.py send <task-id> <role> <text> that sends, checks that the pane status becomes working, and presses Enter once when it does not.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 After runner.py send the target pane is working, or the command reports that the message is still unsent
- [x] #2 A pane that is already working receives the message without a duplicate Enter
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added runner.py send: sends once, verifies the pane started working via the hc send receipt, presses Enter once when the text is unsent.
<!-- SECTION:FINAL_SUMMARY:END -->
