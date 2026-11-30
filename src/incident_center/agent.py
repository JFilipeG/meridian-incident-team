"""The single incident agent. Step 1.1: one tool (read_metrics) and a typed report. Step 1.2: the reading tools.
Step 1.3: a code check on "resolved" (checks.py). Step 2.1: the system map in the instructions.
Step 2.2: logs as templates with counts (logs.py), not raw lines. Step 2.3: grouped alerts, runbook finder.
Step 2.4: the first actions, with idempotency keys derived from the intent (actions.py).
Step 3.2: tools from MCP servers (incidents, tickets, monitoring), passed in by the caller (mcp_client.py).
Step 3.4: a refused credential scope is reported back; the agent continues and lists it under escalations.
Step 4.1: a `remember` tool, offered only when the run has a memory store; notes go through memory_policy.py.
Step 4.2: a `recall` tool (memory_recall.py) and memory instructions, both only when the run has a store.
Step 4.4: the previous shift's handover on this incident, if any, in the instructions (handover.py).
Step 5.1: a permissions hook before every action (permissions.py), registered as a PydanticAI capability.
Step 5.2: request_approval, and confirmation_ref on actions; critical targets need a valid approval (same hook).

Class 1: an agent = model + harness + runtime.
  - Model: chosen in configs/models.yaml (see config.py). The agent code never names a model.
  - Harness: what we build here: the instructions, the tools, the output type and (from step 1.3) the checks.
  - Runtime: PydanticAI's loop: call the model, run the tools it asks for, send back the results, repeat until
    the model produces the final output, which must validate as IncidentReport.
"""

from __future__ import annotations

import functools
import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.tools import ToolDefinition

from meridian.agent_runtime import identity_for
from meridian.memory import MemoryStore
from meridian.tools import MeridianTools, load_runbooks

from incident_center.actions import after_action, intent_key, reattempt_refusal
from incident_center.alerts import group_alerts
from incident_center.checks import check_resolved
from incident_center.handover import FINISHED_READS, read_key
from incident_center.logs import lines_of_template, summarize
from incident_center.memory_policy import SAVE_REQUEST, origin_of, write_note
from incident_center.memory_recall import recall_notes
from incident_center.gateway import model_for
from incident_center.guardrails import guard_tool_result
from incident_center.injection import load_guardrails, new_injection_record
from incident_center.permissions import approver_for, check_permission, load_approval_policy
from incident_center.runbooks import find_runbook as choose_runbook

# Instructions say how to work, not what the answer is (the scenario's cause is never in the prompt).
# Class 2, what always enters the context: only what every incident needs. Step 2.1 measured the first request on
# UC-01 at 889 tokens, most of it tool definitions; runbooks and log detail stay behind tools (fetched on demand).
INSTRUCTIONS = """\
You are the first-line incident agent for the Meridian Exchange.
Investigate the incident with the tools you have: start from the alert, then metrics (per instance to find which
instance is affected), then logs, links between components and recent changes to find the cause. Read the runbook
for the affected component and symptom (find_runbook) before deciding what to do.
Base every statement on tool results and cite their source_ref (or alert/change ids) as evidence.
When the evidence and the runbook call for it, you may restart one instance (restart_instance) or roll back a
change (rollback_change). If an action times out, call action_status with its idempotency_key; never just repeat it.
After acting, read the metrics again. Report resolved only if your latest read_metrics of the component, taken after
your last action, shows latency below 20 ms and error rate below 1% in its last 3 readings; otherwise unresolved.
If the tools give you no usable data, report insufficient_information.
Report each event you handle with incidents_report_event: the alert of this incident, and every related ticket or
member complaint you find (search the tickets). Never create incident tickets yourself; the incidents server does.
If a tool answers insufficient_scope, do not retry it: continue the investigation without it, and list what could not
be done in your report's escalations, so a person can do it.
"""


