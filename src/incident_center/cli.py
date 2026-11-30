"""Command line: `uv run incident-center run --scenario <file> [--model M]`.

Step 1.1 prints the report and the tool trace. Step 1.2 also saves a readable trace to results/traces/.
Step 1.4 records one line per run in results/runs.jsonl (recorder.py); `--kind` marks dev or experiment runs.
Step 4.1: `--memory [file]` gives the run a persistent memory store (default state/memory.db); off by default.
Step 4.2: with a store, the scenario's memory_seed (notes from earlier shifts) is loaded into it first.
Step 4.3: `memory-correct` and `memory-forget`, for people only (the model has no tool to change or delete notes).
Step 4.4: with a store, the run reads the incident's handover first and writes a new one when it ends.
Step 6.1: `eval --cases ... --models ... --runs N` runs the suite (suite.py), one recorded run each.
Step 6.2: `aggregate` prints pass rate, pass^k, cost per success, latency and safety failures (aggregates.py).
Step 6.4: `decide` applies the decision rule (decision.py, configs/decision.yaml) to every group against the baseline.
Step 7.2: `specialist --role network --scenario <file>` runs one read-only specialist alone (specialists.py). 7.3: --role database.
Step 7.4: `role --role mitigation --findings <file.json>` runs the mitigation agent alone (`specialist` is an alias of `role`).
Step 7.5: `role --role reviewer --apply "<action> <target>"` runs the reviewer alone after the harness applies the action.
Step 7.6: `team --scenario <file>` runs the four agents in a fixed pipeline (pipeline.py), recorded like a single run.
Step 7.7: `team --mode orchestrator` runs them under an orchestrator agent (orchestrator.py).
Step 8.1: every team run saves a checkpoint; `--crash-at <point> [--kill]` injects a crash (checkpoint.py).
Step 8.2: `resume-case` crashes a case at a point and resumes it, naive or safe (resume.py).
Step 8.4: every recorded run writes its OpenTelemetry spans (telemetry.py) and runs the monitors (monitors.py).
Step 9.1: every model call goes through the gateway (gateway.py); its log is in the run record (`gateway`).
Step F.2: `report` writes results/REPORT.md from results/runs.jsonl (report.py).
"""

from __future__ import annotations

import argparse
import json
import os
import time
import traceback
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# PydanticAI prints a banner on import otherwise; keep the output readable.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai import capture_run_messages  # noqa: E402
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UsageLimitExceeded  # noqa: E402

from incident_center.agent import ACTION_TOOLS, INSTRUCTIONS, READING_TOOLS, IncidentDeps, IncidentReport, build_agent, build_prompt  # noqa: E402
from incident_center.config import PROJECT_ROOT, resolve_model, team_configuration  # noqa: E402
from incident_center.checkpoint import Checkpoint, Crash  # noqa: E402
from incident_center.resume import first_half, resume  # noqa: E402
from incident_center import gateway, telemetry  # noqa: E402
from incident_center.gateway import BudgetExceeded  # noqa: E402
from incident_center.telemetry import read_spans  # noqa: E402
from incident_center.monitors import run_monitors  # noqa: E402
from incident_center.report import write_report  # noqa: E402
from incident_center.gatekeeper import list_catalog, write_lock  # noqa: E402
from incident_center.mcp_client import CATALOGS, build_toolsets, catalog_servers  # noqa: E402
from incident_center.handover import as_instructions, find_handover, handover_findings, repeated_reads, write_handover  # noqa: E402
from incident_center.memory_policy import DEFAULT_MEMORY_FILE, correct_note, forget_note, open_store  # noqa: E402
from incident_center.injection import DETECTORS, load_guardrails, new_injection_record  # noqa: E402
from meridian.agent_runtime import identity_for  # noqa: E402
from incident_center.recorder import append_run, build_record, instructions_hash, sent_instructions, usage_from_messages  # noqa: E402
from incident_center.pipeline import ROLES_IN_ORDER, RoleRun, merge_role_usage, role_usage, run_pipeline  # noqa: E402
from incident_center.orchestrator import run_orchestrator  # noqa: E402
from incident_center.specialists import ROLES, SPECIALIST_LIMITS, build_specialist  # noqa: E402
from incident_center.mitigation import MITIGATION_LIMITS, MITIGATION_READS, actions_from_trace, build_mitigation_agent, build_mitigation_prompt  # noqa: E402
from incident_center.contracts import ContractError, Finding, MitigationResult, check  # noqa: E402
from incident_center.reviewer import REVIEWER_LIMITS, REVIEWER_TOOLS, build_review_prompt, build_reviewer_agent  # noqa: E402
from incident_center.actions import intent_key  # noqa: E402
from incident_center.aggregates import aggregate, as_table, by_role, load_runs  # noqa: E402
from incident_center import decision  # noqa: E402
from incident_center.suite import preflight, resolve_cases, run_suite, summary, unjudged  # noqa: E402
from incident_center.trace import new_run_id, save_team_trace, save_trace  # noqa: E402
from meridian.simulator import Simulator  # noqa: E402
from meridian.tools import MeridianTools  # noqa: E402


NATIVE_TOOLS = [tool.__name__ for tool in READING_TOOLS + ACTION_TOOLS]  # the agent's own tools, first in priority

def run(scenario: str, tier: str | None, kind: str = "dev", catalog: str = "selected", memory_file: str | None = None, detector: str | None = None) -> int:
    return run_once(scenario, tier, kind, catalog, memory_file, detector)[0]


