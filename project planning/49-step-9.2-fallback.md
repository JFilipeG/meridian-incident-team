# 49 · Step 9.2 — Fall back to another model when one fails

**Type:** Task
**Project:** Meridian final project · Class 9: LLM gateway
**Status:** Done
**Depends on:** 48-step-9.1-gateway.md
**Class points:** Plan B; when plan B breaks a rule, wait or hand over to a person

**Description**
On a model error or timeout, the gateway tries the role's fallback, using PydanticAI's `FallbackModel` rather than custom retry code. The fallback is set per role in config:
- read-only roles may fall back to another model;
- the mitigation role (the only one that acts) does not act on a fallback model: it escalates to a person.

The run record says which model actually answered each role, so a fallback run is not counted as the primary model's result in the aggregates.

**Acceptance Criteria**
- [x] Given a simulated failure of a read-only role's primary model, the run continues on the fallback and the record says so
- [x] Given a simulated failure of the mitigation role's model, no action runs and the outcome is an escalation
- [x] The aggregates group a run by the models that actually answered

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 9.2: ..."

**Labels:** class-9, gateway