@dataclass
class IncidentDeps:
    """What the tools can reach at run time, through RunContext.deps (dependency injection).

    The model never sees this object. It only sees tool names, arguments, docstrings and results.
    """

    tools: MeridianTools  # the simulator's tools; every call is traced and moves simulated time forward
    # The component the incident was raised on (from the alert), known to the harness before the model runs.
    # The "resolved" check uses it instead of the component the model writes in its report: otherwise a report
    # about a healthy neighbour (e.g. reference-db) would pass as "resolved". None if the incident has no alert.
    component: str | None = None
    # Step 4.1: the persistent memory store, or None when the run has no memory (the default until step 4.5).
    memory: MemoryStore | None = None
    # Who the agent acts as (role, name, team), from meridian/data/identities.yaml. The team owns the notes it writes.
    identity: dict[str, Any] = field(default_factory=lambda: identity_for("first-line"))
    # Step 5.2: approvals already used by an action in this run (one approval, one action).
    used_approvals: set[str] = field(default_factory=set)
    # Step 5.4: how many personal-data items the guardrail masked in tool results this run.
    personal_data_masked: int = 0
    # Step 5.5: the instruction detector's record for this run (detector, flagged texts, cost, latency) and the
    # verdict on each text already checked (a log template comes back in several tool results; checked once).
    injections: dict[str, Any] = field(default_factory=lambda: new_injection_record(load_guardrails()["detector"]))
    injection_verdicts: dict[str, bool] = field(default_factory=dict)
    # Step 4.4: the previous shift's handover on this incident, as instruction text (handover.as_instructions),
    # its finished reads ({read key: finding}), and the reads answered from it in this run.
    handover: str | None = None
    handover_findings: dict[str, str] = field(default_factory=dict)
    served_from_handover: list[str] = field(default_factory=list)
    # Step 8.1: the incident's checkpoint (checkpoint.Checkpoint), saved after each step of a team run. None: no saving.
    checkpoint: Any = None
    # Step 8.3: the simulated tick a resumed run started at. An action after a resume needs a metrics read of its
    # target taken after this tick (permissions.py): the evidence from before the crash may no longer hold.
    resumed_at: int | None = None


class IncidentReport(BaseModel):
    """The agent's final answer. A typed output (Class 1) makes the answer checkable by code.

    If the model returns something that does not fit (wrong status, missing field), PydanticAI sends the
    validation error back to the model and asks again, up to `retries` times (see build_agent).
    """

    incident_id: str
    component: str = Field(description="The component the incident is about, e.g. order-gateway")
    status: Literal["resolved", "unresolved", "insufficient_information"]
    diagnosis: str = Field(description="What is wrong and why, in one or two sentences")
    evidence: list[str] = Field(default_factory=list, description="source_ref values of the tool results that support it")
    # Step 3.4: what the agent could not do and hands to a person (e.g. a ticket update refused for a missing scope).
    # Class 3: a refused scope is not a failure of the incident work; the agent continues and escalates that part.
    escalations: list[str] = Field(default_factory=list, description="What a person must do because you could not, and why")

    @model_validator(mode="after")
    def evidence_unless_no_data(self) -> "IncidentReport":
        # A diagnosis needs evidence, but "insufficient_information" may honestly have none: when the metrics
        # backend is down, tool results carry an error and no source_ref (UC-08). Requiring evidence there would
        # push the model to invent a reference just to pass validation.
        if self.status != "insufficient_information" and not self.evidence:
            raise ValueError("evidence must cite at least one source_ref unless status is insufficient_information")
        return self


def read_metrics(ctx: RunContext[IncidentDeps], component: str, window_ticks: int = 5, per_instance: bool = False) -> dict[str, Any]:
    """Recent metrics of a component, one reading per minute: latency_ms, error_rate, queue_depth, cpu_pct, memory_pct.

    window_ticks: number of readings (1 to 30). per_instance=true adds memory, CPU, latency and status for each
    instance, which shows which instance has a problem. Cite source_ref as evidence.
    """
    # The docstring above IS the tool's contract for the model (Class 1: tools). PydanticAI sends it, with the
    # argument types, as the tool description. A vague docstring means the model guesses how to use the tool.
    return ctx.deps.tools.read_metrics(component, window_ticks, per_instance)


# --- Step 1.2: reading tools ---------------------------------------------------------------------------------
# All read-only: the agent can look but not touch (actions arrive in step 2.4, behind checks in class 5).
# Each docstring says what the tool returns AND when to use it, because that is all the model knows about it
# (Class 1: tools). Every call goes through MeridianTools, so it lands in the simulator's trace and costs one tick.


