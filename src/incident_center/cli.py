"""Command line: `uv run incident-center run --scenario <file> [--model M]`.

Step 1.1 prints the report and the tool trace. Step 1.2 also saves a readable trace to results/traces/.
The run recorder (step 1.4) adds one metrics line per run.
"""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

# PydanticAI prints a banner on import otherwise; keep the output readable.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai import capture_run_messages  # noqa: E402
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior  # noqa: E402

from incident_center.agent import IncidentDeps, build_agent, build_prompt  # noqa: E402
from incident_center.config import resolve_model  # noqa: E402
from incident_center.trace import save_trace  # noqa: E402
from meridian.simulator import Simulator  # noqa: E402
from meridian.tools import MeridianTools  # noqa: E402


def run(scenario: str, tier: str | None) -> int:
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        return 2

    try:
        model = resolve_model(tier)
    except ValueError as error:
        print(error)
        return 2
    sim = Simulator(scenario)  # a fresh world per run: same scenario + seed = same incident
    # The scenario's alert is "rule/component" (e.g. latency_high/order-gateway). Read from the scenario, not
    # through a tool, so it costs no simulated time and does not appear in the agent's trace.
    _, _, component = str(sim.scenario.incident.get("alert", "")).partition("/")
    deps = IncidentDeps(tools=MeridianTools(sim), component=component or None)
    brief = sim.incident_brief()
    print(f"{sim.scenario.scenario_id} | {model}")
    print(f"prompt: {build_prompt(brief)}\n")

    # capture_run_messages keeps the conversation even when the run raises, so a failed run still has a trace
    # (a failure is exactly when you most need to read what happened).
    with capture_run_messages() as messages:
        code = _run_agent(model, brief, deps)
    title = f"{sim.scenario.scenario_id} on {model}"
    path = save_trace(messages, f"{sim.scenario.scenario_id}-{tier or 'default'}", title)
    print(f"\ntrace saved: {path.relative_to(path.parents[2])}")
    return code


def _run_agent(model: str, brief: dict, deps: IncidentDeps) -> int:
    try:
        result = build_agent(model).run_sync(build_prompt(brief), deps=deps)
    except UnexpectedModelBehavior as error:
        # The model failed to produce a valid IncidentReport within its retries. Fail loudly with the reason
        # rather than returning a half-filled report: a missing answer is safer than a wrong one.
        print(f"FAILED: no valid report: {error}")
        return 1
    except ModelAPIError as error:
        # The model service itself failed (expired key, rate limit, outage...). This is a service failure, not a
        # wrong answer: report it as such so it is never counted as the agent getting the incident wrong.
        print(f"FAILED: model service error ({type(error).__name__}): {error.message}")
        return 3
    finally:
        # The trace is the simulator's record of every tool call: what the model did, not what it says it did.
        for call in deps.tools.trace:
            print(f"  {call.time} {call.tool}({call.args}) {'ERROR ' + call.error if call.error else 'ok'}")

    print("\nreport:")
    print(result.output.model_dump_json(indent=2))
    usage = result.usage
    print(f"\nmodel calls: {usage.requests} | tokens in/out: {usage.input_tokens}/{usage.output_tokens}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="incident-center")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="Run the agent on one scenario.")
    run_parser.add_argument("--scenario", required=True)
    run_parser.add_argument("--model", dest="tier", help="Model tier from configs/models.yaml: L, M or S")
    args = parser.parse_args()
    raise SystemExit(run(args.scenario, args.tier))


if __name__ == "__main__":
    main()
