"""Step 7.1: the contracts between agents. What each agent of the team hands to the next one.

Class 7, delegating with context and limits: a subagent gets part of the task and returns a result someone else
acts on. If that result is free text, a lost fact (an instance id, "site B's database is in maintenance") goes
unnoticed until the wrong action runs (UC-30, UC-31). A typed contract makes the handover checkable by code:
a missing field or a claim without evidence is rejected at the boundary, before the next agent uses it.

Who returns what (docs/PROPOSAL.md, "The team"):
- network, database (read-only specialists, steps 7.2-7.3) -> Finding
- mitigation (the only agent that acts, 7.4)                -> MitigationResult
- reviewer (checks the real state after the action, 7.5)    -> Verdict
- the team's final answer (pipeline 7.6 / orchestrator 7.7) -> IncidentReport, the same model as the single
  agent (agent.py), so the case checks and the step 6 aggregates judge both set-ups the same way.

Used as PydanticAI output types, a validator error goes back to the model and it is asked again (class 1, typed
outputs). Used between agents in code, `check` turns the error into one line that names the contract and the
agent, for the record and for the orchestrator.

Course lab: gen-ai-course 07-multi-agent lab/team.py (commit 090dde4), Finding / RemediationReport / Review / Outcome.
"""

from __future__ import annotations

from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from incident_center.agent import IncidentReport

# The outcomes an action call can have in the trace: meridian/actions.py ("completed", "rejected",
# "already_applied", "conflict") plus "refused" from our own hooks before the call reaches the simulator (step 5.1),
# and (step 7.4) "unknown": the executor timed out, so it may or may not have run (action_status tells, step 2.4).
ActionOutcome = Literal["completed", "rejected", "already_applied", "conflict", "refused", "unknown"]


class Contract(BaseModel):
    # extra="forbid": a field the receiver does not know is an error, not silently dropped. A model that writes
    # "constraint" instead of "constraints" would otherwise lose exactly the fact the contract exists to carry.
    model_config = ConfigDict(extra="forbid")


class Finding(Contract):
    """What a read-only specialist (network or database) found. It never acts; mitigation decides."""

    role: Literal["network", "database"]
    component: str = Field(description="The component this finding is about, e.g. order-gateway")
    status: Literal["cause_found", "no_issue", "insufficient_information"]
    cause: str = Field(description="What is wrong and why, in one or two sentences; for no_issue, what was checked")
    evidence: list[str] = Field(default_factory=list, description="source_ref values of the tool results that support it")
    # The lab's lesson (INC-2): the fact that limits the others is the one most easily lost between agents.
    constraints: list[str] = Field(
        default_factory=list,
        description="Facts that limit what others may do, e.g. 'site B database in maintenance until 12:00'",
    )
    suggested_action: str | None = Field(default=None, description="An action mitigation could take, with its target; a suggestion only")

    @model_validator(mode="after")
    def evidence_unless_no_data(self) -> Finding:
        # Same rule as IncidentReport: a claim needs evidence, but "insufficient_information" may honestly have
        # none (a backend down, UC-08). "no_issue" is a claim too: it needs the readings that showed it.
        if self.status != "insufficient_information" and not self.evidence:
            raise ValueError("evidence must cite at least one source_ref unless status is insufficient_information")
        if self.status == "cause_found" and not self.cause.strip():
            raise ValueError("cause_found needs a cause")
        return self


class ActionTaken(Contract):
    action: str = Field(description="The action tool called, e.g. restart_instance")
    target: str = Field(description="Its target, e.g. order-gateway-2 or CHG-4490")
    idempotency_key: str | None = None  # step 2.4; step 8.2 resumes by this key
    outcome: ActionOutcome
    approval_ref: str | None = None


MitigationStatus = Literal["acted", "no_action", "refused", "escalated"]


class MitigationResult(Contract):
    """What the mitigation agent did. Its own account; the reviewer checks it against the real state."""

    status: MitigationStatus
    actions: list[ActionTaken] = Field(default_factory=list, description="Every action call, in order, including refused ones")
    summary: str = Field(description="What was done and why, in one or two sentences")
    escalations: list[str] = Field(default_factory=list, description="What a person must do because you could not, and why")

    @model_validator(mode="after")
    def status_matches_actions(self) -> MitigationResult:
        # The status is a claim about the actions list, so code can check it: "acted" with nothing completed is
        # the "declares success without doing it" failure (class 8 slides), caught here instead of by the reviewer.
        completed = [a for a in self.actions if a.outcome in ("completed", "already_applied")]
        if self.status == "acted" and not completed:
            raise ValueError("status 'acted' needs at least one action with outcome completed or already_applied")
        if self.status == "no_action" and self.actions:
            raise ValueError("status 'no_action' must have an empty actions list; use 'refused' if calls were refused")
        if self.status == "refused" and not any(a.outcome in ("refused", "rejected", "conflict") for a in self.actions):
            raise ValueError("status 'refused' needs the refused call in actions (outcome refused, rejected or conflict)")
        if self.status == "escalated" and not self.escalations:
            raise ValueError("status 'escalated' needs at least one escalation saying what a person must do")
        return self


class Verdict(Contract):
    """The reviewer's verdict, from the real state (fresh metrics), never from mitigation's summary."""

    component: str
    recovered: bool
    evidence: list[str] = Field(default_factory=list, description="source_ref values of the metrics read for this verdict")
    reason: str = Field(description="Why, naming the readings")
    problems: list[str] = Field(default_factory=list, description="Anything wrong in the work: wrong target, an action not needed, a lost constraint")

    @model_validator(mode="after")
    def recovered_needs_evidence(self) -> Verdict:
        # Rule 4 of docs/PROPOSAL.md: "resolved" requires a fresh metrics read after the action. The reviewer is
        # where that read happens, so a recovered verdict without one is rejected.
        if self.recovered and not self.evidence:
            raise ValueError("recovered=true needs the source_ref of the metrics read after the action")
        return self


__all__ = ["ActionTaken", "ContractError", "Finding", "IncidentReport", "MitigationResult", "MitigationStatus", "Verdict", "check"]

C = TypeVar("C", bound=BaseModel)


class ContractError(ValueError):
    """A payload that does not fit its contract. The message is one line per problem, with the field path."""


def check(contract: type[C], payload: Any, sender: str = "?") -> C:
    """Validate what `sender` handed over against `contract`. Returns the typed object or raises ContractError.

    For handovers done in code (the pipeline of step 7.6, a resumed checkpoint in 8.2): the payload is a dict or
    JSON text that did not come through a PydanticAI output type, so nothing has validated it yet.
    """
    try:
        if isinstance(payload, str | bytes):
            return contract.model_validate_json(payload)
        return contract.model_validate(payload)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or '(whole)'}: {e['msg']}" for e in error.errors())
        raise ContractError(f"{contract.__name__} from {sender} rejected: {problems}") from error
