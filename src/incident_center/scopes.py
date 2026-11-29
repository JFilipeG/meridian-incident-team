"""Step 3.4: credential scopes. What the agent's credential lets each call do, checked on our side.

Class 3, authentication vs authorization: the credential says who is calling (authentication, already handled by
the transport); its scopes say what that caller may do (authorization). Other teams' servers check scopes on their
side and answer `insufficient_scope`. We check too, for three reasons:

  1. Selection: a tool the credential cannot use is not offered (gatekeeper.py). The model would only collect
     refusals and spend tokens and turns on them.
  2. Time of use: credentials are rotated. Every call is checked again when it is made (ScopeCheckedToolset), so a
     call the credential no longer allows never leaves our side.
  3. Confused deputy: our incidents server writes to the ticket system on the agent's behalf. It must use the
     agent's ticket scopes, never more, or a tickets:read credential could still comment through it.

A refusal is an answer, not a crash: the agent gets a clear error and a next step (continue, and escalate what it
could not do). Every refusal is counted in the run record (recorder.py).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic_ai.toolsets import WrapperToolset

from incident_center.config import PROJECT_ROOT
from meridian.mcp_servers import community, deployments, monitoring, tickets
from meridian.mcp_servers._base import settings_for
from meridian.tools import MeridianTools, ToolCall

SCOPES_FILE = PROJECT_ROOT / "configs" / "tool_scopes.yaml"

# Default credential of each other team's server. The scenario can replace it (a rotated credential, UC-17).
_SERVER_DEFAULTS = {
    "tickets": tickets.DEFAULTS,
    "monitoring": monitoring.DEFAULTS,
    "deployments": deployments.DEFAULTS,
    "ops-community": community.DEFAULTS,
}

INSUFFICIENT_SCOPE = "insufficient_scope"  # the error code the servers use; we answer with the same one
ESCALATE = "Do not retry. Continue without it, and list what could not be done in your report's escalations."


def load_required_scopes(path: Path = SCOPES_FILE) -> dict[str, str | None]:
    """{"server.tool": scope or None}, for the selected tools."""
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def credential_scopes(tools: MeridianTools, server: str) -> set[str] | None:
    """Scopes granted to the agent's credential for `server`, read now (not cached: see "time of use" above).

    In production this is the token's scope claim (token introspection); in the simulator it is the scenario's
    `mcp.credentials`. None = we hold no credential for that server, so anything that needs a scope is refused.
    """
    defaults = _SERVER_DEFAULTS.get(server)
    if defaults is None:
        return None
    return set(settings_for(tools, server, defaults).scopes)


def insufficient_scope(server: str, required: str, granted: set[str] | None) -> dict[str, Any]:
    """The refusal the agent sees: same shape as the servers' own, plus the next step."""
    return {
        "error": INSUFFICIENT_SCOPE,
        "message": f"The credentials used for the {server} server do not grant {required}.",
        "required_scope": required,
        "granted_scopes": sorted(granted or []),
        "next_step": ESCALATE,
    }


def count_server_refusals(trace: list[ToolCall]) -> int:
    """Refusals that reached the simulator's trace: a server answered insufficient_scope, or our incidents server
    could not update a ticket (its answer carries the refusal under ticket_update)."""
    count = 0
    for call in trace:
        result = call.result if isinstance(call.result, dict) else {}
        update = result.get("ticket_update")
        if call.error == INSUFFICIENT_SCOPE or (isinstance(update, dict) and update.get("error") == INSUFFICIENT_SCOPE):
            count += 1
    return count


@dataclass
class ScopeCheckedToolset(WrapperToolset[Any]):
    """Wraps one server's toolset: each call is checked against the credential's scopes before it is sent.

    The gatekeeper already hid the tools whose scope was not granted when the run started; this check covers what
    changes after that (a credential rotated mid-run). A refused call is answered here and never reaches the server.
    """

    server: str = ""
    required: dict[str, str | None] = field(default_factory=dict)  # tool (no server prefix) -> scope
    granted: Callable[[], set[str] | None] = lambda: None
    refused: list[str] = field(default_factory=list)  # "server.tool" of each refused call, for the run record

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: Any, tool: Any) -> Any:
        if name not in self.required:  # no declared scope: fail closed, as the gatekeeper does
            self.refused.append(f"{self.server}.{name}")
            return insufficient_scope(self.server, "a scope declared in configs/tool_scopes.yaml", None)
        scope = self.required[name]
        if scope is not None:
            granted = self.granted()
            if granted is None or scope not in granted:
                self.refused.append(f"{self.server}.{name}")
                return insufficient_scope(self.server, scope, granted)
        return await super().call_tool(name, tool_args, ctx, tool)
