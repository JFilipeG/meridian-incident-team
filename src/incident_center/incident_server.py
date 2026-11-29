"""Step 3.1: the `incidents` MCP server. Report an event; the server attaches it to its incident or opens one.

Class 3, when MCP is worth it: the incident registry is shared. Several agents (and, later, people and other teams'
tools) report events into it, and all must see the same incidents and get the same grouping. As an MCP server it
has one owner, one place for the rules (correlation.py), a catalog any MCP client can read, and calls that can be
checked and scoped (3.3, 3.4). Inside one agent's prompt it would be none of that.

The server runs in-process against the simulator (FastMCP, no network). Incidents are tickets in the simulator's
ticket system (project MRX, type Incident): the server seeds its registry from those already open, comments on an
incident when an event joins it, and creates a ticket for a new one. Every call goes through record_call, so it is
in the trace and costs a tick, like the agent's other tools.

Step 3.4, confused deputy (Class 3, authorization): the server writes tickets on the agent's behalf, so it uses the
agent's ticket scopes (scopes.py), read at each call. Without tickets:comment the event still joins its incident in
the registry, but the ticket is not touched; without tickets:create a new incident gets a local key. Either way the
answer carries the refusal under ticket_update, so the agent can continue and escalate the ticket update.
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from incident_center.correlation import correlate
from incident_center.scopes import credential_scopes, insufficient_scope
from meridian.tools import MeridianTools

SOURCES = ("monitoring", "ticket", "complaint")


def _minute(tools: MeridianTools, tick: int) -> int:
    """Simulated minutes, the time unit of the correlation rules. Absolute, not "since midnight": the rules compare
    differences, and a wrap at midnight would make 00:10 look like it came before 15:00 of the day before (a negative
    gap that passes the 30-minute window)."""
    return tools.sim.clock.minutes_at(tick)


def _seed_registry(tools: MeridianTools) -> dict[str, dict[str, Any]]:
    """Incident tickets already open when the server starts, as incidents the rules can attach events to."""
    registry: dict[str, dict[str, Any]] = {}
    for ticket in tools.sim.tickets.tickets:
        if ticket.project != "MRX" or ticket.issue_type != "Incident" or ticket.status in ("Resolved", "Closed"):
            continue
        seen = _minute(tools, ticket.created_tick)
        event = {"source": "ticket", "ref": ticket.key, "time": seen, "component": ticket.component, "text": f"{ticket.summary}. {ticket.description}"}
        registry[ticket.key] = {
            "key": ticket.key,
            "components": [ticket.component] if ticket.component else [],
            "first_seen": seen,
            "last_seen": seen,
            "events": [event],
        }
    return registry


def build_incident_server(tools: MeridianTools) -> FastMCP:
    """An `incidents` server bound to one simulator run."""
    server = FastMCP("incidents", instructions="Registry of the incidents handled by the operations team.", version="0.1.0")
    registry = _seed_registry(tools)
    sim = tools.sim
    depends_on = {name: set(component.depends_on) for name, component in sim.state.components.items()}
    # An instance name (order-gateway-2) is reported as its component, so it can match that component's incident.
    owner_of = {i.instance_id: name for name, c in sim.state.components.items() for i in c.instances}

    def ticket_write(scope: str) -> dict[str, Any] | None:
        """None if the agent's ticket credential grants `scope` now; otherwise the refusal to return."""
        granted = credential_scopes(tools, "tickets")
        return None if granted is not None and scope in granted else insufficient_scope("tickets", scope, granted)

    # The descriptions are the contract the model reads in the catalog (Class 3: catalog -> request -> result).
    @server.tool(
        description=(
            "Report one event you are handling: a monitoring alert, a ticket or a member complaint. The server attaches "
            "it to the open incident it belongs to (same problem, from any source) or opens a new incident ticket. "
            "source: monitoring, ticket or complaint. text: the event as written (alert rule and value, ticket summary, "
            "complaint text). component: the affected component, if the event names one. ref: the alert id or ticket "
            "key, if any. Returns the incident key and whether the event joined an existing incident; ticket_update "
            "appears only if the incident ticket could not be updated. Report each event once; do not create incident "
            "tickets yourself."
        ),
        run_in_thread=False,
    )
    def report_event(source: str, text: str, component: str | None = None, ref: str | None = None) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            if source not in SOURCES:
                raise KeyError(f"source must be one of {', '.join(SOURCES)}")
            component_name = owner_of.get(component, component) if component else None
            event = {"source": source, "ref": ref, "time": _minute(tools, sim.state.tick), "component": component_name, "text": text}
            key = correlate(event, list(registry.values()), depends_on)
            if key is not None:
                incident = registry[key]
                incident["events"].append(event)
                incident["last_seen"] = event["time"]
                if component_name and component_name not in incident["components"]:
                    incident["components"].append(component_name)
                update = ticket_write("tickets:comment")
                if update is None:
                    sim.tickets.comment(key, f"[{source}{' ' + ref if ref else ''}] {text}", tools.actor, sim.state.tick, sim.clock)
                answer = {"incident": key, "joined_existing": True, "events_in_incident": len(incident["events"])}
                return {**answer, "ticket_update": update} if update else answer
            update = ticket_write("tickets:create")
            if update is None:
                key = sim.tickets.create(
                    {"project": "MRX", "issue_type": "Incident", "summary": text[:80], "description": f"[{source}{' ' + ref if ref else ''}] {text}", "component": component_name},
                    tools.actor,
                    sim.state.tick,
                    sim.clock,
                ).key
            else:
                key = f"LOCAL-{len(registry) + 1}"  # registered here only; no ticket exists for it
            registry[key] = {"key": key, "components": [component_name] if component_name else [], "first_seen": event["time"], "last_seen": event["time"], "events": [event]}
            answer = {"incident": key, "joined_existing": False, "events_in_incident": 1}
            return {**answer, "ticket_update": update} if update else answer

        return tools.record_call("incidents.report_event", {"source": source, "text": text, "component": component, "ref": ref}, run)

    @server.tool(
        description="List the open incidents: key, components, first and last event time (minutes since midnight), and the "
        "events in each (source, ref, text).",
        run_in_thread=False,
    )
    def list_incidents() -> dict[str, Any]:
        def run() -> dict[str, Any]:
            return {
                "incidents": [
                    {**{k: v for k, v in incident.items() if k != "events"}, "events": [{k: e[k] for k in ("source", "ref", "text")} for e in incident["events"]]}
                    for incident in registry.values()
                ]
            }

        return tools.record_call("incidents.list_incidents", {}, run)

    return server