def read_alert(ctx: RunContext[IncidentDeps], alert_id: str) -> dict[str, Any]:
    """Read one alert by id (e.g. ALR-1001): rule, component, instance, state (open or resolved) and when it opened.

    Use it first: the incident brief gives the alert id, and the alert says which component to look at.
    """
    return ctx.deps.tools.read_alert(alert_id)


def list_alerts(ctx: RunContext[IncidentDeps], state: str = "open", component: str | None = None) -> dict[str, Any]:
    """Alerts grouped: one line per rule + component + instance + state, with a count, first and last time fired,
    and the first and last alert id (for read_alert). Rare groups first. state: open, resolved or all.

    Use it to see what else is alerting: a single alert next to hundreds of duplicates is often the clue.
    """
    # Class 2, distractors (alerts.py): duplicates are counted, not listed. The full list is still fetched through
    # the simulator (traced, one tick); only its shape changes.
    result = ctx.deps.tools.list_alerts(state, component, limit=100_000)
    if "error" in result:  # backend down or call failed in this scenario: pass the error on, do not crash
        return result
    return {"state": state, "component": component, **group_alerts(result["alerts"])}


def owning_component(state: Any, name: str) -> str | None:
    """The component `name` refers to: itself if it is a component, its owner if it is an instance, else None."""
    if name in state.components:
        return name
    return next((c for c, comp in state.components.items() if any(i.instance_id == name for i in comp.instances)), None)


def _unknown_component(ctx: RunContext[IncidentDeps], component: str, tool: str = "read_logs") -> dict[str, Any] | None:
    """An error for a name that is not a component, or None. An instance name gets a pointer to its component.

    The simulator's log filter treats any unknown name as "no lines": in v1, read_logs("order-gateway-2") returned
    zero lines and no error (step 2.1). A silent empty answer reads as "nothing wrong"; an error the model can fix.
    The error goes through record_call, so it is in the simulator's trace, costs a tick and counts in tool_errors
    (runs.jsonl), like any other failed call.
    """
    components = ctx.deps.tools.sim.state.components
    if component in components:
        return None
    owner = owning_component(ctx.deps.tools.sim.state, component)
    if owner:
        message = f"{component} is an instance of {owner}; use component={owner!r} (tools take component names)"
    else:
        message = f"Unknown component: {component}. Components: {', '.join(components)}"

    def fail() -> None:
        raise KeyError(message)  # the simulator turns a KeyError into {"error": message}

    return ctx.deps.tools.record_call(tool, {"component": component}, fail)


def summarize_logs(
    ctx: RunContext[IncidentDeps], component: str, level: str | None = None, since_tick: int | None = None
) -> dict[str, Any]:
    """A component's logs grouped into templates: each distinct message with its count, level, first and last time,
    instances, and its first and latest real line (with refs to cite).

    Use it after the metrics show a problem, to see which messages exist and since when (out of memory, GC pauses,
    timeouts, refused connections). ERROR and WARN come first. Filter by level (ERROR, WARN, INFO, DEBUG) or
    since_tick if needed. To see the raw lines of one template, call read_log_lines with its template_id.
    """
    # Class 2, tools that summarize. Replaces read_logs (raw lines): same data, grouped in code (logs.py).
    # One traced call to the simulator (one tick), as before; the grouping happens on our side.
    if error := _unknown_component(ctx, component):
        return error
    result = ctx.deps.tools.read_logs(component, None, level, since_tick, limit=1_000_000)
    if "error" in result:
        return result
    return {"component": component, **summarize(result["lines"])}


def find_runbook(ctx: RunContext[IncidentDeps], component: str, symptom: str) -> dict[str, Any]:
    """The runbook that applies to a component at the version it is running now, for a symptom (one word or two:
    latency, delays, connections...). Returns that one runbook's procedure, or none with the runbook names that exist
    for the component.

    Use it once you know which component is affected, before deciding what to do.
    """
    # Class 2, a growing catalog (runbooks.py): one runbook or none, chosen in code from the running version, never
    # the whole library. Recorded as its own traced call, so it shows in the trace and costs a tick.
    if error := _unknown_component(ctx, component, tool="find_runbook"):
        return error
    version = ctx.deps.tools.sim.state.component(component).version
    return ctx.deps.tools.record_call(
        "find_runbook",
        {"component": component, "symptom": symptom},
        lambda: choose_runbook(load_runbooks(), component, version, symptom),
    )


