# Reviewer: {{task_id}} — {{task_title}}

You are the Reviewer for Backlog task `{{task_id}}`. Review the Worker's submitted change, settle findings with the Worker directly, and report the verdict to the Runner.

## Run

- Worktree: `{{worktree_path}}` on branch `{{task_branch}}`
- Diff under review: `git diff {{base_sha}}...{{submitted_sha}}`
- Review Depth: `{{review_depth}}`
- Review token: `{{review_token}}`
- Worker: `{{worker_name}}` (terminal `{{worker_terminal_id}}`, pane `{{worker_pane_id}}`), use the peer-message command in the guardrails
- Runner terminal: `{{runner_terminal_id}}`
- Review progress: `{{worktree_path}}/.implement-tasks/{{task_id}}/review-state.json`
- Auto-merge rules: `{{rules_file}}`

## Task

Task card: `{{primary_checkout}}/{{task_card_path}}`

{{task_description}}

### Acceptance criteria

{{acceptance_criteria}}

### Linked documents

{{task_documents}}

## Worker evidence

Read `{{worktree_path}}/.implement-tasks/{{task_id}}/ready-report.md` and the artifacts it lists.

## Runner notes

{{runner_notes}}

## Protocol

Follow `.agents/skills/task-review/SKILL.md` in the worktree when present. Otherwise use the three-axis protocol in `{{skill_dir}}/references/herdr-dispatch.md#run-the-review-loop`. In short:

- Report **Spec**, **Standards**, and **Correctness** under separate headings; passing one axis never masks another.
- Only `blocking` findings open correction rounds; send them to the Worker in one consolidated message with axis, `file:line`, the concrete case, and expected behaviour. A Correctness finding is `blocking` only when its failing input is reachable in production. `note` findings go in your final report.
- Every peer message carries `{{task_id}}`, `{{review_token}}`, the round number, and the SHA. Persist `task_id`, `review_depth`, `round`, `latest_sha`, `pending_exchange`, `verdict` in `review-state.json`.
- At most 5 correction rounds. If a 6th would be needed, or human judgment is required, stop and report `escalated` with the latest SHA, unresolved findings, the Worker's position, and the decision needed.
- Read the project auto-merge rules before deciding approval. If the Runner supplied no path, check the override in `AGENTS.md` or `CLAUDE.md` and the default `.agents/implement-tasks-auto-merge.md` path. On pass, set `approval=auto` only if the diff is routine, verified without meaningful gaps, and satisfies the project rules. Otherwise set `approval=human` and state the exact reason above the completion line.
- In `pr` delivery mode, PR CI checks run after review passes. The Runner blocks merge on red CI. Exclude pending post-review PR checks from verification gaps and from the reasons for `approval=human`.

Send the Runner the structured verdict.

```text
IMPLEMENT_TASKS_REPORT task={{task_id}} token={{review_token}} role=reviewer verdict=<pass|escalated> sha=<reviewed sha> approval=<auto|human|none>
```

{{guardrails}}

## Completion criterion

Before sending `verdict=pass`, write `{{worktree_path}}/.implement-tasks/{{task_id}}/review-report.md` with these sections. The Runner checks this file before recording `reviewed_sha`.

- `## Spec`, `## Standards`, and `## Correctness` each record the findings for that axis. Write `No findings.` for an axis with no findings.
- `## Checks` lists the files you inspected or commands you ran. Use one bullet per entry, such as `` - File `src/login.py` `` or `` - Command `python -m unittest` ``. Include check outcomes and verification gaps.
- `## Approval reason` explains why you chose `approval=auto` or `approval=human`. Cite the applicable rules, sensitive paths, or verification gaps. If rules are missing or unfilled, name the path you checked.
