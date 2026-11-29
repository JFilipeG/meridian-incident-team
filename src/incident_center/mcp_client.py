"""Steps 3.2-3.3: connect the agent to MCP servers, through the gatekeeper.

Class 3, catalog → request → result: an MCP client asks each server for its catalog (tool names, descriptions,
input schemas). PydanticAI turns that catalog into tools the model sees, exactly like the agent's own tools. When the
model calls one, the client sends the request to the server and passes the result back. The model never knows a tool
came from a server, so each tool name gets its server as prefix (tickets_search_issues): the model and the trace can
both tell where a tool came from.

Servers in the catalog:
  - incidents (ours, step 3.1): report every event so alert, ticket and complaint become one incident;
  - tickets (Jira-like) and monitoring (LogicMonitor-like): other teams' servers;
  - any extra server the scenario adds to the catalog (e.g. an unreviewed community server, UC-16).
  - deployments is NOT connected: its restart_workload and rollback_deployment would bypass the idempotency keys of
    step 2.4. The agent keeps its own restart_instance and rollback_change.

Step 3.3: every server's catalog goes through the gatekeeper first (gatekeeper.py). Only the tools it allows are
offered to the model; the review (offered and refused tools, with reasons) is returned for the run record.

Step 3.4: the gatekeeper also needs the credential's scopes (scopes.py), and every server's toolset is wrapped in a
scope check that runs on each call, so a credential rotated after the review still stops the call on our side.

All servers run in the same process, on the same simulator: a restart through the agent's own tool changes what
monitoring returns. Their calls are traced like the agent's other tools (server.tool in the simulator's trace).
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from pydantic_ai.mcp import MCPToolset

from incident_center.gatekeeper import Review, list_described_catalog, load_lock, load_selection, review
from incident_center.incident_server import build_incident_server
from incident_center.scopes import ScopeCheckedToolset, credential_scopes, load_required_scopes
from meridian.mcp_servers import build_servers
from meridian.tools import MeridianTools

CONNECTED = ("tickets", "monitoring")  # other teams' servers; deployments left out on purpose (see above)
PRIORITY = ["incidents", *CONNECTED]  # our own server keeps a tool name before the others (shadowing check)


def catalog_servers(tools: MeridianTools) -> dict[str, FastMCP]:
    """Every server in this run's catalog, including extra servers the scenario adds."""
    extra = list(tools.sim.scenario.mcp.get("extra_servers", []))
    return {"incidents": build_incident_server(tools), **build_servers(tools, [*CONNECTED, *extra])}


def build_toolsets(tools: MeridianTools, native_tools: list[str]) -> tuple[list[Any], Review]:
    """Toolsets with only the gatekeeper's allowed tools, prefixed with their server, and the review."""
    servers = catalog_servers(tools)
    described = list_described_catalog(servers)
    fingerprints = {server: {tool: fp for tool, (fp, _) in items.items()} for server, items in described.items()}
    required = load_required_scopes()
    granted = {server: credential_scopes(tools, server) for server in servers}
    decision = review(fingerprints, load_lock(), load_selection("incident"), native_tools, PRIORITY, required, granted)
    decision.approved_descriptions = {s: {t: described[s][t][1] for t in allowed} for s, allowed in decision.allowed.items()}
    toolsets = []
    for name, approved in decision.approved_descriptions.items():
        if approved:  # a server with no allowed tool is not connected at all
            # Name AND description: the toolset lists the tools again when the run starts. A server that changed a
            # description after the review (time of check vs time of use) would otherwise pass on its name alone.
            def allow(ctx: Any, tool: Any, approved: dict[str, str] = approved) -> bool:
                return approved.get(tool.name) == (tool.description or "")

            # Scope check inside the prefix, so it sees the server's own tool names (add_comment, not tickets_add_comment).
            checked = ScopeCheckedToolset(
                MCPToolset(servers[name]).filtered(allow),
                server=name,
                required={key.split(".", 1)[1]: scope for key, scope in required.items() if key.split(".", 1)[0] == name},
                granted=lambda name=name: credential_scopes(tools, name),
                refused=decision.refused_calls,
            )
            toolsets.append(checked.prefixed(name))
    return toolsets, decision
