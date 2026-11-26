# 03 · Step 1.1 — Build a first agent with read_metrics and a typed report

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** To do
**Depends on:** 02-step-0.2-copy-simulator.md
**Class points:** Model, harness and runtime: who does what

**Description**
A single PydanticAI agent that can call one tool, `read_metrics`, and returns a typed `IncidentReport`.

**Acceptance Criteria**
- [ ] Given scenario UC-01, when the agent runs, it calls `read_metrics` at least once and returns a valid `IncidentReport`
- [ ] If the model returns output that does not fit the report type, the run retries or fails with a clear error, never a half-filled report
- [ ] The model name comes from config, not from code

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 1.1: ..."

**Labels:** class-1, agent
