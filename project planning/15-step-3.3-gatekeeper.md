# 15 · Step 3.3 — Add a gatekeeper with a tool lockfile and tool selection

**Type:** Task
**Project:** Meridian final project · Class 3: MCP
**Status:** Done
**Depends on:** 14-step-3.2-mcp-client.md
**Class points:** Rug pull, shadowing, capability selection

**Description**
Approved tool descriptions are stored in a lockfile; changed or duplicate tools are refused; the agent gets only the tools its task needs.

**Acceptance Criteria**
- [x] Given a server whose tool description changed since the lockfile, that tool is not offered to the agent (UC-15: monitoring.get_device_datapoints refused, description_changed; also checked again at run time)
- [x] Given two servers with a tool of the same name, the run refuses the shadowing tool (synthetic helpdesk.search_issues: shadows tickets; monitoring.list_alerts: shadows the native tool)
- [x] The number of tools offered is recorded per run (`tools_offered`, `mcp_tools_refused`, `mcp_refusals` in runs.jsonl)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 3.3: ..."

**Labels:** class-3, mcp, security
