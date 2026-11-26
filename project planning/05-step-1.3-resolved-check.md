# 05 · Step 1.3 — Check in code that "resolved" needs healthy metrics

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** To do
**Depends on:** 04-step-1.2-reading-tools.md
**Class points:** Accepting the result: the harness decides, not the model

**Description**
The agent's report can claim "resolved" only if a fresh `read_metrics` after the last action shows the component healthy.

**Acceptance Criteria**
- [ ] Given a report that claims resolved, when the latest metrics are unhealthy, the claim is rejected and the model is asked to correct it
- [ ] Given a report that claims resolved with no metrics read after the last action, the claim is rejected
- [ ] Rejections are visible in the trace

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 1.3: ..."

**Labels:** class-1, verification
