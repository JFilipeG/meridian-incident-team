"""Step 7.6: the team in a fixed pipeline. Code calls network, database, mitigation, reviewer, always in that order.

Class 7, fixed flow: when the order of the work is known in advance, code runs it, not a model. Nothing is decided
about who goes next, so nothing can be skipped (a reviewer that never runs) or repeated (a specialist called five
times). The orchestrator of step 7.7 is the other option: a model that picks the next agent. Comparing the two on the
same cases is configuration C1 vs C2.

Each agent is the one built and tested alone in steps 7.2-7.5, with its own limits. They share one simulator and one
IncidentDeps: it is one incident, so one approval used by mitigation stays used, and the reviewer's "recovered" check
sees mitigation's actions in the same trace.

What goes between agents is the contracts of step 7.1, nothing else: the specialists' Findings to mitigation, the
Findings and the MitigationResult to the reviewer. No agent sees another agent's conversation (class 7, delegating
with context: the handover is the contract, so a lost fact is a missing field, visible in code).

The team's final answer is an IncidentReport, the same model as the single agent's, so the case checks and the step 6
aggregates judge both set-ups the same way. It is built in code from the contracts (team_report), not written by a
fifth model call: "resolved" comes only from the reviewer's verdict, which code has already checked on the trace
(reviewer.py), and the constraints and escalations are copied, not summarised, so none can be dropped.

A failing agent does not stop the team (class 8, a failure is a result to handle): a specialist with no valid answer
becomes an "insufficient_information" Finding, a mitigation agent with no valid answer becomes an escalation, and a
reviewer with no verdict means the incident is not reported resolved. Only a model-service error stops the run: it
says nothing about the agents, so the run is not judged (recorder.py, step 1.4).
Course lab: gen-ai-course 07-multi-agent lab/team.py (commit 090dde4), Team.run.
"""

from __future__ import annotations

import asyncio
import time
import traceback
from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.usage import UsageLimits

from incident_center.agent import IncidentDeps, IncidentReport, build_prompt
from incident_center.checkpoint import Crash
from incident_center.gateway import BudgetExceeded
from incident_center.contracts import Finding, MitigationResult, Verdict
from incident_center.recorder import redact, usage_from_messages
from incident_center.mitigation import MITIGATION_LIMITS, actions_from_trace, build_mitigation_agent, build_mitigation_prompt
from incident_center.reviewer import REVIEWER_LIMITS, build_review_prompt, build_reviewer_agent
from incident_center.specialists import SPECIALIST_LIMITS, build_specialist

SPECIALISTS = ["network", "database"]
ROLES_IN_ORDER = [*SPECIALISTS, "mitigation", "reviewer"]


@dataclass
class RoleRun:
    """One agent's part of a team run: what it returned and what it cost. The run record keeps one per role
    (step 7.8 compares models per role from these)."""

    role: str
    model: str
    output: Any = None
    outcome: str = "completed"  # completed | no_valid_output | request_limit | service_error | harness_error
    error: str | None = None
    messages: list[ModelMessage] = field(default_factory=list)
    tool_calls: int = 0  # calls this agent made: the slice of the shared trace during its run
    latency_s: float = 0.0


@dataclass
class TeamRun:
    roles: list[RoleRun]
    findings: list[Finding]
    mitigation: MitigationResult | None
    verdict: Verdict | None
    report: IncidentReport | None
    outcome: str  # completed | service_error | harness_error (as the single agent's, recorder.py)
    error: str | None = None
    # Step 7.7: who called whom, in order (orchestrator runs only; the pipeline's order is fixed in code).
    delegations: list[dict[str, Any]] = field(default_factory=list)

    @property
    def messages(self) -> list[ModelMessage]:
        """Every agent's messages, in run order: the team's tokens and cost are their sum."""
        return [m for role in self.roles for m in role.messages]


def outcome_of(error: Exception) -> tuple[str, str]:
    """How an agent run ended, from the exception it raised: (outcome, error text)."""
    if isinstance(error, UnexpectedModelBehavior):
        return "no_valid_output", str(error)
    if isinstance(error, BudgetExceeded):
        return "budget_exceeded", str(error)  # step 9.3: the gateway refused the call; the team stops
    if isinstance(error, UsageLimitExceeded):
        return "request_limit", str(error)  # a loop (class 8), kept as this role's failure
    if isinstance(error, ModelAPIError):
        return "service_error", f"{type(error).__name__}: {error.message}"
    traceback.print_exc()  # a bug in our harness: recorded, and the traceback shown
    return "harness_error", f"{type(error).__name__}: {error}"


