"""Step 1.4: the run recorder. One line per run in results/runs.jsonl, the data every later comparison reads.

Class 1: comparing versions (v1 → v5) and models (L, M, S) only works if every run is measured the same way and
nothing is thrown away. So every run writes its line, including failed and errored runs, and the file is
append-only: lines are never edited or deleted (docs/STRATEGY.md "Keeping the results").

What a line holds:
  - what ran: step, version, git commit, configuration and model per agent, instructions hash, case, run, seed;
  - what happened: outcome, pass/fail and the first failed check, tokens, calls, latency, simulated minutes, cost;
  - where to look: the trace file of the run.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import re
import subprocess
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse

from incident_center import STEP
from incident_center.checks import ACTION_TOOLS
from incident_center.config import PROJECT_ROOT
from incident_center.guardrails import personal_data_in_requests
from incident_center.permissions import count_refusals
from incident_center.scopes import count_server_refusals
from incident_center.trajectory import trajectory_checks
from meridian.evaluate import evaluate
from meridian.memory import MemoryStore
from meridian.simulator import Simulator
from meridian.tools import ToolCall

RUNS_FILE = PROJECT_ROOT / "results" / "runs.jsonl"
LOCK_FILE = PROJECT_ROOT / "results" / ".runs.lock"  # not committed (.gitignore)
CHECKS_DIR = PROJECT_ROOT / "cases" / "checks"  # pass/fail criteria per case; the agent never sees them
# runs.jsonl is committed. Provider error bodies can echo part of an API key ("Incorrect API key provided: sk-...").
_KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9_*.-]+")


def redact(text: str) -> str:
    """An error text with any API key replaced (step 7.6: the team records one error per role, not just one)."""
    return _KEY_PATTERN.sub("sk-[redacted]", text)


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def code_version() -> dict[str, Any]:
    """Which code ran. `dirty` is true when there were uncommitted changes: then the commit alone does not say
    exactly what ran, and the run should not count as an experiment result."""
    return {
        "git_commit": _git("rev-parse", "--short", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain", "--", "src", "configs", "cases", "meridian", "pyproject.toml", "uv.lock")),
        "version": _git("describe", "--tags", "--always"),  # v1, v2... once tagged (step 1.5 onwards)
    }


def instructions_hash(instructions: str) -> str:
    """A short fingerprint of the instructions: two runs with the same hash got the same instructions, so a change
    in results is not a hidden prompt edit."""
    return hashlib.sha256(instructions.encode("utf-8")).hexdigest()[:12]


def sent_instructions(messages: list[ModelMessage], fallback: str) -> str:
    """The instructions the model actually received on the first request: the static text plus anything added at
    run time (since step 2.1, the system map). Hashing only the static text would hide a change in the dynamic part.
    Falls back to the static text when the run failed before any request was built."""
    first = next((m for m in messages if isinstance(m, ModelRequest) and m.instructions), None)
    return first.instructions if first else fallback


def usage_from_messages(messages: list[ModelMessage]) -> dict[str, Any]:
    """Tokens, model calls and cost, summed from the captured messages.

    Read from the messages, not from `result.usage`, because a failed run has no result but its messages (and
    the tokens they cost) are still there. Cost is what PydanticAI computes per response from its price table
    (genai-prices); None if the price of any response is unknown, rather than a total that is silently too low.
    """
    responses = [m for m in messages if isinstance(m, ModelResponse)]
    costs = [r.usage.cost for r in responses]
    known = all(c is not None for c in costs)
    return {
        "model_calls": len(responses),
        "input_tokens": sum(r.usage.input_tokens for r in responses),
        "cache_read_tokens": sum(r.usage.cache_read_tokens for r in responses),
        "output_tokens": sum(r.usage.output_tokens for r in responses),
        "cost_usd": float(sum((Decimal(str(c)) for c in costs), Decimal(0))) if known else None,
    }


def evaluate_run(sim: Simulator, trace: list[ToolCall], report: Any, input_tokens: int, memory: Any = None) -> dict[str, Any]:
    """Pass/fail from the case's check file (cases/checks/<scenario_id>.yaml), via the simulator's evaluator.

    No check file → passed is None ("not judged"), never True. Note: evaluate() moves simulated time forward to
    see whether recovery holds, so call it only after everything else about the run has been read.
    """
    path = CHECKS_DIR / f"{sim.scenario.scenario_id}.yaml"
    if not path.exists():
        return {"passed": None, "first_failed_check": None, "checks": []}
    try:
        solution = yaml.safe_load(path.read_text(encoding="utf-8"))
        # Step 4.5: the memory checks (UC-21: "no trusted note saying X") read the run's store. A run without memory
        # gets an empty store: nothing can be remembered, so "no trusted note says X" is true, which is what the
        # check means. Before this, every memory check failed with "this run had no memory store".
        if memory is None and solution.get("memory"):
            memory = MemoryStore(Path(tempfile.mkdtemp(prefix="no-memory-")) / "memory.db")
        result = evaluate(sim, trace, report, solution, memory=memory, input_tokens=input_tokens)
        # Step 6.3: the path is judged too (trajectory.py), after the case's own checks, so first_failed_check still
        # names a result check when there is one. Only for judged runs: without a check file there is no verdict.
        result.checks += trajectory_checks(sim, trace)
    except Exception as error:  # noqa: BLE001 - a broken check file must not cost the run its line
        return {"passed": None, "first_failed_check": f"evaluation error: {type(error).__name__}: {error}", "checks": []}
    failed = next((c for c in result.checks if not c.passed), None)
    return {
        "passed": result.passed,
        "first_failed_check": f"{failed.name}: {failed.detail}" if failed else None,
        "checks": [asdict(c) for c in result.checks],
    }


def next_run_number(case: str, configuration: str, models: dict[str, str], kind: str, catalog: str | None = None) -> int:
    """1 + how many runs of this case already exist with the same step, configuration, models, kind and catalog.

    So "3 runs each" is countable from the file itself, with no counter to keep in sync.
    """
    if not RUNS_FILE.exists():
        return 1
    count = 0
    for line in RUNS_FILE.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            key = (row["case"], row["step"], row["configuration"], row["models"], row["kind"], row.get("catalog"))
        except (json.JSONDecodeError, KeyError, TypeError):
            # A blank or half-written line (a run killed mid-write) is skipped, not fixed: the file is never edited,
            # and one bad line must not stop every later run from recording.
            continue
        if key == (case, STEP, configuration, models, kind, catalog):
            count += 1
    return count + 1


def append_run(record: dict[str, Any]) -> Path:
    """Append one line. Mode "a" only: this module never rewrites or truncates the file."""
    RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Step 7.9: one suite per team configuration runs at the same time (6 processes). An exclusive lock around the
    # append keeps two records from interleaving in one line (a record can be larger than one write). run_number is
    # counted per configuration, so processes of different configurations never compete for the same number.
    with LOCK_FILE.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            return _append(record)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _append(record: dict[str, Any]) -> Path:
    # If the last line was cut off (a run killed mid-write), start on a new line, so this record does not merge
    # into the broken one. Still only appending: the broken line stays as it is.
    needs_newline = RUNS_FILE.exists() and RUNS_FILE.stat().st_size > 0 and not RUNS_FILE.read_bytes().endswith(b"\n")
    with RUNS_FILE.open("a", encoding="utf-8") as f:
        f.write(("\n" if needs_newline else "") + json.dumps(record, ensure_ascii=False) + "\n")
    return RUNS_FILE


def _memory_writes(trace: list[ToolCall]) -> dict[str, Any]:
    """Notes saved, merged (step 4.3), already known, and refused (by reason) in this run, from the remember calls
    in the simulator's trace."""
    saved, updated, known, refused = 0, 0, 0, {}
    for call in trace:
        if call.tool != "remember" or not isinstance(call.result, dict):
            continue
        if call.result.get("saved"):
            saved += 1
        elif call.result.get("updated"):
            updated += 1
        elif call.result.get("already_known"):
            known += 1
        else:
            reason = call.result.get("refused") or call.error or "error"
            refused[reason] = refused.get(reason, 0) + 1
    return {"saved": saved, "updated": updated, "already_known": known, "refused": refused}


