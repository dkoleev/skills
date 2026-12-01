# Harness Launch Matrix

Discover the Runner's own harness with `hc get "$HC_TERMINAL_ID" --json` (Herdr GUI) or `herdr agent get "$HERDR_PANE_ID"` (Herdr TUI), and inspect installed harness CLIs (`codex`, `claude`, `agy`, `kimi`, `opencode`, `crush`, `gemini`, `cursor`, `copilot`, `grok`, `pi`, and others).

- In **Herdr GUI**, launch via `argv` in `herdr-app do space.new` / `pane.split` (see the Windows PowerShell wrapper below when `.ps1` shims or user profile env vars are needed).
- In **Herdr TUI**, pass native CLI flags after `--` in `herdr agent start <name> --kind <kind> --pane <pane-id> -- <args...>`.

| Harness (`--kind`) | Auto-approve / full permissions | Model & reasoning effort flags | Live catalog / stats check | Runtime & Herdr notes |
| :--- | :--- | :--- | :--- | :--- |
| `codex` | `--dangerously-bypass-approvals-and-sandbox` (or `--approve-for-me` if repo uses Codex rules) | `-m <model> -c "model_reasoning_effort=<effort>"` | `codex debug models` (`supported_reasoning_levels` lists each model's efforts) | **Herdr GUI (`hc`) requires `--no-daemon`** or Codex commands run outside `hc`. Windows may require PowerShell / `.ps1` shim launch. |
| `claude` | `--dangerously-skip-permissions` | `--model <model> --effort <low\|medium\|high\|xhigh\|max>` | Built-in aliases (`haiku`, `sonnet`, `opus`, each accepting all five efforts) or custom endpoint IDs; `claude --help` | If the project docs specify a custom endpoint (e.g., z.ai GLM Coding Plan `glm-5.3-flash`, `glm-5.3`, `glm-5.4`), use those documented model IDs instead of `haiku`/`sonnet`/`opus`, and set each pool model's family because an alias no longer implies Claude. Windows may require PowerShell / `.ps1` shim launch. |
| `agy` | `--dangerously-skip-permissions` | `--model <base model> --effort <effort>`; a model rejects efforts it lacks, and a suffixed variant ID such as `gemini-4-neon-high` conflicts with any other `--effort` | `agy models` (one row per effort variant; the editor merges them into base models) | Native binary. **Herdr caveat:** `agy` can show `idle` while background tasks/subagents continue — always gate on completion line, token, and SHA. |
| `kimi` | `--auto` | `-m <model>` (no CLI `--effort` flag; send `/effort <level>` + `Enter` after `idle` if needed) | `kimi provider list` / `config.toml` aliases | Native binary. |
| `opencode` | `--auto` | None in interactive mode (omit model/effort flags unless configured) | `opencode models`; `opencode stats` | Windows may require PowerShell / `.ps1` shim launch. |
| `crush` | `-y` | Use the configured default or choose **Switch Model** and the supported reasoning effort in the interactive UI before sending the task. Verify the selection in the pane. | `crush models`; `crush stats` | In GUI, launch through `argv`. Choose **Nope** if Crush offers to initialize the project, then wait for the input prompt. In TUI, check `herdr agent start --help` for `crush` before marking the Harness available. Windows may require PowerShell / `.ps1` shim launch. |
| `pi` | No bypass flag: `pi` never asks for per-tool approval and has no built-in sandbox, so it already runs with the account's full permissions; pass `--approve` (or `--no-approve`) for an explicit one-time project-trust decision in automated runs | `--model <provider/id>` (exact ID, fuzzy pattern, or optional `:<thinking>` suffix) and `--thinking <off\|minimal\|low\|medium\|high\|xhigh\|max>`; a Routing Rule effort maps to `--thinking <effort>`, effort `default` omits the flag, and `pi` clamps the level to the nearest the model supports, searching upward first (`zai/glm-5.3` has no `medium`, so `--thinking medium` runs as `high`); `--list-models` only shows thinking yes/no, so the catalog offers every effort for those models and a requested effort may run higher; record the effective level in `worker_effort` from the last `thinking_level_change` entry (`thinkingLevel`) of the Worker's session JSONL under `~/.pi/agent/sessions/` | `pi --list-models` (the `thinking` column marks models that accept `--thinking`; a no-models message means no provider credentials yet) | Node CLI. On Windows the `pi`/`pi.cmd` shim launches it and the shell tool needs a Bash (Git for Windows) on `PATH`. |
| Other `herdr` kinds (`gemini`, `grok`, `cursor`, etc.) | Check `<kind> --help` for equivalent non-interactive/auto flag | Check `<kind> --help`; omit unsupported flags cleanly | `<kind> --help` | `grok` shares the `agy` Herdr caveat where `idle` does not prove background work finished. |

Never hardcode stale model names in prompts or scripts. Inspect live model catalogs or project-documented model tables at run time and only interpolate validated values into launch commands. If a harness does not support `--model` or `--effort` in interactive CLI mode, omit the unsupported flag and rely on that harness's configured default.

## Windows launch and `.ps1` npm-shim fallback

On Windows, `codex`, `claude`, `opencode`, and `crush` may be installed as npm `.ps1` shims or wrapped by user PowerShell `$PROFILE` settings (such as clearing or setting `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`).

- **In Herdr GUI (`herdr-app do space.new` / `pane.split`):** pass `argv` through PowerShell **without** `-NoProfile`, e.g.:
  ```json
  ["powershell", "-NoLogo", "-Command", "codex -m <model> -c 'model_reasoning_effort=\"medium\"' --dangerously-bypass-approvals-and-sandbox --no-daemon"]
  ```
  (Use `pwsh` if preferred, or `powershell`.) Launching via PowerShell loads `$PROFILE` first, resolves `.ps1` shims cleanly, and starts the agent interactively inside `hc`.
- **In Herdr TUI (`herdr agent start`):** if `herdr agent start` times out on a PowerShell function or `.ps1` shim, inspect the pane first. If at an interactive PowerShell prompt and `<kind>.ps1` exists, launch directly via `herdr pane run`:
  ```powershell
  $scriptPath = (Get-Command "$kind.ps1" -CommandType ExternalScript -ErrorAction Stop).Source
  $launch = "& `"$scriptPath`" $($validatedArgs -join ' ')"
  herdr pane run $targetPane $launch
  ```
  Wait until `herdr agent get $targetPane` detects the expected agent kind, then assign its name with `herdr agent rename $targetPane $agentName`. Prompt the agent only after it becomes ready.