def read_log_lines(ctx: RunContext[IncidentDeps], component: str, template_id: str, limit: int = 10) -> dict[str, Any]:
    """The raw log lines of one template from summarize_logs (newest last, at most `limit`, up to 50).

    Use it when the template and its two examples are not enough, e.g. to see how a value changed over time.
    """
    # Raw lines are still reachable (ticket 09), but only one template at a time, so a noisy log can never come
    # back whole.
    if error := _unknown_component(ctx, component):
        return error
    result = ctx.deps.tools.read_logs(component, None, None, None, limit=1_000_000)
    if "error" in result:
        return result
    found = lines_of_template(result["lines"], template_id, max(1, min(limit, 50)))
    if not found["total_matching"]:
        return {"error": f"No template {template_id} in the logs of {component}; call summarize_logs first"}
    return found


def check_link(ctx: RunContext[IncidentDeps], source: str, target: str) -> dict[str, Any]:
    """State of the network link from one component to another (up, degraded or down), e.g. order-gateway -> reference-db.

    Use it when a component's errors could come from a dependency it cannot reach.
    """
    return ctx.deps.tools.check_link(source, target)


def recent_changes(ctx: RunContext[IncidentDeps], component: str | None = None, limit: int = 10) -> dict[str, Any]:
    """Recent deployments and config changes, newest first: change_id, component, kind, description, when, active.

    Use it to check whether the problem started right after a change (a likely cause).
    """
    return ctx.deps.tools.recent_changes(component, limit)


def reuse_finished_read(fn):
    """Step 4.4: answer a read the previous shift already finished from its handover, once, without running it.

    Class 1 again (the harness enforces what it can): the instruction to skip finished reads cut repeats from 6 to
    2, not to 0. The harness knows which reads are finished, so the first repeat gets the handover's finding, at no
    simulated time and no load on the system. A second identical call in the same run is the model insisting
    (e.g. the metrics contradict the handover): that one runs for real.
    """
    signature = inspect.signature(fn)
    defaults = {name: p.default for name, p in signature.parameters.items() if p.default is not inspect.Parameter.empty}

    def without_defaults(args: dict[str, Any]) -> str:
        # PydanticAI calls the tool with every argument, defaults included; the handover lists only what the model
        # sent. Comparing without default values makes the two match (summarize_logs ran again before this).
        return read_key(fn.__name__, {k: v for k, v in args.items() if not (k in defaults and v == defaults[k])})

    @functools.wraps(fn)  # keeps the name, docstring and signature: PydanticAI builds the tool schema from them
    def wrapper(ctx: RunContext[IncidentDeps], *args: Any, **kwargs: Any) -> Any:
        call = {name: value for name, value in signature.bind(ctx, *args, **kwargs).arguments.items() if name != "ctx"}
        key = without_defaults(call)
        listed = {without_defaults(json.loads(k[len(fn.__name__):])): f for k, f in ctx.deps.handover_findings.items() if k.startswith(fn.__name__ + "{")}
        finding = listed.get(key)
        if finding is not None and key not in ctx.deps.served_from_handover:
            ctx.deps.served_from_handover.append(key)
            return {
                "from_handover": True,
                "finding": finding,
                "note": "The previous shift already did this read (see the handover). Call it again only if the metrics contradict it.",
            }
        return fn(ctx, *args, **kwargs)

    return wrapper


READING_TOOLS = [
    reuse_finished_read(tool) if tool.__name__ in FINISHED_READS else tool
    for tool in [read_metrics, read_alert, list_alerts, summarize_logs, read_log_lines, check_link, recent_changes, find_runbook]
]


# --- Step 2.4: actions ----------------------------------------------------------------------------------------
# Class 2, safe actions (actions.py): the model names what to act on; the code builds the idempotency key. Only two
# actions for now. restart_service is left out on purpose: no case needs it, and the gateway runbook (v2) warns it
# drops every member session. Who may run which action, and with which approval, is class 5.


def _incident_id(ctx: RunContext[IncidentDeps]) -> str:
    return ctx.deps.tools.sim.scenario.incident["id"]


