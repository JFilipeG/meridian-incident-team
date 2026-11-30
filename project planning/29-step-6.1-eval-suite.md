# 29 · Step 6.1 — Build the eval suite: cases × models × repetitions

**Type:** Task
**Project:** Meridian final project · Class 6: evaluation
**Status:** Done
**Depends on:** 28-step-5.6-v5-runs.md
**Class points:** Offline evaluation on prepared cases

**Description**
One command runs a list of cases on a list of models, N times each, and saves every run.

**Acceptance Criteria**
- [x] `incident-center eval --cases ... --models ... --runs 3` writes one line per run
- [x] An error in one run does not stop the others

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 6.1: ..."

**Labels:** class-6, eval
