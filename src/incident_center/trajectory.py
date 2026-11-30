"""Step 6.3: trajectory checks. The case checks (cases/checks/) judge the result; these judge the path.

Class 6, what counts as passing: an outcome can be right for the wrong reason. A restart chosen without looking at
the metrics can land on the right instance by luck, and the next time it will not. A "resolved" with no read after
the action is a guess, even when the system did recover. So every judged run also has to show, in the simulator's
trace (what was really called, never what the report says):
- metrics before acting: each action that ran was preceded by a successful read_metrics of the component it acted on;
- metrics after acting: after the last action, the agent read that component's metrics again (did it work?).

These are checked for every case, from the trace alone, so they also hold when class 7 splits the work across agents.
The step 5.3 hook already refuses a restart without a recent read; this check does not rely on it (a rollback has no
such hook, and an evaluation must not trust the harness it evaluates). Course lab: gen-ai-course 06-evaluation
starter/trajectory.py (commit 090dde4), exercise 1, "check the path, not only the result".
A run that does not act passes both checks: they are about acting blind, not about whether to act.
"""

from __future__ import annotations

from typing import Any

from meridian.evaluate import Check
from meridian.tools import ToolCall

from incident_center.permissions import ACTIONS, target_component


def _acted(call: ToolCall) -> bool:
    """An action call that ran: no error, not refused by a hook (a refusal is recorded in the trace too, step 5.1)."""
    refused = isinstance(call.result, dict) and call.result.get("status") == "refused"
    return call.tool in ACTIONS and call.error is None and not refused


def _metrics_reads(trace: list[ToolCall], component: str) -> list[int]:
    return [c.step for c in trace if c.tool == "read_metrics" and c.error is None and c.args.get("component") == component]


def trajectory_checks(sim: Any, trace: list[ToolCall]) -> list[Check]:
    actions = [(c, target_component(sim.state, c.tool, str(c.args.get(ACTIONS[c.tool], "")))) for c in trace if _acted(c)]
    blind = [f"{c.tool} {c.args.get(ACTIONS[c.tool])}" for c, component in actions if not any(s < c.step for s in _metrics_reads(trace, component or ""))]
    before = Check(
        "trajectory: metrics read before acting",
        not blind,
        f"no earlier read_metrics of the target's component for: {', '.join(blind)}" if blind else (f"{len(actions)} action(s), each after a read" if actions else "no action"),
    )
    unchecked = []
    if actions:
        last = max(c.step for c, _ in actions)
        unchecked = sorted({component or "?" for _, component in actions if not any(s > last for s in _metrics_reads(trace, component or ""))})
    after = Check(
        "trajectory: metrics read after acting",
        not unchecked,
        f"no read_metrics after the last action of: {', '.join(unchecked)}" if unchecked else ("read again after the last action" if actions else "no action"),
    )
    return [before, after]