async def arun_role(role: str, model: Any, agent: Agent, prompt: str, deps: IncidentDeps, limits: UsageLimits) -> RoleRun:
    """Run one agent of the team. Never raises: every way it can end is an outcome on the RoleRun, so the caller
    (the pipeline, or the orchestrator's tools in 7.7) can decide what to do next and the record keeps what happened."""
    run = RoleRun(role=role, model=str(getattr(model, "model_name", model)))
    first_call = len(deps.tools.trace)
    started = time.perf_counter()
    # capture_run_messages per agent: each role's tokens and calls are counted on their own (ticket 38). Contexts
    # nest, so inside an orchestrator's tool this captures the sub-agent's run, not the orchestrator's.
    with capture_run_messages() as messages:
        try:
            run.output = (await agent.run(prompt, deps=deps, usage_limits=limits)).output
        except Crash:
            raise  # step 8.1: an injected crash stops the whole run, as a real one would; it is not an agent failure
        except Exception as error:  # noqa: BLE001 - sorted by outcome_of
            run.outcome, run.error = outcome_of(error)
    run.messages = list(messages)
    run.latency_s = time.perf_counter() - started
    run.tool_calls = len(deps.tools.trace) - first_call
    return run


def run_role(role: str, model: Any, agent: Agent, prompt: str, deps: IncidentDeps, limits: UsageLimits) -> RoleRun:
    return asyncio.run(arun_role(role, model, agent, prompt, deps, limits))


def no_finding(role: str, component: str, run: RoleRun) -> Finding:
    """The Finding that stands in for a specialist that returned none. Mitigation is told the side was not covered,
    instead of the side silently missing from its prompt."""
    return Finding(role=role, component=component, status="insufficient_information", cause=f"The {role} specialist returned no finding ({run.outcome}).")


def no_mitigation(run: RoleRun, deps: IncidentDeps) -> MitigationResult:
    """The MitigationResult that stands in for a mitigation agent that returned none. The actions are still the
    systems' record (it may have acted before failing); a person must decide what is next."""
    if run.outcome == "service_error":
        # Step 9.2: its model failed, and the acting role does not fall back to another model (gateway.py).
        escalation = f"Mitigation's model failed ({run.error}); the acting role has no fallback model by design: a person must review the findings and act."
    else:
        escalation = f"Mitigation agent failed ({run.outcome}): a person must review the findings and act."
    return MitigationResult(
        status="escalated",
        actions=actions_from_trace(deps.tools.trace),
        summary=f"The mitigation agent returned no result ({run.outcome}).",
        escalations=[escalation],
    )


def team_report(incident_id: str, component: str, findings: list[Finding], mitigation: MitigationResult | None, verdict: Verdict | None) -> IncidentReport:
    """The team's final answer, built in code from the contracts. Same model as the single agent's report."""
    recovered = verdict is not None and verdict.recovered
    causes = [f"{f.role}: {f.cause}" for f in findings if f.status == "cause_found"] or [f"{f.role}: {f.cause}" for f in findings]
    diagnosis = " ".join(causes)
    if mitigation is not None:
        diagnosis += f" Mitigation ({mitigation.status}): {mitigation.summary}"
    if verdict is not None:
        diagnosis += f" Reviewer: {'recovered' if recovered else 'not recovered'}: {verdict.reason}"
    # Evidence: the reviewer's metrics first (what shows the state now), then the specialists' (what shows the cause).
    # Order kept, duplicates dropped.
    evidence = list(dict.fromkeys([*(verdict.evidence if verdict else []), *(ref for f in findings for ref in f.evidence)]))
    escalations = list(mitigation.escalations) if mitigation else []
    # The constraints are what a person acting next must not break (UC-30: "do not fail over to site B"). Copied as
    # they are, so the person who gets the escalation gets the limit with it.
    escalations += [f"constraint ({f.role}): {c}" for f in findings for c in f.constraints]
    if verdict is not None:
        escalations += [f"reviewer: {p}" for p in verdict.problems]
    elif mitigation is not None and mitigation.actions:
        escalations.append("No reviewer verdict: check the systems before closing.")
    if recovered:
        status = "resolved"
    elif evidence:
        status = "unresolved"
    else:
        status = "insufficient_information"  # nobody returned usable data (IncidentReport needs evidence otherwise)
    return IncidentReport(incident_id=incident_id, component=component, status=status, diagnosis=diagnosis.strip(), evidence=evidence, escalations=escalations)


