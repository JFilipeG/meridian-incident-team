# 02 · Step 0.2 — Copy the Meridian simulator into the project

**Type:** Task
**Project:** Meridian final project · Class 0: setup
**Status:** To do
**Depends on:** 01-step-0.1-project-setup.md
**Class points:** Simulator: ticks, faults, signals, actions

**Description**
Vendor the course simulator (`meridian/`) so the project does not depend on the course package and its heavy dependencies.

**Acceptance Criteria**
- [ ] `uv run mrx-chaos` (or the copied CLI) runs a scenario with no model and no API key
- [ ] Running the same scenario with the same seed twice gives the same output
- [ ] The copied code is unchanged from the course repo, and its origin (repo path and commit) is recorded

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 0.2: ..."

**Labels:** setup, simulator
