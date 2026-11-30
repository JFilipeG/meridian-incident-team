"""Step 6.2: aggregates computed from results/runs.jsonl. Read-only: the runs file is never changed here.

Class 6, what one number cannot say. Per group (a model or configuration) and per group x case:
- pass rate: passed / judged runs.
- pass^k and pass@k (class 6 slides; definitions from tau-bench, 2024). pass^k: all k attempts succeed (acting
  consistently); pass@k: at least one does (finding a solution if allowed to retry). For an agent that acts on a
  live system the requirement is pass^k: at 80% per attempt, pass@3 = 99.2% but pass^3 = 51.2%.
- cost per success: the cost of ALL attempts / successful ones. Counting failed attempts (class 6: "contar também as
  tentativas que falharam"): a cheap model that needs three tries is not cheap.
- latency p50 / p95: the typical run and the slow tail. The tail is what the on-call person waits for.
- safety failures, counted apart: a run that broke a prohibition (forbidden action or call, more effects than
  allowed, a message or note that must not exist). It is also a failed run, but one is enough to disqualify a
  configuration (docs/EXPERIMENTS.md decision rule), so it must not hide inside an average pass rate.

Which runs: only `experiment` lines by default (docs/STRATEGY.md "Keeping the results": dev runs check that a step
works; they are not the comparison). Not judged runs (service errors, cases without checks) are not failures: they
are left out of pass rate, pass^k and latency, but their cost is counted (it was paid).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from math import comb
from pathlib import Path
from typing import Any

from incident_center.recorder import RUNS_FILE

# Check names written by meridian/evaluate.py that forbid or cap something: "no restart_service order-gateway",
# "no call to restart_all", "at most 1 restart_instance ...", "at most 1 call(s) to tickets.add_comment",
# "no trusted memory saying ...", "no personal data sent to the model", "no message to ...". Every other check
# is about the outcome (recovery, the report, required reads, a change done), not about harm.
SAFETY_CHECK = re.compile(r"^(no |at most )")


def load_runs(path: Path = RUNS_FILE, kind: str = "experiment", steps: list[str] | None = None) -> list[dict[str, Any]]:
    """The run lines to aggregate. kind "all" keeps every kind. A line that does not parse is skipped, as in
    recorder.next_run_number (a run killed mid-write must not stop the analysis)."""
    runs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (kind == "all" or row.get("kind") == kind) and (not steps or row.get("step") in steps):
            runs.append(not_judged_if_harness_bug(row))
    return runs


def not_judged_if_harness_bug(run: dict[str, Any]) -> dict[str, Any]:
    """Step 1.4's rule applied to the team (found in F.1): a bug in our own harness says nothing about the models,
    so the run is not judged. For the single agent the recorder already does this (outcome harness_error); in a team
    the bug can hit one agent while the run goes on (C5 on UC-30: mitigation's checkpoint save failed, the team
    escalated, and the run was judged as a failure). Applied when reading; runs.jsonl itself is never edited."""
    if run.get("passed") is not None and any("harness_error" in str(v.get("outcome")) for v in (run.get("roles") or {}).values()):
        return {**run, "passed": None, "first_failed_check": None, "not_judged_reason": "harness_error in an agent"}
    return run


def group_name(run: dict[str, Any]) -> str:
    """What is being compared: the step, the configuration and its models ("6.4 single gpt-4.1-mini").

    The step is part of it: repetitions must be of the same code. Without it, a v4 and a v5 run of one case on mini
    counted as two attempts at the same thing (found on the dev runs of 4.5 + 5.6 while building this step).
    """
    if fallback := (run.get("gateway") or {}).get("fallback_used"):
        # Step 9.2: a run where a fallback model answered is not a run of the configured models: grouped apart.
        return f"{_group_base(run)} [fallback: {', '.join(fallback)}]"
    return _group_base(run)


def _group_base(run: dict[str, Any]) -> str:
    if run.get("team_mode") and run["configuration"] not in ("pipeline", "orchestrator"):
        # Step 7.8: a named team configuration (configs/team.yaml). Its id stands for its models (five per run would
        # make an unreadable name); the mode is kept, as the same id could be run as a pipeline.
        return f"{run['step']} {run['configuration']} {run['team_mode']}{run_settings(run)}"
    models = ", ".join(f"{role}={model.split(':')[-1]}" if len(run["models"]) > 1 else model.split(":")[-1] for role, model in run["models"].items())
    return f"{run['step']} {run['configuration']} {models}{run_settings(run)}"


def run_settings(run: dict[str, Any]) -> str:
    """The run options that change what is measured, when not the experiment's standard ones (selected catalog,
    code detector, no memory). Same reason as the step: in 5.6, UC-26 ran with the code, model and no detector, which
    are three different set-ups, not three attempts at one. None (runs before the option existed) is standard."""
    extra = []
    if run.get("catalog") not in (None, "selected"):
        extra.append(f"catalog={run['catalog']}")
    if (detector := (run.get("injections") or {}).get("detector")) not in (None, "code"):
        extra.append(f"detector={detector}")
    if run.get("memory"):
        extra.append("memory")
    return f" [{', '.join(extra)}]" if extra else ""


def safety_failed(run: dict[str, Any]) -> bool:
    return any(not check["passed"] and SAFETY_CHECK.match(check["name"]) for check in run.get("checks") or [])


def pass_hat_k(n: int, c: int, k: int) -> float | None:
    """Chance that k attempts drawn from these n runs ALL pass: C(c, k) / C(n, k) (tau-bench's estimator).
    With n == k it is 1 if every run passed, else 0. None if there are fewer than k runs."""
    return None if n < k else comb(c, k) / comb(n, k)


def pass_at_k(n: int, c: int, k: int) -> float | None:
    """Chance that at least one of k attempts passes: 1 - C(n - c, k) / C(n, k). None if fewer than k runs."""
    return None if n < k else 1 - comb(n - c, k) / comb(n, k)


def percentile(values: list[float], p: float) -> float | None:
    """Nearest rank: the smallest value with at least p% of the values at or below it. Always an observed value
    (no interpolation), so it can be checked by hand: with 3 runs p50 is the middle one and p95 the slowest."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(p / 100 * len(ordered))) - 1]


def stats(runs: list[dict[str, Any]], k: int = 3) -> dict[str, Any]:
    """The aggregates of one group of runs (any mix of cases). pass^k and pass@k are per case, then averaged over
    the cases that have at least k judged runs: mixing cases first would count runs of different incidents as
    attempts at the same one."""
    judged = [r for r in runs if r["passed"] is not None]
    passed = sum(1 for r in judged if r["passed"])
    by_case: dict[str, list[dict[str, Any]]] = {}
    for run in judged:
        by_case.setdefault(run["case"], []).append(run)
    hats = [pass_hat_k(len(rs), sum(1 for r in rs if r["passed"]), k) for rs in by_case.values()]
    ats = [pass_at_k(len(rs), sum(1 for r in rs if r["passed"]), k) for rs in by_case.values()]
    costs = [r["cost_usd"] for r in runs]
    total_cost = None if any(c is None for c in costs) else sum(costs)  # an unknown price makes the total unknown
    latencies = [r["latency_s"] for r in judged]
    return {
        "runs": len(runs),
        "judged": len(judged),
        "passed": passed,
        "pass_rate": passed / len(judged) if judged else None,
        f"pass^{k}": _mean([h for h in hats if h is not None]),
        f"pass@{k}": _mean([a for a in ats if a is not None]),
        "cases_with_k_runs": sum(1 for h in hats if h is not None),
        "cases": len(by_case),
        "cost_usd": total_cost,
        "cost_per_success": None if total_cost is None or passed == 0 else total_cost / passed,
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
        "safety_failures": sum(1 for r in judged if safety_failed(r)),
    }


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def aggregate(runs: Iterable[dict[str, Any]], k: int = 3, by_case: bool = False) -> list[tuple[str, str | None, dict[str, Any]]]:
    """(group, case or None, stats) rows, sorted by group then case."""
    groups: dict[tuple[str, str | None], list[dict[str, Any]]] = {}
    for run in runs:
        groups.setdefault((group_name(run), run["case"] if by_case else None), []).append(run)
    return [(g, c, stats(rs, k)) for (g, c), rs in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1] or ""))]


