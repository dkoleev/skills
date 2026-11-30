SHIP_PR task={{task_id}} token={{ship_token}} base={{primary_branch}}

The Runner authorizes you to publish `{{task_id}}` now:

1. Push: `git push -u origin HEAD:{{task_branch}}` from `{{worktree_path}}`.
2. Open the PR with `gh pr create --base {{primary_branch}} --head {{task_branch}}`, or update the existing PR for `{{task_branch}}`. Format the body with `.agents/skills/pr/SKILL.md` when present and use `GLOSSARY.md` terms.
3. Reply to the Runner (`{{runner_terminal_id}}`, via `{{send_cmd}}`):

```text
IMPLEMENT_TASKS_REPORT task={{task_id}} token={{ship_token}} role=worker verdict=pr_open sha=<head sha> pr=<pr url> approval=none
```

Never push `{{primary_branch}}` and never force-push.