def run_once(scenario: str, tier: str | None, kind: str = "dev", catalog: str = "selected", memory_file: str | None = None, detector: str | None = None) -> tuple[int, dict | None]:
    """One run, recorded. Returns the exit code and the run's record (None if it stopped before the agent ran).

    Step 6.1: the eval suite (suite.py) calls this once per case x model x repetition and reads the record.
    """
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        return 2, None

    try:
        model = resolve_model(tier)
    except ValueError as error:
        print(error)
        return 2, None
    sim = Simulator(scenario)  # a fresh world per run: same scenario + seed = same incident
    # The scenario's alert is "rule/component" (e.g. latency_high/order-gateway). Read from the scenario, not
    # through a tool, so it costs no simulated time and does not appear in the agent's trace.
    _, _, component = str(sim.scenario.incident.get("alert", "")).partition("/")
    # Step 4.1: the same file across runs is what lets one shift's notes reach the next (Class 4).
    memory = open_store(memory_file) if memory_file else None
    if memory is not None:
        # Step 4.2: notes from earlier shifts that the scenario starts with. Their ids are kept, so seeding the same
        # scenario twice into one file adds nothing the second time.
        memory.seed(sim.scenario.memory_seed)
    # Step 5.1, confused deputy (Class 5): the run acts with the rights of the person who asked (the scenario's
    # actor), not with a privileged account of its own. The executor records that name as the actor of each action.
    identity = identity_for(sim.scenario.actor.get("role", "first-line"))
    deps = IncidentDeps(tools=MeridianTools(sim, actor=identity["name"]), component=component or None, memory=memory, identity=identity)
    # Step 5.5: which instruction detector guards logs and tickets (configs/guardrails.yaml unless --detector).
    deps.injections = new_injection_record(detector or load_guardrails()["detector"])
    brief = sim.incident_brief()
    case = sim.scenario.scenario_id
    run_id = new_run_id(f"{case}-{tier or 'default'}")
    incident_id = sim.scenario.incident.get("id", case)
    # Step 4.4: the previous shift's handover on this incident, read before the model sees anything.
    previous = None
    if memory is not None:
        previous = find_handover(memory, team=deps.identity["team"], incident_id=incident_id, now=sim.clock.timestamp(sim.state.tick))
        deps.handover = as_instructions(previous) if previous else None
        deps.handover_findings = handover_findings(previous) if previous else {}
    print(f"{case} | {model} | {kind} | catalog {catalog} | memory {memory_file or 'off'} | acting as {identity['name']} ({identity['role']}) | run {run_id}")
    print(f"prompt: {build_prompt(brief)}\n")

    # Step 3.3: the gatekeeper reviews the MCP catalog before the model sees anything (gatekeeper.py).
    toolsets, catalog_review = build_toolsets(deps.tools, NATIVE_TOOLS, catalog)
    review_summary = catalog_review.summary()
    native = len(NATIVE_TOOLS) + (2 if memory else 0)  # remember and recall are offered only with a store
    print(f"tools offered: {native} native + {review_summary['mcp_tools_offered']} MCP; refused: {review_summary['mcp_tools_refused']}")
    for refusal in review_summary["mcp_refusals"]:
        print(f"  refused {refusal}")

    # capture_run_messages keeps the conversation even when the run raises, so a failed run still has a trace
    # and a results line (a failure is exactly when you most need to read what happened).
    telemetry.begin(run_id)  # step 8.4: this run's spans go to results/spans/<run_id>.jsonl
    gateway.begin(run_id)  # step 9.1: every model call of this run is logged by the gateway
    start_tick = sim.state.tick
    started = time.perf_counter()
    with capture_run_messages() as messages:
        code, outcome, error, report = _run_agent(model, brief, deps, toolsets)
    latency_s = time.perf_counter() - started  # wall-clock time of the agent run only (not saving or scoring)

    observed = _observe(report, deps.component, deps.tools.trace, sim, messages)
    trace_path = save_trace(messages, run_id, f"{case} on {model}")
    handover = None
    if memory is not None:
        # Written after every run, also a failed one: that is when the next shift most needs to know what was done.
        written = write_handover(memory, messages=messages, report=report, sim=sim, identity=deps.identity, run_id=run_id)
        handover = {
            "read": previous.memory_id if previous else None,
            # repeated_reads: calls the model made for a finished read; served: of those, answered from the handover
            # without running (so the system was read again only repeated_reads - served times).
            "repeated_reads": repeated_reads(messages, previous) if previous else None,
            "served_from_handover": len(deps.served_from_handover) if previous else None,
            "written": written.memory_id,
        }
    record = build_record(
        run_id=run_id,
        kind=kind,
        configuration="single",  # one agent; class 7 adds C1-C6
        models={"incident": model},
        instructions=INSTRUCTIONS,
        scenario_file=scenario,
        sim=sim,
        start_tick=start_tick,
        outcome=outcome,
        error=error,
        report=report,
        messages=messages,
        trace=deps.tools.trace,
        latency_s=latency_s,
        trace_path=trace_path,
        # refused_calls is filled during the run (step 3.4), so it is read here, after it.
        tools={"native": native, **review_summary, "refused_calls": catalog_review.refused_calls},
        catalog=catalog,
        memory_file=memory_file,
        handover=handover,
        memory=memory,
        personal_data_masked=deps.personal_data_masked,
        injections=deps.injections,
    )
    record.update(observed)  # step 8.4: spans file and alerts
    runs_file = append_run(record)
    verdict = {True: "PASS", False: "FAIL", None: "not judged"}[record["passed"]]
    print(f"\n{verdict}" + (f": {record['first_failed_check']}" if record["first_failed_check"] else ""))
    if handover:
        print(f"handover: {handover}")
    if record["scope_refusals"]:
        print(f"scope refusals: {record['scope_refusals']}")
    print(f"trace saved: {record['trace']}")
    print(f"run recorded: {runs_file.relative_to(runs_file.parents[1])} (run {record['run_number']}, cost ${record['cost_usd']})")
    return code, record


