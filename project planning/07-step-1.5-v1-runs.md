# 07 · Step 1.5 — Run UC-01, UC-02, UC-08 on mini and tag v1

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** Done
**Depends on:** 06-step-1.4-run-recorder.md
**Class points:** First version, on the cases later versions are compared on

**Description**
First recorded runs of the single agent.

**Acceptance Criteria**
- [x] UC-01, UC-02 and UC-08 run on the mini model and each writes a `dev` line in `runs.jsonl` (2026-11-28, commit a8baec4, clean tree)
- [x] `results/steps/1.5.md` has a table: case, passed, tokens, cost, latency (values checked against `runs.jsonl` by script)
- [x] Git tag `v1` points to this commit

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from (no code in this step; case file headers say where they come from)
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 1.5: ..."

**Labels:** class-1, runs
