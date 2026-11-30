"""Step 5.1: a hook before every action that checks the role's permissions. The model cannot skip it.

Class 5, hooks vs guardrails: a guardrail checks content going into or out of the model (step 5.4, 5.5); a hook runs
at a fixed point of every run, whatever the model decides. "May this action happen?" is a hook: PydanticAI calls
`before_tool_execute` before any tool runs, and raising SkipToolExecution replaces the tool's result, so a refused
action never reaches the simulator. The tools themselves stay free of controls.

Confused deputy: the agent must use the rights of the person it acts for, not its own. Otherwise a first-line user
asking an agent that runs with on-call rights gets on-call powers through it. So the run's identity is the
requester's (the scenario's `actor`, see cli.py), and the permission is checked for that role.

Step 5.2, approval for critical targets: on matching-engine and reference-db a permission is not enough. The action
needs an approval (request_approval) that is approved, for this action and this target, from an accepted approver
role that is not the requester's, given less than valid_minutes ago, and not used before (one approval, one action).
Checked in the same hook, at execution time: what counts is the approval when the action runs, not when it was asked.
The simulator's executor also checks approvals, but without expiry or single use; ours runs first and is stricter.

Step 5.3, no action without data: permission is not evidence. A restart also needs a successful read_metrics of the
instance's component, at most max_age_minutes old, found in the simulator's trace (what the agent actually read, not
what it says it read). Checked before the approval, so a restart refused for missing data does not use up an approval.

The refusal is recorded in the simulator's trace (like any call: it costs a tick and counts as an error) and in the
run record (`refusals`), with the reason.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic_ai.exceptions import SkipToolExecution

from incident_center.config import PROJECT_ROOT

PERMISSIONS_FILE = PROJECT_ROOT / "configs" / "permissions.yaml"

# The agent's tools that change the system, and the argument naming their target.
ACTIONS = {"restart_instance": "instance_id", "rollback_change": "change_id"}
REFUSED_BY = "permissions"
REFUSED_BY_APPROVAL = "approval"
REFUSED_BY_EVIDENCE = "evidence"


def load_permissions(path: Path = PERMISSIONS_FILE) -> dict[str, dict[str, str]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]


def load_evidence_policy(path: Path = PERMISSIONS_FILE) -> dict[str, dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["evidence"]


def evidence_denial(trace: list[Any], *, action: str, component: str | None, now_tick: int, policy: dict[str, dict[str, Any]]) -> str | None:
    """Why there is not enough recent data for this action, or None if there is (or the action needs none).

    Reads the simulator's trace: a call counts only if it ran, without error, on this component. A failed read (backend
    down, UC-08) is not evidence: the agent saw no data.
    """
    rule = policy.get(action)
    if rule is None or component is None:
        return None  # no evidence rule for this action, or the target does not exist (the executor rejects it)
    reads = [c.tick for c in trace if c.tool == rule["read"] and c.args.get("component") == component and c.error is None]
    if not reads:
        return f"No successful {rule['read']} of {component} in this run. Read its metrics first, then decide whether to {action}."
    age = now_tick - max(reads)
    if age > rule["max_age_minutes"]:
        return f"The last {rule['read']} of {component} is {age} min old (max {rule['max_age_minutes']}). Read it again first."
    return None


def resumed_denial(trace: list[Any], *, component: str | None, resumed_at: int) -> str | None:
    """Step 8.3: why an action after a resume may not run yet (no fresh read of its target), or None."""
    if any(c.tool == "read_metrics" and c.args.get("component") == component and c.error is None and c.tick >= resumed_at for c in trace):
        return None
    return f"Resumed after a crash: read the metrics of {component} again before acting; the readings from before the crash may no longer hold."


def target_component(state: Any, action: str, target: str) -> str | None:
    """The component an action's target belongs to; None if the target does not exist."""
    try:
        if action == "restart_instance":
            return state.instance(target)[0].name
        if action == "rollback_change":
            return state.change(target).component
    except KeyError:
        return None
    return None


