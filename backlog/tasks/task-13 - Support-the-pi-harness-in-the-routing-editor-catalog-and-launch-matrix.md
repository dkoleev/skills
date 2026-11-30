---
id: TASK-13
title: Support the pi harness in the routing editor catalog and launch matrix
status: Done
assignee:
  - '@dmitry'
created_date: '2026-11-30T13:15:16Z'
updated_date: '2026-11-30T13:28:54Z'
labels: []
dependencies: []
documentation:
  - skills/implement-tasks/references/harnesses.md
ordinal: 18000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Pi is listed in HARNESSES in skills/implement-tasks/scripts/routing.py, so the routing editor accepts it and its default efforts (default, low, medium, high, xhigh, max) already match the pi --thinking vocabulary. But pi is absent from COMMANDS in routing_catalog.py, so the editor loads no live model catalog and model IDs must be typed by hand. More importantly, the launch matrix in skills/implement-tasks/references/harnesses.md has no pi row, so nothing tells a dispatcher that a Routing Rule effort translates to the pi flag --thinking <level> and that pi takes --model <provider/id>; an effort assigned to a pi candidate can be silently dropped or the launch can fail. Context: pi --list-models prints columns provider/model/context/max-out/thinking/images, and pi CLI supports --model <pattern> and --thinking off|minimal|low|medium|high|xhigh|max.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 references/harnesses.md launch matrix documents a pi row: auto-approve/perms flags, model flag form (provider/id), effort flag --thinking with its levels, and catalog command pi --list-models
- [x] #2 routing_catalog.py reads pi --list-models and returns model IDs (provider/id) with supported efforts derived from the thinking column
- [x] #3 The routing editor shows live pi models and their efforts instead of an empty catalog
- [x] #4 A pi candidate with effort high dispatches with --thinking high applied, and effort default omits the flag
- [x] #5 Tests in scripts/test_routing.py cover the pi catalog parsing
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. routing_catalog.py: add pi to COMMANDS (--list-models); add a pi_models(rows) parser that finds the provider/model/context/max-out/thinking/images header, derives fixed column offsets from it, and returns provider/id IDs with efforts (low, medium, high, xhigh, max) for thinking=yes rows and None otherwise; wire it into catalog().
2. references/harnesses.md: add a pi row to the launch matrix (no per-tool approvals + --approve/--no-approve project-trust flags; --model provider/id; --thinking <level> with the Routing effort mapping, default omitted, clamped to model capabilities; pi --list-models catalog with the thinking column; Windows shim/Bash note).
3. scripts/test_routing.py: unit-test pi_models with a real captured table, a wider-column table, and a missing-header error.
4. Run scripts/test_routing.py and scripts/check_docs.py; verify catalog("pi") live against the installed pi CLI.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
- routing_catalog.py: pi added to COMMANDS; new pi_models() parses the space-aligned provider/model/context/max-out/thinking/images table by deriving column offsets from the header, returns provider/id IDs, thinking=yes gives low/medium/high/xhigh/max, thinking=no gives None; catalog() wires it in.
- harnesses.md: pi row added to the launch matrix (no per-tool approvals plus --approve/--no-approve project trust; --model provider/id; --thinking levels with default omitted and clamping; pi --list-models thinking column; Windows shim and Bash note).
- test_routing.py: test_pi_catalog_reads_efforts_from_the_thinking_column covers a real captured table, a wider-column table, a blank line, and the missing-header error.
- Verified live: catalog("pi") returns 9 provider/id models with efforts; editor catalog/pi route serves them with detected families; pi --model zai/glm-5.4 --thinking high -p dispatches OK. scripts/test_routing.py (17 tests), scripts/test_run_state.py, and scripts/check_docs.py all pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Pi is now a first-class harness in the routing editor catalog and launch matrix.

- skills/implement-tasks/scripts/routing_catalog.py: COMMANDS gained 'pi': ('--list-models',); pi_models() locates the provider/model/context/max-out/thinking/images header, derives fixed column offsets from it, and folds rows into provider/id IDs; thinking=yes maps to the routing efforts (low, medium, high, xhigh, max) and thinking=no maps to None; catalog() wires the branch in, and unparseable output (for example the no-credentials message) surfaces as the standard catalog error.
- skills/implement-tasks/references/harnesses.md: new pi row in the launch matrix. Permissions: pi never prompts per tool call and has no sandbox, so no bypass flag exists; --approve/--no-approve give an explicit project-trust decision for automated runs. Model/effort: --model <provider/id> plus --thinking <off|minimal|low|medium|high|xhigh|max>, with a Routing Rule effort mapping to --thinking, effort default omitting the flag, and clamping to the model's capabilities. Catalog: pi --list-models with its thinking column. Runtime note: Windows pi/pi.cmd shim and the shell tool's Bash requirement.
- scripts/test_routing.py: test_pi_catalog_reads_efforts_from_the_thinking_column exercises a real captured table, a wider-column variant, a blank row, and the missing-header ValueError.

Verification: live catalog('pi') returned 9 provider/id models (efforts on thinking=yes, families detected); the editor's catalog/pi HTTP route served the same; pi --model zai/glm-5.4 --thinking high -p replied OK (effort default omits the flag by the documented mapping); python scripts/test_routing.py (17 tests), python scripts/test_run_state.py, and python scripts/check_docs.py all pass. Changes are uncommitted in the working tree for review.
<!-- SECTION:FINAL_SUMMARY:END -->
