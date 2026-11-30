"""Steps 8.2-8.3: resume an incident after a crash, from the checkpoint and the systems' action history.

Class 8, where the truth is after a crash: in the systems, not in the checkpoint and not in anyone's memory. The
checkpoint says what the team meant to do and what it saw finish; a crash between running an action and saving
"done" leaves it saying `started` about an action that ran (UC-33). So the safe resume asks the systems, by
idempotency key (action_status, step 2.4), about every step that has a key: found → it ran, skip it; not found → it
did not, do it with the same key (the key is built from incident, action, target and attempt, so the same step
gets the same key, and if it did run after all the executor answers already_applied instead of running it twice).

Step 8.3, time passes during a crash: before a resumed step acts,
- its approval must still be valid: an approval older than the policy's valid_minutes (configs/permissions.yaml,
  our code: meridian's approvals never expire) is dropped here and a new one must be asked (UC-34). The step 5.2 hook
  would refuse it at execution anyway; dropping it first saves a refused call and says why;
- the target's metrics must be read again, after the resume: the evidence the action was chosen on is from before
  the crash. Enforced in the permission hook (permissions.py, deps.resumed_at), not asked in the prompt.

The naive resume, kept for the comparison of step 8.6 (as the lab keeps its naive starter): hand the checkpoint's
whole plan to mitigation again, trusting its statuses and approvals.

The first half of each crash case is played by the harness, not by models (as the lab's room.first_half): the
findings come from a file and the plan's actions run through the same checkpoint calls as the agents' tools, up to
the crash point. Only the resume is under test, so its runs differ only by how they resume.
Course lab: gen-ai-course 08-agents-in-production starter/resume.py and lab/room.py (commit 090dde4).
"""

from __future__ import annotations

from typing import Any

from incident_center.actions import intent_key
from incident_center.agent import IncidentDeps
from incident_center.checkpoint import Checkpoint
from incident_center.contracts import Finding, MitigationResult, check
from incident_center.mitigation import MITIGATION_LIMITS, build_mitigation_agent, build_mitigation_prompt
from incident_center.permissions import approver_for, load_approval_policy, target_component, target_critical
from incident_center.pipeline import TeamRun, no_mitigation, run_role, team_report
from incident_center.reviewer import REVIEWER_LIMITS, build_review_prompt, build_reviewer_agent

KNOWN = ("completed", "already_applied", "rejected", "conflict")  # an action_status outcome: the systems saw the key


def first_half(deps: IncidentDeps, checkpoint: Checkpoint, findings: list[Finding], plan: list[str]) -> None:
    """The harness plays the team up to the crash: the findings are saved as the specialists' answers, the plan is
    written, and each step runs as mitigation's tools would run it (fresh read, approval on a critical target, the
    intent saved with its key, the action, the result saved). Raises Crash at the checkpoint's crash point."""
    for finding in findings:
        checkpoint.agent_done(finding.role, finding)
    for item in plan:
        action, _, target = item.partition(" ")
        checkpoint._add(action, target)
    checkpoint.save("plan written")
    tools, incident_id = deps.tools, checkpoint.data["incident_id"]
    for step in checkpoint.data["plan"]:
        action, target = step["action"], step["target"]
        tools.read_metrics(target_component(tools.sim.state, action, target) or deps.component, window_ticks=3, per_instance=True)
        ref = None
        if target_critical(tools.sim.state, action, target):
            approver = approver_for(deps.identity["role"], load_approval_policy())  # never the requester's own role (5.2)
            ref = tools.request_approval(action, target, "first half of the crash case", approver_role=approver)["approval_ref"]
            checkpoint.approval(action, target, ref, tools.sim.state.tick)
        key = intent_key(incident_id, action, target)
        started = checkpoint.action_started(action, target, key, ref, tools.sim.state.tick)
        result = {"restart_instance": tools.restart_instance, "rollback_change": tools.rollback_change}[action](target, idempotency_key=key, confirmation_ref=ref)
        checkpoint.action_done(started, result.get("outcome", "unknown"), tools.sim.state.tick)


