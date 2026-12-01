# Multi-Harness Routing, Permissions, and Guardrails

## Supported harnesses and launch matrix

The full launch matrix (per-harness auto-approve/full-permission flags, model and reasoning-effort flags, live catalog checks, and runtime/Herdr notes) plus the Windows PowerShell / `.ps1` shim launch wrappers live in [launch-matrix.md](launch-matrix.md). Read only the row for the harness you are launching; the rest of this file covers routing and selection and is not needed to build a launch argv. Never hardcode stale model names in prompts or scripts — inspect live model catalogs or project-documented model tables at run time and only interpolate validated values into launch commands.

## Structured project routing

From the primary checkout, run `python "<implement-tasks skill directory>/scripts/routing.py" rules` once before selecting new work. The command reads `.agents/implement-tasks-routing.json`. JSON `null` selects the existing [prose workflow](#harness-pool-complexity-routing-and-subscription-limits). If Python is unavailable and the file is absent, use the prose workflow directly. Report malformed or unreadable settings and keep new work queued until they can be read.

Compare the task's title, description, and acceptance criteria with each rule's `description`. The description is the only matching criterion, so a project replaces the editor's sample descriptions with its own task kinds. Pass the matching 1-based positions to `python "<implement-tasks skill directory>/scripts/routing.py" select --role worker --matches <positions>`. For the Reviewer use `--role reviewer` and the same matching positions. Leave `--matches` empty when no descriptions apply. When several rules match, the first one wins, so narrower rules sit above broader ones. The command applies role eligibility within that rule. Use `assignment` when `status` is `selected`. Every decision that names a rule also carries that rule's `review_depth` (`none`, `light`, `standard`, or `deep`; `standard` when the rule omits it); the Runner passes the Reviewer decision's value to the Reviewer as `$review_depth`. `none` is absolute: no Reviewer is selected (`--role reviewer` returns `status: skipped`, and the rule needs no reviewer-capable Candidate), the task takes the skip-review path, and the Approval Gate and `--handle` apply unchanged. When `status` is `queued`, display its `reason` in the Status Pane and leave the task queued. If Worker work already exists, keep its worktree and evidence and defer review until an eligible assignment exists.

Treat the assignment's `harness`, `model`, and `effort` as data and pass them as separate launch arguments using the [launch matrix](launch-matrix.md). A saved custom model ID is a valid explicit choice. A pool entry's `efforts` list, when present, comes from the live catalog and names the efforts that model accepts. When `model` is JSON `null`, omit the model flag and record the Harness default. For `default` effort, omit the effort flag. If the Harness cannot apply an explicit model through a supported launch or interactive selection, explain the reason and retain the queue entry. Use the actual assignment in the role's `*_harness`, `*_model`, and `*_effort` fields in the Run Record. For a Harness that only supports its default effort, record `default`.

A Worker candidate's optional `escalate_to` names a higher effort for a retry. When the Review Loop opens Correction Round 2, switch the Worker to that effort: send the Harness's in-session effort command when it has one (such as `kimi` `/effort <level>`), otherwise respawn the Worker in the same worktree as for a quota failover. Update `worker_effort` in the Run Record. Reviewers keep their effort.

Apply `launch_notes.project` and `launch_notes.harnesses[assignment.harness]` when present. They describe project launch conventions, such as the PowerShell profile or a custom endpoint. Keep the selected assignment and mandatory prompt guardrails in force.

### Runtime restrictions and capacity

Ordinary `select` calls need no `--runtime`: active counts come from the Run Records. Pass `--runtime` and send a JSON object on stdin only to restrict the invocation, supply `capacity`, `quota_remaining` or `available`, correct an observed `active` count, or give a Reviewer selection its `worker` independence metadata. Map an explicit launch restriction such as `codex only` to `allowed_harnesses`. Use `allowed_models` for a restriction on specific Harness/model pairs. Store restrictions in the invocation or Session Record for its lifetime, including retries. A new invocation reads the full project configuration with only its own restrictions.

```json
{
  "allowed_harnesses": ["codex"],
  "harnesses": {"codex": {"active": 1, "capacity": 2}},
  "models": [{"harness": "codex", "model": "custom-id", "active": 1, "quota_remaining": 1}]
}
```

Read active assignments from Run Records and confirm their terminal state in the Orchestration Backend. Count reserved or starting assignments and live work across roles. Include `capacity`, `quota_remaining`, and `available` when known from local usage clues, enabled Harnesses, launch capabilities, or user limits. An observed throttle sets `quota_remaining` to `0` for the affected Harness or model for the remainder of the invocation. Missing limits leave capacity or quota unknown. `select` also reads the active counts itself from the Run Records (worker in any active phase, reviewer while `review_starting`/`reviewing`); a `--runtime` entry overrides the observed count for the same Harness or model, so supply `active` only to correct it. Do not supply Assignment counts: `select` reads them itself. `allowed_models` takes a list of `{ "harness": ..., "model": ... }` pairs, using JSON `null` for a Harness default.

#### Selection order and Assignment history

`select` ranks the eligible, active, available, in-quota, under-capacity candidates of the first matching rule and takes the lowest by this tuple:

1. Reviewer independence rank (Reviewer role only, see [Reviewer selection](#reviewer-selection)).
2. Active load (Harness, then model).
3. Known remaining quota, larger first; known ranks ahead of unknown.
4. Assignments in the history window: fewest for the Harness, then fewest for the Harness+model.
5. Least recently assigned Harness+model first.
6. List order.

The history is every Assignment stamped within the last 7 days in `<git-common-dir>/implement-tasks/*/run.json`. `select` reads those files directly, so a series of one-task invocations rotates instead of always choosing the first candidate. Both roles and all Routing Rules count, and each Assignment counts once regardless of model or effort. A Run Record without `worker_assigned_at` / `reviewer_assigned_at` is ignored. `run_state.py set` stamps that UTC time whenever the role's harness or model changes, and a quota failover overwrites the previous stamp. Only this repository's records are visible, so usage by other repositories on the same subscription is not counted.

Resolve and reserve assignments one at a time in the Runner. Persist the assignment and `phase=starting` in the Run Record before spawning, and count that reservation in the next selection. Advance the record when launch succeeds, or release the reservation on failure. For a structured assignment failure or quota failover, refresh runtime data and select again from the same first matching rule. Keep the task queued with the reported reason if no candidate remains. For an in-flight task, retain its branch, worktree, evidence, and review round.

When reserving the first structured Worker assignment, include the selector's `rule` as `routing_rule` and a one-sentence `routing_reason` based on the task scope or risk in the same `run_state.py set` call. Keep both fields through retries and candidate changes.

### Reviewer selection

For structured routing, give `select --role reviewer` the same matching rule positions and runtime restrictions. Include `worker` in the runtime object with the actual `harness`, `model`, and `family` from the Run Record, using JSON `null` for an unresolved Harness default or unknown family. New Reviewers always start in a fresh terminal and session, including fallback Reviewers using the same Harness or model as the Worker.

When the saved preference is enabled, selection ranks a different Harness and known family first, then a different known family. When either family is unknown, a different Harness ranks ahead of the final fallback to any available independent Reviewer. Role, restrictions, availability, and quota always apply. Use the same capacity selection as for Workers within each preference level. Record the actual chosen Harness, model, effort, and known family in the Run Record.

## Harness pool, complexity routing, and subscription limits

1. **Determine the allowed harness pool:** Read any harness preferences, role assignments (for example, `worker=codex, reviewer=claude`), model mappings, or subscription/quota priorities from the launch prompt, `<repo-root>/.agents/implement-tasks-auto-merge.md` (`## Harness Pool & Routing`), `AGENTS.md`, or `CLAUDE.md`. If none are specified, default the pool to the Runner's own active harness so unauthenticated or unconfigured CLIs are never launched blindly.
2. **Select model and effort by complexity — never inherit the Runner's model:**
   - **Mechanical** (boilerplate, renames, small localized edits, docs/config): fast/economical model at `low` reasoning effort.
   - **Typical** (standard features, bug fixes, tests, single-module refactors): fast general-purpose model at `medium` reasoning effort.
   - **High-risk / architectural** (ambiguous requirements, concurrency, data migrations, security/auth, cross-cutting refactors): strongest available model at `high` reasoning effort.
   Assess Worker and Reviewer risk independently (when a Reviewer is launched) and record the chosen harness, model, and effort in the Run Record and `summary.md`.
3. **Balance and respect subscription limits:**
   - Check available local usage clues when supported (for example `opencode stats --days 0 --models`) alongside explicit budget hints from the user (for example, conserving a primary subscription for high-risk tasks or reviews).
   - Spread concurrent work across enabled harnesses in the pool when multiple subscriptions are available instead of exhausting a single provider unnecessarily.
4. **Reactive failover on rate limits or quota exhaustion:**
   - If `hc read` / `herdr agent read` reveals a rate-limit, usage-cap, or exhausted-subscription error on a Worker or Reviewer, mark that `(harness, model-tier)` throttled for the remainder of the run.
   - Route new dispatches to another enabled harness/tier in the pool.
   - If an in-flight Worker or Reviewer stalls on quota exhaustion, respawn that role in the same task worktree using an alternative harness/model from the pool, passing the existing branch, current `HEAD`, and `<worktree>/.implement-tasks/<task-id>/review-state.json` so completed work and round counts are preserved. Report to the user if no alternative harness remains.

## Mandatory prompt guardrails

Because Workers and Reviewers are launched with auto-approve and maximum permissions (no interactive approval prompts or OS sandbox), **every** Worker and Reviewer prompt carries non-negotiable guardrails: worktree boundary, Git safety (push only after `SHIP_PR`), Herdr boundary, host safety, and the unsent-input check for peer messages. Their single source is [`templates/guardrails.md`](../templates/guardrails.md); `scripts/render_prompt.py` inserts it into every rendered Worker and Reviewer prompt. Edit the guardrails there, never in a prompt.
