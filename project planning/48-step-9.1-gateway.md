# 48 · Step 9.1 — Put a gateway in front of every model call

**Type:** Task
**Project:** Meridian final project · Class 9: LLM gateway
**Status:** To do
**Depends on:** 47-step-8.6-v8-runs.md
**Class points:** Routing: no model, small or large; cache only when the answer is still true

**Description**
One function builds every model the agents use (agent roles and the instruction detector), from the per-role config of step 7.8, and logs each call with its role and model. Routing is that config; "no model" stays the code path where one exists (e.g. the code instruction detector). No response cache: an incident answer depends on the live state of the systems, so a stored answer is not still true. The decision is written in docs/EXPERIMENTS.md. An in-code gateway, not LiteLLM or a hosted gateway: the project is not deployed.

**Acceptance Criteria**
- [ ] Every model call in a run passes through the gateway and is logged with its role and model
- [ ] No module builds a model outside the gateway

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 9.1: ..."

**Labels:** class-9, gateway
