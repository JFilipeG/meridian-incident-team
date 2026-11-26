# 08 · Step 2.1 — Measure the first request and choose what is always in context

**Type:** Task
**Project:** Meridian final project · Class 2: context engineering and tools
**Status:** To do
**Depends on:** 07-step-1.5-v1-runs.md
**Class points:** Context rot; what always enters, what only on demand

**Description**
Measure the tokens of the first model request and decide what stays in the instructions and what is fetched by tools.

**Acceptance Criteria**
- [ ] The token count of the first request on UC-01 is recorded before and after the change
- [ ] The instructions list only what is always needed; everything else is reachable through a tool

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 2.1: ..."

**Labels:** class-2, context