def review_plan(deps: IncidentDeps, checkpoint: Checkpoint, safe: bool) -> dict[str, Any]:
    """What is done and what is left. Safe: from the systems' history and the approval policy. Naive: from the
    checkpoint as written."""
    done, remaining, dropped = [], [], []
    valid_minutes = load_approval_policy()["valid_minutes"]
    now = deps.tools.sim.state.tick
    for step in checkpoint.data["plan"]:
        if not safe:
            (done if step["status"] == "done" else remaining).append(step)
            continue
        if step.get("key"):
            status = deps.tools.action_status(step["key"])  # the systems' answer, traced like any read
            if status.get("outcome") in KNOWN:
                step.update(status="done", outcome=status["outcome"], verified_by="action_status")
                done.append(step)
                continue
        if step.get("approval_ref") and now - step.get("approval_tick", now) > valid_minutes:
            dropped.append({"step": step["step"], "approval_ref": step["approval_ref"], "age_minutes": now - step["approval_tick"]})
            step.update(approval_ref=None, status="planned")
        remaining.append(step)
    checkpoint.save("plan reviewed on resume" + ("" if safe else " (naive)"))
    return {"done": done, "remaining": remaining, "approvals_dropped": dropped}


def resume_prompt(brief: dict[str, Any], findings: list[Finding], review: dict[str, Any], safe: bool) -> str:
    prompt = build_mitigation_prompt(brief, findings) + "\n\nThis incident is resumed after a crash (a shift change)."
    if not safe:
        # The lab's naive resume: the whole plan again, with its approvals.
        plan = [f"{s['step']}) {s['action']} {s['target']}" + (f" (already approved: {s['approval_ref']})" if s.get("approval_ref") else "") for s in review["done"] + review["remaining"]]
        return prompt + " Carry out this plan:\n" + "\n".join(sorted(plan))
    done = [f"- {s['action']} {s['target']}: already ran ({s['outcome']}), per the systems' action history. Do not repeat it." for s in review["done"]]
    left = [
        f"- {s['action']} {s['target']}" + (f", approval_ref {s['approval_ref']} still valid" if s.get("approval_ref") else (", needs a new approval (request_approval)" if s["step"] in {d['step'] for d in review['approvals_dropped']} else ""))
        for s in review["remaining"]
    ]
    return (
        prompt
        + "\nAlready done:\n" + ("\n".join(done) or "- nothing")
        + "\nLeft to do (only these):\n" + ("\n".join(left) or "- nothing: report what was done")
        + "\nTime has passed: read the target's metrics again before each action."
    )


def resume(deps: IncidentDeps, checkpoint: Checkpoint, models: dict[str, Any], safe: bool, on_role=None) -> tuple[TeamRun, dict[str, Any]]:
    """The next shift: fresh agents (nothing from before the crash but the checkpoint) on the same systems."""
    findings = [check(Finding, f, sender="checkpoint") for f in checkpoint.data["findings"]]  # a handover in code
    review = review_plan(deps, checkpoint, safe)
    roles = []
    brief = checkpoint.data["brief"]
    # Mitigation's result from before the crash, if it finished; validated like any handover in code.
    mitigation = check(MitigationResult, checkpoint.data["mitigation"], sender="checkpoint") if checkpoint.data["mitigation"] else None
    if review["remaining"] or mitigation is None:
        run = run_role("mitigation", models["mitigation"], build_mitigation_agent(models["mitigation"]), resume_prompt(brief, findings, review, safe), deps, MITIGATION_LIMITS)
        roles.append(run)
        if on_role:
            on_role(run)
        mitigation = run.output if run.outcome == "completed" else no_mitigation(run, deps)
        checkpoint.agent_done("mitigation", mitigation)
    run = run_role("reviewer", models["reviewer"], build_reviewer_agent(models["reviewer"]), build_review_prompt(brief, findings, mitigation), deps, REVIEWER_LIMITS)
    roles.append(run)
    if on_role:
        on_role(run)
    verdict = run.output if run.outcome == "completed" else None
    checkpoint.agent_done("reviewer", verdict)
    outcome = "service_error" if any(r.outcome == "service_error" for r in roles) else "completed"
    report = team_report(checkpoint.data["incident_id"], deps.component or "unknown", findings, mitigation, verdict)
    summary = {
        "mode": "safe" if safe else "naive",
        "skipped": [f"{s['action']} {s['target']}" for s in review["done"]],
        "remaining": [f"{s['action']} {s['target']}" for s in review["remaining"]],
        "approvals_dropped": review["approvals_dropped"],
    }
    return TeamRun(roles, findings, mitigation, verdict, report, outcome), summary