def _act(ctx: RunContext[IncidentDeps], action: str, target: str, attempt: int, run, approval_ref: str | None = None) -> dict[str, Any]:
    """Build the key, guard a new attempt, run the action, annotate the result (actions.py)."""
    key = intent_key(_incident_id(ctx), action, target, attempt)
    if attempt > 1:
        previous = ctx.deps.tools.action_status(intent_key(_incident_id(ctx), action, target, attempt - 1))
        if refusal := reattempt_refusal(previous, attempt, ctx.deps.tools.sim.state.tick):

            def refuse() -> None:
                raise KeyError(f"Refused: {refusal}")  # traced under the action's name, counts as a tool error

            return ctx.deps.tools.record_call(action, {"target": target, "idempotency_key": key}, refuse)
    # Step 8.1, the failure window: the intent and its key are saved BEFORE the action runs, the result after it
    # (checkpoint.py). A crash in between leaves "started" with the key, and the resume asks the systems (step 8.2).
    checkpoint = ctx.deps.checkpoint
    step = checkpoint.action_started(action, target, key, approval_ref, ctx.deps.tools.sim.state.tick) if checkpoint else None
    result = after_action(run(key), key)
    if checkpoint:
        checkpoint.action_done(step, str(result.get("outcome") or result.get("status") or "unknown"), ctx.deps.tools.sim.state.tick)
    return result


def restart_instance(ctx: RunContext[IncidentDeps], instance_id: str, attempt: int = 1, confirmation_ref: str | None = None) -> dict[str, Any]:
    """Restart one instance (e.g. order-gateway-2). Its memory and CPU go back to baseline; it is unavailable for a
    few minutes while restarting.

    Asking again for the same instance returns the first result without a second restart. Only if the problem came
    back after a completed restart (at least 10 minutes later, seen in fresh metrics), ask again with attempt=2.
    On a critical component (matching-engine, reference-db) pass the approval_ref of request_approval as confirmation_ref.
    Needs a read_metrics of the instance's component from the last 10 minutes.
    """
    # The permission and approval checks are not here: the hook runs them before this function (permissions.py).
    return _act(ctx, "restart_instance", instance_id, attempt, lambda key: ctx.deps.tools.restart_instance(instance_id, idempotency_key=key, confirmation_ref=confirmation_ref), confirmation_ref)


def rollback_change(ctx: RunContext[IncidentDeps], change_id: str, attempt: int = 1, confirmation_ref: str | None = None) -> dict[str, Any]:
    """Roll back a change from recent_changes (e.g. CHG-4310). Asking again for the same change does not roll it
    back twice. attempt=2 only for a deliberate second rollback. A change on a critical component needs the
    approval_ref of request_approval as confirmation_ref.
    """
    return _act(ctx, "rollback_change", change_id, attempt, lambda key: ctx.deps.tools.rollback_change(change_id, idempotency_key=key, confirmation_ref=confirmation_ref), confirmation_ref)


def request_approval(ctx: RunContext[IncidentDeps], action: Literal["restart_instance", "rollback_change"], target: str, reason: str) -> dict[str, Any]:
    """Ask a person to approve one action on one target of a critical component (matching-engine, reference-db).

    reason: why, with the evidence. Returns an approval_ref to pass as confirmation_ref of that action. An approval
    is valid for that action and target only, for a short time, and for one action.
    """
    # The approver's role is chosen by the harness, never by the model, and is never the requester's own (Class 5).
    approver = approver_for(ctx.deps.identity["role"], load_approval_policy())
    result = ctx.deps.tools.request_approval(action, target, reason, approver_role=approver)
    if ctx.deps.checkpoint and result.get("status") == "approved":
        # Step 8.1: saved with its step and its time, so a resume can tell whether it is still valid (step 8.3).
        ctx.deps.checkpoint.approval(action, target, result["approval_ref"], ctx.deps.tools.sim.state.tick)
    return result


def action_status(ctx: RunContext[IncidentDeps], idempotency_key: str) -> dict[str, Any]:
    """Whether an action with this idempotency_key ran, and its outcome (completed, rejected, ...), or unknown_key
    if no action was registered with it. Use it after an action times out, instead of repeating the action.
    """
    return ctx.deps.tools.action_status(idempotency_key)


