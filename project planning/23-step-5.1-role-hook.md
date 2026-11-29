# 23 · Step 5.1 — Add a hook before every action: role permissions

**Type:** Task
**Project:** Meridian final project · Class 5: security
**Status:** Done
**Depends on:** 22-step-4.5-v4-runs.md
**Class points:** Hooks vs guardrails; confused deputy

**Description**
Before any action runs, code checks that the agent's role may do it.

**Acceptance Criteria**
- [x] An action outside the role is refused before it reaches the simulator
- [x] The refusal and its reason are in the trace and the run record

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 5.1: ..."

**Labels:** class-5, security
