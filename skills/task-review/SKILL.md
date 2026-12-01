---
name: task-review
description: Review a task's diff along three separate axes (Spec, Standards, Correctness) at a chosen Review Depth (light, standard, deep). The implement-tasks Reviewer follows it; invoke it directly to review a branch or commit range against its task.
disable-model-invocation: true
---

# Task Review

Review the diff between a pinned base and head the way the senior developer who gets paged when it breaks would: every finding carries a concrete case, every fix is the smallest one that works, and each axis reports on its own.

## 1. Pin the inputs

- **Range:** `git diff <base>...<head>` plus `git log <base>..<head> --oneline`. Inside implement-tasks the Runner supplies the base and submitted SHAs. Invoked directly, use the range the user names, else the merge-base with the primary branch up to `HEAD`. Confirm both refs resolve and the diff is non-empty before reviewing.
- **Spec:** the task's acceptance criteria and linked specification. Inside implement-tasks the Runner passes them. Invoked directly, read the `Backlog.md` task named in the commit messages or branch (`backlog task view <id> --plain`) or the path the user gives. With no spec, the Spec axis reports `no spec available`.
- **Standards:** every file that documents how code is written here: `AGENTS.md` / `CLAUDE.md` and the guides they point to, `CODING_STANDARDS.md`, `CONTRIBUTING.md`, `GLOSSARY.md`, `docs/adr/`, and `.agents/implement-tasks-auto-merge.md` when present.
- **Depth:** `light`, `standard`, or `deep`. Inside implement-tasks the Runner passes `review_depth`. Invoked directly, use the user's choice, else `standard`.

## 2. Review Depth

| | `light` | `standard` | `deep` |
| :--- | :--- | :--- | :--- |
| **Read** | The diff | The diff, direct callers and callees of changed functions, touched tests | The diff, every caller of a changed signature or behaviour, and the end-to-end data flow (where data enters, what is stored, what leaves) |
| **Spec** | Full | Full | Full |
| **Standards** | Documented rules | Documented rules, smell baseline as notes | Documented rules, smell baseline as notes |
| **Correctness** | Bug visible in the diff itself | Bug, Risk, Missing test | Bug, Risk, Missing test, Scale, Speed |

Every depth checks every acceptance criterion; depth only changes how far you read and which Correctness checks apply. Raise the depth yourself when the diff carries more risk than assumed (a changed public signature, a security, persistence, or concurrency path), record why, and review at the raised depth. Depth only ever goes up.

## 3. Axes

### Spec

Report (a) acceptance criteria missing or partial, (b) behaviour nobody asked for (scope creep), and (c) criteria that look implemented but behave wrong. Quote the criterion or spec line for each.

### Standards

Report every place the diff breaks a documented rule, citing the file and the rule. A documented rule outranks the smell baseline: where the repo endorses something the baseline would flag, the repo wins. Leave to tooling whatever linters, formatters, or architectural tests already enforce.

Smell baseline (Fowler, _Refactoring_ ch. 3), at `standard` and `deep`, always a `note`:

- **Mysterious Name**: the name hides what it does or holds → rename it.
- **Duplicated Code**: the same logic shape in two hunks or files → extract it once.
- **Feature Envy**: a method uses another object's data more than its own → move it to that data.
- **Data Clumps**: the same fields or params travel together → bundle them into one type.
- **Primitive Obsession**: a primitive stands in for a domain concept → give the concept a small type.
- **Repeated Switches**: the same switch on the same type recurs → polymorphism, or one map both sites share.
- **Shotgun Surgery**: one logical change scatters edits across files → gather them into one module.
- **Divergent Change**: one module is edited for unrelated reasons → split it by reason.
- **Speculative Generality**: hooks, params, or abstraction the spec lacks → inline back.
- **Message Chains**: `a.b().c().d()` navigation → one method on the first object.
- **Middle Man**: a class that mostly delegates → call the real target.
- **Refused Bequest**: a subclass that ignores most of what it inherits → composition.

### Correctness