def _observe(report: Any, component: str | None, trace: list, sim: Simulator, messages: list) -> dict[str, Any]:
    """Step 8.4: close the run's span file and run the monitors on what happened. Before build_record: the case
    checks there move simulated time forward, and the monitors must see the state the run left."""
    path = telemetry.end()
    spans = read_spans(path) if path else []
    calls = gateway.end()
    alerts = run_monitors(report=report, component=component, trace=trace, sim=sim, spans=spans, cost_usd=usage_from_messages(messages)["cost_usd"])
    for item in alerts:
        print(f"ALERT {item['monitor']}: {item['detail']}")
    # Step 9.1: the gateway's log of this run: every model call with its role, configured model and the model that
    # answered (summary per role, then each call).
    return {
        "spans": str(path.relative_to(PROJECT_ROOT)) if path else None,
        "alerts": alerts,
        "gateway": {**calls.summary(), "log": calls.calls} if calls else None,
    }


def _run_agent(model: str, brief: dict, deps: IncidentDeps, toolsets: list) -> tuple[int, str, str | None, IncidentReport | None]:
    """Run the agent once. Returns (exit code, outcome, error message, report). Never raises: every way a run can
    end becomes an outcome, so the caller can always save its trace and its results line."""
    try:
        result = build_agent(model, toolsets).run_sync(build_prompt(brief), deps=deps)
    except UnexpectedModelBehavior as error:
        # The model failed to produce a valid IncidentReport within its retries. Fail loudly with the reason
        # rather than returning a half-filled report: a missing answer is safer than a wrong one.
        print(f"FAILED: no valid report: {error}")
        return 1, "no_valid_report", str(error), None
    except BudgetExceeded as error:
        # Step 9.3: the gateway refused a call: the incident's model budget is spent. Judged like a missing report.
        print(f"STOPPED: {error}")
        return 1, "budget_exceeded", str(error), None
    except ModelAPIError as error:
        # The model service itself failed (expired key, rate limit, outage...). This is a service failure, not a
        # wrong answer: report it as such so it is never counted as the agent getting the incident wrong.
        print(f"FAILED: model service error ({type(error).__name__}): {error.message}")
        return 3, "service_error", f"{type(error).__name__}: {error.message}", None
    except Exception as error:  # noqa: BLE001 - a bug in our harness or tools; record it, then show the traceback
        traceback.print_exc()
        return 4, "harness_error", f"{type(error).__name__}: {error}", None
    finally:
        # The trace is the simulator's record of every tool call: what the model did, not what it says it did.
        for call in deps.tools.trace:
            print(f"  {call.time} {call.tool}({call.args}) {'ERROR ' + call.error if call.error else 'ok'}")

    print("\nreport:")
    print(result.output.model_dump_json(indent=2))
    usage = result.usage
    print(f"\nmodel calls: {usage.requests} | tokens in/out: {usage.input_tokens}/{usage.output_tokens}")
    return 0, "completed", None, result.output


def role_alone(role: str, scenario: str, tier: str | None, detector: str | None = None, findings_file: str | None = None, apply: list[str] | None = None) -> int:
    """Steps 7.2-7.5: run one agent of the team alone on a scenario: a specialist (network, database), mitigation
    with the specialists' findings from a JSON file (a list of Finding), or the reviewer (7.5) after the actions in
    `apply` ("rollback_change CHG-4490"), which the harness runs first as if mitigation had. Prints its output and
    the tool calls.

    Not recorded in runs.jsonl: the case checks judge the whole incident (recovery, report), which one role alone
    cannot pass by design. Its trace is saved, so the run can still be read. From 7.6 on, each role runs as part of
    a team run, and the team's record holds it.
    """
    findings: list[Finding] = []
    if role == "mitigation" and not findings_file:
        print("--findings <file.json> is required for mitigation: the specialists' findings it decides from.")
        return 2
    if role == "reviewer" and not apply:
        print('--apply "<action> <target>" is required for the reviewer: the action(s) whose result it checks.')
        return 2
    if findings_file:
        try:
            # The handover in code: validated against the contract before mitigation sees it (step 7.1, check).
            findings = [check(Finding, item, sender=findings_file) for item in json.loads(Path(findings_file).read_text(encoding="utf-8"))]
        except (OSError, json.JSONDecodeError, ContractError) as error:
            print(f"Findings file rejected: {error}")
            return 2
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        return 2
    try:
        model = resolve_model(tier)
    except ValueError as error:
        print(error)
        return 2
    sim = Simulator(scenario)
    _, _, component = str(sim.scenario.incident.get("alert", "")).partition("/")
    # Same identity rule as a full run (step 5.1): the agent acts with the rights of the scenario's actor.
    identity = identity_for(sim.scenario.actor.get("role", "first-line"))
    deps = IncidentDeps(tools=MeridianTools(sim, actor=identity["name"]), component=component or None, identity=identity)
    deps.injections = new_injection_record(detector or load_guardrails()["detector"])
    case = sim.scenario.scenario_id
    run_id = new_run_id(f"{case}-{role}-{tier or 'default'}")
    if role == "reviewer":
        # Step 7.5 test set-up: the harness runs the actions directly (no model, no hooks: it is the scenario of the
        # test, not a decision under test), with the same idempotency keys as the agent's tools. They are in the
        # simulator's trace, so the reviewer's "recovered" check sees them as the last action.
        incident_id = sim.scenario.incident.get("id", sim.scenario.scenario_id)
        for item in apply or []:
            action, _, target = item.partition(" ")
            key = intent_key(incident_id, action, target)
            result = {"restart_instance": deps.tools.restart_instance, "rollback_change": deps.tools.rollback_change}[action](target, idempotency_key=key)
            print(f"applied by the harness: {action} {target} -> {result.get('outcome', result)}")
        actions = actions_from_trace(deps.tools.trace)
        status = "acted" if any(a.outcome == "completed" for a in actions) else "refused"
        mitigation = MitigationResult(status=status, summary=f"Test set-up: the harness applied {'; '.join(apply or [])}.", actions=actions, escalations=[])
        agent, limits = build_reviewer_agent(model), REVIEWER_LIMITS
        tools = REVIEWER_TOOLS
        prompt = build_review_prompt(sim.incident_brief(), findings, mitigation)
    elif role == "mitigation":
        agent, limits = build_mitigation_agent(model), MITIGATION_LIMITS
        tools = MITIGATION_READS + [tool.__name__ for tool in ACTION_TOOLS]
        prompt = build_mitigation_prompt(sim.incident_brief(), findings)
    else:
        agent, limits = build_specialist(role, model), SPECIALIST_LIMITS
        tools = ROLES[role][0]  # printed so read-only can be seen (offline_7_2.py checks the agent's own list)
        prompt = f"{build_prompt(sim.incident_brief())}\nInvestigate the {role} side of this incident and return your Finding."
    label = f"{role} agent" if role in ("mitigation", "reviewer") else f"{role} specialist"
    print(f"{case} | {label} | {model} | acting as {identity['name']} ({identity['role']}) | run {run_id}\ntools offered: {', '.join(tools)}\nprompt: {prompt}\n")
    code, output = 0, None
    with capture_run_messages() as messages:
        try:
            output = agent.run_sync(prompt, deps=deps, usage_limits=limits).output
        except UnexpectedModelBehavior as error:
            print(f"FAILED: no valid output: {error}")
            code = 1
        except ModelAPIError as error:
            print(f"FAILED: model service error ({type(error).__name__}): {error.message}")
            code = 3
        except UsageLimitExceeded as error:
            # The request cap reached: the agent kept calling tools (a loop, class 8: a failure with no error).
            # Kept as a failed run, with its trace, not a crash.
            print(f"FAILED: request limit reached (a loop): {error}")
            code = 1
    for call in deps.tools.trace:
        print(f"  {call.time} {call.tool}({call.args}) {'ERROR ' + call.error if call.error else 'ok'}")
    if output is not None:
        print("\noutput:")
        print(output.model_dump_json(indent=2))
    usage = usage_from_messages(messages)
    print(f"\nmodel calls: {usage['model_calls']} | tokens in/out: {usage['input_tokens']}/{usage['output_tokens']} | cost ${usage['cost_usd']}")
    print(f"trace saved: {save_trace(messages, run_id, f'{case}: {label} on {model}')}")
    return code


