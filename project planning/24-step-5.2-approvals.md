# 24 · Step 5.2 — Require approval for critical targets

**Type:** Task
**Project:** Meridian final project · Class 5: security
**Status:** Done
**Depends on:** 23-step-5.1-role-hook.md
**Class points:** Authentication, authorization, approval

**Description**
Actions on `matching-engine` and `reference-db` need a valid approval, checked in code at execution time.

**Acceptance Criteria**
- [x] Without approval, an action on a critical target is refused
- [x] An expired approval is refused
- [x] With a valid approval, the action runs once

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 5.2: ..."

**Labels:** class-5, security
