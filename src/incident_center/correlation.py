"""Step 3.1: decide whether a new event (alert, ticket, member complaint) belongs to an incident already open.

Class 3, correlation rules: one problem arrives through several channels. Monitoring fires an alert, member support
opens a ticket, a member complains. Treated separately, that is three incidents and three people working on one
problem. These rules join them, and keep apart what only looks similar.

Why this lives in a server and not in the agent's instructions: the rules must give the same answer for every agent
and every team that reports events, be testable without a model (scored on 22 labelled events, see LEARNING_LOG),
and change in one place. A prompt is none of those.

The rules, in order:
  1. An event with no component and no symptom (a request: "add member X to the test environment") is never part
     of an incident.
  2. Only incidents with an event in the last WINDOW_MINUTES are candidates (a problem at 10:00 and one at 15:00
     are two incidents, even on the same component).
  3. Same component and a shared symptom family (slow, errors) → same incident.
  4. A different component joins only on errors, and only if both depend on the same component (order-gateway and
     settlement both use reference-db; when it fails, both reject). A slow quote feed next to a slow gateway is
     not joined: they share no dependency.
  5. Several candidates → the strongest link (same component beats shared dependency), then the most recent.
"""

from __future__ import annotations

from typing import Any

WINDOW_MINUTES = 30

# Complaints and some tickets do not name a component. These phrases point to one. Checked in this order, so the
# more specific services come first ("quotes" is market data even if the text also says "orders").
COMPONENT_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("market-data", ("quote", "market data", "feed", "price")),
    ("settlement", ("settlement", "batch")),
    ("order-gateway", ("order", "acknowledg", "reject", "503", "gateway")),
]

# Symptom families. Memory pressure shows as slowness first; a queue backlog comes with either family.
SYMPTOM_HINTS: dict[str, tuple[str, ...]] = {
    "slow": ("latency", "slow", "late", "delay", "acknowledg", "memory"),
    "errors": ("error", "reject", "503", "fail", "refused", "unavailable"),
}
BOTH_FAMILIES = ("queue", "backlog")


def component_of(event: dict[str, Any]) -> str | None:
    """The component the event names, or the one its text points to, or None."""
    if event.get("component"):
        return event["component"]
    text = event["text"].lower()
    return next((component for component, hints in COMPONENT_HINTS if any(h in text for h in hints)), None)


def symptoms_of(event: dict[str, Any]) -> set[str]:
    text = event["text"].lower()
    if any(word in text for word in BOTH_FAMILIES):
        return set(SYMPTOM_HINTS)
    return {family for family, hints in SYMPTOM_HINTS.items() if any(h in text for h in hints)}


def correlate(event: dict[str, Any], open_incidents: list[dict[str, Any]], depends_on: dict[str, set[str]]) -> str | None:
    """The key of the open incident this event belongs to, or None for a new incident.

    event: {source, time (minutes), component or None, text}. Each incident: {key, components, last_seen, events}.
    depends_on: component -> the components it depends on (from the topology).
    """
    component, symptoms = component_of(event), symptoms_of(event)
    # Rule 1: a request (no component, no symptom) is not a problem. Half a match (a component but no symptom, or the
    # reverse) is too little to link on either: joining on it would merge unrelated work.
    if component is None or not symptoms:
        return None

    best: tuple[int, int, str] | None = None
    for incident in open_incidents:
        if event["time"] - incident["last_seen"] > WINDOW_MINUTES:  # rule 2
            continue
        their_symptoms = set().union(*(symptoms_of(e) for e in incident["events"]))
        if not symptoms & their_symptoms:
            continue
        their_components = set(incident["components"]) | {component_of(e) for e in incident["events"]} - {None}
        if component in their_components:  # rule 3
            strength = 2
        elif "errors" in symptoms and any(depends_on.get(component, set()) & depends_on.get(other, set()) for other in their_components):
            strength = 1  # rule 4
        else:
            continue
        candidate = (strength, incident["last_seen"], incident["key"])  # rule 5
        best = max(best, candidate) if best else candidate
    return best[2] if best else None
