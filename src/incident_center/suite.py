"""Step 6.1: the eval suite. A list of cases x a list of models x N repetitions, every run saved.

Class 6, offline evaluation on prepared cases: the cases are fixed scenarios with check files (cases/), so a change
to the agent or a different model is measured on the same incidents, not on whatever happened that day. One run
proves little: the same model on the same case can pass once and fail the next time, so each pair runs N times.

Each run is an ordinary `run` (cli.run_once): fresh simulator, same recorder, one line in results/runs.jsonl with its
trace. The suite only plans the runs, keeps going when one breaks, and prints what happened. Aggregates (pass rate,
pass^k, cost per success) are computed from runs.jsonl in step 6.2, never from this printout.

Course lab: gen-ai-course 06-evaluation/lab/suite.py (commit 090dde4) runs the cases in parallel threads. Here they
run one after another: run_number is counted from runs.jsonl before each append, so two runs of the same case at the
same time could get the same number; and a sequential suite stays under the API rate limits.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from incident_center.config import PROJECT_ROOT, resolve_model

SCENARIOS_DIR = PROJECT_ROOT / "cases" / "scenarios"
CHECKS_DIR = PROJECT_ROOT / "cases" / "checks"


def resolve_cases(specs: list[str]) -> list[Path]:
    """Scenario files from the --cases arguments: "all", a case id (s01-gateway-latency), a glob (s05-*) or a path.

    Order kept, duplicates dropped. Anything that matches no file is an error before any run starts: a typo must
    not turn a 20-case suite into a 19-case one that looks complete.
    """
    found: list[Path] = []
    for spec in specs:
        if spec == "all":
            matches = sorted(SCENARIOS_DIR.glob("*.yaml"))
        elif spec.endswith(".yaml"):
            matches = [Path(spec).resolve()] if Path(spec).is_file() else []
        else:
            matches = sorted(SCENARIOS_DIR.glob(f"{spec}.yaml"))
        if not matches:
            raise ValueError(f"No scenario matches {spec!r} (cases/scenarios/)")
        found += [m for m in matches if m not in found]
    return found


@dataclass
class SuiteRun:
    case: str
    tier: str
    repetition: int
    code: int | None = None
    record: dict[str, Any] | None = None
    error: str | None = None  # an exception outside the agent run, so no record was written


def plan(cases: list[Path], tiers: list[str], runs: int) -> list[tuple[int, str, Path]]:
    """(repetition, tier, case) in run order. Repetition is the outer loop: if the suite is stopped halfway, the
    rounds already finished cover every case and model, instead of all repetitions of the first few cases."""
    return [(rep, tier, case) for rep in range(1, runs + 1) for tier in tiers for case in cases]


def run_suite(
    cases: list[Path],
    tiers: list[str],
    runs: int,
    runner: Callable[..., tuple[int, dict[str, Any] | None]],
    **run_options: Any,
) -> list[SuiteRun]:
    """Run every planned run with `runner` (cli.run_once). An exception in one run is caught and the suite goes on.

    Errors inside the agent run (no valid report, model service down, a harness bug) are already turned into a
    recorded outcome by cli._run_agent. What is caught here is what happens outside it (e.g. the simulator failing
    to load a scenario): that run has no line in runs.jsonl, so it is listed at the end and the exit code says so.
    """
    results: list[SuiteRun] = []
    planned = plan(cases, tiers, runs)
    for index, (rep, tier, case) in enumerate(planned, start=1):
        print(f"\n===== eval {index}/{len(planned)}: {case.stem} | {tier} | repetition {rep}/{runs} =====")
        item = SuiteRun(case=case.stem, tier=tier, repetition=rep)
        try:
            item.code, item.record = runner(str(case), tier, **run_options)
        except Exception as error:  # noqa: BLE001 - one broken run must not stop the others (ticket 6.1)
            item.error = f"{type(error).__name__}: {error}"
            print(f"RUN NOT RECORDED: {item.error}")
        results.append(item)
    return results


def preflight(cases: list[Path], tiers: list[str]) -> list[str]:
    """Problems that would make every run fail, found before the first (paid) run."""
    problems = []
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        problems.append("OPENAI_API_KEY is missing. Copy .env.example to .env and set it.")
    for tier in tiers:
        try:
            resolve_model(tier)
        except ValueError as error:
            problems.append(str(error))
    return problems


def unjudged(cases: list[Path]) -> list[str]:
    """Cases without a check file: they run and are recorded, but passed is None (not judged)."""
    return [case.stem for case in cases if not (CHECKS_DIR / case.name).is_file()]


def summary(results: list[SuiteRun]) -> str:
    """One line per case x model: passes out of recorded runs, and the outcomes. A printout for the person running
    the suite; the numbers that go in the report come from runs.jsonl (step 6.2)."""
    groups: dict[tuple[str, str], list[SuiteRun]] = {}
    for item in results:
        groups.setdefault((item.case, item.tier), []).append(item)
    lines = ["", "case | model | passed / judged | outcomes"]
    for (case, tier), items in groups.items():
        # Judged = recorded with passed True or False. A service error or a case without checks has passed None:
        # it is not a wrong answer, so it is not counted as a failure (same rule as the recorder, step 1.4).
        judged = [i.record for i in items if i.record and i.record["passed"] is not None]
        passed = sum(1 for r in judged if r["passed"])
        outcomes = ", ".join(i.record["outcome"] if i.record else "NOT RECORDED" for i in items)  # in repetition order
        lines.append(f"{case} | {tier} | {passed}/{len(judged)} | {outcomes}")
    costs = [i.record["cost_usd"] for i in results if i.record]
    total = "unknown" if any(c is None for c in costs) else f"${sum(costs):.4f}"
    missing = sum(1 for i in results if not i.record)
    lines.append(f"\n{len(results)} runs planned, {len(results) - missing} recorded, {missing} not recorded; cost {total}")
    return "\n".join(lines)