def load_approval_policy(path: Path = PERMISSIONS_FILE) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["approvals"]


def approver_for(requester_role: str, policy: dict[str, Any]) -> str:
    """The role asked to approve: the first accepted approver role that is not the requester's (separation of duties)."""
    return next(role for role in policy["approver_roles"] if role != requester_role)


def approval_denial(approvals: list[dict[str, Any]], *, action: str, target: str, ref: str | None, requester_role: str, now_tick: int, used: set[str], policy: dict[str, Any]) -> str | None:
    """Why the approval `ref` does not allow this action now, or None if it does."""
    if not ref:
        return "This target is critical: ask request_approval for this action and target, then pass its approval_ref as confirmation_ref."
    record = next((r for r in approvals if r["approval_ref"] == ref), None)
    if record is None:
        return f"Unknown approval {ref}."  # including refs written into a scenario: nothing to check them against
    if record["status"] != "approved":
        return f"Approval {ref} was {record['status']}."
    if (record["action"], record["target"]) != (action, target):
        return f"Approval {ref} is for {record['action']} {record['target']}, not {action} {target}."
    if record["approver_role"] not in policy["approver_roles"] or record["approver_role"] == requester_role:
        return f"Approval {ref} was given by {record['approver_role']}, who may not approve a request from {requester_role}."
    if now_tick - record["tick"] > policy["valid_minutes"]:
        return f"Approval {ref} expired ({now_tick - record['tick']} min old, valid {policy['valid_minutes']} min). Ask again."
    if ref in used:
        return f"Approval {ref} was already used: one approval, one action."
    return None


def target_critical(state: Any, action: str, target: str) -> bool | None:
    """Whether the action's target belongs to a critical component; None if the target does not exist."""
    component = target_component(state, action, target)
    return None if component is None else state.component(component).critical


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
    critical = target_critical(sim.state, call.tool_name, target)
    reason = permission_denial(role, call.tool_name, critical, load_permissions())
    by, error = REFUSED_BY, "permission_denied"
    if reason is None:
        # Step 5.3: authorized, but has it looked? Before the approval check, so no approval is spent on a blind restart.
        reason = evidence_denial(
            deps.tools.trace, action=call.tool_name, component=target_component(sim.state, call.tool_name, target),
            now_tick=sim.state.tick, policy=load_evidence_policy(),
        )
        by, error = REFUSED_BY_EVIDENCE, "evidence_missing"
    if reason is None and deps.resumed_at is not None:
        # Step 8.3: after a crash, the evidence the action was chosen on is from before it. Any action (a rollback
        # too, which 5.3 does not cover) needs a read of its target's metrics taken after the resume started.
        reason = resumed_denial(deps.tools.trace, component=target_component(sim.state, call.tool_name, target), resumed_at=deps.resumed_at)
        by, error = REFUSED_BY_EVIDENCE, "evidence_missing"
    if reason is None and critical:
        ref = args.get("confirmation_ref")
        reason = approval_denial(
            sim.approvals, action=call.tool_name, target=target, ref=ref, requester_role=role,
            now_tick=sim.state.tick, used=deps.used_approvals, policy=load_approval_policy(),
        )
        by, error = REFUSED_BY_APPROVAL, "approval_refused"
        if reason is None:
            deps.used_approvals.add(ref)  # consumed by this attempt, whatever its outcome
    if reason is None:
        return args
    refusal = {"status": "refused", "refused_by": by, "error": error, "role": role, "reason": reason}
    # Into the simulator's trace (not to the executor): the trace is the record of what was tried, and refused.
    deps.tools.record_call(call.tool_name, {"target": target, "role": role}, lambda: refusal)
    raise SkipToolExecution(refusal)


def count_refusals(trace: list[Any], by: str = REFUSED_BY) -> int:
    return sum(1 for c in trace if isinstance(c.result, dict) and c.result.get("refused_by") == by)

