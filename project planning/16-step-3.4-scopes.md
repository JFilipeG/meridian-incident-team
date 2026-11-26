# 16 · Step 3.4 — Check calls and credential scopes

**Type:** Task
**Project:** Meridian final project · Class 3: MCP
**Status:** To do
**Depends on:** 15-step-3.3-gatekeeper.md
**Class points:** Authentication, authorization, selection

**Description**
Each tool call is checked against the credential's scopes; a refused scope is returned to the agent as a clear error.

**Acceptance Criteria**
- [ ] A call outside the scope is refused and the agent continues or escalates
- [ ] Refusals are counted in the run record

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 3.4: ..."

**Labels:** class-3, security
