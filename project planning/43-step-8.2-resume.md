# 43 · Step 8.2 — Resume from the systems' action history

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** To do
**Depends on:** 42-step-8.1-checkpoint.md
**Class points:** The truth after a crash is in the systems; idempotency keys

**Description**
On resume, compare the checkpoint with the systems' action history (`action_status(key)` from step 2.4) instead of trusting the checkpoint's status. A step found in the history is skipped; a step not found is retried with the same key it was saved with. Only the remaining steps go to the mitigation agent.

**Acceptance Criteria**
- [ ] UC-32: given a crash after step 1, the resumed run skips step 1 and finishes the rest
- [ ] UC-33: given a crash after an action ran but before it was saved (`started` in the checkpoint), the resumed run does not repeat the effect
- [ ] A retried step uses the same idempotency key as the first attempt

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.2: ..."

**Labels:** class-8, resume
