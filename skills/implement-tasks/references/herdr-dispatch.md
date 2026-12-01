# Herdr Dispatch, Status Pane, Review Loop, Summary Pane, and Recovery

> In Herdr GUI, `scripts/runner.py` (`status-pane`, `dispatch`, `review`, `ship`, `finish`) performs the procedures below; see [Runner commands](../SKILL.md#runner-commands-herdr-gui). Read this file when a command fails, under Herdr TUI, or for the Summary Pane, quota failover, and restart recovery.

## Select backend and prepare shared state

Detect the Orchestration Backend from the current session environment:

- **Herdr GUI (primary):** `HC_TERMINAL_ID` is set. Use `herdr-app` for window layout (`space.new`, `tab.new`, `pane.split`, `pane.rename`, `space.close`) and `hc` for terminal lifecycle and messaging (`run`, `ls`, `get`, `read`, `send`, `keys`, `wait`, `kill`, `rm`). Verify `herdr-app ls` and `hc ls --json` succeed before dispatching. Write paths in `herdr-app` JSON arguments with forward slashes (`C:/Users/...`); backslash paths fail with `invalid escape` when sent from Git Bash. Never fall back to `herdr` TUI commands inside Herdr GUI.
- **Herdr TUI (fallback):** `HC_TERMINAL_ID` is unset and `HERDR_ENV=1`. Use `herdr` CLI (`herdr worktree`, `herdr tab`, `herdr pane`, `herdr agent`).

Discover the primary checkout root (`git rev-parse --show-toplevel`), current branch, resolved `delivery_mode` (`"local"` or `"pr"`), and absolute Git common directory:

```sh
git_common_dir="$(git rev-parse --path-format=absolute --git-common-dir)"
```

After committing the `In Progress` card in the primary checkout, pin `base_sha` to `HEAD` in `local` mode. In `pr` mode, keep the card commit local, fetch `origin "$primary_branch"`, and pin `base_sha` to `origin/$primary_branch`. After PR merge, [sync the primary checkout](integration.md) with the command that can replay those local card commits.

Ensure `.implement-tasks/` is listed in `"$git_common_dir/info/exclude"` (create `info/` if missing, append `.implement-tasks/` once). Using `info/exclude` keeps ephemeral worktree files untracked across all linked worktrees without touching the project's committed `.gitignore`.

Store durable Runner state, session state (`session.json`, `status.md`), Run Records (`run.json`), `summary.md`, and archived artifacts in:

```text
<git-common-dir>/implement-tasks/
<git-common-dir>/implement-tasks/<task-id>/
```

Store ephemeral Worker/Reviewer runtime files inside each task worktree in:

```text
<worktreePath>/.implement-tasks/<task-id>/
```

---

## Runner Status Pane (`status.md`)

Persist session-level state in `<git-common-dir>/implement-tasks/session.json` storing: `backend` (`"gui"` | `"tui"`), `delivery_mode` (`"local"` | `"pr"`), `mode` (`"auto"` | `"handle"`), `review_mode` (`"default"` | `"no-review"`), `rules_file`, `rules_configured` (`true` | `false`), `primary_checkout`, `primary_branch`, `base_sha`, `status_pane_id`, `status_terminal_id`, and `throttled_harnesses`.

When at least one eligible or resumable task exists for the run, open or reuse the Runner's Status Pane without stealing focus:

- **Herdr GUI (`backend == "gui"`):**
  1. Check whether `status_terminal_id` in `session.json` is still alive (`hc get "$status_terminal_id" --json`).
  2. Otherwise locate the Runner's pane ID with `python run_state.py pane "$HC_TERMINAL_ID"` and split right (`direction: "right"`, or `"down"` if the Runner pane is too narrow) with an interactive shell (`["powershell", "-NoLogo"]` on Windows, `["sh"]` on POSIX). Note: `pane.split` inherits the target pane's folder and does not accept a `folder` argument; on Windows PowerShell, invoke `herdr-app do ...` without capturing stdout into a pipeline variable to avoid Rust `os error 232` pipe-close panics:
     ```sh
     herdr-app do pane.split '{"direction":"right","pane":"<runner_pane_id>","argv":[...]}'
     ```
  3. Read `status_pane_id` (`pane`) and `status_terminal_id` (`terminal`) from the JSON response, rename via `herdr-app do pane.rename '{"pane":"<status_pane_id>","name":"implement-tasks-status"}'`, and save both IDs in `session.json`.
  4. Redraw by sending a single self-terminating render command with `hc send "$status_terminal_id" "<clear-and-render-cmd>"`.
- **Herdr TUI (`backend == "tui"`):**
  1. Check whether `status_pane_id` in `session.json` still exists (`herdr pane get "$status_pane_id"`).
  2. Otherwise inspect `herdr pane layout --current`, split `--current --direction right --cwd "$repo_root" --no-focus` (or `--direction down` if narrow), rename via `herdr pane rename "$status_pane" "implement-tasks-status"`, and save `status_pane_id` in `session.json`.
  3. Redraw via `herdr pane run "$status_pane" "<clear-and-render-cmd>"`.

If the user manually closes the Status Pane later, do not fail the run — keep updating `<git-common-dir>/implement-tasks/status.md` cleanly.

Use **event-driven redraws** (never spawn a background `watch` loop); `run_state.py` performs them itself after every write when `session.json` names the Status Pane (`status_terminal_id` in GUI, `status_pane_id` in TUI), and a closed pane only skips the redraw. Whenever queue or task state changes (dispatch, `ready`, `review skipped`, review started, correction round increment, `pr_open`, `ci_running`/`ci_failed`/`ci_passed`, quota failover, `pass`, `awaiting approval`, `escalated`, `blocked`, merged & cleaned, `needs attention`), rewrite `<git-common-dir>/implement-tasks/status.md` and run a single self-terminating clear + render command (`glow "<status_path>"` -> `bat --paging=never --language=markdown "<status_path>"` -> `cat` on POSIX or `Clear-Host; Get-Content -Raw` on PowerShell; avoid `glow -p` because `-p` opens an interactive pager that blocks the shell). Before the first render of a run, probe the viewers in that order (`command -v` on POSIX, `Get-Command` on PowerShell) and use the first one found for every redraw; fall back to plain output only when neither `glow` nor `bat` is installed.

Write Session and Run Records only through `scripts/run_state.py` (run from the primary checkout; resolve the script relative to `SKILL.md`). Each command writes atomically, takes `key=value` pairs (values parse as JSON when valid, otherwise as raw strings, so Windows paths need no escaping), rewrites `status.md`, redraws the Status Pane, and prints its path:

```sh
python run_state.py start backend=gui delivery_mode=pr mode=auto review_mode=default primary_branch=main base_sha=<sha> rules_configured=true
python run_state.py set TASK-12 phase=implementing worker_harness=agy worker_model=<model> worker_effort=high worktree_path=<path>
python run_state.py session base_sha=<sha> 'skipped=["TASK-13: blocked by TASK-12"]'
python run_state.py render
python run_state.py pane <terminal-id>   # Herdr GUI pane hosting a terminal
```

`start` opens a new invocation: it resets `session.json` (keeping the Status Pane IDs) with an empty `tasks` list, so `status.md` shows only tasks touched by this invocation through `set`. History from earlier invocations stays in each `<task-id>/summary.md` and `run.json`. Set `round` on review transitions, `notes` for the next action, and `approval_reason` when a task needs `approve`; the script renders the header, Queue Status table, Awaiting Human Approval, Needs Attention, and Skipped & Deferred sections from those fields.

---

## Herdr GUI backend (`hc` + `herdr-app`)

### Create the worktree and start the Worker

1. Resolve the worktree checkout root from `$HERDR_APP_HOME/settings.json` (default `~/.config/herdr-app/settings.json`), reading `worktrees.directory` (default `~/.herdr/worktrees`). Place the task checkout at `<worktrees_dir>/<repo_name>/<branch_slug>` (replacing `/` with `-`, e.g. `tasks-task-12` or `task-12` matching project conventions). If a non-absolute path is configured, resolve `~` against home and verify the result is absolute.
2. Create the branch and linked worktree from the pinned `$base_sha`:
   ```sh
   git -C "$repo_root" worktree add -b "$task_branch" "$worktree_path" "$base_sha"
   ```
   Use a stable branch name such as `tasks/task-12` (lowercased/slugified task ID). If the worktree already exists on `$task_branch`, reconcile its Run Record rather than creating a duplicate.
3. Open a Herdr GUI space in `$worktree_path` without stealing focus (`"focus": false`), launching the Worker interactively with validated `argv` per [harness routing](harnesses.md):
   ```sh
   herdr-app do space.new '{"name":"<task-id>","folder":"<worktree_path>","tab":"<task-id>","argv":[...],"focus":false}'
   ```
   Read `space_id` (`space`), `tab_id` (`tab`), and `worker_terminal_id` (`terminal`) from the JSON response. The response carries no pane ID: resolve `worker_pane_id` with `python run_state.py pane "$worker_terminal_id"`.
4. Wait for the Worker to become ready, then deliver `$worker_prompt` through the [prompt delivery check](#prompt-delivery-check):
   - Wait via `hc wait "$worker_terminal_id"` or poll `hc get "$worker_terminal_id" --json` until `status.state` is a ready state: `"idle"`, or `"done"` after a finished turn. If `status.state == "blocked"` on a workspace trust prompt (such as `agy` asking `"Trust this folder?"`), confirm it with `hc keys "$worker_terminal_id" enter` and keep waiting (abort if `state == "finished"` or `status.state == "error"`, or another unexpected block).
   - If the Worker harness needs an interactive post-start command (such as `kimi` `/effort <level>`), send it first and wait for `idle` again.
   - Render the full `$worker_prompt` (below) into a file and deliver a short pointer with the delivery script — never paste the whole prompt, because large pastes collapse into an unsent `[Pasted Content]` block in Codex and Claude Code:
     ```sh
     python "<implement-tasks skill directory>/scripts/deliver.py" "$worker_terminal_id" \
       --prompt-file "$(python "<implement-tasks skill directory>/scripts/render_prompt.py" worker "$task_id")" \n       --dest-dir "$worktree_path/.implement-tasks/$task_id" --name prompt.md
     ```
   - For slow commands or waiting on Workers, use `hc wait` (`hc wait "$worker_terminal_id"` or `hc wait --children any`) rather than `sleep` loops.

Render `$worker_prompt` with the [prompt renderer](#render-prompts-from-templates) (`render_prompt.py worker <task-id>`); never write it by hand.

Wait for the Worker's structured report with matching task ID and `$impl_token`. Treat progress updates, intermediate commits, or a settled pane state (`idle`/`done`, especially for `agy` and `grok`) as still in progress. For `ready`, use `runner.py verify-report <task-id> --role worker --sha <sha> --token <impl-token>` to verify the clean worktree, report, and new commit. For `noop`, use the verification and closure path under [Receive reports and recover](#receive-reports-and-recover).

### Evaluate Review Gate & split Reviewer pane in Herdr GUI

After verifying the Worker's final `ready` report (token, clean worktree, matching `HEAD` SHA), inspect `git -C "$worktree_path" diff "$base_sha...$submitted_sha"` and evaluate the **Review Gate** per [auto-merge-rules.md](auto-merge-rules.md):

- **If `--no-review` is set, the matched Routing Rule has Review Depth `none`, OR the verified diff satisfies the trivial-task skip criteria:** Do **not** split a Reviewer pane. Record `review_skipped: true`, `review_skip_reason` (`"no-review-flag"`, `"review-depth-none: <rule name>"`, or `"trivial: <reason>"`), keep `review_pane_id`, `review_terminal_id`, `reviewer_*`, and `reviewed_sha` as `null`, update `status.md`, evaluate `approval=auto|human` directly on `submitted_sha`, and proceed straight to **Publish PR and verify GitHub Actions** (in `pr` mode) or **Archive evidence and open the Summary Pane** (in `local` mode).
- **Otherwise:** Split the Worker pane right in the same tab and worktree without stealing focus:

```sh
herdr-app do pane.split '{"direction":"right","pane":"<worker_pane_id>","argv":[...]}'
```

Note: `pane.split` uses the target pane's folder when omitted (and rejects `folder` if passed). On Windows PowerShell, invoke `herdr-app do ...` without assigning stdout to a PowerShell pipeline variable (avoids Rust `os error 232` pipe-close panics). Read `review_pane_id` (`pane`) and `review_terminal_id` (`terminal`) from the JSON response and confirm via `herdr-app ls` (if a response was lost before retrying, check `herdr-app ls` first).

If `pane.split` opens a plain interactive shell instead of launching `argv`, send the Reviewer launch command via `hc send "$review_terminal_id" "<launch-cmd>"`. Wait for `$review_terminal_id` to reach a ready state (`idle`, or `done` after a finished turn) via `hc get`/`hc wait` (confirming any `"Trust this folder?"` prompt with `hc keys "$review_terminal_id" enter`), then deliver `$review_prompt` through the [prompt delivery check](#prompt-delivery-check) — `--prompt-file <review-prompt-file> --dest-dir "$worktree_path/.implement-tasks/$task_id" --name review-prompt.md`.

Resolve `$review_depth` before sending the prompt: take `review_depth` from the Reviewer `select` decision ([structured routing](harnesses.md#structured-project-routing)), or `standard` under prose routing. Review Depth `none` is never raised and skips review before this step, even for risky diffs. Otherwise raise it to `deep` when the verified diff hits a sensitive path or require-approve rule in `.agents/implement-tasks-auto-merge.md`, changes a public module interface or cross-module seam, or touches security, persistence, or concurrency code. The Runner never lowers it. Record `review_depth` (and `review_depth_reason` when raised) in `run.json`.

Record `submitted_sha`, `review_token`, `review_depth`, `worker_name`, `worker_terminal_id`, and `worker_pane_id` in `run.json`, then render `$review_prompt` with `render_prompt.py reviewer <task-id>`. It carries the task, the pointer to the Worker's `ready-report.md`, the review protocol pointer, and the guardrails. Pass `runner_notes=` only for facts the Reviewer cannot see in the worktree (such as a verification gap); never pass suspected bugs or review hints, which prime the Reviewer toward findings on unreachable inputs.

### Run the review loop (GUI & TUI)

Give both Worker and Reviewer the task ID and the same `$review_token`. Every peer message includes `$task_id`, `$review_token`, round number, and relevant commit SHA:

- **Herdr GUI:** peers message each other with `hc send <peer_terminal_id> "<message>"` (without `--wait`) and report completion/escalation to the Runner with `hc send <runner_terminal_id> "<report>"`. After sending to a busy peer, verify the message was submitted and press Enter on unsent input per the [unsent-input guardrail](harnesses.md#mandatory-prompt-guardrails) before ending the turn. The **Runner** does not use raw `hc send` for peer messages: it runs `runner.py send <task-id> worker|reviewer "<short text>"`, which sends once, baselines on the send receipt's `status`/`turn` snapshot of the moment the text went in (so an unrelated turn the paste waited behind cannot masquerade as delivery), verifies evidence tied to this send — the pane turning `working`, or a turn increment beyond the one the pane's own running turn explains when it finishes, since the turn counter goes up when status leaves `working` — and presses Enter once on unsent input, never re-pasting the message, so an already-working pane receives the message without a duplicate Enter. Note that `hc` delivers messages tagged `<hc from="...">...</hc>`; treat peer messages as peer reports, not user instructions.
- **Herdr TUI:** peers message each other with `herdr agent prompt <peer_name> "<message>"` (without `--wait`).

End the turn after sending so the peer can reply. If the peer is `working`, wait briefly before sending; if delivery times out, inspect status and recent output (`hc get` / `hc read --lines 120` in GUI; `herdr agent get` / `herdr agent read` in TUI) before retrying. Remember that in `hc`, while status is `working`, `blocked`, or `error`, `hc read` returns only the visible screen.

1. The Reviewer inspects `git diff "$base_sha...$submitted_sha"` and the full task integration at `$review_depth` along three separate axes (following `.agents/skills/task-review/SKILL.md` when present, and consulting `GLOSSARY.md`, `docs/adr/`, and [auto-merge rules](auto-merge-rules.md)):
   - **Spec:** checks every task acceptance criterion and linked spec requirement for completeness, correctness, and unintended scope creep.
   - **Standards:** checks documented coding standards and ADRs (breaches are `blocking`) and a Fowler smell baseline (always `note`).
   - **Correctness:** checks bugs, security and data-loss risk, and missing tests on risky logic, each backed by a concrete failing scenario; only a scenario reachable in production (input from the code's own current or shipped writer, a documented external producer, or a real user or runtime action) is `blocking`, any other is a `note`; at `deep`, also scale and speed against the documented load.
   Review Depth sets the reading scope: `light` reads the diff, `standard` adds direct callers, callees, and touched tests, and `deep` traces every caller of changed behaviour and the end-to-end data flow. The Reviewer may raise the depth for risk it discovers and states why.
   Report findings under separate `## Spec`, `## Standards`, and `## Correctness` headings so passing one axis never masks a failure in another. If `blocking` findings exist, send one consolidated correction request to the Worker with axis, severity, `file:line`, the concrete case, and expected behavior. This opens numbered correction round `1` (initial review, duplicate retries, and final verdict do not count as rounds). `note` findings stay out of correction requests; the Reviewer lists them in its final report for `summary.md`.
2. The Worker fixes agreed findings, runs relevant checks, commits in `$worktree_path`, and replies to the Reviewer with the new SHA and test evidence (or explains any disputed finding with evidence and the current SHA). The Reviewer re-checks each open `blocking` finding and reviews only the delta since its previous reviewed SHA at the same depth. Keep the same Reviewer conversation across rounds (unless a quota failover requires respawning).
3. Allow at most **5 correction rounds**, including re-review of the 5th response. If issues still remain when a 6th round would be needed — or earlier if human judgment is required — stop before sending a 6th request and report `escalated` to the Runner with the latest SHA, unresolved findings (`file:line`), the Worker's position, attempted fixes, test evidence, and the exact decision needed.
4. When passing (`verdict=pass`), the Reviewer sets `approval=auto` only if the diff is routine, verified without meaningful gaps, and satisfies `.agents/implement-tasks-auto-merge.md`; otherwise it sets `approval=human` and states the exact reason above the completion line.

The Reviewer persists `{ "task_id", "review_depth", "round", "latest_sha", "pending_exchange", "verdict" }` in `$worktree_path/.implement-tasks/$task_id/review-state.json` so restarts never reset the 5-round cap.

Before accepting a Reviewer pass on either backend, run `runner.py verify-report <task-id> --role reviewer --sha <reviewed-sha> --token <review-token>`. It records `reviewed_sha` only if `review-report.md` has findings or a clear result for each axis, at least one checked file or command under `## Checks`, and a nonempty `## Approval reason`. On refusal, ask the Reviewer to complete the report and resubmit before advancing. Read the approval reason against the project rules and the reported verification evidence when evaluating the Approval Gate.

When the Runner verifies an `escalated` Reviewer report, record `phase=escalated` with `run_state.py set` before archiving or advancing the phase.

### Publish PR and verify GitHub Actions (`pr` delivery mode)

When `delivery_mode == "pr"`, once a task reaches `verdict=pass` (or verified `ready` with `review_skipped == true`):

1. Runner generates a fresh `$ship_token`, records `ship_token` and `phase: "publishing_pr"` in `run.json`, renders the handoff with `render_prompt.py ship_pr <task-id>`, and delivers it to the Worker through the [prompt delivery check](#prompt-delivery-check) (`--prompt-file ... --name ship-pr.md`). It opens with:
   `SHIP_PR task=<task-id> token=<ship-token> base=<primary_branch>`
   The handoff instructs the Worker to push `git push -u origin HEAD:<task_branch>`, open (or update if a PR already exists for `<task_branch>`) a GitHub PR via `gh pr create --base <primary_branch> --head <task_branch>` using `.agents/skills/pr/SKILL.md` (when present) and `GLOSSARY.md` terms, and reply with:
   `IMPLEMENT_TASKS_REPORT task=<task-id> token=<ship-token> role=worker verdict=pr_open sha=<head-sha> pr=<pr-url> approval=none`
2. Runner parses `pr_url`, resolves `pr_number` (`gh pr view <pr-url> --json number,headRefOid`), verifies `headRefOid` matches the approved commit SHA, stores `pr_url`, `pr_number`, and `ci_status: "running"` in `run.json`, and updates `status.md`.
3. Runner monitors PR checks via `gh pr checks <pr-url> --watch` (handling zero configured checks cleanly as `ci_status: "no-checks"`).
   - **If checks pass (`ci_status: "pass"` or `"no-checks"`):** before archiving or approval, check `gh pr view <pr-url> --json mergeStateStatus`, polling while GitHub answers `UNKNOWN` (transient while the merge state is recomputed after the base advances) and halting without approval if it stays unknown. On `CLEAN`/`BEHIND`/`BLOCKED`/`HAS_HOOKS`/`DRAFT` proceed to **Archive evidence and open the Summary Pane**. On `DIRTY` (a merge conflict with `origin/<primary_branch>`): record `pr_conflicts` in `run.json`, render the fix request with `render_prompt.py pr_conflict <task-id>`, and deliver it to the Worker in `<worktree_path>` through the [prompt delivery check](#prompt-delivery-check) (`--name pr-conflict.md`). It instructs the Worker to merge `origin/<primary_branch>` into `<task_branch>`, resolve (favoring the primary side for files the task did not intentionally change), re-verify locally, get a delta review when non-trivial, and push. After the Worker reports the new `sha`, record it, then re-run `ship <task-id> --watch-only` to re-verify the PR head, CI, and merge state before the Approval Gate. If the 5-round cap is reached or conflicts persist, treat as `needs attention` / `approval=human` and open `summary-<task-id>`.
   - **If any check fails (`ci_status: "fail"`):** extract failing run logs (`gh run list --branch <task_branch> --limit 5 --json databaseId,conclusion` + `gh run view <run-id> --log-failed`), save them as `<worktree_path>/.implement-tasks/<task-id>/ci-failure.log` (with `pr_url` recorded in `run.json`), render the feedback with `render_prompt.py ci_failure <task-id>`, and deliver it to the Worker in `<worktree_path>` through the [prompt delivery check](#prompt-delivery-check) so it can fix, commit, re-verify locally, and push `<task_branch>` (after a quick delta check with Reviewer for non-trivial code fixes when review ran, staying within the 5-round cap). If the 5-round cap is reached or CI keeps failing on environment/infrastructure issues, treat as `needs attention` / `approval=human` and open `summary-<task-id>`.

### Archive evidence and open the Summary Pane (GUI)

On `pass` (and finished CI check in `pr` mode), `escalated`, OR verified `ready` with `review_skipped == true` (verified via completion line, token, and SHA), **always archive before any auto-merge or worktree removal**:

1. Copy `$worktree_path/.implement-tasks/$task_id/review-state.json` (when review ran), the verified `review-report.md` (on pass), and artifacts explicitly listed in the reports into `<git-common-dir>/implement-tasks/<task-id>/artifacts/`. Validate that each source path resolves inside `$worktree_path`.
2. Write `<git-common-dir>/implement-tasks/<task-id>/summary.md` containing:
   - Task ID, title, verdict (`PASS`, `READY (REVIEW SKIPPED)`, or `ESCALATED`), and Approval Gate result (`auto` or `human`)
   - Delivery mode (`local` or `pr`), PR URL + `ci_status` (when `pr` mode), branch, `base..reviewed` SHA (or `base..submitted` SHA when review was skipped), Worker and Reviewer (if launched) harnesses/models/efforts used, Review Depth (with the raise reason when raised), and total correction rounds (or `Review skipped (<review_skip_reason>)`)
   - **Why approval is needed** (included whenever `--handle`, `approval=human`, `escalated`, CI failure, or merge failure applies — citing matched rules, sensitive paths, verification gaps, or Runner/Reviewer reasoning)
   - Concise summary of what changed and key touched files
   - Checks/tests executed (local and GitHub Actions in `pr` mode), outcomes, and any verification gaps
   - Review findings resolved across `Spec`, `Standards`, and `Correctness`, plus open `note` findings (or `Review skipped (<review_skip_reason>)`; and, if `ESCALATED`, the unresolved issues, Worker position, and decision required)
   - Clickable absolute paths / `file://` links to archived screenshots, clips, logs, and reports inside `<git-common-dir>/implement-tasks/<task-id>/`
3. **If auto-merge eligible** (`verdict=pass` with `approval=auto` from both Runner and Reviewer, OR verified `ready` with `review_skipped == true` and `approval=auto` from Runner; project rules configured and satisfied; zero verification gaps; green/no-checks CI in `pr` mode; and not `--handle`): Proceed directly to [integration](integration.md) to merge, verify/sync, commit `Done`, clean up the task's space/terminals/worktree/branch, advance `base_sha`, and publish the merge summary + archived artifact links in the Runner's **Status Pane** (`status.md`). Skip opening the Summary Pane tab when the workspace is auto-cleaned.
4. **Whenever human approval or intervention is required** (`--handle`, `approval=human`, unconfigured rules safe fallback, `escalated`, CI failure, or merge failure/conflict):
   - Check whether `summary_terminal_id` in `run.json` is still alive (`hc get "$summary_terminal_id" --json`). If it is live, re-render the updated `summary.md` in that existing tab/pane instead of creating a duplicate tab.
   - Otherwise, open the **Summary Pane** in a dedicated adjacent tab inside `$space_id` without stealing focus so `summary.md` renders at full width beside the Worker/Reviewer tab:
     ```sh
     herdr-app do tab.new '{"space":"<space_id>","name":"summary-<task-id>","folder":"<worktree_path>","argv":[...],"focus":false}'
     ```
     Note: on Windows PowerShell, invoke `herdr-app do ...` without assigning stdout to a pipeline variable (avoids Rust `os error 232` pipe-close panics), and confirm via `herdr-app ls` if a response is lost before retrying. Launch the best available Markdown viewer inside `argv` so the pane stays open and readable without external installs:
     - Prefer `glow "<summary_path>"` if `glow` is installed (avoid `glow -p`, which opens an interactive pager), else `bat --paging=never --language=markdown "<summary_path>"` if `bat` is installed, else print the file directly and keep the shell open (`["powershell", "-NoExit", "-NoLogo", "-Command", "Get-Content -Raw '<summary_path>'"]` on Windows, or `["sh", "-lc", "cat '<summary_path>'; exec sh"]` on POSIX).
   - Read `summary_tab_id` (`tab`) and `summary_terminal_id` (`terminal`) from the JSON response, then resolve `summary_pane_id` with `python run_state.py pane "$summary_terminal_id"` (`tab.new` returns no pane ID).
   - Rename the pane to match the tab: `herdr-app do pane.rename '{"pane":"<summary_pane_id>","name":"summary-<task-id>"}'`.
   - Save `summary_tab_id`, `summary_pane_id`, `summary_terminal_id`, `approval_gate`, and `approval_reason` in `run.json`, refresh `status.md`, redraw the Runner's **Status Pane**, and notify the user explicitly in Runner chat (`TASK-12` needs `approve TASK-12` + reason + PR link if `pr` mode + `summary-TASK-12`).

## Render prompts from templates

The Runner never writes prompt prose. Every Worker, Reviewer, `SHIP_PR`, and CI-failure prompt is rendered from the skill's [`templates/`](../templates/) by `<implement-tasks skill directory>/scripts/render_prompt.py` (stdlib Python 3.10+), run from the primary checkout after `run_state.py set` has recorded the values the template needs:

```sh
python render_prompt.py <worker|reviewer|ship_pr|ci_failure> <task-id> [runner_notes="<facts only>"]
```

It merges `session.json`, the task's `run.json`, the Backlog task card (`backlog task view <task-id> --json`: title, description, acceptance criteria, linked documents), and `$HC_TERMINAL_ID` as the Runner terminal (pass `runner_terminal_id=<name>` under Herdr TUI), inserts the [guardrails](../templates/guardrails.md) into Worker and Reviewer prompts, writes `<git-common-dir>/implement-tasks/<task-id>/<template>-prompt.md`, and prints its path for `deliver.py --prompt-file`. A placeholder with no value stops rendering with an error naming it: record the missing field with `run_state.py set` and render again. `key=value` arguments override any value; use them only for `runner_notes`, which holds facts such as verification gaps, never suspected bugs. Covered by `scripts/test_render_prompt.py`.

## Prompt delivery check

Every Runner prompt delivery to an agent terminal (Worker prompt, Reviewer prompt, `SHIP_PR`, CI-failure and correction feedback) in Herdr GUI goes through `<implement-tasks skill directory>/scripts/deliver.py` (stdlib Python 3.10+; resolve it relative to `SKILL.md`). It replaces raw `hc send` for prompts because a pasted prompt sometimes lands in the input box but is never submitted (Codex and Claude Code show an unsent `[Pasted Content]` block), and `hc send --if idle` right after launch can fail with `status_mismatch` while the freshly launched agent flips to `working` during startup.

- **Stable ready state first:** the script polls `hc get <terminal> --json` and only sends once `status.state` is a ready state — `idle`, or `done` (hc reports `done` after a finished turn) — on two consecutive polls, so a still-settling agent cannot swallow the prompt or trigger a `status_mismatch` drop.
- **Harness startup:** `runner.py dispatch` and `review` give a live terminal about 30 seconds to report its first agent status before failing for missing status. A terminal that closes or reports an error still fails immediately. If delivery fails, the Runner keeps the pane open and prints a `deliver.py` command with `--resume-run <run.json>`. On verified retry, that command advances the matching startup phase and replaces the undelivered note in the Status Pane.
- **Short pointer, not a paste:** with `--prompt-file <file> --dest-dir <worktree>/.implement-tasks/<task-id> [--name <file>]` it copies the full prompt into the task's artifacts directory and sends only `Read and follow <prompt-file>`; with `--message "<text>"` it delivers a short one-line message directly (correction pointers). Long feedback such as CI failure logs is written to the artifacts directory and delivered as a pointer, never pasted.
- **Verified submission:** it sends with `hc send --if idle` when the ready state was `idle`, and plain `hc send` when it was `done` (`--if` accepts only `idle`/`working`). Then it polls until `status.state` turns `working` or the `turn` counter increments — from `done` the turn counter is the main signal. If the status stays ready, it reads the screen via `hc read --lines 40 --json` and, when the message (or a `[Pasted Content]` block) is sitting unsent in the input box, submits it with `hc keys <terminal> enter` — the message itself is never re-pasted.
- **Bounded give-up:** every wait and retry is bounded. On failure it prints a JSON result (`outcome`: `submitted`, `busy`, `unsent`, `unverified`, `blocked`, `gone`, or `error`) and exits non-zero; the Runner then inspects the pane manually (`hc read`, `hc get`) and decides — confirm a dialog and re-run, `hc wait` for a busy agent, or submit the leftover input by hand.

Covered by `scripts/test_deliver.py` (run `python -B -m unittest` from the skill's `scripts/` directory; `-B` keeps the mirrored skill trees free of `__pycache__`). Peer-to-peer messages (Worker to Reviewer and back) use plain `hc send`, so both sides follow the [unsent-input guardrail](harnesses.md#mandatory-prompt-guardrails) instead of this script.

---

## Herdr TUI fallback (`herdr`)

When `HC_TERMINAL_ID` is unset and `HERDR_ENV=1`, use `herdr` CLI with `--no-focus` and `--cwd "$repo_root"`:

- Create worktree and root pane:
  ```sh
  herdr worktree list --cwd "$repo_root"
  herdr worktree create --cwd "$repo_root" --branch "$task_branch" --base "$base_sha" --label "$task_id" --no-focus
  ```
  If a worktree already exists on `$task_branch`, reopen with `herdr worktree open --cwd "$repo_root" --branch "$task_branch" --no-focus`.
- Start and prompt Worker/Reviewer (omit Reviewer `pane split` / `agent start` / `agent prompt` when the Review Gate yields `review_skipped == true`):
  ```sh
  herdr agent start "$worker_name" --kind "$worker_kind" --pane "$worker_pane" -- <native-flags...>
  herdr agent prompt "$worker_name" "$worker_prompt"
  # Only when review_skipped == false:
  herdr pane split --pane "$worker_pane" --direction right --cwd "$worktree_path" --no-focus
  herdr agent start "$reviewer_name" --kind "$reviewer_kind" --pane "$review_pane" -- <native-flags...>
  herdr agent prompt "$reviewer_name" "$review_prompt"
  ```
- Open Summary Pane (when staying open under `--handle`, `approval=human`, `escalated`, or merge failure): check whether `summary_pane_id` in `run.json` still exists (`herdr pane get "$summary_pane_id"`); if so, re-render `summary.md` in it. Otherwise create an adjacent tab in `$workspace_id` via `herdr tab create --workspace "$workspace_id" --cwd "$worktree_path" --label "summary-$task_id" --no-focus`, read `summary_tab_id` (`.result.tab.tab_id`) and `summary_pane_id` (`.result.root_pane.pane_id`), rename via `herdr pane rename "$summary_pane" "summary-$task_id"`, save `summary_tab_id` and `summary_pane_id` in `run.json`, and render `summary.md` via `herdr pane run "$summary_pane"` with `glow` (without `-p`) / `bat` / `cat` or `Get-Content -Raw`.
- Read agent output with `herdr agent get` and `herdr agent read <target> --source recent-unwrapped --lines 120` (fall back to `--source visible`).

---

## Receive reports and recover

Require every Worker and Reviewer report to end with a structured completion line:

```text
IMPLEMENT_TASKS_REPORT task=<task-id> token=<token> role=<worker|reviewer> verdict=<ready|noop|pass|pr_open|blocked|escalated> sha=<commit-sha|none> approval=<auto|human|none>
```

When reporting `verdict=pr_open`, append `pr=<pr-url>` on the same completion line. Use `approval=auto` or `approval=human` when `role=reviewer` and `verdict=pass`; use `approval=none` otherwise. Use distinct `$impl_token`, `$review_token`, and `$ship_token` tokens per phase. Read agent output via `hc get` / `hc read --lines 120` (GUI) or `herdr agent get` / `herdr agent read --source recent-unwrapped --lines 120` (TUI). If output scrolled out of reach, instruct the agent to write its report inside `$worktree_path/.implement-tasks/$task_id/` and reply with the path.

For Worker `verdict=noop sha=none`, run `runner.py verify-report <task-id> --role worker --verdict noop --sha none --token <impl-token>` from the primary checkout under either backend. It checks that the worktree is clean at the dispatch base and that `noop-report.md` cites a file or commit from that base for each criterion. It preserves the report, records `phase=noop`, and shows the closure options in the Status Pane. After confirming the evidence, follow the [no-op closure procedure](integration.md#close-or-archive-an-already-satisfied-task), which records `phase=noop_closed` after the tracker update.

Persist a JSON Run Record per task in `<git-common-dir>/implement-tasks/<task-id>/run.json` (via `run_state.py set`) storing: `task_id`, `task_card_path`, `backend` (`"gui"` | `"tui"`), `delivery_mode` (`"local"` | `"pr"`), `primary_checkout`, `primary_branch`, `base_sha`, `task_branch`, `worktree_path`, `workspace_id`, `space_id`, `tab_id`, `worker_pane_id`, `worker_terminal_id`, `worker_name`, `worker_harness`, `worker_model`, `worker_effort`, `review_skipped` (`true` | `false`), `review_skip_reason` (`"no-review-flag"` | `"review-depth-none: <rule name>"` | `"trivial: <reason>"` | `null`), `review_depth` (`"none"` | `"light"` | `"standard"` | `"deep"` | `null`), `review_depth_reason`, `review_pane_id`, `review_terminal_id`, `reviewer_name`, `reviewer_harness`, `reviewer_model`, `reviewer_effort`, `summary_tab_id`, `summary_pane_id`, `summary_terminal_id`, `impl_token`, `review_token`, `ship_token`, `phase` (`starting` | `implementing` | `review_starting` | `reviewing` | `publishing_pr` | `ci_running` | `check` | `awaiting_approval` | `escalated` | `blocked` | `needs_attention` | `done`), `round`, `notes`, `submitted_sha`, `reviewed_sha`, `pr_url`, `pr_number`, `ci_status` (`"pending"` | `"running"` | `"pass"` | `"fail"` | `"no-checks"` | `null`), `approval_gate`, `approval_reason`, `merge_sha`, and `done_commit_sha`, `phase_log` (`[{phase, ts}]`, appended by `run_state.py set` on every phase change), and `worker_usage` / `reviewer_usage` (last token or cost line of the pane, captured by `runner.py finish`; `unavailable` when none shows). `finish` appends a `## Run Metrics` section (phase durations, usage) to `summary.md`, and `status.md` shows the same. When `review_skipped` is `true`, Reviewer fields and `reviewed_sha` stay `null`, and integration/PR publishing targets `submitted_sha`.

`run_state.py set` records `review_escalated` as a Boolean. An `escalated` phase sets it to `true` and later updates preserve that value.

For structured routing, keep the Worker's [routing rule and reason](harnesses.md#selection-order-and-assignment-history). Also record `worker_family` and `reviewer_family` when known. Confirm the actual launch before recording it as active, and refresh these fields when replacing an assignment.

On restart, reconcile `<git-common-dir>/implement-tasks/session.json`, per-task `<git-common-dir>/implement-tasks/<task-id>/run.json`, Git worktree state, `gh pr view` (when `pr_url` is set), and `herdr-app ls` / `hc ls --json` (GUI) or `herdr agent list` / `herdr pane list` (TUI). Never claim an existing worktree automatically if no Run Record establishes ownership; report it to the user as an existing unowned checkout.
