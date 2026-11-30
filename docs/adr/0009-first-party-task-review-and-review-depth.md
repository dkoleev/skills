---
status: accepted
---

# First-Party Task Review Skill and Review Depth per Routing Rule

Reviewers launched by `implement-tasks` followed the two-axis protocol of the external `code-review` skill from [mattpocock/skills](https://github.com/mattpocock/skills): **Standards** and **Spec**. That protocol has no axis for correctness: a diff that follows every documented rule and appears to satisfy its acceptance criteria can still ship a logic bug, a data-loss path, or risky logic without a test. Every task also paid the same review cost whatever its risk, judgement-call smells opened Correction Rounds, and the Review Loop depended on a third-party file path and heading layout that can change on any upstream update. We decide who owns the review protocol and how its cost scales with task risk.

## Considered Options

- **Keep the external `code-review` skill and patch it locally:** Smallest change, but the next `npx skills update` overwrites the patch, and `implement-tasks` keeps depending on a format it does not control.
- **Use `ponytail-review` from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail):** Strong on correctness (callers, data flow, a concrete failure case per finding), but it has no acceptance-criteria axis, and its output targets a human reader rather than the Review Loop.
- **A first-party `task-review` skill with a per-rule Review Depth:** Combines the **Spec** and **Standards** axes and smell baseline with a **Correctness** axis and the concrete-case rule, owns the report contract the Review Loop consumes, and lets each **Routing Rule** choose `light`, `standard`, or `deep`.

## Consequences

- `skills/task-review/` ships from this repository and is user-invoked: the Runner passes its path in the Reviewer prompt, and users can run it directly on a branch. Without it, Reviewers fall back to the built-in three-axis protocol in `implement-tasks`. This supersedes the `code-review` part of [ADR-0006](0006-external-companion-skills-installation.md); the other companion skills keep their opportunistic integration.
- Routing Rules gain an optional `review_depth` (`none`, `light`, `standard`, `deep`; missing means `standard`; `none` skips review for the rule's tasks, is never raised, and leaves the Approval Gate unchanged). `routing.py` validates it, renders it in the Markdown section, and returns it with every decision that names a rule. Existing configurations keep working unchanged.
- The Runner raises the depth to `deep` for diffs that hit sensitive paths, public interfaces, cross-module seams, or security, persistence, or concurrency code, and records it in the Run Record and `summary.md`. The Reviewer may raise it further. Neither ever lowers it.
- Every depth checks every acceptance criterion. Depth changes only the reading scope and the Correctness checks, so cheap reviews stay cheap without dropping the Spec axis.
- Findings are `blocking` or `note`. Only `blocking` findings open Correction Rounds; smell-baseline hits are always `note` and land in `summary.md`. Re-review after a fix covers the delta since the previous reviewed SHA.
- Testing requirements stay with the project (`AGENTS.md` and the required checks in `.agents/implement-tasks-auto-merge.md`); Routing Rules carry no separate verification level, so each project keeps one source of truth for required checks.
- Upstream improvements to `code-review` and `ponytail-review` no longer arrive automatically; maintainers port them into `task-review` by hand when they matter.
