---
id: TASK-8
title: Resolve Herdr GUI pane IDs from herdr-app ls
status: Done
assignee:
  - '@claude'
created_date: '2026-11-29T11:50:34Z'
updated_date: '2026-11-29T11:51:07Z'
labels:
  - bug
dependencies: []
ordinal: 14000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
herdr-app space.new and tab.new responses carry no pane ID, so the Runner could not read worker_pane_id or summary_pane_id from them and the Reviewer pane.split and pane.rename steps had no target. The fix was first made locally in a consumer project and was lost on the next skills update, so it has to live here.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 run_state.py pane <terminal-id> prints the pane hosting that terminal from herdr-app ls and exits non-zero naming the terminal when it is absent
- [x] #2 herdr-dispatch.md resolves the Runner, Worker, and Summary pane IDs through run_state.py pane and documents forward-slash paths in herdr-app JSON arguments
- [x] #3 scripts/test_run_state.py covers the found and missing terminal cases; all CI checks pass
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Ported verbatim from the consumer project commit that patched the installed copy (git apply of its implement-tasks diff, applied cleanly on top of TASK-7). test_run_state.py 3/3 (new in-process test with a faked herdr-app ls), test_routing.py 13/13, check_docs.py PASS. Not exercised against a live Herdr GUI here.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added run_state.py pane <terminal-id>, which finds the pane hosting a terminal in herdr-app ls. herdr-dispatch.md now resolves the Runner, Worker (space.new), and Summary (tab.new) pane IDs through it instead of reading a pane field those responses lack, and notes forward-slash paths in herdr-app JSON from Git Bash. Restores a fix that a skills update had overwritten in a consumer project.
<!-- SECTION:FINAL_SUMMARY:END -->
