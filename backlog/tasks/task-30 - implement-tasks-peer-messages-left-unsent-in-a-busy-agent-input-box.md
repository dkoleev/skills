---
id: TASK-30
title: 'implement-tasks: peer messages left unsent in a busy agent input box'
status: To Do
assignee: []
created_date: '2026-12-01T17:11:16Z'
labels: []
dependencies: []
priority: medium
ordinal: 35000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Source: dkoleev/unity-mobile-game-template TASK-58 (moved here). Messages between the Worker and Reviewer sometimes end up in the receiving agent's input box without being submitted. Example: during that repo's TASK-38, the Reviewer pane (codex gpt-6.2-sol) ended its run with both of the Worker's "round fixed" messages (round 1 `40f1f21` and round 2 `7a86af3`) still in the codex composer. The owner has seen this on several runs.

Root-cause hypothesis:
- Peer messages use plain `hc send` plus the unsent-input guardrail (`skills/implement-tasks/templates/guardrails.md` item 5), which each agent applies by hand.
- Both that guardrail and `runner.py send` treat a target pane in the `working` state as proof of delivery ("A working pane needs no Enter"). When codex is busy, the pasted text plus Enter can stay in the composer, so the check passes falsely.
- Agents also skip the manual polling.

Impact: so far none, because the Reviewer read the new SHA from git. But a loop where one side waits for the peer message could stall.

Direction:
- A scripted peer send that agents call, for example `deliver.py --peer` or a `send` exposed to agents. It sends once. If the target was `working`, it waits for that turn to finish and then checks `hc read` for the leftover text or a `[Pasted Content]` block. It presses Enter once and never re-pastes.
- Update `guardrails.md` and `references/herdr-dispatch.md` to require the script, and fix the same false positive in `runner.py send`.
- Optionally, add a Runner-side sweep for unsent composer text at phase transitions.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Reproduce: a peer message sent to a working codex pane is left unsubmitted, and the current guardrail check reports it as delivered
- [ ] #2 Worker and Reviewer peer messages go through a scripted send that verifies submission after a busy turn and presses Enter once without re-pasting
- [ ] #3 runner.py send no longer treats a working target as delivered without checking for leftover composer text
- [ ] #4 Skill tests cover a busy target with leftover text, a busy target that consumed it, and an idle target
<!-- AC:END -->
