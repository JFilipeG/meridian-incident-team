# 10 · Step 2.3 — Group alerts and add a runbook finder

**Type:** Task
**Project:** Meridian final project · Class 2: context engineering and tools
**Status:** Done
**Depends on:** 09-step-2.2-log-templates.md
**Class points:** Distractors; a growing tool catalog

**Description**
Group related alerts, and return only the runbook that applies to the component and symptom.

**Acceptance Criteria**
- [x] Duplicate alerts for one component are returned as one group with a count (UC-07: 202 alerts → 2 groups; offline)
- [x] The runbook finder returns one runbook (or none) for a component and symptom, not the whole list (chosen by running version: v2 at 2.4.0, v1 at 2.3.4, none at 2.5.0)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 2.3: ..."

**Labels:** class-2, tools
