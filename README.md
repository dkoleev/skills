# skills

Reusable, cross-harness agent skills by [dkoleev](https://github.com/dkoleev). Discoverable via [skills.sh](https://skills.sh/); work with Codex, Claude Code, Antigravity, Kimi Code, OpenCode, and other coding-agent harnesses.

| Skill | What it does |
| :--- | :--- |
| [`implement-tasks`](#implement-tasks) | Runs your `Backlog.md` queue in parallel: one isolated Git worktree per task, peer review, risk-gated auto-merge. |
| [`task-review`](#task-review) | Reviews a task's diff on three separate axes: **Spec**, **Standards**, **Correctness**. |
| [`edit-article`](#edit-article) | Removes AI-sounding style from an article in two stages, without touching code, numbers, or quotes. |
| [`to-doc`](#to-doc) | Distills the current conversation into verified, sanitized project documentation in English. |
| [`pixel-art-forge`](#pixel-art-forge) | Generates production-ready pixel-art sprites, modular UI, and PixiJS v8 spritesheets matched to a reference pack. |

## Installation

```bash
npx skills add dkoleev/skills                        # all skills
npx skills add dkoleev/skills --skill implement-tasks  # one skill
```

Per-skill setup:

| Skill | Install | Requires |
| :--- | :--- | :--- |
| `implement-tasks` | `npx skills add dkoleev/skills --skill implement-tasks --skill task-review` | [Herdr](https://herdr.dev/), [Backlog.md](https://github.com/MrLesk/Backlog.md), [Git](https://git-scm.com/), one or more [harness CLIs](#supported-harnesses); [GitHub CLI](https://cli.github.com/) for `pr` mode |
| `task-review` | `npx skills add dkoleev/skills --skill task-review` | [Git](https://git-scm.com/); [Backlog.md](https://github.com/MrLesk/Backlog.md) to read acceptance criteria |
| `edit-article` | see below | [`no-ai-slop`](https://github.com/petergyang/no-ai-slop) and [`humanizer`](https://github.com/blader/humanizer) ([ADR-0006](docs/adr/0006-external-companion-skills-installation.md)) |
| `to-doc` | `npx skills add dkoleev/skills --skill to-doc` | None |
| `pixel-art-forge` | `npx skills add dkoleev/skills --skill pixel-art-forge` | Python 3.10+ (`Pillow`, `numpy`); harness image generator or `image-generator` subagent |

`implement-tasks` Reviewers follow `task-review` when it is installed, so install both for the full workflow. `edit-article` needs two third-party skills installed separately:

```bash
npx skills add dkoleev/skills --skill edit-article
npx skills add petergyang/no-ai-slop --skill no-ai-slop
npx skills add blader/humanizer
```

> **Crush:** it writes `.crush/.gitignore` containing `*`, so skills under `.crush/` are ignored by Git. Track them with `git add -f .crush/skills/<skill>`.

---

## `implement-tasks`

Turns ready `To Do` tasks from `Backlog.md` into reviewed, merged work. Run it from your primary checkout inside **Herdr GUI** (`HC_TERMINAL_ID`, via `herdr-app` + `hc`) or **Herdr TUI** (`HERDR_ENV=1`, via `herdr`).

```text
To Do ─▶ Worker (own worktree) ─▶ Review Gate ─▶ Approval Gate ─▶ merge + Done
                                   │                │
                       trivial diff? skip      risky? wait for `approve`
```

### Key features

- **Parallel queue:** up to **10** independent tasks at once, each in its own Git worktree. Blocked dependencies, parent tickets, owner-only cards, and tasks that touch the same files are skipped or deferred.
- **Review Gate:** after the Worker finishes, the Runner inspects the real diff. Trivial mechanical changes skip review; everything else gets a fresh Reviewer and up to **5 correction rounds** before escalation. The Reviewer follows [`task-review`](#task-review).
- **Risk-gated auto-merge:** verified, routine changes merge on their own according to `.agents/implement-tasks-auto-merge.md`. Risky or sensitive changes pause until you reply `approve <task-id>`. If the rules file is missing, the Runner offers to draft it.
- **Two delivery modes:** local merge or GitHub PR with a CI gate (see below).
- **Cross-harness routing:** assign Harnesses, models, and reasoning effort per task type in a [local editor](#local-routing-editor).
- **Live Status Pane:** `implement-tasks-status` sits beside the Runner and shows queue progress, phases, PR and CI links, pending approvals, and merge summaries.
- **Full permissions with guardrails:** agents run auto-approved, while every prompt enforces worktree, tracker, `git push`, and Herdr boundaries ([ADR-0003](docs/adr/0003-full-permissions-with-prompt-guardrails.md)).

### Modes

| Axis | Option | Behavior |
| :--- | :--- | :--- |
| **Delivery** | `--local` (default) | Worktrees branch from `HEAD` and merge with `git merge --no-ff --no-commit`. **`git push` is always manual.** |
| | `--pr` | Worktrees branch from `origin/<primary_branch>`. After review passes, the Runner sends `SHIP_PR`, the Worker pushes and opens a PR, the Runner waits for green CI, then merges with `gh pr merge`. Details: [integration](skills/implement-tasks/references/integration.md). |
| **Integration** | default | Risk-gated auto-merge. |
| | `--handle` | Every task waits for `approve <task-id>` in its `summary-<task-id>` pane. |
| **Review** | default | Reviewer, except trivial diffs. |
| | `--no-review` | No Reviewers for the whole run; the Runner checks each diff itself. |

The three axes are independent. `--pr` can also be set with `## Delivery Mode` in `.agents/implement-tasks-auto-merge.md`.

### Usage

1. **Prepare tasks.** Move ready tasks to `To Do`. Record repo-specific conflict surfaces, shared-resource locks, owner-only card rules, and test or screenshot expectations in `AGENTS.md` or `CLAUDE.md`.
2. **Configure rules (once per project).** Describe what may auto-merge and what needs `approve` in `.agents/implement-tasks-auto-merge.md`, or let the Runner analyze the repo and draft it on first run.
3. **Start in Herdr.** Open the primary checkout in a Herdr GUI or TUI session with your harness.
4. **Invoke explicitly** (`implement-tasks`, `/implement-tasks`, or `$implement-tasks`, depending on the harness):
   - *"Use implement-tasks on TASK-12 and TASK-15. Prefer Codex for workers, Claude for review, and conserve Claude quota for high-risk tasks."*
   - *"Use implement-tasks --pr"*
   - *"Use implement-tasks --handle"*
   - *"Use implement-tasks --pr --no-review --handle"*
5. **Watch and approve.** Follow the Status Pane. For a gated task, inspect its `summary-<task-id>` tab, then reply `approve TASK-12` (or `approve all` / `merge TASK-12`).

<details>
<summary>On-Demand and Scheduled Checks (optional)</summary>

For verification the Runner cannot run in a worktree, declare `## On-Demand Checks` in `.agents/implement-tasks-auto-merge.md`:

```markdown
- `device` — workflow `device-smoke.yml`; inputs `modes` (`2d|3d|both`); offered at `awaiting-approval`
```

While a task awaits `approve <task-id>`, the Runner offers the check. `device <task-id> 3d` dispatches the workflow on the task branch and watches it. A green result goes into `summary.md`; a red one becomes a Correction Round within the 5-round cap, and `approve` stays valid over red.

`## Scheduled Checks` lists workflows (for example `device-nightly.yml`) whose latest conclusion the Runner reads at startup, proposing a task when one is red. Without these sections both features are off.
</details>

### Local routing editor

Run `implement-tasks --configure` from an agent session in the target repository (Codex: `$implement-tasks --configure`). The skill starts a local browser editor and returns its URL; click **Stop editor** when done. Requires Python 3.10+.

Direct launch, replacing the placeholder with the installed skill directory (add `--policy <path-from-project-root>` before `edit` for a custom policy file; stop with Ctrl+C):

```sh
python "<implement-tasks skill directory>/scripts/routing.py" edit
```

How to configure:

1. **Add a Harness** to the pool, then a model from its catalog, an exact ID, or the Harness default.
2. **Write routing rules.** Each rule assigns pool models with a reasoning effort and roles, and sets a **Review Depth** (`none`, `light`, `standard`, `deep`; see [`task-review`](#review-depth)).
3. **Order matters.** The Runner picks a rule by its description and the **first match wins**, so put narrower rules above broader ones and rewrite the sample descriptions for your project.
4. **Save** with the button or Ctrl+S. The editor writes `.agents/implement-tasks-routing.json` (read by the Runner) and updates the `Harness Pool & Routing` section of `.agents/implement-tasks-auto-merge.md`; the Markdown panel previews it.

Good to know:

- A Worker candidate can name a higher effort for retries, applied from Correction Round 2.
- A Reviewer from a different Harness and known **Model Family** is preferred. Fix a model's family in the pool once and it applies to every rule using it.
- The editor warns about candidates that can never be selected, sample descriptions, and Claude models on a custom endpoint without a family.
- On first use the Markdown panel shows the old handwritten routing section; carry its policy into rules and Launch Notes before saving. Projects without saved settings keep the prose workflow.

### Supported harnesses

| Tool | Command | Links |
| :--- | :--- | :--- |
| OpenAI Codex CLI | `codex` | [GitHub](https://github.com/openai/codex) · [Docs](https://learn.chatgpt.com/docs/codex/cli) |
| Claude Code | `claude` | [Docs](https://code.claude.com/docs) |
| Google Antigravity CLI | `agy` | [Docs](https://antigravity.google/docs/cli/overview) · [GitHub](https://github.com/google-antigravity/antigravity-cli) |
| Kimi Code CLI | `kimi` | [Docs](https://moonshotai.github.io/kimi-code/) · [GitHub](https://github.com/MoonshotAI/kimi-code) |
| OpenCode | `opencode` | [opencode.ai](https://opencode.ai) · [GitHub](https://github.com/anomalyco/opencode) |

Other required tools: [Herdr](https://herdr.dev/) ([GitHub](https://github.com/herdrdev/herdr)) as the orchestration backend, [Backlog.md](https://github.com/MrLesk/Backlog.md) as the task source, [Git](https://git-scm.com/) for worktrees and state, and [GitHub CLI](https://cli.github.com/) for `pr` mode.

> **Optional:** with [`glow`](https://github.com/charmbracelet/glow) or [`bat`](https://github.com/sharkdp/bat) on `PATH`, the Status and Summary Panes render Markdown; otherwise they fall back to plain terminal output.

---

## `task-review`

A first-party review protocol for one task's diff. Axes are reported separately, so a pass on one never hides a failure on another.

| Axis | Checks |
| :--- | :--- |
| **Spec** | Every acceptance criterion and linked requirement is present and behaves as asked, with no scope creep. |
| **Standards** | The diff follows documented rules (`AGENTS.md` and its guides, ADRs, `GLOSSARY.md`), plus a Fowler smell baseline reported as notes. |
| **Correctness** | Bugs, security and data-loss risk, risky logic without a test; at `deep`, also scale and speed against the documented load. |

Every finding carries a concrete case: a failing scenario (Correctness), the quoted criterion (Spec), or the quoted rule (Standards). Findings are either:

- **`blocking`:** opens a Correction Round.
- **`note`:** listed in `summary.md`, costs no round. Smell-baseline hits are always notes.

### Review Depth

| Depth | Reviewer reads | Correctness checks | Typical rule |
| :--- | :--- | :--- | :--- |
| `none` | Nothing; review is skipped | None | Task kinds that never need a Reviewer |
| `light` | The diff | Bugs visible in the diff | Docs, renames, config and copy edits |
| `standard` (default) | Diff, direct callers and callees, touched tests | Bug, Risk, Missing test | Routine features and fixes inside one module |
| `deep` | Every caller of changed behavior and the end-to-end data flow | Bug, Risk, Missing test, Scale, Speed | Architecture, public interfaces, persistence, security, concurrency |

- Depth changes only how far the Reviewer reads. **Spec is checked in full at every depth except `none`.**
- **`none` is absolute:** no Reviewer is selected, the Runner never raises it, and the task is recorded as `review_skipped` with `review_skip_reason: "review-depth-none: <rule name>"`. The Approval Gate and `--handle` still apply.
- At `standard` and `deep`, a Reviewer whose harness supports sub-agents runs the three axes in parallel with fresh contexts. Re-review after a fix covers only the delta since the last reviewed commit.

### With `implement-tasks`

1. **Install both skills.** Without `task-review`, Reviewers fall back to a shorter built-in three-axis protocol.
2. **Set a Review Depth per Routing Rule** in the [routing editor](#local-routing-editor). Rules without one use `standard`; new configurations start with `deep` for `High-risk / architectural`. The saved depth appears as `· review <depth>` in `.agents/implement-tasks-auto-merge.md`.
3. **Run the queue as usual.** The Runner takes the depth from the Reviewer routing decision and raises it to `deep` when the diff touches a sensitive path or require-approve rule, a public interface or cross-module seam, or security, persistence, or concurrency code. The Reviewer may raise it further; nothing lowers it. Depth and raise reason are stored in the Run Record and `summary.md`.
4. **Read the result** in the Summary Pane or archived `summary.md`: findings per axis, open notes, depth used.

Test commands and required checks stay in your `AGENTS.md` and the `Required Checks` section of `.agents/implement-tasks-auto-merge.md`. `task-review` checks that risky logic has a test; it does not choose which suites run.

### Standalone

Invoke `/task-review` or `$task-review` from a branch:

- *"Use task-review on this branch against TASK-12."*
- *"Use task-review deep since main."*

It reviews the range you name (default: merge-base with the primary branch up to `HEAD`), reads acceptance criteria from `Backlog.md` when commits or the branch name a task, and reports `## Spec`, `## Standards`, `## Correctness` with numbered findings. **It changes no code.**

---

## `edit-article`

Edits a drafted or generated article in place, in any repository. Invoke `/edit-article <path>` or `$edit-article <path>`. Without both companion skills it stops and prints the install commands from [Installation](#installation).

| Stage | Skill | What happens |
| :--- | :--- | :--- |
| 1 | `no-ai-slop` | Removes cliches, binary contrasts, filler openers, epithet triples, grand conclusions. Shows the full text. |
| 2 | `humanizer` | Rewrite pass plus audit pass for rhythm, coherence, and leftover template phrasing, in a neutral engineering tone with no invented facts. Shows the full text and writes the file. |
| Report | | In English, whatever the article's language: `before -> after` for edits that change a claim, number, name, or scope; a one-line summary of style-only edits; passages left alone on doubt. |

- **Never changed:** code blocks, inline code, URLs, front matter, numbers, versions, quotations, and terms from the target repository's `GLOSSARY.md`, `AGENTS.md`, or `CLAUDE.md`.
- The full diff is `git diff <path>`. **The skill never commits.**

---

## `to-doc`

Distills the current conversation into verified, sanitized project documentation in English. Invoke `/to-doc [path]` or `$to-doc [path]`.

- **Target resolution:** Uses the explicit path if provided; otherwise scans `docs/` and `README.md`. Updates a single clear match in place, and asks for confirmation before creating a new file under `docs/` or when multiple files could fit.
- **Repository verification:** Cross-checks commands, script names, file paths, flags, and config values against the repository so stale chat attempts are excluded.
- **Sanitization:** Replaces passwords, tokens, API keys, private keys, certificates, encryption keys, and machine-local paths with generic placeholders.
- **Scope boundary:** Writes guides, runbooks, and reference docs in English; leaves `GLOSSARY.md` and `docs/adr/` untouched and flags candidates in the final report. **The skill never commits.**

---

## `pixel-art-forge`

Generates production-ready pixel-art sprites, modular UI, and PixiJS v8 spritesheets matched to a reference asset pack. Invoke `/pixel-art-forge` or `$pixel-art-forge` in Antigravity, Codex, Claude Code, or other harnesses.

- **Style extraction:** `scripts/pixel_forge.py analyze` extracts a palette and outline color (`style.json` + swatch) from reference PNGs.
- **Cross-harness generation:** Uses Antigravity's `image-generator` subagent when available, or falls back to the host harness's native image generation / MCP image tool (e.g., Codex) or a deterministic Python raster fallback.
- **Deterministic post-processing:** `scripts/pixel_forge.py process` performs border flood-fill chroma removal, binary `0/255` alpha cleanup, grid-aligned downsampling to exact `W x H` dimensions, perceptual palette snapping, and despeckle; `pack` builds PixiJS v8 spritesheet PNG + JSON atlases.
- **Visual QA gate:** `scripts/pixel_forge.py qa-sheet` renders a 4x nearest-neighbor side-by-side contact sheet against reference assets on the target game background before integration.

---

## Companion skills

`implement-tasks` uses engineering skills from [`mattpocock/skills`](https://github.com/mattpocock/skills) when they are installed under `.agents/skills/`, and falls back to built-in protocols when they are not. They are never bundled here ([ADR-0006](docs/adr/0006-external-companion-skills-installation.md)); peer review is the exception and uses the first-party [`task-review`](#task-review) ([ADR-0009](docs/adr/0009-first-party-task-review-and-review-depth.md)).

| Phase | Skill | Role |
| :--- | :--- | :--- |
| Planning | `codebase-design` | Modularization and architecture before tasks are drafted. |
| Planning | `domain-modeling` | Domain models, shared language, domain ADRs. |
| Planning | `grill-with-docs` | Probes trade-offs against existing docs; updates `GLOSSARY.md` and ADRs. |
| Planning | `to-spec` | Turns discussions into technical specifications. |
| Planning | `to-tickets` | Slices specs into dependency-ordered `Backlog.md` tasks. |
| Implementation | `tdd` | Workers write red-before-green tests at public module seams. |
| Review | [`task-review`](#task-review) | Three-axis peer review (this repository). |
| Delivery | `pr` | Formats PR bodies on the post-review `SHIP_PR` handoff. |
| Retrospective | `retro` | Turns recurring agent issues into checks and rules. |

Install them all at once:

```bash
npx skills add mattpocock/skills --skill codebase-design --skill domain-modeling --skill grill-with-docs --skill to-spec --skill to-tickets --skill tdd --skill pr --skill retro
```

> A maintainer's checkout may also hold gitignored authoring-time skills in `.agents/skills/` (such as `domain-modeling`, `grill-with-docs`, `grilling`). They are used only to maintain this repository and are not distributed.

---

## Architecture and domain docs

- [Glossary](GLOSSARY.md): shared terminology (Runner, Worker, Reviewer, Review Gate, Approval Gate, Delivery Mode, ...).
- [Architecture Decision Records](docs/adr/):

| ADR | Decision |
| :--- | :--- |
| [0001](docs/adr/0001-herdr-as-orchestration-backend.md) | Herdr as the orchestration backend |
| [0002](docs/adr/0002-two-tier-state-and-artifact-storage.md) | Two-tier state and artifact storage |
| [0003](docs/adr/0003-full-permissions-with-prompt-guardrails.md) | Full permissions with prompt guardrails |
| [0004](docs/adr/0004-auto-merge-default-with-handle-opt-out.md) | Risk-gated auto-merge with project rules and `--handle` opt-out |
| [0005](docs/adr/0005-review-gate-trivial-skip-and-no-review-mode.md) | Post-diff Review Gate for trivial tasks and orthogonal `--no-review` |
| [0006](docs/adr/0006-external-companion-skills-installation.md) | External companion skills installation and opportunistic integration |
| [0007](docs/adr/0007-pr-delivery-mode-and-ci-gate.md) | GitHub PR delivery mode and CI gate |
| [0008](docs/adr/0008-project-harness-routing-configuration.md) | Project harness routing configuration |
| [0009](docs/adr/0009-first-party-task-review-and-review-depth.md) | First-party task review skill and Review Depth per Routing Rule |
