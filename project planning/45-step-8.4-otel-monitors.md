# 45 · Step 8.4 — Add OpenTelemetry traces and monitors

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** To do
**Depends on:** 44-step-8.3-recheck-approvals.md
**Class points:** Failures that only traces show; logs vs metrics vs traces; personal data in spans

**Description**
Turn on PydanticAI's OpenTelemetry instrumentation and export the spans to a local file per run (no collector or backend: the project is not deployed). Prompt and response content is left out of the spans (class 5). Monitors are code functions that read a run and return alerts; they reuse what already exists (recovery check, step 6.3 trajectory checks, run cost) instead of repeating it.

Monitors:
- reported resolved but not recovered;
- an agent with too many model calls in one run (loop);
- the same tool call repeated with no progress;
- refused or rejected actions;
- cost per incident over the limit.

**Acceptance Criteria**
- [ ] Each run writes its spans, with agent, model and tokens per span, and no prompt text
- [ ] A run that repeats the same tool call with no progress is flagged
- [ ] A resolved claim with unhealthy metrics is flagged
- [ ] No monitor fires on a passing run of UC-01
- [ ] The aggregates can show tokens and cost per agent role, from the spans

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.4: ..."

**Labels:** class-8, observability
