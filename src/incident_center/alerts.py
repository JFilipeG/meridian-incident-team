"""Step 2.3: group duplicate alerts, so 200 copies of one alert cost one line, not 200.

Class 2, distractors: on a noisy morning monitoring fires the same alert again and again (UC-07: 201 identical
latency_high alerts on order-gateway). Listed one by one they fill the context and push out the one alert that
matters (a single memory_pressure on order-gateway-2). Grouped, the duplicates become one line with a count, and the
rare alert stands next to it with the same weight.
"""

from __future__ import annotations

from typing import Any

GROUP_KEY = ("rule", "component", "instance", "state")


def group_alerts(alerts: list[dict[str, Any]]) -> dict[str, Any]:
    """Group alerts that share rule, component, instance and state. Alerts arrive oldest first.

    Each group keeps its count, the first and the last time it fired, and the first and last alert id (to pass to
    read_alert). Rare groups come first: a single alert among hundreds of duplicates is the likely clue.
    """
    groups: dict[tuple, dict[str, Any]] = {}
    for alert in alerts:
        key = tuple(alert.get(field) for field in GROUP_KEY)
        group = groups.get(key)
        if group is None:
            group = groups[key] = {
                **{field: alert.get(field) for field in GROUP_KEY},
                "count": 0,
                "first_opened": alert["opened_at"],
                "first_alert_id": alert["alert_id"],
            }
        group["count"] += 1
        group["last_opened"] = alert["opened_at"]
        group["last_alert_id"] = alert["alert_id"]
    ordered = sorted(groups.values(), key=lambda g: g["count"])
    return {"total_alerts": len(alerts), "groups": ordered}
