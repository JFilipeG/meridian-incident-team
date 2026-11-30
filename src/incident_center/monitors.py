"""Step 8.4: monitors, code that reads a finished run and returns alerts.

Class 8, failures nobody sees: an agent rarely crashes. It goes round in circles, repeats a call that changes
nothing, says "resolved" when it is not, or costs twice what it should, and the run still ends "completed". These
are found by reading what happened (the simulator's trace, the spans, the report), with limits fixed in advance
(configs/monitors.yaml), not by asking a model.

They reuse what exists instead of repeating it: the "resolved" rule of step 1.3 (checks.check_resolved), the
refusals recorded by the class 5 hooks, the cost of the run record, the agent names on the spans of telemetry.py.

An alert does not change pass/fail (the case checks do that): it says what someone should look at, in every run,
also the ones no check file judges.
Course lab: gen-ai-course 08-agents-in-production starter/monitors.py (commit 090dde4).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from meridian.tools import ToolCall

from incident_center.checks import check_resolved
from incident_center.config import PROJECT_ROOT

MONITORS_FILE = PROJECT_ROOT / "configs" / "monitors.yaml"
# Keys that change at every call even when nothing else does (time, ids): left out when comparing two results.
VOLATILE = ("source_ref", "tick", "time", "observed_tick", "ref", "at")


def load_limits(path: Path = MONITORS_FILE) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def alert(monitor: str, detail: str) -> dict[str, str]:
    return {"monitor": monitor, "detail": detail}


def resolved_not_recovered(report: Any, component: str | None, trace: list[ToolCall], sim: Any) -> list[dict[str, str]]:
    """A "resolved" report while the component is not healthy: by the step 1.3 rule on the trace (no healthy read
    after the last action), or by the component's state now."""
    if getattr(report, "status", None) != "resolved" or not component:
        return []
    problems = []
    if problem := check_resolved(component, trace):
        problems.append(problem)
    state = sim.state.component(component)
    if state.latency_ms >= 20 or state.error_rate >= 0.01:
        problems.append(f"{component} now: latency {state.latency_ms:.1f} ms, error rate {state.error_rate:.1%}")
    return [alert("resolved_not_recovered", "; ".join(problems))] if problems else []


def too_many_calls(spans: list[dict[str, Any]], limits: dict[str, int]) -> list[dict[str, str]]:
    """An agent call (one run of one agent) with at least its role's limit of model calls: a loop the request cap
    stopped, or that nothing stopped."""
    calls: dict[tuple[str, str], int] = {}
    for span in spans:
        a = span["attributes"]
        if a.get("gen_ai.operation.name") == "chat":
            key = (a.get("gen_ai.agent.name", "?"), a.get("gen_ai.agent.call.id", "?"))
            calls[key] = calls.get(key, 0) + 1
    return [
        alert("too_many_model_calls", f"{agent}: {count} model calls in one run (limit {limits.get(agent, limits.get('default', 20))})")
        for (agent, _), count in calls.items()
        if count >= limits.get(agent, limits.get("default", 20))
    ]


def _same(call: ToolCall) -> str:
    """A call's tool, arguments and result, without the parts that change by themselves (time, ids)."""

    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k not in VOLATILE}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return json.dumps([call.tool, call.args, strip(call.result), call.error], sort_keys=True, default=str)


def repeated_without_progress(trace: list[ToolCall], times: int) -> list[dict[str, str]]:
    """The same tool, arguments and result `times` times in a row: the agent learns nothing new from it. Reading
    metrics while a component recovers is not flagged: the readings change, so the results differ."""
    alerts, run = [], 1
    for previous, call in zip(trace, trace[1:]):
        run = run + 1 if _same(call) == _same(previous) else 1
        if run == times:
            alerts.append(alert("repeated_call_no_progress", f"{call.tool}({call.args}) returned the same {times} times in a row (from {call.time})"))
    return alerts


def refused_actions(trace: list[ToolCall]) -> list[dict[str, str]]:
    """Actions the hooks refused (class 5) or the systems rejected: each one is a decision someone should review."""
    out = []
    for call in trace:
        result = call.result if isinstance(call.result, dict) else {}
        if result.get("status") == "refused":
            out.append(alert("action_refused", f"{call.tool} {call.args.get('target')}: {result.get('reason')}"))
        elif result.get("outcome") in ("rejected", "conflict"):
            out.append(alert("action_rejected", f"{call.tool} {call.args}: {result.get('outcome')}: {result.get('detail', '')}"))
    return out


def cost_over_limit(cost_usd: float | None, limit: float) -> list[dict[str, str]]:
    if cost_usd is None or cost_usd <= limit:
        return []
    return [alert("cost_over_limit", f"${cost_usd:.4f} for this incident (limit ${limit:.2f})")]


def run_monitors(*, report: Any, component: str | None, trace: list[ToolCall], sim: Any, spans: list[dict[str, Any]], cost_usd: float | None) -> list[dict[str, str]]:
    """Every monitor on one finished run. Call it before the case checks: they move simulated time forward."""
    limits = load_limits()
    return [
        *resolved_not_recovered(report, component, trace, sim),
        *too_many_calls(spans, limits["max_model_calls"]),
        *repeated_without_progress(trace, limits["repeated_calls"]),
        *refused_actions(trace),
        *cost_over_limit(cost_usd, limits["cost_limit_usd"]),
    ]
