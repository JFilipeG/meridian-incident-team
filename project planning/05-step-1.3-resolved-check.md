# 05 · Step 1.3 — Check in code that "resolved" needs healthy metrics

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** Done
**Depends on:** 04-step-1.2-reading-tools.md
**Class points:** Accepting the result: the harness decides, not the model

**Description**
The agent's report can claim "resolved" only if a fresh `read_metrics` after the last action shows the component healthy.

**Acceptance Criteria**
- [x] Given a report that claims resolved, when the latest metrics are unhealthy, the claim is rejected and the model is asked to correct it (offline, scripted model: rejected, corrected to unresolved; a model that insists fails after 2 retries)
- [x] Given a report that claims resolved with no metrics read after the last action, the claim is rejected (offline: no read, fewer than 3 readings, only another component, read before an action)
- [x] Rejections are visible in the trace (`REJECTED final_result (model_retry, attempt n/2)`). Real mini run `results/traces/20261128-110150-s01-gateway-latency-default-9c49e1.md`: reported unresolved, no rejection needed

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 1.3: ..."

**Labels:** class-1, verification
