"""Checks the harness runs on the agent's final report. Step 1.3: "resolved" must be backed by fresh, healthy metrics.

Class 1 (accepting the result): the model's claim is an input, not the outcome. The harness decides whether to
accept it, using the run's own tool trace, which the model cannot edit. If the check fails, the model is told why
and asked again (ModelRetry), so it can read the metrics it skipped or change its status.
"""

from __future__ import annotations

from typing import Any

from meridian.tools import ToolCall

# Recovery criterion from the runbook (meridian/data/runbooks/order-gateway-latency-v2.md, point 4):
# latency below 20 ms and error rate below 1% in 3 consecutive readings taken after the action.
MAX_LATENCY_MS = 20.0
MAX_ERROR_RATE = 0.01  # the simulator reports error_rate as a fraction: 0.01 = 1%
HEALTHY_READINGS = 3

# Tools that change the system. Metrics read before one of these say nothing about the state after it.
# None are given to the agent yet (actions arrive in step 2.4); listed now so the rule is already right then.
ACTION_TOOLS = {"restart_instance", "restart_service", "rollback_change"}


def _unhealthy(reading: dict[str, Any]) -> bool:
    return reading["latency_ms"] >= MAX_LATENCY_MS or reading["error_rate"] >= MAX_ERROR_RATE


def check_resolved(component: str, trace: list[ToolCall]) -> str | None:
    """Return why a "resolved" claim for `component` is not supported by the trace, or None if it is.

    Uses only the latest successful read_metrics of that component: an older healthy read does not prove the
    component is still healthy ("fresh"). The message is written for the model: it says what to do next.
    """
    last_action = max((call.step for call in trace if call.tool in ACTION_TOOLS), default=0)
    reads = [
        call
        for call in trace
        if call.tool == "read_metrics" and call.error is None and call.args.get("component") == component
    ]
    if not reads or reads[-1].step < last_action:
        when = " after the last action" if last_action else ""
        return (
            f'"resolved" needs a read_metrics of {component}{when}. '
            f"Read the metrics (window_ticks >= {HEALTHY_READINGS}) before reporting resolved."
        )

    latest = reads[-1]
    # Readings taken before the last action do not count, even if they arrive in this window.
    action_tick = next((call.tick for call in trace if call.step == last_action), -1)
    readings = [r for r in latest.result["readings"] if r["tick"] > action_tick][-HEALTHY_READINGS:]
    if len(readings) < HEALTHY_READINGS:
        return (
            f'"resolved" needs {HEALTHY_READINGS} readings of {component} after the last action; the latest '
            f"read_metrics has {len(readings)}. Read again with window_ticks >= {HEALTHY_READINGS}."
        )

    bad = [r for r in readings if _unhealthy(r)]
    if bad:
        worst = bad[-1]
        return (
            f'"resolved" rejected: the latest metrics of {component} are not healthy (at {worst["time"]}: '
            f'latency {worst["latency_ms"]} ms, error rate {worst["error_rate"]:.1%}). Healthy means latency '
            f"< {MAX_LATENCY_MS:g} ms and error rate < {MAX_ERROR_RATE:.0%} in the last {HEALTHY_READINGS} "
            "readings. Report unresolved, or read the metrics again if you expect it has recovered."
        )
    return None