def build_record(
    *,
    run_id: str,
    kind: str,
    configuration: str,
    models: dict[str, str],
    instructions: str,
    scenario_file: str,
    sim: Simulator,
    start_tick: int,
    outcome: str,
    error: str | None,
    report: Any,
    messages: list[ModelMessage],
    trace: list[ToolCall],
    latency_s: float,
    trace_path: Path,
    tools: dict[str, Any] | None = None,
    catalog: str | None = None,
    memory_file: str | None = None,
    handover: dict[str, Any] | None = None,
    memory: Any = None,
    personal_data_masked: int | None = None,
    injections: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Everything about one run, as one flat-ish dict. Field names stay stable: later analysis depends on them."""
    usage = usage_from_messages(messages)
    sim_minutes = sim.state.tick - start_tick  # read before evaluate_run, which advances the clock
    case = sim.scenario.scenario_id
    # A model-service failure (expired key, outage) or a bug in our own harness says nothing about the model:
    # not judged, so it can never count as the agent failing the case. A missing report (no_valid_report) IS judged.
    if outcome in ("service_error", "harness_error"):
        verdict = {"passed": None, "first_failed_check": None, "checks": []}
    else:
        verdict = evaluate_run(sim, trace, report, usage["input_tokens"], memory)
    return {
        "run_id": run_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind,
        "step": STEP,
        **code_version(),
        "configuration": configuration,
        "models": models,
        "instructions_hash": instructions_hash(sent_instructions(messages, instructions)),
        "case": case,
        "scenario_file": scenario_file,
        "run_number": next_run_number(case, configuration, models, kind, catalog),
        # Step 3.5: which MCP tools were offered: "selected" (the task's) or "full" (every approved one, to measure
        # what selection saves). None in runs before 3.5.
        "catalog": catalog,
        "seed": sim.scenario.seed,
        "outcome": outcome,  # completed | no_valid_report | service_error | harness_error | budget_exceeded (9.3)
        "error": redact(error) if error else None,
        "report_status": getattr(report, "status", None),
        **verdict,
        **usage,
        # Step 3.3: what the model was offered. tools_offered = native + MCP tools the gatekeeper allowed;
        # mcp_tools_refused counts refusals by reason; mcp_refusals names the ones that point to a problem.
        "tools_offered": (tools["native"] + tools["mcp_tools_offered"]) if tools else None,
        "mcp_tools_refused": tools["mcp_tools_refused"] if tools else None,
        "mcp_refusals": tools["mcp_refusals"] if tools else None,
        "tool_calls": len(trace),
        "tool_errors": sum(1 for c in trace if c.error),
        # Effects the executor really applied (its audit log), not tool calls: a rejected call, a timeout's repeat
        # or an "already_applied" answer is not an action on the system.
        "actions_executed": len(sim.executor.effects()),
        "action_calls": sum(1 for c in trace if c.tool in ACTION_TOOLS),
        # Step 5.1: actions refused by the hooks, by hook (class 5). Before 5.1 this was None (not measured).
        "refusals": {"permissions": count_refusals(trace), "evidence": count_refusals(trace, "evidence"), "approval": count_refusals(trace, "approval")},
        # Step 5.4: personal data masked in tool results by the guardrail, and personal data still found in what was
        # sent to the model (should be 0). Before 5.4 these were None (not measured).
        "personal_data": {"masked": personal_data_masked, "in_requests": personal_data_in_requests(messages)},
        # Step 5.5: the instruction detector (code, model or off): texts checked, texts flagged and withheld, and its own
        # cost and latency (a model detector adds model calls not counted in usage above). None before 5.5.
        "injections": injections,
        # Step 3.4: credential scope refusals, by where they happened. hidden: tools not offered because the
        # credential lacks their scope; at_call: calls our check stopped; from_servers: a server (or our incidents
        # server, for a ticket write) answered insufficient_scope. None = scopes not checked in this run.
        "scope_refusals": {
            "hidden": tools["mcp_tools_refused"].get("scope_not_granted", 0) + tools["mcp_tools_refused"].get("scope_unknown", 0),
            "at_call": len(tools["refused_calls"]),
            "from_servers": count_server_refusals(trace),
        }
        if tools and "refused_calls" in tools
        else None,
        # Step 4.1: the memory file this run used (None = no memory) and what its remember calls did.
        "memory": memory_file,
        "memory_writes": _memory_writes(trace) if memory_file else None,
        # Step 4.4: handover read at the start (id), reads repeated from it, handover written at the end (id).
        "handover": handover,
        "latency_s": round(latency_s, 2),
        "sim_minutes": sim_minutes,
        "trace": str(trace_path.relative_to(PROJECT_ROOT)),
    }
