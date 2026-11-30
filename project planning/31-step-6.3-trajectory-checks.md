# 31 · Step 6.3 — Add trajectory checks and stronger checks

**Type:** Task
**Project:** Meridian final project · Class 6: evaluation
**Status:** Done
**Depends on:** 30-step-6.2-aggregates.md
**Class points:** What counts as passing

**Description**
Check that metrics are read before and after acting; cases that need an action require one (`min_effects`), because the simulator restarts at 100% memory by itself.

**Acceptance Criteria**
- [x] A run that passes only because of the automatic OOM restart now fails
- [x] A run that acts without reading metrics first fails the trajectory check

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 6.3: ..."

**Labels:** class-6, eval
