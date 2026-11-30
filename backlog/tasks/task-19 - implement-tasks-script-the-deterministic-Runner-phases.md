---
id: TASK-19
title: 'implement-tasks: script the deterministic Runner phases'
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-30T19:06:47Z'
updated_date: '2026-11-30T19:32:53Z'
labels: []
dependencies:
  - TASK-18
references:
  - skills/implement-tasks/SKILL.md
  - skills/implement-tasks/scripts/run_state.py
priority: medium
ordinal: 24000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Measured in unity-mobile-game-template TASK-42 (a single-task pr-mode run): the Runner read about 97 KB of skill text (SKILL.md 19 KB plus references 78 KB, of which herdr-dispatch.md is 33 KB) and made about 45 tool calls of mechanical plumbing (run_state set, status-pane redraws, hc send, worktree and space setup, archive copies, merge and cleanup). The Runner runs on the most expensive model, and every tool call re-sends its whole context.

Move the deterministic sequences into scripts so the Runner reads a short SKILL.md and spends its turns on decisions: routing, verifying reports, the Approval Gate.

Also observed: archiving was inconsistent across tasks (some runs kept no review-round files), and worktree cleanup failed because an adb server started from inside the worktree held the directory. The cleanup rule only names Unity processes.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A dispatch command takes a task ID and a selected assignment and performs: card to In Progress and commit, base pin, branch and worktree, Herdr space and Worker launch, prompt render and delivery, Run Record and status redraw
- [x] #2 A ship command performs: ship token, SHIP_PR delivery, PR head verification against the reviewed SHA, and CI watch with the result recorded
- [x] #3 A finish command performs: archive of every review-round, worker-response, report and evidence file, merge and sync, Done commit and push, cleanup of terminals, space, worktree and branch, then reports any process (not only Unity) that still holds the worktree directory
- [x] #4 run_state.py redraws the Status Pane itself after each write
- [x] #5 On the happy path of a single-task run the Runner does not need to read herdr-dispatch.md or integration.md; SKILL.md points to them for failures only
- [x] #6 Each command fails with a clear message and leaves state recoverable; unit tests cover the commands with hc, herdr-app, git and gh stubbed
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. run_state.py: extract set/session helpers, redraw the Status Pane (hc send in GUI, herdr pane run in TUI) after every write; probe glow/bat once.
2. New scripts/runner.py (Herdr GUI backend, injectable command runner): status-pane, dispatch, review, ship, finish. Reuse render_prompt and deliver.
3. dispatch rolls back card/worktree/space when it fails before prompt delivery; finish archives the whole worktree artifact dir, merges, commits Done, cleans up and reports every process holding a leftover worktree dir.
4. scripts/test_runner.py with hc, herdr-app, git, gh, backlog stubbed; wire into CI.
5. SKILL.md happy path points at the commands; herdr-dispatch.md / integration.md for failures and TUI only.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
New scripts/runner.py (Herdr GUI only; TUI keeps the reference procedures): status-pane, dispatch, review, ship, finish. run_state.py redraws the Status Pane after every write (hc send in GUI, herdr pane run in TUI; a closed pane only logs). render_prompt.py gained write_prompt for reuse.
finish takes --check-ac/--final-summary and applies them with Done after the merge, because TASK-20 sync_pr.py (called via its CLI in pr mode) needs a clean tracked checkout.
Leftover worktree dir: holders found by command line/executable (CIM on Windows), Sysinternals handle when installed, /proc cwd+cmdline on Linux, lsof elsewhere; only Unity holders are stopped.
Tests: skills/implement-tasks/scripts/test_runner.py (21 tests, everything stubbed) + redraw test in scripts/test_run_state.py; CI now runs the skill script tests. Not yet exercised against a live hc/herdr-app session.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Moved the deterministic Runner phases into skills/implement-tasks/scripts/runner.py (status-pane, dispatch, review, ship, finish) and made run_state.py redraw the Status Pane itself. SKILL.md now drives the GUI happy path through these commands and sends the Runner to herdr-dispatch.md / integration.md only on failure, under TUI, or for Summary Pane/failover/recovery. dispatch rolls back space, worktree, branch and card if it fails before prompt delivery; finish archives the whole worktree artifact dir, merges (local or gh + sync_pr.py), commits Done, cleans up and reports every process holding a leftover worktree. Verified with stubbed unit tests (all skill, run_state, routing and doc checks pass). Risk: not yet run against a live Herdr GUI session; pr-mode finish depends on TASK-20 sync_pr.py.
<!-- SECTION:FINAL_SUMMARY:END -->