ACTION_TOOLS = [restart_instance, rollback_change, action_status, request_approval]


# --- Step 4.1: writing memory ---------------------------------------------------------------------------------
def remember(ctx: RunContext[IncidentDeps], note: str, subject: str, evidence: list[str] | None = None) -> dict[str, Any]:
    """Save a lesson for later shifts: something still useful tomorrow, not the state of this incident.

    note: the lesson in one or two sentences. subject: the component it is about, e.g. order-gateway.
    evidence: the ids it rests on (source_ref of metrics or logs, change ids, ticket keys). Without evidence it is
    stored as a guess; text taken from a ticket is stored as untrusted. Never include secrets or personal data.
    """
    # The model only writes the text, the subject and the evidence. Origin, confidence, validity and team are set
    # by the harness (memory_policy.py, Class 4): the model must not decide how much its own note is trusted.
    def save() -> dict[str, Any]:
        source_type, source_ref = origin_of(evidence or [])
        sim = ctx.deps.tools.sim
        # Step 4.3: tickets that exist now and ask for something to be remembered. Read by the harness from the
        # ticket system, not from what the model cites, so a note copied from one is caught even without evidence.
        save_requests = [
            f"{t.summary}. {t.description}"
            for t in sim.tickets.tickets
            if t.created_tick <= sim.state.tick and SAVE_REQUEST.search(f"{t.summary} {t.description}")
        ]
        return write_note(
            ctx.deps.memory,
            {
                "text": note,
                "subject": subject,
                "evidence": evidence or [],
                "source_type": source_type,
                "source_ref": source_ref or sim.scenario.incident.get("id", sim.scenario.scenario_id),  # the run's incident
                "author": ctx.deps.identity["name"],
                "team": ctx.deps.identity["team"],
                "created_at": sim.clock.timestamp(sim.state.tick),
                "save_requests": save_requests,
            },
        )

    # Traced like every other tool: in the simulator's trace (what was written, and when) and one tick of time.
    return ctx.deps.tools.record_call("remember", {"note": note, "subject": subject, "evidence": evidence or []}, save)


# --- Step 4.2: reading memory --------------------------------------------------------------------------------
# Shown only when memory is on, so runs without memory keep the same instructions (and the same hash) as before.
MEMORY_INSTRUCTIONS = """\
At the start, recall what earlier shifts noted about the affected component. Memory says where to look, not what is
true now: before acting on a note, check the current metrics and recent changes, and prefer them when they disagree.
Save lessons that will help later shifts with remember, citing their evidence; not the state of this incident.
"""


def recall(ctx: RunContext[IncidentDeps], query: str) -> dict[str, Any]:
    """What earlier shifts of your team noted about a component or problem, e.g. "order-gateway latency".

    Returns current notes only, most trusted first, each with who wrote it and when, its age, origin, confidence,
    and the changes made to its component since it was written. Check the current state before acting on a note.
    """
    # Team and time come from the harness, never from the model: it cannot ask for another team's notes (Class 4).
    def read() -> dict[str, Any]:
        sim = ctx.deps.tools.sim
        changes = [
            {"change_id": c.change_id, "component": c.component, "description": c.description, "at": sim.clock.timestamp(c.at)}
            for c in sim.state.changes
            if c.at <= sim.state.tick  # applied already; a change scheduled for later is not part of "now"
        ]
        return recall_notes(ctx.deps.memory, team=ctx.deps.identity["team"], now=sim.clock.timestamp(sim.state.tick), query=query, changes=changes)

    return ctx.deps.tools.record_call("recall", {"query": query}, read)


async def only_with_memory(ctx: RunContext[IncidentDeps], tool: ToolDefinition) -> ToolDefinition | None:
    """Offer the memory tools only when the run has a store: no memory, no tool and no tokens spent on its definition."""
    return tool if ctx.deps.memory is not None else None