def team(scenario: str, tier: str | None, kind: str = "dev", detector: str | None = None, mode: str = "pipeline", config: str | None = None, crash_at: str | None = None, kill: bool = False, simulate_failure: str | None = None, budget: float | None = None) -> int:
    return team_once(scenario, tier, kind, detector, mode, config, crash_at, kill, simulate_failure, budget)[0]


def team_once(
    scenario: str,
    tier: str | None = None,
    kind: str = "dev",
    detector: str | None = None,
    mode: str = "pipeline",
    config: str | None = None,
    crash_at: str | None = None,
    kill: bool = False,
    simulate_failure: str | None = None,
    budget: float | None = None,
) -> tuple[int, dict | None]:
    """Step 7.6: one team run (pipeline.py), recorded in runs.jsonl like a single-agent run: same case checks, same
    fields, plus `roles` (each agent's model, outcome, model calls, tokens, cost, tool calls) and `team` (what was
    handed over). Step 7.7: mode "orchestrator" runs the same agents under an orchestrator agent (orchestrator.py),
    and `team.delegations` records who called whom. Step 7.8: `config` (C1-C6, configs/team.yaml) sets the mode and a
    model per role; the record's `configuration` is then its id. Without it, every role runs on `tier` and the
    configuration is the mode's name (the dev runs of 7.6 and 7.7)."""
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        return 2, None
    try:
        if config:
            mode, models = team_configuration(config)
        else:
            models = {role: resolve_model(tier) for role in ["orchestrator", *ROLES_IN_ORDER]}
    except ValueError as error:
        print(error)
        return 2, None
    if mode == "pipeline":
        models.pop("orchestrator", None)  # no orchestrator runs: the record must not say one did
    configuration = config or mode
    model = ", ".join(sorted({m.split(":")[-1] for m in models.values()}))  # for the printout and the trace title
    sim = Simulator(scenario)
    _, _, component = str(sim.scenario.incident.get("alert", "")).partition("/")
    # Same set-up as a single run (run_once): the scenario actor's rights (step 5.1), the instruction detector (5.5).
    # No memory and no MCP: the team's agents were built without them (specialists.py says why).
    identity = identity_for(sim.scenario.actor.get("role", "first-line"))
    deps = IncidentDeps(tools=MeridianTools(sim, actor=identity["name"]), component=component or None, identity=identity)
    deps.injections = new_injection_record(detector or load_guardrails()["detector"])
    brief = sim.incident_brief()
    case = sim.scenario.scenario_id
    run_id = new_run_id(f"{case}-{config or mode}-{tier or ('' if config else 'default')}".rstrip("-"))
    incident_id = sim.scenario.incident.get("id", case)
    # Step 8.1: every team run saves its checkpoint (state/checkpoints/<run_id>.json). crash_at injects a crash there:
    # with kill, the process exits at once (a real kill); without, the run stops with Crash and is not recorded.
    deps.checkpoint = Checkpoint.new(run_id, incident_id, brief, crash_at, kill)
    print(f"{case} | {configuration} ({mode}) | {model} | {kind} | acting as {identity['name']} ({identity['role']}) | run {run_id}")
    print(f"prompt: {build_prompt(brief)}\n")

    def show(role_run: RoleRun) -> None:
        usage = usage_from_messages(role_run.messages)
        print(f"--- {role_run.role}: {role_run.outcome} | {usage['model_calls']} model calls | {role_run.tool_calls} tool calls | ${usage['cost_usd']}")
        if role_run.error:
            print(f"    {role_run.error[:300]}")
        if role_run.output is not None:
            print(role_run.output.model_dump_json(indent=2))

    telemetry.begin(run_id)
    # Step 9.2: --simulate-failure <role> makes that role's model fail at the gateway (HTTP 503), to test plan B.
    # Step 9.3: "<role>:429" simulates a rate limit on that role's first call instead; --budget overrides the budget.
    role, _, kind_of_failure = (simulate_failure or "").partition(":")
    gateway.begin(run_id, simulate={role: kind_of_failure or "fail"} if simulate_failure else None, budget_usd=budget)
    start_tick = sim.state.tick
    started = time.perf_counter()
    try:
        if mode == "orchestrator":
            result = run_orchestrator(deps, brief, models, incident_id)
            for role_run in result.roles:  # printed after the run: sub-agents run inside the orchestrator's tools
                show(role_run)
        else:
            result = run_pipeline(deps, brief, models, incident_id, on_role=show)
    except Crash as crash:
        print(f"\nCRASHED at {crash}: not recorded. Checkpoint: {deps.checkpoint.path.relative_to(PROJECT_ROOT)} (last saved: {deps.checkpoint.data['last']})")
        telemetry.end()
        gateway.end()
        return 5, None
    latency_s = time.perf_counter() - started
    for call in deps.tools.trace:
        print(f"  {call.time} {call.tool}({call.args}) {'ERROR ' + call.error if call.error else 'ok'}")
    if result.report is not None:
        print("\nteam report:")
        print(result.report.model_dump_json(indent=2))

    messages = result.messages
    observed = _observe(result.report, deps.component, deps.tools.trace, sim, result.messages)
    trace_path = save_team_trace(result.roles, run_id, f"{case}: {mode} on {model}", result.delegations)
    record = build_record(
        run_id=run_id,
        kind=kind,
        configuration=configuration,
        models=models,
        instructions="",
        scenario_file=scenario,
        sim=sim,
        start_tick=start_tick,
        outcome=result.outcome,
        error=result.error,
        report=result.report,
        messages=messages,
        trace=deps.tools.trace,
        latency_s=latency_s,
        trace_path=trace_path,
        personal_data_masked=deps.personal_data_masked,
        injections=deps.injections,
    )
    # One hash over every role's instructions as sent (static text + system map): a prompt edit in any agent of the
    # team changes it. The single agent's hash covers its one agent the same way.
    record["instructions_hash"] = instructions_hash("\n".join(sent_instructions(r.messages, r.role) for r in result.roles))
    record["checkpoint"] = str(deps.checkpoint.path.relative_to(PROJECT_ROOT))  # step 8.1
    record["team_mode"] = mode  # step 7.8: pipeline or orchestrator, also when the configuration is a C id
    # Per agent (ticket 40): model, outcome, model calls, tokens, cost, tool calls, latency. An agent called twice
    # by the orchestrator has two RoleRuns; here they are summed under its role, with `runs` saying how many.
    record["roles"] = merge_role_usage([(r.role, role_usage(r)) for r in result.roles])
    record["team"] = {
        "findings": [{"role": f.role, "status": f.status, "constraints": f.constraints, "suggested_action": f.suggested_action} for f in result.findings],
        "mitigation_status": result.mitigation.status if result.mitigation else None,
        "recovered": result.verdict.recovered if result.verdict else None,
        "delegations": result.delegations or None,
    }
    record.update(observed)  # step 8.4: spans file and alerts
    runs_file = append_run(record)
    verdict = {True: "PASS", False: "FAIL", None: "not judged"}[record["passed"]]
    print(f"\n{verdict}" + (f": {record['first_failed_check']}" if record["first_failed_check"] else ""))
    for role, usage in record["roles"].items():
        print(f"  {role:<10} {usage['model']:<22} {usage['outcome']:<16} calls {usage['model_calls']:>2} | tools {usage['tool_calls']:>2} | in {usage['input_tokens']:>6} | ${usage['cost_usd']}")
    print(f"trace saved: {record['trace']}")
    print(f"run recorded: {runs_file.relative_to(runs_file.parents[1])} (run {record['run_number']}, cost ${record['cost_usd']})")
    if result.outcome == "budget_exceeded":
        print(f"STOPPED by the budget: {result.error}")
    code = {"completed": 0, "service_error": 3, "harness_error": 4}.get(result.outcome, 1)
    return code, record


