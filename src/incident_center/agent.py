"""Step 1.1: the first agent. One tool (read_metrics) and a typed report.

Class 1: an agent = model + harness + runtime.
  - Model: chosen in configs/models.yaml (see config.py). The agent code never names a model.
  - Harness: what we build here: the instructions, the tools, the output type and (from step 1.3) the checks.
  - Runtime: PydanticAI's loop: call the model, run the tools it asks for, send back the results, repeat until
    the model produces the final output, which must validate as IncidentReport.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_ai import Agent, RunContext

from meridian.tools import MeridianTools

# Instructions say how to work, not what the answer is (the scenario's cause is never in the prompt).
# Kept short on purpose: class 2 measures what each request sends and moves detail into tools.
INSTRUCTIONS = """\
You are the first-line incident agent for the Meridian Exchange.
Investigate the incident with the tools you have. Base every statement on tool results and cite their source_ref
as evidence. You cannot act on the system yet, so never claim it is resolved unless metrics show it is healthy.
If the tools give you no usable data, report insufficient_information.
"""


@dataclass
class IncidentDeps:
    """What the tools can reach at run time, through RunContext.deps (dependency injection).

    The model never sees this object. It only sees tool names, arguments, docstrings and results.
    """

    tools: MeridianTools  # the simulator's tools; every call is traced and moves simulated time forward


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
    Components: order-gateway, matching-engine, market-data, settlement, reference-db.
    """
    # The docstring above IS the tool's contract for the model (Class 1: tools). PydanticAI sends it, with the
    # argument types, as the tool description. A vague docstring means the model guesses how to use the tool.
    return ctx.deps.tools.read_metrics(component, window_ticks, per_instance)


def build_agent(model: str) -> Agent[IncidentDeps, IncidentReport]:
    """Assemble the harness around a model. Same harness + different model = the comparison we want."""
    agent = Agent(
        model,
        deps_type=IncidentDeps,
        output_type=IncidentReport,
        instructions=INSTRUCTIONS,
        # Retries the model gets when a tool call or the final IncidentReport fails validation, before the run
        # fails. In this PydanticAI version one setting covers both.
        retries=2,
    )
    agent.tool(read_metrics)
    return agent


def build_prompt(brief: dict[str, Any]) -> str:
    """The first user message: only what an on-call engineer would get when paged. No hints about the cause."""
    alert = f" Related alert: {brief['alert_id']}." if brief.get("alert_id") else ""
    return f"Incident {brief['incident_id']} ({brief['time']}): {brief['summary']}{alert}"
