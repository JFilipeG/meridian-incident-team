# 06 · Step 1.4 — Record one result line per run

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** To do
**Depends on:** 05-step-1.3-resolved-check.md
**Class points:** Comparing versions needs the same measurements

**Description**
Save every run to `results/runs.jsonl` with the fields from STRATEGY.md "Keeping the results".

**Acceptance Criteria**
- [ ] Each run appends one line with step, git commit, model, case, run number, seed, pass/fail, tokens, model and tool calls, latency, cost and `kind`
- [ ] A run that fails or raises an error still writes its line, with the messages captured
- [ ] The full trace is saved to `results/traces/<run_id>.json` and the line points to it
- [ ] Existing lines are never edited or deleted

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 1.4: ..."

**Labels:** class-1, results