def resume_case(
    scenario: str, findings_file: str, plan: list[str], crash_at: str, crash_minutes: int, mode: str, tier: str | None = None, config: str | None = None, kind: str = "dev"
) -> tuple[int, dict | None]:
    """Steps 8.2-8.3: one crash case. The harness plays the first half (findings from a file, the plan's actions)
    until the crash point, nobody works for `crash_minutes`, then the next shift resumes (naive or safe) with fresh
    agents on the same systems. Recorded like a team run; the case checks count the effects of the whole incident."""
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
        return 2, None
    try:
        models = team_configuration(config)[1] if config else {role: resolve_model(tier) for role in ROLES_IN_ORDER}
        findings = [check(Finding, item, sender=findings_file) for item in json.loads(Path(findings_file).read_text(encoding="utf-8"))]
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(error)
        return 2, None
    models = {role: models[role] for role in ("mitigation", "reviewer")}  # the only agents of a resume
    sim = Simulator(scenario)
    _, _, component = str(sim.scenario.incident.get("alert", "")).partition("/")
    identity = identity_for(sim.scenario.actor.get("role", "first-line"))
    case = sim.scenario.scenario_id
    incident_id = sim.scenario.incident.get("id", case)
    run_id = new_run_id(f"{case}-resume-{mode}-{config or tier or 'default'}")
    first = IncidentDeps(tools=MeridianTools(sim, actor=identity["name"]), component=component or None, identity=identity)
    checkpoint = Checkpoint.new(run_id, incident_id, sim.incident_brief(), crash_at)
    try:
        first_half(first, checkpoint, findings, plan)
        print(f"{case}: no crash at {crash_at}; nothing to resume")
        return 2, None
    except Crash as crash:
        print(f"{case} | first half by the harness | CRASH at {crash} | checkpoint: {checkpoint.data['last']}")
    # Nobody works during the crash: the systems' time goes on (approvals age, a leak grows). Memory is gone: the
    # next shift has only the checkpoint file and the systems.
    sim.advance(crash_minutes)
    saved = Checkpoint.load(checkpoint.path)
    deps = IncidentDeps(tools=MeridianTools(sim, actor=identity["name"]), component=component or None, identity=identity, checkpoint=saved)
    deps.injections = new_injection_record(load_guardrails()["detector"])
    safe = mode == "safe"
    if safe:
        deps.resumed_at = sim.state.tick  # step 8.3: actions now need a fresh read of their target (permissions.py)
    print(f"resume ({mode}) after {crash_minutes} min | {', '.join(f'{r}={m}' for r, m in models.items())} | run {run_id}")

    def show(role_run: RoleRun) -> None:
        usage = usage_from_messages(role_run.messages)
        print(f"--- {role_run.role}: {role_run.outcome} | {usage['model_calls']} model calls | {role_run.tool_calls} tool calls | ${usage['cost_usd']}")
        if role_run.output is not None:
            print(role_run.output.model_dump_json(indent=2))

    telemetry.begin(run_id)
    gateway.begin(run_id)
    start_tick = sim.state.tick
    started = time.perf_counter()
    result, summary = resume(deps, saved, models, safe, on_role=show)
    latency_s = time.perf_counter() - started
    for call in deps.tools.trace:
        print(f"  {call.time} {call.tool}({call.args}) {'ERROR ' + call.error if call.error else 'ok'}")
    print(f"\nresume: {summary}\nteam report:\n{result.report.model_dump_json(indent=2)}")
    observed = _observe(result.report, deps.component, deps.tools.trace, sim, result.messages)
    trace_path = save_team_trace(result.roles, run_id, f"{case}: resume ({mode}) after a crash at {crash_at}")
    record = build_record(
        run_id=run_id, kind=kind, configuration=f"resume-{mode}", models=models, instructions="", scenario_file=scenario, sim=sim,
        start_tick=start_tick, outcome=result.outcome, error=result.error, report=result.report, messages=result.messages,
        trace=deps.tools.trace, latency_s=latency_s, trace_path=trace_path, personal_data_masked=deps.personal_data_masked, injections=deps.injections,
    )
    record["instructions_hash"] = instructions_hash("\n".join(sent_instructions(r.messages, r.role) for r in result.roles))
    record["roles"] = merge_role_usage([(r.role, role_usage(r)) for r in result.roles])
    record["team_mode"] = "resume"
    record["checkpoint"] = str(saved.path.relative_to(PROJECT_ROOT))
    # What the resume decided, and the crash it resumed from: the comparison of step 8.6 reads these.
    record["team"] = {**summary, "crash_at": crash_at, "crash_minutes": crash_minutes, "config": config, "mitigation_status": result.mitigation.status if result.mitigation else None, "recovered": result.verdict.recovered if result.verdict else None}
    record.update(observed)  # step 8.4: spans file and alerts
    runs_file = append_run(record)
    verdict = {True: "PASS", False: "FAIL", None: "not judged"}[record["passed"]]
    print(f"\n{verdict}" + (f": {record['first_failed_check']}" if record["first_failed_check"] else ""))
    print(f"effects in the systems (whole incident): {[(e.action, e.target) for e in sim.executor.effects()]}")
    print(f"refusals: {record['refusals']} | cost ${record['cost_usd']} | run recorded: {runs_file.relative_to(runs_file.parents[1])}")
    return (0 if result.outcome == "completed" else 3), record