- **Bug:** wrong result, crash, missed edge case (empty, zero, null, last item, rounding, time zones), a caller broken by the change, or a fix applied in one caller while the shared code stays broken.
- **Risk:** injection, leaked secrets, unchecked input at a trust boundary, data loss (swallowed errors, writes in the wrong order, partial saves).
- **Missing test:** risky new logic (a branch, a parser, money, security, persisted data, a bug fix) with no test that goes red when it breaks. One good test, not coverage.
- **Scale:** check-then-write races, state or lists that only grow, a query or load per item, O(n²) on realistic input, allocations in per-frame or per-request hot paths. Judge against the load the repo documents and state the load you assumed.
- **Speed:** a slowdown that breaks the expected load is `blocking`; a small win is a `note`.

### Visual evidence

When the diff or the task artifacts include screenshots, clips, or contact sheets, open every image and add an itemized `## Visual` entry per image. A bare "inspected" or "looks clear" is not a finding. For each image, list what you see: clipping, overlap, off-screen or crowded elements, unreadable text or low contrast, and whether it matches the layout the spec asks for. Write "none seen" for a category only after looking for it. An image you could not open, or a user-facing change submitted with no image, is a verification gap reported as a `note`, never a pass. A visible defect that breaks an acceptance criterion is `blocking` under Spec.

## 4. Findings

Each finding carries its case. For Correctness it is a scenario ("this input or situation produces this wrong result"), for Spec the quoted criterion, and for Standards the quoted rule. A finding stays in the report only with its case. Re-read the lines first to confirm the caller exists, the value can really be empty, or the code really is unused.

A case is **reachable** when it can occur in production: its input comes from the code's own writer (the current version or any shipped one), from a documented external producer (an API, file format, or integration the repo names), or from a real user or runtime action (a click, a crash mid-write, a network drop). A hand-crafted payload that no such producer emits, such as a save file with duplicate or differently-cased keys the writer never writes, is not reachable. Read loosely phrased criteria ("loads as before", "stays compatible") against reachable inputs only, and record the ambiguity as a `note` instead of widening the criterion.

- **`blocking`**: a Spec gap or wrong behaviour, a broken documented rule, a Correctness Bug or Risk, a Missing test on risky logic, or slowness that breaks the expected load. A Spec or Correctness finding blocks only with a reachable case, and a blocking Correctness finding names who or what produces its input. Blocking findings open a Correction Round.
- **`note`**: smell-baseline hits, small speed-ups, shorter forms, Spec or Correctness cases that are not reachable, and ambiguous criteria. Notes go into the report and the task summary and leave the Worker's commit as it is.

A `shortcut:` comment that names its limit is a recorded decision; report it only when the expected load already crosses that limit. Propose the smallest fix that works, and prefer fixes that delete code.

## 5. Run the axes

At `standard` and `deep`, when your harness can launch sub-agents, run Spec, Standards, and Correctness in parallel, each with a fresh context, its inputs, the depth row, and its own axis section. Otherwise, and always at `light`, review one axis at a time and finish it before starting the next.

## 6. Report

```md
Review Depth: <depth> [raised from <depth>: <reason>]

## Spec
1. [blocking] `path:line`: <problem>. Case: <quoted criterion>. Fix: <smallest fix>.

## Standards
2. [note] `path:line`: possible Feature Envy. Case: <quoted hunk>. Fix: <move>.

## Correctness
3. [blocking] `path:line`: <problem>. Case: <producer> sends <input or situation> → <wrong result>. Fix: <smallest fix>.

Spec: 1 blocking, 0 notes (worst: 1) · Standards: 0 blocking, 1 note · Correctness: 1 blocking, 0 notes (worst: 3)
```

Number findings across axes so the Worker can answer "fixed 1, disputing 3". Keep each axis under its own heading with its own tally: a pass on one axis never offsets a failure on another. An empty axis reads `No findings.` The verdict is `pass` when no `blocking` finding remains. Inside implement-tasks, the Runner's prompt defines the Review Loop messages and the completion line.

## 7. Re-review

After a fix commit, check each open `blocking` finding against the new SHA, then review only `git diff <previous-sha>..<new-sha>` at the same depth. A new `blocking` finding in that delta opens the next Correction Round.

---

The Spec / Standards axes and the smell baseline adapt the `code-review` skill from [mattpocock/skills](https://github.com/mattpocock/skills); the Correctness axis and the concrete-case rule adapt `ponytail-review` from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail).
