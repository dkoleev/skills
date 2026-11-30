---
id: TASK-16
title: Token spend audit skill across all coding agents
status: To Do
assignee: []
created_date: '2026-11-30T15:08:21Z'
labels: []
dependencies: []
references:
  - >-
    https://github.com/dkoleev/unity-mobile-game-template/blob/0fb05fc97e5c654cc511875ecbe823e9804f8c93/backlog/tasks/task-23%20-%20Token-spend-audit-skill-across-all-coding-agents.md
type: feature
ordinal: 21000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Token spend across all coding agents used across projects, including the Unity mobile game template and its game projects (Claude Code, Codex, Gemini CLI, Antigravity CLI, Pi) is invisible as a whole. The owner wants one tool that shows where tokens go per project and per task, and points at waste: model requests that a deterministic utility, script or hook could replace; an over-complicated pipeline (extra review rounds, subagents that re-derive context, fix loops); and a model or effort level heavier than the work needed.

The analysis itself must stay cheap: raw transcripts are processed locally by a script and only a compact aggregated report is handed to a model for qualitative recommendations. Existing tools such as `ccusage` / `@ccusage/codex` cover plain totals for Claude Code and Codex only and do not explain waste.

Local log sources observed on 2026-11-29 (Windows, user home):
- Claude Code: `~/.claude/projects/<cwd-slug>/*.jsonl`, per-message `message.model` and `message.usage` (input, output, cache read/write), tool calls, `isSidechain` for subagents. Herdr worktrees get their own slug (`...-herdr-worktrees-<repo>-task-<n>`), which carries the task ID.
- Codex: `~/.codex/sessions/YYYY/MM/DD/*.jsonl`, `session_meta` with `cwd`, `token_count` events.
- Gemini CLI: `~/.gemini/tmp/<project>/chats/session-*.json`.
- Antigravity CLI: `~/.gemini/antigravity-cli/conversations/<uuid>.db` (SQLite with WAL; message JSON contains `input_tokens` / `output_tokens`), workspace in `history.jsonl`.
- Pi: `~/.pi/agent/sessions/<cwd-slug>/*.jsonl`, `session` record with `cwd`, per-message `usage` incl. `cost`, `thinking_level_change` records.

Effort may not be recorded in every transcript; the implement-tasks routing state (`skills/implement-tasks/scripts/run_state.py`, `routing*.py`) knows the model and effort chosen per pipeline stage.

Use the Unity mobile game template as the first project to validate the skill against real local data, including Herdr worktree grouping, task attribution and implement-tasks pipeline stage attribution.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 One command reads Claude Code, Codex, Gemini CLI, Antigravity CLI and Pi logs and normalises them into a single table of session, agent, project, task ID, pipeline stage, model, effort, token counts and tool calls
- [ ] #2 Sessions are filtered by project, with Herdr worktrees of the same repository grouped under that project and attributed to their task ID
- [ ] #3 The report ranks spend by project, task, pipeline stage, agent and model, with an estimated cost
- [ ] #4 Deterministic rules flag at least: repeated identical tool-call sequences across sessions that a script or hook could replace; heavy model or high effort on sessions dominated by mechanical tool calls with little output; review or fix rounds that cost tokens without changing the result; subagents with large fresh context; oversized session-start context multiplied by session count; low cache-hit ratio; the same file read repeatedly in one session
- [ ] #5 Each finding names the evidence (sessions, commands or files) and a concrete suggestion: utility or hook, cheaper model or effort, or pipeline simplification
- [ ] #6 An optional step passes only the aggregated report, never raw transcripts, to one model call for qualitative recommendations
- [ ] #7 A missing or unreadable source for any agent is reported and skipped without failing the whole run
- [ ] #8 Parsers and rules are covered by tests on small fixture logs for each of the five agents
- [ ] #9 The tool is packaged as a repository skill discoverable by Claude Code and Codex
<!-- AC:END -->