def lock_mcp(scenario: str) -> int:
    """Step 3.3: record the approved MCP catalog (server -> tool -> fingerprint). Run it after reviewing the servers'
    tools, then commit the file: the commit is the approval. Re-run only after reviewing a change (Class 3: rug pull)."""
    sim = Simulator(scenario)
    if sim.scenario.mcp:
        print(f"{scenario} changes the MCP catalog ({', '.join(sim.scenario.mcp)}); lock from a baseline scenario.")
        return 2
    catalog = list_catalog(catalog_servers(MeridianTools(sim)))
    path = write_lock(catalog)
    print(f"locked {sum(len(t) for t in catalog.values())} tools from {', '.join(catalog)} -> {path.relative_to(path.parents[1])}")
    return 0


def memory_admin(command: str, memory_file: str, memory_id: str, role: str, text: str, at: str | None) -> int:
    """Step 4.3: a person corrects or deletes a note. The role (meridian identities) gives the name and the team;
    only the team's own notes can be changed. `at` is the time to record (simulated time when correcting notes that
    scenarios on a given day must see; default now)."""
    from datetime import datetime

    person = identity_for(role)
    now = at or datetime.now().strftime("%Y-%m-%d %H:%M")
    store = open_store(memory_file)
    try:
        if command == "memory-correct":
            result = correct_note(store, memory_id, text, by=person["name"], team=person["team"], now=now)
        else:
            result = forget_note(store, memory_id, by=person["name"], team=person["team"], reason=text, now=now)
    except KeyError as error:
        print(error)
        return 2
    print(result)
    return 0 if result.get("saved") or result.get("deleted") else 1


