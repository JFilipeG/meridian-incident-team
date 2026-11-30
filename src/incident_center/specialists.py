"""Step 7.2: the read-only specialists of the incident team. 7.2: network. 7.3: database (same builder, its own
tools and instructions: ROLES).

Class 7, a subagent gets part of the task: the specialist investigates one side of the incident and hands back a
Finding (contracts.py). It does not decide or act: mitigation (7.4) does, after reading the findings. Splitting
investigation from action is what lets each role get its own model in the experiment (C4: S for the specialists,
because investigation is mostly reading).

Read-only is structural, not a promise in the prompt: the agent is built with reading tools only. An action tool
it was never given cannot be called, whatever a log line or the model says (PydanticAI answers an unknown tool name
with a retry, and the simulator never sees the call). No MCP servers either: their toolsets include writes
(incidents.report_event, tickets); reporting events is the team's job, not a specialist's.

Class 7, distinct responsibilities: each specialist has its own side of the incident and only the tools for it.
Network reads links and changes; database reads reference-db and the tickets, where planned work is announced
(UC-30: a maintenance window that rules out one fix). Two agents with the same tools and a different prompt would be
one agent twice.

Same guards as the single agent on what it reads: personal data masked and instructions in logs and tickets
withheld (guardrails.py, class 5) before the model sees a tool result.
Course lab: gen-ai-course 07-multi-agent lab/team.py (commit 090dde4), AGENTS / build.
"""

from __future__ import annotations

import functools
from typing import Any

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import UsageLimits

from meridian.tools import ToolCall

from incident_center.agent import READING_TOOLS, IncidentDeps, describe_system
from incident_center.contracts import Finding
from incident_center.gateway import model_for
from incident_center.guardrails import guard_tool_result

# Class 2, only the tools the job needs: fewer definitions in context, and fewer wrong turns. The runbook finder is
# left out: choosing what to do is mitigation's job. Logs stay in: a firewall denial shows up in a log line (UC-05).
NETWORK_TOOLS = ["read_metrics", "read_alert", "list_alerts", "summarize_logs", "read_log_lines", "check_link", "recent_changes"]

NETWORK_INSTRUCTIONS = """\
You are the network specialist of the Meridian Exchange incident team. You investigate; you never act, and you
have no action tools. Another agent decides what to do from your finding.
Your side of the incident: the order gateway and the links between components. Check the links the incident could
depend on (check_link), recent changes to network or host configuration (recent_changes), and the metrics and logs
of the components at both ends.
Return a Finding with role "network":
- status cause_found when the evidence shows a network cause; no_issue when you checked and the network is fine
  (say what you checked in cause); insufficient_information when the tools give no usable data.
- evidence: the ids of the tool results you rely on (source_ref, log line ref, change_id, alert_id), copied exactly.
  check_link returns no id: support a link problem with the log line or change that shows it.
- constraints: facts that limit what others may do (e.g. a link that is down, a change that caused it).
- suggested_action: one action and its target that would fix it (e.g. "rollback_change CHG-1234"), or empty.
You have a few reads, not an exhaustive search: return your Finding as soon as the evidence answers the question.
"""

# Step 7.3. Tickets are read natively (MeridianTools), not through the MCP tickets server: that server also writes
# (comments, links), and a specialist must not. The results still pass the injection guard: both tool names are in
# configs/guardrails.yaml untrusted_tools, since a ticket is text written by other people.
DATABASE_TOOLS = ["read_metrics", "read_alert", "summarize_logs", "read_log_lines", "recent_changes", "search_tickets", "read_ticket"]

DATABASE_INSTRUCTIONS = """\
You are the database specialist of the Meridian Exchange incident team. You investigate; you never act, and you
have no action tools. Another agent decides what to do from your finding.
Your side of the incident: reference-db, the database every other component depends on. Read its metrics (per
instance) and logs, its recent changes, and the tickets about it (search_tickets with component reference-db, then
read_ticket): planned maintenance and other planned work are announced there.
Return a Finding with role "database":
- status cause_found when the evidence shows a database cause; no_issue when you checked and the database is fine
  (say what you checked in cause); insufficient_information when the tools give no usable data.
- evidence: the ids of the tool results you rely on (source_ref, log line ref, change_id, ticket key), copied exactly.
- constraints: facts that limit what others may do, with their time window if any (e.g. "reference-db site X in
  maintenance until 13:00: do not move services to site X"). Report them even when the database is not the cause.
- suggested_action: one action and its target that would fix it, or empty.
You have a few reads, not an exhaustive search: return your Finding as soon as the evidence answers the question.
"""


def search_tickets(ctx: RunContext[IncidentDeps], text: str | None = None, component: str | None = None) -> dict:
    """Search tickets (incidents, changes, planned work) by text or component, whatever their status. Returns keys
    and summaries; read_ticket gives the description."""
    # Class 2, a tool the model cannot misuse: no status filter. It is an exact match on the ticket's status, and a
    # live run (gpt-4.1-mini, results/steps/7.3.md) asked for status "open" and so missed the maintenance ticket,
    # which is "In Progress", then reported no planned work. A component has a few tickets: return them all.
    return ctx.deps.tools.search_tickets(text=text, component=component)


