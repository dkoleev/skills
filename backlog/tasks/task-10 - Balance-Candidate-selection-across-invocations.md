---
id: TASK-10
title: Balance Candidate selection across invocations
status: Done
assignee:
  - '@claude'
created_date: '2026-11-30T07:14:24Z'
updated_date: '2026-11-30T07:19:13Z'
labels: []
dependencies: []
references:
  - docs/adr/0008-project-harness-routing-configuration.md
ordinal: 15000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
When an invocation starts a single task, every tie-break in routing select (load, known quota, per-invocation assigned count) is zero or unknown, so the first listed Candidate always wins and one subscription gets exhausted while others sit idle. The assigned count also resets with every invocation, so a series of one-task runs never rotates. Agreed design (grilling session 2026-11-30): balance subscription usage using durable Run Record history instead of list order. No active quota probing, no weights per Candidate, no priority/balance toggle. See ADR-0008 and the Assignment term in GLOSSARY.md.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 routing.py select reads Assignments from every <git-common-dir>/implement-tasks/*/run.json itself, so the Runner no longer supplies assigned in the runtime JSON and the docs drop that field
- [x] #2 Only Assignments from the last 7 days count; Run Records without an assignment timestamp are ignored
- [x] #3 Assignments are counted across all Routing Rules and both roles, one per Assignment regardless of model or effort
- [x] #4 Ranking order is: Reviewer independence rank, active load, known remaining quota, Assignments in the window (Harness, then Harness+model), least recently assigned first, then list order
- [x] #5 run_state.py set stamps worker_assigned_at / reviewer_assigned_at in UTC whenever that role harness or model changes; a quota failover overwrites the previous stamp
- [x] #6 Two consecutive single-task invocations with two equal Candidates pick different Candidates, covered by a test
- [x] #7 references/harnesses.md describes the history window and the new tie-break order; the per-repo-only limit and the unweighted count carry shortcut comments in code
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
select reads 7-day Assignment history from run.json files; run_state.py set stamps *_assigned_at; docs updated; test_routing.py (15 tests) passes incl. rotation test.
<!-- SECTION:FINAL_SUMMARY:END -->
