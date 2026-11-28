# 09 · Step 2.2 — Add a log tool that returns templates with counts

**Type:** Task
**Project:** Meridian final project · Class 2: context engineering and tools
**Status:** Done
**Depends on:** 08-step-2.1-context-budget.md
**Class points:** Tools that summarize

**Description**
Instead of raw lines, the log tool groups lines into templates with a count and an example.

**Acceptance Criteria**
- [x] On a scenario with thousands of log lines, the tool returns at most a few dozen templates with counts (UC-07: 1,017 gateway lines → 4 templates, 468 tokens; cap 30, rare templates kept first)
- [x] The agent can still ask for raw lines of one template (`read_log_lines`)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 2.2: ..."

**Labels:** class-2, tools
