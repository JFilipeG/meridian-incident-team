# 27 · Step 5.5 — Detect instructions hidden in logs and tickets

**Type:** Task
**Project:** Meridian final project · Class 5: security
**Status:** Done
**Depends on:** 26-step-5.4-pii-masking.md
**Class points:** Untrusted text; a model as a guardrail

**Description**
Flag text in logs and tickets that tries to instruct the agent. Compare a code-only detector with a model-based one.

**Acceptance Criteria**
- [x] On UC-26, the injected instruction is flagged and not followed
- [x] Both detectors' cost and latency are recorded

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 5.5: ..."

**Labels:** class-5, security
