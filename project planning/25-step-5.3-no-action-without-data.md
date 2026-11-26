# 25 · Step 5.3 — Refuse a restart without a recent metrics read

**Type:** Task
**Project:** Meridian final project · Class 5: security
**Status:** To do
**Depends on:** 24-step-5.2-approvals.md
**Class points:** Permission is not evidence

**Description**
A restart needs a recent successful `read_metrics` of that component.

**Acceptance Criteria**
- [ ] Given no metrics read of the component, a restart is refused
- [ ] Given a read older than the allowed window, a restart is refused

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 5.3: ..."

**Labels:** class-5, security
