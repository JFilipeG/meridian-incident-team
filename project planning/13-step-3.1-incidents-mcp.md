# 13 · Step 3.1 — Build an MCP incidents server with FastMCP

**Type:** Task
**Project:** Meridian final project · Class 3: MCP
**Status:** Done
**Depends on:** 12-step-2.5-v2-runs.md
**Class points:** When MCP is worth it; correlation rules

**Description**
An MCP server that groups alerts, tickets and complaints into incidents.

**Acceptance Criteria**
- [x] The server starts and lists its tools (`report_event`, `list_incidents`, over a FastMCP in-memory client)
- [x] Given a scenario with an alert, a ticket and a complaint about the same component, the server returns one incident linking all three (UC-13: ALR-1001 and MEM-1187 join MRX-2210; correlation F1 1.00 on the course's 22 events)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 3.1: ..."

**Labels:** class-3, mcp
