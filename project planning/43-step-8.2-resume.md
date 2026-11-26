# 43 · Step 8.2 — Resume from the systems' action history

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** To do
**Depends on:** 42-step-8.1-checkpoint.md
**Class points:** The truth after a crash is in the systems

**Description**
On resume, read the action history and reuse idempotency keys instead of trusting the checkpoint alone.

**Acceptance Criteria**
- [ ] Given a crash after an action ran, the resumed run does not repeat the effect

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.2: ..."

**Labels:** class-8, resume
