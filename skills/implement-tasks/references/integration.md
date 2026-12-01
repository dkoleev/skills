# Integration, Approval Gate, Auto-Merge, PR Delivery, and Cleanup

> In Herdr GUI, `scripts/runner.py finish` performs pre-merge verification, archiving, both merge paths, the `Done` commit, and cleanup. Read this file when it fails, under Herdr TUI, or for `approve all`, close-only, manual cleanup, and `git push` requests.

## Integration modes

- **Risk-gated auto-merge (default):** Evaluates the [Approval Gate](auto-merge-rules.md) after a verified `pass` review OR after a verified Worker `ready` report when review was skipped (trivial-task skip or `--no-review`), plus green PR checks in `pr` mode. Only when project rules in `<repo-root>/.agents/implement-tasks-auto-merge.md` are configured and satisfied, verification has no meaningful gaps, and `approval=auto` holds (from both Runner and Reviewer when reviewed, or from the Runner alone when review was skipped), the Runner automatically integrates (`--no-ff --no-commit` + combined verification in `local` mode, or `gh pr merge` + primary checkout sync in `pr` mode), commits `Backlog.md` `Done`, cleans up the task's Herdr terminals, space/workspace, Git worktree, and merged branch, advances `base_sha` in `session.json`, reassesses deferred conflicting tasks, and updates `status.md` in the Runner's **Status Pane** with the PR link (if `pr` mode), merge commit SHA, `Done` commit SHA, verification results, and clickable links to archived `summary.md` and screenshots/artifacts.
- **Human approval (`approve` / `--handle`):** Never auto-merges when running with `--handle`, when `.agents/implement-tasks-auto-merge.md` is missing/unfilled, when `approval=human` (from Reviewer or Runner), when `escalated`/`blocked`, when CI failed in `pr` mode, or when merge/verification fails. Instead, the task remains `In Progress` (`awaiting approval`) with its worktree, PR (in `pr` mode), and **Summary Pane** (`summary-<task-id>`) open, and the Runner asks the user for `approve <task-id>` in chat and in **Status Pane**.
- **Accepted approval commands:** `approve <task-id>` (for example `approve TASK-12`), `approve all` (authorizes all currently `awaiting approval` tasks at their verified target commit: `reviewed_sha` when reviewed, or `submitted_sha` when `review_skipped == true`), and synonym `merge <task-id>` authorize sequential merge, combined verification (or PR merge in `pr` mode), committing `Done`, and automatic cleanup unless the user explicitly asks to keep the workspace open. Handle close-only requests for unmerged work separately and confirm whether the branch or any uncommitted changes should be preserved.
- **`git push` rule:** In `local` delivery mode, never run `git push` automatically; remote pushes always require separate explicit user authorization. In `pr` delivery mode, pushing `<task_branch>` is authorized once review completes via `$ship_token`, and pushing `<primary_branch>` is authorized after PR merge when updating `Backlog.md` `Done`.

## Pre-merge verification

For every task entering integration (automatically via `approval=auto`, or on `approve <task-id>` / `approve all` / `merge <task-id>`), read its Run Record (`<git-common-dir>/implement-tasks/<task-id>/run.json`) and `backlog instructions task-finalization`. Verify that:
- The destination matches the recorded `primary_checkout` and `primary_branch`.
- The worktree belongs to the task and its branch and `HEAD` still match the verified target commit (`reviewed_sha` when reviewed, or `submitted_sha` when `review_skipped == true`).
- The task worktree is clean and archived evidence (`summary.md`, listed artifacts, and `review-state.json` when review ran) already exists in `<git-common-dir>/implement-tasks/<task-id>/`.
- In `pr` delivery mode, verify via `gh pr view <pr-url> --json state,headRefOid,mergeStateStatus,statusCheckRollup` that `headRefOid` still matches the verified target commit and checks are green (`ci_status` is `"pass"` or `"no-checks"`), or detect cleanly if the PR was already merged manually on GitHub. When the user approves a PR whose checks are red only because of a failure already present on `<primary_branch>`, check the latest `<primary_branch>` run first; if it has since turned green, run `gh pr update-branch <pr-url>` and wait for `gh pr checks <pr-url> --watch` again, so the task's own tests run in CI before merge. Merge on red only when `<primary_branch>` is still red, and say so in the Status Pane and the `Done` summary.

If the task commit changed since verified completion, re-evaluate the Review Gate (and re-run peer review if required) and obtain fresh user `approve` if required before integrating.
- After CI turns green and before the Approval Gate, the Runner checks `gh pr view <pr-url> --json mergeStateStatus`, polling a transient `UNKNOWN` (GitHub recomputes the merge state after the base advances) and halting without approval if it stays unknown; on `DIRTY` it records the conflict in `run.json`, sends the `pr-conflict.md` fix request to the Worker, and exits 1 instead of asking for `approve`, so a primary-branch conflict is surfaced before the owner approves, not during finish.

