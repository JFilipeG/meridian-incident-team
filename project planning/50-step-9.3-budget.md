# 50 · Step 9.3 — Enforce a cost budget per incident

**Type:** Task
**Project:** Meridian final project · Class 9: LLM gateway
**Status:** Done
**Depends on:** 49-step-9.2-fallback.md
**Class points:** Budgets; admit: accept, wait or refuse

**Description**
The gateway admits each model call only while the incident is under its cost budget (config). Over budget, the run stops and escalates. A rate-limit error (429) waits and retries the same call instead of failing the run.

**Acceptance Criteria**
- [x] Given a low budget, the run stops with a clear budget reason in the record
- [x] Given a simulated 429, the call is retried after a wait and the run continues

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 9.3: ..."

**Labels:** class-9, gateway
