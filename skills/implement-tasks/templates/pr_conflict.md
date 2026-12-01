PR {{pr_url}} for `{{task_id}}` has a merge conflict with `origin/{{primary_branch}}` (CI is green).

1. In `{{worktree_path}}`, update the task branch from the primary branch: `git fetch origin {{primary_branch}}` then `git merge origin/{{primary_branch}}` (never force-push, never push `{{primary_branch}}`). Resolve the conflicts, favoring the primary branch's side for files your task did not intentionally change.
2. Re-run the relevant checks locally and commit the resolution. Get a delta review from the Reviewer when the resolution is non-trivial.
3. Push `git push origin HEAD:{{task_branch}}`.
4. Reply to the Runner (`{{runner_terminal_id}}`, via `{{send_cmd}}`):

```text
IMPLEMENT_TASKS_REPORT task={{task_id}} token={{ship_token}} role=worker verdict=pr_open sha=<head sha> pr={{pr_url}} approval=none
```

If the conflict is environmental and you cannot resolve it, report `verdict=blocked` with the reason in `{{worktree_path}}/.implement-tasks/{{task_id}}/ready-report.md`.