## Close or archive an already satisfied task

For a verified Worker `noop`, open the durable `noop-report.md` linked in the Status Pane and independently confirm how the cited evidence satisfies the current card on the destination branch. In PR delivery mode, check the current `origin/<primary_branch>`. If the evidence is insufficient or behavior changed, explain the gap and resume implementation from an appropriate base. With sufficient evidence, offer `close <task-id>` (mark Done) or `archive <task-id>` (mark Done and move off the board), including cleanup of the task's worktree. Keep the task In Progress and advance independent work while awaiting the user's decision.

After the user chooses one of those actions:

1. Read `backlog instructions task-finalization`. Confirm the recorded worktree still belongs to the task, is clean, and has HEAD at the verified dispatch base. Confirm the task branch points to that base and is already in the destination history. If a check fails, keep the worktree and report the discrepancy. In PR mode, sync the primary checkout with `sync_pr.py` if needed so its HEAD also contains the base before cleanup.
2. Retain the durable report and archive any referenced worktree artifacts before cleanup. On the primary branch, with a clean index and card, use `backlog task edit <task-id> -s Done` with `--check-ac` for the confirmed criteria and a `--final-summary` describing the existing implementation and its evidence. For `archive`, follow with `backlog task archive <task-id>`. Commit only the tracker change. For an archive, include removal of the original card and addition of the archived card. Record the tracker commit as `done_commit_sha` and advance the session base in local mode. In PR mode the tracker commit stays local unless separately authorized for publication.
3. Record `phase=noop_closed` with notes describing the tracker outcome and pending cleanup. Use the [backend-specific cleanup commands](#automatic-post-merge-cleanup) for the already integrated base, keeping the worktree if the user asked to retain it. On success, record `cleanup=complete` and include cleanup in the notes. If cleanup fails, keep the closure outcome and record the failed step for retry.

This path uses the existing implementation on the destination branch and only commits tracker changes. The Status Pane retains the evidence link after cleanup.

## Merge and verify sequentially

### Path A: `local` delivery mode

1. Verify the primary checkout has no merge in progress, a clean Git index, and no local edits overlapping incoming files. Distinguish ordinary uncommitted `Backlog.md` metadata changes from code changes under test, keeping pre-existing edits outside the merge.
2. Prepare the merge using the repository's merge convention (for standard merges: `git merge --no-ff --no-commit <approved-sha>`) and run the relevant combined verification checks **before** committing.
3. **Failure handling:** If merging introduces conflicts, overlaps uncommitted primary edits, or fails combined verification checks, run `git merge --abort`, preserve the task worktree and pre-existing primary edits, open the task's **Summary Pane** (`summary-<task-id>`) if not already open, update `status.md` (`needs attention`) and redraw the Runner's **Status Pane**, and do not mark `Done`. Routine merge conflicts may be reconciled inside the task worktree followed by a fresh review pass (or fresh diff/verification check when `--no-review` or when the reconciled diff still satisfies trivial-skip rules); non-trivial conflicts or combined-test failures escalate to the user.
4. Commit the merge and verify `<approved-sha>` is incorporated (`git merge-base --is-ancestor <approved-sha> HEAD`).

### Path B: `pr` delivery mode (GitHub Pull Request + CI gate)

1. Verify the primary checkout has no merge in progress, a clean Git index, and no uncommitted local edits overlapping `<primary_branch>`.
2. Unless `state == "MERGED"` already (merged manually by the user on GitHub), merge the PR via `gh pr merge <pr-url> --merge`, then delete the remote branch with `git -C "<primary_checkout>" push origin --delete <task_branch>`. Leave `--delete-branch` off: run beside a linked worktree, it also tries to remove that worktree and the local branch, which fails midway on Windows long paths (Unity `Library/`, `node_modules/`) and strands a half-deleted folder; the worktree and local branch go in **Automatic post-merge cleanup** instead. If GitHub reports a merge conflict or branch-protection block:
   - For routine merge conflicts with `origin/<primary_branch>`, instruct the Worker to update `<task_branch>` cleanly from `origin/<primary_branch>`, re-verify locally, push, re-check CI (and pass a delta review when non-trivial), staying within the 5-round cap.
   - Otherwise leave the PR and worktree open, update `status.md` (`needs attention`), open/update `summary-<task-id>`, and escalate to the user.
3. Run `python "<skill-dir>/scripts/sync_pr.py" "<primary_checkout>" "<primary_branch>"`. The command fetches the remote branch and fast-forwards when possible. If local commits need replaying, it checks that each is a single-parent commit changing only tracked files under `backlog/` (task cards, the archive, and other Backlog.md files such as `backlog/config.yml`), then rebases them onto the fetched tip. Rebasing requires a clean tracked checkout. If sync fails, keep the task `In Progress`, report the failure as `needs attention`, and resume sync once the primary checkout is ready. After sync succeeds, verify `<approved-sha>` is an ancestor of `HEAD` (`git merge-base --is-ancestor <approved-sha> HEAD`).

## Update Backlog.md to Done and advance `base_sha`

After the code merge commit (or PR merge and primary checkout sync) succeeds:
- Use the `backlog` CLI in the primary checkout to check off acceptance criteria with evidence, write the final summary (including PR URL in `pr` mode), and move the task to `Done`.
- Commit **only** the updated task card file (`git commit --only -m "<task-id>: Done" -- "<card-path>"`) so unrelated files stay untouched and the primary checkout remains clean.
- In `pr` mode, push `<primary_branch>` (`git -C "<primary_checkout>" push origin "<primary_branch>"`) so downstream task worktrees fork from an up-to-date `origin/<primary_branch>`.
- Advance `base_sha` in `<git-common-dir>/implement-tasks/session.json` to the new primary `HEAD` (or `origin/<primary_branch>` in `pr` mode), record `merge_sha` and `done_commit_sha` in `run.json`, and immediately reassess any deferred tasks that were waiting on shared-file conflicts.
- In `local` mode, run `git push` only with separate explicit user authorization.

## Automatic post-merge cleanup

Once a task is merged and verified (either via risk-gated auto-merge or after user `approve`), automatically clean up all runtime resources for the merged task unless the user explicitly asked to keep the task's workspace/worktree open:

1. Confirm the task worktree is clean (`git -C "<worktree_path>" status --porcelain` is empty), archived evidence exists in `<git-common-dir>/implement-tasks/<task-id>/`, and the verified target commit (`reviewed_sha` when reviewed, or `submitted_sha` when `review_skipped == true`) is an ancestor of `HEAD` in the primary checkout. Never clean up unmerged or dirty worktrees without explicit user confirmation.
2. **Herdr GUI (`backend == "gui"`):**
   - Terminate and remove the task's recorded non-null terminals if still present (`hc kill <t>` then `hc rm <t>` for `worker_terminal_id`, `review_terminal_id`, `summary_terminal_id`, skipping `null` entries and ignoring `not_found`).
   - Close the task's Herdr space (`herdr-app do space.close '{"id":"<space_id>","confirmed":true}'`); a `no space` answer counts as already closed and is not a cleanup problem.
   - Remove the linked Git worktree (`git -C "<primary_checkout>" worktree remove "<worktree_path>"`).
   - Delete the merged local task branch safely (`git -C "<primary_checkout>" branch -d "<task_branch>"`, never `-D`; in `pr` mode, `--delete-branch` already handles the remote branch).
3. **Herdr TUI (`backend == "tui"`):**
   - Verify `workspace_id` against `herdr worktree list --cwd "<primary_checkout>"`.
   - Remove the workspace and worktree via `herdr worktree remove --workspace "<workspace_id>"`.
   - Delete the merged local task branch safely (`git -C "<primary_checkout>" branch -d "<task_branch>"`, never `-D`).
4. Never use `--force` on `git worktree remove` or `-D` on `git branch`. If any cleanup step fails, preserve the checkout and report its exact state. On Windows, a `Filename too long` failure means `core.longpaths` is off: report it and ask the user to run `git config --global core.longpaths true` rather than changing their config yourself.
5. **Verify the checkout directory is gone.** `git worktree remove` can unregister the worktree yet leave files behind while a process still uses the directory: a Unity Editor or import worker with `-projectpath <worktree_path>` holds locks and recreates `Library/`, `Logs/`, `UserSettings/`, `*.sln`, and a server started from inside the worktree (such as `adb`) keeps it as its working directory. Closing the Herdr space does not stop them. After removal, if `<worktree_path>` still exists: stop only the Unity processes whose command line contains `<worktree_path>`, delete the leftover directory (it is no longer a registered worktree and holds only ignored files), and report it in the cleanup status. If it still cannot be deleted, report every process that holds it (by command line, executable, working directory, or open handle; on Windows Sysinternals `handle` finds directory handles) rather than ignoring it.
6. Refresh `<git-common-dir>/implement-tasks/status.md` and redraw the Runner's **Status Pane** with the per-task outcome, PR link (in `pr` mode), destination merge commit SHA, card `Done` commit SHA, verification results, cleanup status, and clickable links to the durable `summary.md` and archived artifacts.
