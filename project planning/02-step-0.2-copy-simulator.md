# 02 · Step 0.2 — Copy the Meridian simulator into the project

**Type:** Task
**Project:** Meridian final project · Class 0: setup
**Status:** Done
**Depends on:** 01-step-0.1-project-setup.md
**Class points:** Simulator: ticks, faults, signals, actions

**Description**
Vendor the course simulator (`meridian/`) so the project does not depend on the course package and its heavy dependencies.

**Acceptance Criteria**
- [x] `uv run mrx-chaos` (or the copied CLI) runs a scenario with no model and no API key
- [x] Running the same scenario with the same seed twice gives the same output
- [x] The copied code is unchanged from the course repo, and its origin (repo path and commit) is recorded

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 0.2: ..."

**Labels:** setup, simulator