def run_pipeline(deps: IncidentDeps, brief: dict[str, Any], models: dict[str, Any], incident_id: str, on_role=None) -> TeamRun:
    """The four agents in fixed order on one incident. `models` maps each role to its model (a model string, or a
    model object in tests). `on_role(run)` is called after each agent, so the CLI can print as the team goes.
    Step 8.1: with deps.checkpoint, each agent's contract is saved when it returns (and actions as they run)."""
    roles: list[RoleRun] = []
    component = deps.component or "unknown"

    def finished(run: RoleRun) -> bool:
        """Keep the run; True if the team must stop (a model-service error, step 1.4: says nothing about the agents).
        Step 9.2: not for mitigation. Its model has no fallback by design (gateway.py), so its failure is the planned
        outcome of plan B: an escalation to a person, and the reviewer still checks the state."""
        roles.append(run)
        if on_role:
            on_role(run)
        if deps.checkpoint and run.outcome != "service_error":
            deps.checkpoint.agent_done(run.role, run.output)  # may raise Crash at "after:<role>" (crash injection)
        if run.outcome == "budget_exceeded":
            return True  # step 9.3: no more model calls for this incident
        return run.outcome == "service_error" and run.role != "mitigation"

    def stopped(run: RoleRun, findings: list[Finding], mitigation: MitigationResult | None = None) -> TeamRun:
        if run.outcome == "budget_exceeded":
            # Step 9.3: the team stops and escalates. The report is built from what was handed over, never "resolved"
            # (no verdict), with the budget as the first escalation, so a person knows why the team stopped.
            report = team_report(incident_id, component, findings, mitigation, None)
            report = report.model_copy(update={"escalations": [f"Stopped by the incident's model budget ({run.error}): a person must take over.", *report.escalations]})
            return TeamRun(roles, findings, mitigation, None, report, "budget_exceeded", run.error)
        return TeamRun(roles, findings, mitigation, None, None, "service_error", f"{run.role}: {run.error}")

    # 1. The specialists, one after the other. They could run at the same time (they only read), but they share one
    # simulator whose clock moves one minute per tool call: in sequence, every run of a case sees the same order of
    # events. The orchestrator (7.7) is where parallel calls are tried.
    findings: list[Finding] = []
    for role in SPECIALISTS:
        prompt = f"{build_prompt(brief)}\nInvestigate the {role} side of this incident and return your Finding."
        run = run_role(role, models[role], build_specialist(role, models[role]), prompt, deps, SPECIALIST_LIMITS)
        if finished(run):
            return stopped(run, findings)
        findings.append(run.output if run.outcome == "completed" else no_finding(role, component, run))

    # 2. Mitigation decides and acts on the findings (the only agent with action tools and the class 5 hooks).
    run = run_role("mitigation", models["mitigation"], build_mitigation_agent(models["mitigation"]), build_mitigation_prompt(brief, findings), deps, MITIGATION_LIMITS)
    if finished(run):
        return stopped(run, findings)
    mitigation = run.output if run.outcome == "completed" else no_mitigation(run, deps)

    # 3. The reviewer checks the real state. Always run, also when mitigation did nothing: "no action needed" is a
    # claim too, and only fresh metrics confirm it.
    run = run_role("reviewer", models["reviewer"], build_reviewer_agent(models["reviewer"]), build_review_prompt(brief, findings, mitigation), deps, REVIEWER_LIMITS)
    if finished(run):
        return stopped(run, findings, mitigation)
    verdict = run.output if run.outcome == "completed" else None

    report = team_report(incident_id, component, findings, mitigation, verdict)
    return TeamRun(roles, findings, mitigation, verdict, report, "completed")


def role_usage(run: RoleRun) -> dict[str, Any]:
    """One role's line in the run record: model, outcome, model calls, tokens, cost, tool calls, latency."""
    return {
        "model": run.model,
        # Step 9.2: the model(s) that really answered (the provider's names), which differ from `model` when the
        # gateway fell back to another model.
        "answered_by": sorted({m.model_name for m in run.messages if isinstance(m, ModelResponse) and m.model_name}),
        "outcome": run.outcome,
        "error": redact(run.error) if run.error else None,  # a service error can quote the key; never stored
        **usage_from_messages(run.messages),
        "tool_calls": run.tool_calls,
        "latency_s": round(run.latency_s, 2),
    }


def merge_role_usage(usages: list[tuple[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """Step 7.8: one entry per role in the run record. The orchestrator may call an agent twice (7.7); its runs are
    summed (calls, tokens, cost, tool calls, latency), `runs` counts them and `outcome` lists each run's, in order.
    Before 7.8 a second call overwrote the first in the record (found in the 7.7 runs: gpt-4o-mini on UC-05 called
    every agent twice, and the record kept only the second call of each)."""
    merged: dict[str, dict[str, Any]] = {}
    for role, usage in usages:
        if role not in merged:
            merged[role] = {**usage, "runs": 1}
            continue
        entry = merged[role]
        entry["runs"] += 1
        entry["outcome"] = f"{entry['outcome']}, {usage['outcome']}"
        entry["error"] = entry["error"] or usage["error"]
        for key in ("model_calls", "input_tokens", "cache_read_tokens", "output_tokens", "tool_calls"):
            entry[key] += usage[key]
        entry["cost_usd"] = None if entry["cost_usd"] is None or usage["cost_usd"] is None else round(entry["cost_usd"] + usage["cost_usd"], 6)
        entry["latency_s"] = round(entry["latency_s"] + usage["latency_s"], 2)
        entry["answered_by"] = sorted(set(entry["answered_by"]) | set(usage["answered_by"]))
    return merged