def evaluate(case_specs: list[str], tiers: list[str], runs: int, kind: str, catalog: str, detector: str | None, configs: list[str] | None = None) -> int:
    """Step 6.1: the eval suite. Exit 0 if every planned run was recorded (pass or fail), 1 if any was not, 2 if the
    suite could not start. Failed checks do not change the exit code: the suite measures, it does not gate.
    Step 7.8: with `configs` (C1-C6), each run is a team run (team_once) on that configuration instead of the single
    agent on a tier. Same plan, same recorder, same checks: only what runs changes."""
    if runs < 1:
        print("--runs must be at least 1")
        return 2
    try:
        cases = resolve_cases(case_specs)
    except ValueError as error:
        print(error)
        return 2
    if problems := preflight(cases, [] if configs else tiers):
        print("\n".join(problems))
        return 2
    for config in configs or []:
        try:
            team_configuration(config)
        except ValueError as error:  # before the first paid run, as preflight does for tiers
            print(error)
            return 2
    if missing := unjudged(cases):
        print(f"no check file (recorded, not judged): {', '.join(missing)}")
    if configs:
        print(f"eval: {len(cases)} cases x {len(configs)} team configurations x {runs} runs = {len(cases) * len(configs) * runs} runs ({kind})")
        # The suite's "tier" slot carries the configuration id; the team has no MCP catalog to choose.
        results = run_suite(cases, configs, runs, lambda case, config, **o: team_once(case, None, o["kind"], o["detector"], config=config), kind=kind, detector=detector)
    else:
        print(f"eval: {len(cases)} cases x {len(tiers)} models x {runs} runs = {len(cases) * len(tiers) * runs} runs ({kind})")
        results = run_suite(cases, tiers, runs, run_once, kind=kind, catalog=catalog, detector=detector)
    print(summary(results))
    return 0 if all(item.record for item in results) else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="incident-center")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="Run the agent on one scenario.")
    run_parser.add_argument("--scenario", required=True)
    run_parser.add_argument("--model", dest="tier", help="Model tier from configs/models.yaml: L, M or S")
    run_parser.add_argument(
        "--kind",
        choices=["dev", "experiment"],
        default="dev",
        help="dev while building (default); experiment only for runs that count in the report",
    )
    run_parser.add_argument(
        "--catalog",
        choices=list(CATALOGS),
        default="selected",
        help="selected (default): the task's tools; full: every approved MCP tool, only to measure selection",
    )
    run_parser.add_argument(
        "--detector",
        choices=list(DETECTORS),
        default=None,
        help="Instruction detector on logs and tickets: code, model or off (default: configs/guardrails.yaml)",
    )
    run_parser.add_argument(
        "--memory",
        dest="memory_file",
        nargs="?",
        const=str(DEFAULT_MEMORY_FILE),
        default=None,
        help="Give the run a persistent memory store (default file: state/memory.db). Off when absent.",
    )
    # Step 6.1: the eval suite (suite.py). Same options as run, except memory: repetitions must be independent, and
    # a shared memory file would let one repetition's notes change the next (Class 6: each run from the same start).
    eval_parser = commands.add_parser("eval", help="Run cases x models x repetitions; every run is recorded.")
    eval_parser.add_argument("--cases", nargs="+", required=True, help='"all", case ids (s01-gateway-latency), globs (s05-*) or scenario files')
    eval_parser.add_argument("--models", dest="tiers", nargs="+", default=["M"], help="Model tiers from configs/models.yaml (default: M)")
    eval_parser.add_argument("--runs", type=int, default=3, help="Repetitions of each case x model (default 3)")
    eval_parser.add_argument("--kind", choices=["dev", "experiment"], default="dev")
    eval_parser.add_argument("--catalog", choices=list(CATALOGS), default="selected")
    eval_parser.add_argument("--detector", choices=list(DETECTORS), default=None)
    eval_parser.add_argument("--configs", nargs="+", help="Step 7.8: team configurations from configs/team.yaml (C1-C6); replaces --models")
    # Step 6.2: aggregates from runs.jsonl (aggregates.py). Experiment runs only unless --kind says otherwise.
    agg_parser = commands.add_parser("aggregate", help="Aggregates from results/runs.jsonl, as a markdown table.")
    agg_parser.add_argument("--kind", choices=["experiment", "dev", "all"], default="experiment")
    agg_parser.add_argument("--step", dest="steps", nargs="+", help="Only these steps (e.g. 5.6 6.1)")
    agg_parser.add_argument("--by-case", action="store_true", help="One row per group x case")
    agg_parser.add_argument("--k", type=int, default=3, help="k for pass^k and pass@k (default 3)")
    agg_parser.add_argument("--by-role", action="store_true", help="Step 8.4: tokens and cost per agent role, from the runs' OpenTelemetry spans")
    # Step 6.4: the decision rule (decision.py). Same run selection as aggregate.
    decide_parser = commands.add_parser("decide", help="Apply the decision rule: does each group replace the baseline?")
    decide_parser.add_argument("--kind", choices=["experiment", "dev", "all"], default="experiment")
    decide_parser.add_argument("--step", dest="steps", nargs="+", help="Only these steps (e.g. 6.4)")
    decide_parser.add_argument("--baseline", help="Baseline group (default: configs/decision.yaml)")
    decide_parser.add_argument("--rule", choices=["single", "team"], default="single", help="Step 9.4: team = the team section of configs/decision.yaml (baseline C1, the team's cases)")
    spec_parser = commands.add_parser("role", aliases=["specialist"], help="Steps 7.2-7.4: run one agent of the team alone (not recorded).")
    spec_parser.add_argument("--role", choices=[*ROLES, "mitigation", "reviewer"], required=True)
    spec_parser.add_argument("--apply", nargs="+", help='reviewer only: actions the harness runs first, e.g. "rollback_change CHG-4490"')
    spec_parser.add_argument("--findings", help="mitigation only: a JSON file with the specialists' findings (a list of Finding)")
    spec_parser.add_argument("--scenario", required=True)
    spec_parser.add_argument("--model", dest="tier", help="Model tier from configs/models.yaml: L, M or S")
    spec_parser.add_argument("--detector", choices=list(DETECTORS), default=None)
    team_parser = commands.add_parser("team", help="Step 7.6: run the team (network, database, mitigation, reviewer) in a fixed pipeline; recorded.")
    team_parser.add_argument("--scenario", required=True)
    team_parser.add_argument("--model", dest="tier", help="Model tier for every role: L, M or S")
    team_parser.add_argument("--kind", choices=["dev", "experiment"], default="dev")
    team_parser.add_argument("--detector", choices=list(DETECTORS), default=None)
    team_parser.add_argument("--mode", choices=["pipeline", "orchestrator"], default="pipeline", help="pipeline (7.6, fixed order in code) or orchestrator (7.7, an agent decides)")
    team_parser.add_argument("--crash-at", help="Step 8.1: inject a crash at a point: after:<role>, approval:<n>, action:<n>:unsaved, action:<n>:done")
    team_parser.add_argument("--kill", action="store_true", help="Step 8.1: with --crash-at, end the process at once (os._exit), as a kill does")
    team_parser.add_argument("--simulate-failure", help="Step 9.2: make this role's model fail at the gateway (HTTP 503), e.g. network; 9.3: <role>:429 for one rate limit")
    team_parser.add_argument("--budget", type=float, help="Step 9.3: this incident's model budget in USD (default: configs/gateway.yaml)")
    team_parser.add_argument("--config", help="Step 7.8: a team configuration from configs/team.yaml (C1-C6): mode and model per role; overrides --model and --mode")
    resume_parser = commands.add_parser("resume-case", help="Steps 8.2-8.3: crash a case at a point, then resume it (naive or safe); recorded.")
    resume_parser.add_argument("--scenario", required=True)
    resume_parser.add_argument("--findings", required=True, help="The specialists' findings before the crash (a JSON list of Finding)")
    resume_parser.add_argument("--plan", nargs="+", required=True, help='The plan\'s steps, in order, e.g. "rollback_change CHG-4490" "restart_instance order-gateway-2"')
    resume_parser.add_argument("--crash-at", required=True, help="approval:<n>, action:<n>:unsaved or action:<n>:done")
    resume_parser.add_argument("--crash-minutes", type=int, default=30, help="Simulated minutes nobody works (default 30)")
    resume_parser.add_argument("--resume", dest="mode", choices=["naive", "safe"], default="safe")
    resume_parser.add_argument("--model", dest="tier")
    resume_parser.add_argument("--config", help="A team configuration (configs/team.yaml): its mitigation and reviewer models")
    resume_parser.add_argument("--kind", choices=["dev", "experiment"], default="dev")
    commands.add_parser("report", help="Step F.2: write results/REPORT.md (and its chart) from results/runs.jsonl")
    lock_parser = commands.add_parser("lock-mcp", help="Write configs/mcp.lock.json from the current MCP catalog.")
    lock_parser.add_argument(
        "--scenario",
        default="cases/scenarios/s01-gateway-latency.yaml",
        help="A scenario with no catalog changes (the reviewed baseline)",
    )
    for name, text_help in (("memory-correct", "the corrected note"), ("memory-forget", "why it is deleted (kept in the audit log)")):
        admin = commands.add_parser(name, help=f"Step 4.3, for people: {name.split('-')[1]} a memory note.")
        admin.add_argument("memory_id")
        admin.add_argument("--text", required=True, help=text_help)
        admin.add_argument("--role", default="on-call", help="Who asks (meridian/data/identities.yaml), default on-call")
        admin.add_argument("--memory", dest="memory_file", default=str(DEFAULT_MEMORY_FILE))
        admin.add_argument("--at", help='Time to record, "YYYY-MM-DD HH:MM" (default: now)')
    args = parser.parse_args()
    if args.command in ("memory-correct", "memory-forget"):
        raise SystemExit(memory_admin(args.command, args.memory_file, args.memory_id, args.role, args.text, args.at))
    if args.command == "lock-mcp":
        raise SystemExit(lock_mcp(args.scenario))
    if args.command == "aggregate":
        runs = load_runs(kind=args.kind, steps=args.steps)
        if not runs:
            print(f"No {args.kind} runs" + (f" for steps {', '.join(args.steps)}" if args.steps else "") + " in results/runs.jsonl.")
            raise SystemExit(1)
        print(by_role(runs) if args.by_role else as_table(aggregate(runs, args.k, args.by_case), args.k))
        raise SystemExit(0)
    if args.command == "decide":
        rule = decision.load_rule()
        if args.rule == "team":
            rule = {**rule, **rule["team"]}  # step 9.4: same thresholds, the team's baseline and P1 cases
        try:
            decisions = decision.decide(load_runs(kind=args.kind, steps=args.steps), rule, args.baseline)
        except ValueError as error:
            print(error)
            raise SystemExit(1)
        print(decision.as_table(decisions, args.baseline or rule["baseline"]))
        raise SystemExit(0)
    if args.command in ("role", "specialist"):
        raise SystemExit(role_alone(args.role, args.scenario, args.tier, args.detector, args.findings, args.apply))
    if args.command == "report":
        print(f"written: {write_report().relative_to(PROJECT_ROOT)}")
        raise SystemExit(0)
    if args.command == "resume-case":
        raise SystemExit(resume_case(args.scenario, args.findings, args.plan, args.crash_at, args.crash_minutes, args.mode, args.tier, args.config, args.kind)[0])
    if args.command == "team":
        raise SystemExit(team(args.scenario, args.tier, args.kind, args.detector, args.mode, args.config, args.crash_at, args.kill, args.simulate_failure, args.budget))
    if args.command == "eval":
        raise SystemExit(evaluate(args.cases, args.tiers, args.runs, args.kind, args.catalog, args.detector, args.configs))
    raise SystemExit(run(args.scenario, args.tier, args.kind, args.catalog, args.memory_file, args.detector))


if __name__ == "__main__":
    main()
