CI failed for `{{task_id}}` on PR {{pr_url}}.

The failing run logs are in `{{worktree_path}}/.implement-tasks/{{task_id}}/ci-failure.log`.

1. Find the cause in the logs, fix it in `{{worktree_path}}`, re-run the relevant checks locally, and commit.
2. If review ran and the fix is non-trivial, get a delta check from the Reviewer before pushing.
3. Push `git push origin HEAD:{{task_branch}}` (never `{{primary_branch}}`, never force-push).
4. Reply to the Runner (`{{runner_terminal_id}}`, via `{{send_cmd}}`):

```text
IMPLEMENT_TASKS_REPORT task={{task_id}} token={{ship_token}} role=worker verdict=pr_open sha=<head sha> pr={{pr_url}} approval=none
```

If the failure is environmental and you cannot fix it, report `verdict=blocked` with the reason in `{{worktree_path}}/.implement-tasks/{{task_id}}/ready-report.md`.
