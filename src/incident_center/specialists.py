"""Step 7.2: the read-only specialists of the incident team. 7.2: network. (7.3 adds database.)

Class 7, a subagent gets part of the task: the specialist investigates one side of the incident and hands back a
Finding (contracts.py). It does not decide or act: mitigation (7.4) does, after reading the findings. Splitting
investigation from action is what lets each role get its own model in the experiment (C4: S for the specialists,
because investigation is mostly reading).

Read-only is structural, not a promise in the prompt: the agent is built with reading tools only. An action tool
it was never given cannot be called, whatever a log line or the model says (PydanticAI answers an unknown tool name
with a retry, and the simulator never sees the call). No MCP servers either: their toolsets include writes
(incidents.report_event, tickets); reporting events is the team's job, not a specialist's.

Same guards as the single agent on what it reads: personal data masked and instructions in logs withheld
(guardrails.py, class 5) before the model sees a tool result.
Course lab: gen-ai-course 07-multi-agent lab/team.py (commit 090dde4), AGENTS / build.
"""

from __future__ import annotations

from typing import Any

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.capabilities import Hooks

from incident_center.agent import READING_TOOLS, IncidentDeps, describe_system
from incident_center.contracts import Finding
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
"""


def _tool(name: str):
    return next(tool for tool in READING_TOOLS if tool.__name__ == name)


def ids_in_run(trace: list[Any]) -> set[str]:
    """Every id this run's tools returned: values of keys named *ref or *_id (source_ref, ref, change_id,
    alert_id...), found anywhere in the results. Exact ids, not a text search: a substring match would accept
    "down" or "order-gateway" as evidence, because those words appear in some result."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if isinstance(inner, str) and (key.endswith("ref") or key.endswith("_id")):
                    found.add(inner)
                walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    for call in trace:
        if call.error is None:
            walk(call.result)
    return found


def build_network_agent(model: str) -> Agent[IncidentDeps, Finding]:
    agent = Agent(
        model,
        deps_type=IncidentDeps,
        output_type=Finding,
        instructions=NETWORK_INSTRUCTIONS,
        # No before-tool permission hook: there is no action to allow or refuse. The after-tool guard stays.
        capabilities=[Hooks(after_tool_execute=guard_tool_result)],
        retries=2,
    )
    for name in NETWORK_TOOLS:
        agent.tool(_tool(name))

    @agent.instructions
    def system_map(ctx: RunContext[IncidentDeps]) -> str:
        return describe_system(ctx.deps.tools.sim.state)  # same map as the single agent (step 2.1)

    @agent.output_validator
    def evidence_was_returned(ctx: RunContext[IncidentDeps], finding: Finding) -> Finding:
        # Class 6, check the path: the contract makes evidence required, this makes it real. Each cited id must
        # appear in a tool result of this run (the simulator's trace, not the model's memory of it). A finding the
        # next agent acts on cannot rest on an id the specialist never read. Possible here, and not for the single
        # agent in 6.3, because a specialist has no MCP tools: all its results are in the simulator's trace.
        if finding.role != "network":
            raise ModelRetry('You are the network specialist: role must be "network".')
        seen = ids_in_run(ctx.deps.tools.trace)
        missing = [ref for ref in finding.evidence if ref not in seen]
        if missing:
            raise ModelRetry(f"These evidence ids are not in any tool result of this run: {', '.join(missing)}. Cite source_ref values exactly as returned.")
        return finding

    return agent