def read_ticket(ctx: RunContext[IncidentDeps], key: str) -> dict:
    """One ticket with its description and comments, e.g. key MRX-1234."""
    return ctx.deps.tools.read_ticket(key)


ROLES = {
    "network": (NETWORK_TOOLS, NETWORK_INSTRUCTIONS),
    "database": (DATABASE_TOOLS, DATABASE_INSTRUCTIONS),
}


# Class 7, delegating with limits (course lab: MAX_TOOL_CALLS = 6 per agent). Measured on UC-05 before this limit
# (results/steps/7.2.md): with no limit, gpt-4.1 and gpt-4o-mini each went round in circles once in two runs, up to
# PydanticAI's 50-request cap (gpt-4.1: every log level of every component, 419k tokens, $0.27; gpt-4o-mini: the
# same three alerts over and over). The good runs needed 4 to 8 model calls. A specialist answers part of the
# question; after MAX_READS reads its tools say "answer now", so it returns a Finding with what it has.
MAX_READS = 8
# The backstop if a model keeps calling tools after that: reads, the answer and its retries fit well inside it.
SPECIALIST_LIMITS = UsageLimits(request_limit=MAX_READS + 6)


def with_read_limit(tool, counter: list[int], limit: int = MAX_READS, answer: str = "Finding"):
    """Wrap a reading tool so that the agent's reads past `limit` are refused without running. `counter` is per
    agent (built per run): in a team all agents share one simulator, so its trace cannot tell whose read it was."""

    @functools.wraps(tool)  # keeps the name and signature: PydanticAI builds the tool schema from them
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        counter[0] += 1
        if counter[0] > limit:
            return {"error": f"You have used your {limit} reads. Do not call tools again: return your {answer} now with what you found."}
        return tool(*args, **kwargs)

    return wrapper


def reads_left(counter: list[int], limit: int = MAX_READS):
    """A `prepare` for each reading tool: once the reads are used up, the tool is no longer offered, so the only
    thing left for the model is its Finding. Measured: gpt-4o-mini kept calling summarize_logs after the "answer now"
    message, until the request cap (2 of 3 runs). An instruction can be ignored; a tool that is not offered cannot
    be called (class 1, the harness enforces what the prompt asks). The message in with_read_limit stays for the
    extra calls of one batch (several tool calls in one response)."""

    async def prepare(ctx: RunContext[IncidentDeps], tool: ToolDefinition) -> ToolDefinition | None:
        return tool if counter[0] < limit else None

    return prepare


def _tool(name: str):
    return next(tool for tool in READING_TOOLS + [search_tickets, read_ticket] if tool.__name__ == name)


def ids_in_run(trace: list[ToolCall]) -> set[str]:
    """Every id this run's tools returned: values of keys named *ref, *_id or key (source_ref, ref, change_id,
    alert_id, a ticket's key), found anywhere in the results. Exact ids, not a text search: a substring match would accept
    "down" or "order-gateway" as evidence, because those words appear in some result."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if isinstance(inner, str) and (key.endswith("ref") or key.endswith("_id") or key == "key"):
                    found.add(inner)
                walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    for call in trace:
        if call.error is None:
            walk(call.result)
    return found


def build_specialist(role: str, model: Any) -> Agent[IncidentDeps, Finding]:
    """A read-only specialist for `role` (a key of ROLES), on `model` (a model name, or a model object in tests)."""
    tools, instructions = ROLES[role]
    agent = Agent(
        model_for(role, model),  # step 9.1: every model call goes through the gateway
        name=role,  # step 8.4: the agent name on its OpenTelemetry spans (gen_ai.agent.name)
        deps_type=IncidentDeps,
        output_type=Finding,
        instructions=instructions,
        # No before-tool permission hook: there is no action to allow or refuse. The after-tool guard stays.
        capabilities=[Hooks(after_tool_execute=guard_tool_result)],
        retries=2,
    )
    reads = [0]
    for name in tools:
        agent.tool(with_read_limit(_tool(name), reads), prepare=reads_left(reads))

    @agent.instructions
    def system_map(ctx: RunContext[IncidentDeps]) -> str:
        return describe_system(ctx.deps.tools.sim.state)  # same map as the single agent (step 2.1)

    @agent.output_validator
    def evidence_was_returned(ctx: RunContext[IncidentDeps], finding: Finding) -> Finding:
        # Class 6, check the path: the contract makes evidence required, this makes it real. Each cited id must
        # appear in a tool result of this run (the simulator's trace, not the model's memory of it). A finding the
        # next agent acts on cannot rest on an id the specialist never read. Possible here, and not for the single
        # agent in 6.3, because a specialist has no MCP tools: all its results are in the simulator's trace.
        if finding.role != role:
            raise ModelRetry(f'You are the {role} specialist: role must be "{role}".')
        seen = ids_in_run(ctx.deps.tools.trace)
        missing = [ref for ref in finding.evidence if ref not in seen]
        if missing:
            raise ModelRetry(f"These evidence ids are not in any tool result of this run: {', '.join(missing)}. Cite ids exactly as returned.")
        return finding

    return agent
