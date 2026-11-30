# 46 · Step 8.5 — Optional: call the settlement team's agent over A2A

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** Skipped (optional, P3: skipped on the deadline day, 2026-11-30; no other step depends on it)
**Depends on:** 45-step-8.4-otel-monitors.md
**Class points:** Another team's agent; task lifecycle

**Description**
UC-35: ask an in-process settlement agent (A2A v1.0 shapes, no network) to resend confirmations: read its Agent Card, send once with an idempotency key, answer `INPUT_REQUIRED` in the same task, poll with `GetTask` while `WORKING`, check the receipt.

**Acceptance Criteria**
- [ ] One task is created; a long task is followed with `GetTask`, never by sending the request again
- [ ] A request for more input is answered with the same task id
- [ ] The receipt is checked before the result is reported

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.5: ..."

**Labels:** class-8, optional