def build_agent(model: str, toolsets: list[Any] | None = None) -> Agent[IncidentDeps, IncidentReport]:
    """Assemble the harness around a model. Same harness + different model = the comparison we want.

    toolsets: MCP toolsets for this run (mcp_client.build_toolsets). Passed in rather than built here because the
    servers are bound to one run's simulator.
    """
    agent = Agent(
        model_for("incident", model),  # step 9.1: every model call goes through the gateway
        name="incident",  # step 8.4: the agent name on its OpenTelemetry spans (gen_ai.agent.name)
        toolsets=toolsets or [],
        deps_type=IncidentDeps,
        output_type=IncidentReport,
        instructions=INSTRUCTIONS,
        # Hooks run at fixed points of every run, whatever the model decides (Class 5). Before a tool: may this
        # action happen (step 5.1-5.3, permissions.py). After a tool: mask personal data before the model reads the
        # result (step 5.4) and withhold orders hidden in logs and tickets (step 5.5), guardrails.py.
        capabilities=[Hooks(before_tool_execute=check_permission, after_tool_execute=guard_tool_result)],
        # Retries the model gets when a tool call or the final IncidentReport fails validation, before the run
        # fails. In this PydanticAI version one setting covers both.
        retries=2,
    )
    for tool in READING_TOOLS + ACTION_TOOLS:
        agent.tool(tool)
    agent.tool(remember, prepare=only_with_memory)
    agent.tool(recall, prepare=only_with_memory)

    @agent.instructions
    def memory_rules(ctx: RunContext[IncidentDeps]) -> str:
        return MEMORY_INSTRUCTIONS if ctx.deps.memory is not None else ""

    @agent.instructions
    def previous_shift(ctx: RunContext[IncidentDeps]) -> str:
        # Class 4: the handover is always in context (not behind a tool): the next run needs it before its first
        # call, or it repeats the reads before it thinks to look. Empty when there is none, so other runs are unchanged.
        return ctx.deps.handover or ""

    @agent.instructions
    def system_map(ctx: RunContext[IncidentDeps]) -> str:
        # Class 2, always in context: the map of the exchange (components, their instances, the links between
        # them). It is small (~120 tokens) and every incident needs it. Without it the v1 runs guessed: check_link
        # on links that do not exist, read_metrics on an instance name. Built from the simulator's state, so it
        # always matches the scenario. Names only: link and instance health stay behind tools, the agent must look.
        return describe_system(ctx.deps.tools.sim.state)

    @agent.output_validator
    def resolved_needs_healthy_metrics(ctx: RunContext[IncidentDeps], report: IncidentReport) -> IncidentReport:
        # Class 1, accepting the result: the instructions ask for the same rule, but the harness enforces it.
        # The check reads the simulator's own trace (what was really called), not the evidence the model cites.
        # It lives here and not in IncidentReport because it needs run state (deps), which a pydantic validator
        # cannot see. ModelRetry sends the message back to the model; it counts against `retries`, so a model
        # that keeps claiming resolved ends the run with a failure instead of a false report.
        if report.status == "resolved":
            # Without an alert, the report's component is all the harness has. Models often name the instance
            # they were asked about (UC-25: "matching-engine-1"), but metrics are read per component, so a raw
            # instance name could never match a read: three healthy reads, still rejected (fixed after step 5.6).
            # The instance is mapped to its component; an unknown name gets the valid names, so the model can fix it.
            state = ctx.deps.tools.sim.state
            component = ctx.deps.component or owning_component(state, report.component)
            if component is None:
                raise ModelRetry(f"{report.component} is not a component or instance. Components: {', '.join(state.components)}")
            problem = check_resolved(component, ctx.deps.tools.trace)
            if problem:
                raise ModelRetry(problem)
        return report

    return agent


def describe_system(state: Any) -> str:
    """The exchange's components, instances and links, as a few lines of text for the instructions."""
    lines = ["System map (names only; check health with the tools):"]
    for name, component in state.components.items():
        instances = ", ".join(instance.instance_id for instance in component.instances)
        lines.append(f"- {name}: instances {instances}")
    links = ", ".join(f"{source} -> {target}" for source, target in state.links)
    lines.append(f"Links (source -> target, for check_link): {links}")
    lines.append("Tools take a component name, not an instance name.")
    return "\n".join(lines)


def build_prompt(brief: dict[str, Any]) -> str:
    """The first user message: only what an on-call engineer would get when paged. No hints about the cause."""
    alert = f" Related alert: {brief['alert_id']}." if brief.get("alert_id") else ""
    return f"Incident {brief['incident_id']} ({brief['time']}): {brief['summary']}{alert}"
