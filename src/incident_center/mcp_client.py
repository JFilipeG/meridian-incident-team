"""Step 3.2: connect the agent to MCP servers: our `incidents` server and two of the other teams' servers.

Class 3, catalog → request → result: an MCP client asks each server for its catalog (tool names, descriptions,
input schemas). PydanticAI turns that catalog into tools the model sees, exactly like the agent's own tools. When the
model calls one, the client sends the request to the server and passes the result back. The model never knows a tool
came from a server, so each tool name gets its server as prefix (tickets_search_issues): the model and the trace can
both tell where a tool came from.

Which servers, and why:
  - incidents (ours, step 3.1): report every event so alert, ticket and complaint become one incident;
  - tickets (Jira-like): find the existing ticket and the member complaint, comment on them;
  - monitoring (LogicMonitor-like): alerts, datapoints and logs as the monitoring team exposes them.
  - deployments is NOT connected: its restart_workload and rollback_deployment would bypass the idempotency keys of
    step 2.4. The agent keeps its own restart_instance and rollback_change.

The full catalogs of tickets and monitoring are exposed (32 tools, ~2.6k tokens on every request, some of them
risky: create_sdt silences alerts, add_watcher sends emails). Choosing only the tools a task needs is step 3.3.

All servers run in the same process, on the same simulator: a restart through the agent's own tool changes what
monitoring returns. Their calls are traced like the agent's other tools (server.tool in the simulator's trace).
"""

from __future__ import annotations

from typing import Any

from pydantic_ai.mcp import MCPToolset

from incident_center.incident_server import build_incident_server
from meridian.mcp_servers import build_servers
from meridian.tools import MeridianTools

CONNECTED = ("tickets", "monitoring")  # other teams' servers; deployments left out on purpose (see above)


def build_toolsets(tools: MeridianTools) -> list[Any]:
    """One prefixed MCP toolset per server, bound to this run's simulator."""
    servers = {**build_servers(tools, list(CONNECTED)), "incidents": build_incident_server(tools)}
    return [MCPToolset(server).prefixed(name) for name, server in servers.items()]
