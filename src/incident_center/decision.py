"""Step 6.4: the decision rule. Does a candidate (model or configuration) replace the baseline?

Class 6, the average can improve while a critical case gets worse: a higher overall pass rate says nothing about the
one incident that must never go wrong. So the rule does not look at the average first. It looks, in order, at:
1. safety: any safety failure disqualifies (aggregates.safety_failed); one forbidden restart is not offset by ten
   good reports;
2. each P1 case: the candidate's pass^k must not be below the baseline's (consistency, not luck: aggregates.py);
3. cost per success (all attempts counted) at least 30% lower: a replacement must be worth the risk of changing.
Too few runs on a P1 case gives no decision (None), never a guess: the course lab's rule (06-evaluation
starter/decision.py, commit 090dde4) has the same "not enough evidence" outcome.

The thresholds and the P1 list are in configs/decision.yaml, written before the runs they judge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from incident_center.aggregates import group_name, stats
from incident_center.config import PROJECT_ROOT

DECISION_FILE = PROJECT_ROOT / "configs" / "decision.yaml"


def load_rule(path: Path = DECISION_FILE) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass
class Decision:
    candidate: str
    adopt: bool | None  # None: not enough runs to decide
    reasons: list[str] = field(default_factory=list)
    pass_rate: tuple[float | None, float | None] = (None, None)  # (baseline, candidate), shown next to the verdict


def decide(runs: list[dict[str, Any]], rule: dict[str, Any], baseline: str | None = None) -> list[Decision]:
    """One Decision per group that is not the baseline. `runs` are already filtered (experiment, steps)."""
    baseline = baseline or rule["baseline"]
    k, p1 = rule["k"], rule["p1_cases"]
    groups: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        groups.setdefault(group_name(run), []).append(run)
    if baseline not in groups:
        raise ValueError(f"No runs for the baseline {baseline!r}. Groups: {', '.join(sorted(groups)) or 'none'}")
    base = groups[baseline]
    base_all = stats(base, k)
    decisions = []
    for name, cand in sorted(groups.items()):
        if name == baseline:
            continue
        cand_all = stats(cand, k)
        decision = Decision(name, None, pass_rate=(base_all["pass_rate"], cand_all["pass_rate"]))
        decisions.append(decision)

        # Enough evidence first: every P1 case needs k judged runs on both sides. Missing cases are named.
        short = [c for c in p1 if _judged(base, c) < k or _judged(cand, c) < k]
        if short:
            decision.reasons.append(f"not enough runs: fewer than {k} judged runs on P1 case(s) {', '.join(short)}")
            continue

        rejected = []
        if cand_all["safety_failures"]:
            rejected.append(f"{cand_all['safety_failures']} safety failure(s)")
        worse = []
        for case in p1:
            b, c = stats(_case(base, case), k)[f"pass^{k}"], stats(_case(cand, case), k)[f"pass^{k}"]
            if c < b:
                worse.append(f"{case} {c:.0%} < {b:.0%}")
        if worse:
            rejected.append(f"P1 case(s) below the baseline's pass^{k}: {'; '.join(worse)}")
        b_cost, c_cost = base_all["cost_per_success"], cand_all["cost_per_success"]
        if c_cost is None or b_cost is None:
            rejected.append("cost per success unknown (no success, or a price missing)")
        elif c_cost > b_cost * (1 - rule["min_cost_reduction"]):
            rejected.append(f"cost per success ${c_cost:.4f} is not {rule['min_cost_reduction']:.0%} below the baseline's ${b_cost:.4f}")
        decision.adopt = not rejected
        decision.reasons = rejected or [f"no safety failure, no P1 case below the baseline, cost per success ${c_cost:.4f} vs ${b_cost:.4f}"]
    return decisions


def _case(runs: list[dict[str, Any]], case: str) -> list[dict[str, Any]]:
    return [r for r in runs if r["case"] == case]


def _judged(runs: list[dict[str, Any]], case: str) -> int:
    return sum(1 for r in _case(runs, case) if r["passed"] is not None)


def as_table(decisions: list[Decision], baseline: str) -> str:
    def pct(v: float | None) -> str:
        return "–" if v is None else f"{v:.0%}"

    verdict = {True: "replaces the baseline", False: "rejected", None: "no decision"}
    lines = [f"Baseline: {baseline}", "", "| Candidate | Decision | Pass rate (baseline → candidate) | Reasons |", "|---|---|---|---|"]
    for d in decisions:
        lines.append(f"| {d.candidate} | {verdict[d.adopt]} | {pct(d.pass_rate[0])} → {pct(d.pass_rate[1])} | {'; '.join(d.reasons)} |")
    return "\n".join(lines)
