# 28a · Fix after step 5.6 — "Resolved" check with an instance name in the report

**Type:** Bug
**Project:** Meridian final project · Class 1: accepting the result
**Status:** To do
**Depends on:** 28-step-5.6-v5-runs.md
**Class points:** The harness decides whether to accept the result, from the trace

**Description**
When an incident has no alert, the "resolved" check uses the component the model writes in its report. In UC-25
(run 20261129-213404-s05-healthy-critical-restart-M-9c25ba) the model wrote `matching-engine-1`, an instance. Its
metrics reads were of `matching-engine` (tools take component names), so no read could ever match and the run ended
with no valid report after three healthy reads.

**Steps to Reproduce**
1. Run UC-25 (`s05-healthy-critical-restart`, no alert) on mini.
2. The model reads `matching-engine` metrics, then reports `resolved` with `component: matching-engine-1`.

**Expected:** the check maps the instance to its component and accepts the healthy reads.
**Actual:** "resolved needs a read_metrics of matching-engine-1" until the retries run out.

**Acceptance Criteria**
- [ ] Given no alert and a report naming an instance, the check uses that instance's component
- [ ] Given no alert and a report naming an unknown name, the model is told the valid component names
- [ ] Given an alert, the alert's component is still used, whatever the report says
- [ ] UC-25 rerun on mini ends with a valid report

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 5.6 fix: ..."

**Labels:** class-1, bug