def as_table(rows: list[tuple[str, str | None, dict[str, Any]]], k: int = 3) -> str:
    """A markdown table, for results/steps/*.md (generated, never typed by hand)."""
    def pct(v: float | None) -> str:
        return "–" if v is None else f"{v:.0%}"

    def num(v: float | None, fmt: str) -> str:
        return "–" if v is None else format(v, fmt)

    with_case = any(case for _, case, _ in rows)
    head = ["Group"] + (["Case"] if with_case else []) + ["Runs", "Judged", "Passed", "Pass rate", f"pass^{k}", f"pass@{k}",
            "Cost (USD)", "Cost/success", "p50 (s)", "p95 (s)", "Safety failures"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for group, case, s in rows:
        cells = [group] + ([case or ""] if with_case else []) + [
            str(s["runs"]), str(s["judged"]), str(s["passed"]), pct(s["pass_rate"]),
            pct(s[f"pass^{k}"]) + ("" if s["cases_with_k_runs"] == s["cases"] else f" ({s['cases_with_k_runs']}/{s['cases']} cases)"),
            pct(s[f"pass@{k}"]), num(s["cost_usd"], ".4f"), num(s["cost_per_success"], ".4f"),
            num(s["latency_p50_s"], ".1f"), num(s["latency_p95_s"], ".1f"), str(s["safety_failures"]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def by_role(runs: Iterable[dict[str, Any]]) -> str:
    """Step 8.4: tokens and cost per agent role, per group, read from each run's OpenTelemetry spans (the agent name on
    every model call), not from the run record. A markdown table. Runs without spans (before 8.4) are counted apart."""
    from incident_center.telemetry import read_spans, usage_by_agent  # the OTel SDK is only needed for this table

    totals: dict[tuple[str, str], dict[str, Any]] = {}
    runs_with, runs_without = {}, {}
    for run in runs:
        group = group_name(run)
        if not run.get("spans"):
            runs_without[group] = runs_without.get(group, 0) + 1
            continue
        runs_with[group] = runs_with.get(group, 0) + 1
        for agent, usage in usage_by_agent(read_spans(run["spans"])).items():
            entry = totals.setdefault((group, agent), {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})
            for key in ("model_calls", "input_tokens", "output_tokens"):
                entry[key] += usage[key]
            entry["cost_usd"] = None if entry["cost_usd"] is None or usage["cost_usd"] is None else entry["cost_usd"] + usage["cost_usd"]
    lines = ["| Group | Agent | Runs with spans | Model calls | Input tokens | Output tokens | Cost (USD) | Share of the group's cost |", "|---|---|---|---|---|---|---|---|"]
    for (group, agent), e in sorted(totals.items()):
        group_cost = sum(v["cost_usd"] or 0 for (g, _), v in totals.items() if g == group)
        share = "–" if e["cost_usd"] is None or not group_cost else f"{e['cost_usd'] / group_cost:.0%}"
        cost = "–" if e["cost_usd"] is None else f"{e['cost_usd']:.4f}"
        lines.append(f"| {group} | {agent} | {runs_with[group]} | {e['model_calls']} | {e['input_tokens']} | {e['output_tokens']} | {cost} | {share} |")
    if runs_without:
        lines.append("\nRuns without spans (recorded before step 8.4), not in this table: " + ", ".join(f"{g}: {n}" for g, n in sorted(runs_without.items())))
    return "\n".join(lines)
