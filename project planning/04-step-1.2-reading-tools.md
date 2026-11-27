# 04 · Step 1.2 — Add the reading tools and read a trace of UC-01

**Type:** Task
**Project:** Meridian final project · Class 1: agent harness
**Status:** Done, except a real-model trace (API key in .env still expired on 2026-11-27)
**Depends on:** 03-step-1.1-first-agent.md
**Class points:** Tools and the loop; reading a trace to diagnose

**Description**
Give the agent the alert, logs, links and changes tools, all read-only.

**Acceptance Criteria**
- [x] The agent can call each reading tool on UC-01 and every call shows in the trace (checked offline: a scripted model called all six; each appears in the simulator trace, one tick each)
- [x] Each tool has a description that says what it returns and when to use it
- [ ] A trace of one UC-01 run is saved and can be read step by step (model call → tool call → result) (renderer and saving work, including failed runs and rejections; a real mini trace is pending a valid key)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 1.2: ..."

**Labels:** class-1, tools
