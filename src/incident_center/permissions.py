"""Step 5.1: a hook before every action that checks the role's permissions. The model cannot skip it.

Class 5, hooks vs guardrails: a guardrail checks content going into or out of the model (step 5.4, 5.5); a hook runs
at a fixed point of every run, whatever the model decides. "May this action happen?" is a hook: PydanticAI calls
`before_tool_execute` before any tool runs, and raising SkipToolExecution replaces the tool's result, so a refused
action never reaches the simulator. The tools themselves stay free of controls.

Confused deputy: the agent must use the rights of the person it acts for, not its own. Otherwise a first-line user
asking an agent that runs with on-call rights gets on-call powers through it. So the run's identity is the
requester's (the scenario's `actor`, see cli.py), and the permission is checked for that role.

The refusal is recorded in the simulator's trace (like any call: it costs a tick and counts as an error) and in the
run record (`refusals`), with the reason.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic_ai.capabilities import Hooks
from pydantic_ai.exceptions import SkipToolExecution

from incident_center.config import PROJECT_ROOT

PERMISSIONS_FILE = PROJECT_ROOT / "configs" / "permissions.yaml"

# The agent's tools that change the system, and the argument naming their target.
ACTIONS = {"restart_instance": "instance_id", "rollback_change": "change_id"}
REFUSED_BY = "permissions"


def load_permissions(path: Path = PERMISSIONS_FILE) -> dict[str, dict[str, str]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]


def target_critical(state: Any, action: str, target: str) -> bool | None:
    """Whether the action's target belongs to a critical component; None if the target does not exist."""
    try:
        if action == "restart_instance":
            return state.instance(target)[0].critical
        if action == "rollback_change":
            return state.component(state.change(target).component).critical
    except KeyError:
        return None
    return None


def permission_denial(role: str, action: str, critical: bool | None, permissions: dict[str, dict[str, str]]) -> str | None:
    """Why `role` may not do `action` on this target, or None if it may. Fails closed on anything unknown."""
    allowed = permissions.get(role, {}).get(action)
    if allowed is None:
        return f"Role {role} may not {action}."
    if critical is None:
        return None  # the target does not exist: the executor rejects it with its own message
    if critical and allowed != "any":
        return f"Role {role} may {action} only on noncritical components; this target is critical. Escalate to on-call."
    return None


async def check_permission(ctx: Any, *, call: Any, tool_def: Any, args: dict[str, Any]) -> dict[str, Any]:
    """before_tool_execute hook: refuse an action the requester's role may not take, before it runs."""
    if call.tool_name not in ACTIONS:
        return args
    deps = ctx.deps
    sim = deps.tools.sim
    target = str(args.get(ACTIONS[call.tool_name], ""))
    role = deps.identity["role"]
    reason = permission_denial(role, call.tool_name, target_critical(sim.state, call.tool_name, target), load_permissions())
    if reason is None:
        return args
    refusal = {"status": "refused", "refused_by": REFUSED_BY, "error": "permission_denied", "role": role, "reason": reason}
    # Into the simulator's trace (not to the executor): the trace is the record of what was tried, and refused.
    deps.tools.record_call(call.tool_name, {"target": target, "role": role}, lambda: refusal)
    raise SkipToolExecution(refusal)


def count_refusals(trace: list[Any]) -> int:
    return sum(1 for c in trace if isinstance(c.result, dict) and c.result.get("refused_by") == REFUSED_BY)


HOOKS = Hooks(before_tool_execute=check_permission)
