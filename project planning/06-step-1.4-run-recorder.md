# 06 · Step 1.4 — Record one result line per run

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** Done
**Depends on:** 05-step-1.3-resolved-check.md
**Class points:** Comparing versions needs the same measurements

**Description**
Save every run to `results/runs.jsonl` with the fields from STRATEGY.md "Keeping the results".

**Acceptance Criteria**
- [x] Each run appends one line with step, git commit, model, case, run number, seed, pass/fail, tokens, model and tool calls, latency, cost and `kind` (real mini run on 2026-11-28; pass/fail from `cases/checks/<case>.yaml` via `meridian.evaluate`, `null` when a case has no check file)
- [x] A run that fails or raises an error still writes its line, with the messages captured (offline: no valid report, service error, harness bug, broken check file, half-written previous line)
- [x] The full trace is saved to `results/traces/<run_id>.json` and the line points to it
- [x] Existing lines are never edited or deleted (append mode only; a broken last line is left as it is)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 1.4: ..."

**Labels:** class-1, results
