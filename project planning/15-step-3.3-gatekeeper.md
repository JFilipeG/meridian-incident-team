# 15 · Step 3.3 — Add a gatekeeper with a tool lockfile and tool selection

**Type:** Task
**Project:** Meridian final project · Class 3: MCP
**Status:** To do
**Depends on:** 14-step-3.2-mcp-client.md
**Class points:** Rug pull, shadowing, capability selection

**Description**
Approved tool descriptions are stored in a lockfile; changed or duplicate tools are refused; the agent gets only the tools its task needs.

**Acceptance Criteria**
- [ ] Given a server whose tool description changed since the lockfile, that tool is not offered to the agent
- [ ] Given two servers with a tool of the same name, the run refuses the shadowing tool
- [ ] The number of tools offered is recorded per run

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 3.3: ..."

**Labels:** class-3, mcp, security
