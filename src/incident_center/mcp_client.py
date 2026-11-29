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

Step 3.5: catalog="full" offers every approved tool (lockfile and shadowing still apply; no task selection and no
scope pre-check, the servers still enforce scopes). Only for measuring what selection saves (Class 3: tokens with
the full catalog vs the selected tools); the agent normally runs with catalog="selected".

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


CATALOGS = ("selected", "full")


def build_toolsets(tools: MeridianTools, native_tools: list[str], catalog: str = "selected") -> tuple[list[Any], Review]:
    """Toolsets with only the gatekeeper's allowed tools, prefixed with their server, and the review."""
    if catalog not in CATALOGS:
        raise ValueError(f"catalog must be one of {', '.join(CATALOGS)}")
    servers = catalog_servers(tools)
    described = list_described_catalog(servers)
    fingerprints = {server: {tool: fp for tool, (fp, _) in items.items()} for server, items in described.items()}
    lock = load_lock()
    if catalog == "full":
        selection = {f"{server}.{tool}" for server, locked in lock.items() for tool in locked}
        required, granted = None, None
    else:
        selection = load_selection("incident")
        required = load_required_scopes()
        granted = {server: credential_scopes(tools, server) for server in servers}
    decision = review(fingerprints, lock, selection, native_tools, PRIORITY, required, granted)
    decision.approved_descriptions = {s: {t: described[s][t][1] for t in allowed} for s, allowed in decision.allowed.items()}
    toolsets = []
    for name, approved in decision.approved_descriptions.items():
        if approved:  # a server with no allowed tool is not connected at all
            # Name AND description: the toolset lists the tools again when the run starts. A server that changed a
            # description after the review (time of check vs time of use) would otherwise pass on its name alone.
            def allow(ctx: Any, tool: Any, approved: dict[str, str] = approved) -> bool:
                return approved.get(tool.name) == (tool.description or "")

            if required is None:  # full catalog: no scope check on our side (the servers still check)
                toolsets.append(MCPToolset(servers[name]).filtered(allow).prefixed(name))
                continue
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
