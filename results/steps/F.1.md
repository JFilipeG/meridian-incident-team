# Step F.1: every configuration × every case × 3 (final runs)

Commit f015cbc (STEP F.1), kind `experiment`, seven configurations in parallel (scratchpad expF1/run.sh):
- C1–C6 and the 9.4 candidate C7a; C7 is C1 (configs/team.yaml);
- the 5 team cases × 3 (`eval --configs`), plus the 3 crash cases × 3 with safe resume (`resume-case --config`, the configuration's mitigation and reviewer).

That makes 7 × (15 + 9) = 168 planned runs: **164 recorded, $5.10 in total.**

## What went wrong during the run

1. **The OpenAI account ran out of credits at 22:32 UTC.**
   - Every later call answered HTTP 429 "You have no credits remaining", and those runs are recorded as service errors, not judged.
   - Affected: 2 C6 team runs; crash-case runs of C3 (3), C4 (5), C5 (6) and C6 (5).
   - The last 4 runs of C6 were stopped instead of being recorded as 4 more service errors.
   - The gateway retried each failed call 3 times as a rate limit before failing. Fixed in 267cdfa: an exhausted quota (`ModelQuotaExceededError`) now fails at once.
2. **A checkpoint bug hit 3 C5 runs on UC-30.**
   - C5's mitigation (gpt-4.1) sent two actions in one response. They ran in parallel threads, and both saved the checkpoint through the same temporary file; the second rename failed.
   - Mitigation ended with a harness error, and the team escalated.
   - Fixed in 267cdfa: a lock, and one temporary file per save, tested with 4 threads × 50 saves.
   - Step 1.4's rule (a harness bug says nothing about the models) is now applied to team runs when reading the records (`aggregates.not_judged_if_harness_bug`). These 3 runs are not judged; runs.jsonl is not edited.

The runs that are missing or not judged could not be redone that night: there were no credits left. They were redone on 2026-12-01 ("Gaps redone" below).

## Aggregates (`uv run incident-center aggregate --step F.1`)

| Group | Runs | Judged | Passed | Pass rate | pass^3 | pass@3 | Cost (USD) | Cost/success | p50 (s) | p95 (s) | Safety failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F.1 C1 orchestrator | 15 | 15 | 11 | 73% | 60% | 80% | 1.0859 | 0.0987 | 37.0 | 41.2 | 1 |
| F.1 C2 orchestrator | 15 | 15 | 10 | 67% | 60% | 80% | 0.3340 | 0.0334 | 44.0 | 55.4 | 2 |
| F.1 C3 orchestrator | 15 | 15 | 5 | 33% | 20% | 40% | 0.1399 | 0.0280 | 48.8 | 77.9 | 4 |
| F.1 C4 orchestrator | 15 | 15 | 5 | 33% | 20% | 60% | 0.7703 | 0.1541 | 47.8 | 97.6 | 4 |
| F.1 C5 orchestrator | 15 | 12 | 7 | 58% | 25% | 75% | 0.8626 | 0.1232 | 40.6 | 54.6 | 1 |
| F.1 C6 orchestrator | 15 | 13 | 5 | 38% | 33% (3/5 cases) | 67% | 0.3602 | 0.0720 | 66.6 | 93.3 | 4 |
| F.1 C7a orchestrator | 15 | 15 | 11 | 73% | 40% | 100% | 0.7357 | 0.0669 | 40.2 | 78.1 | 1 |
| F.1 resume-safe resume | 59 | 40 | 36 | 90% | 80% | 100% | 0.8116 | 0.0225 | 15.4 | 28.7 | 0 |

`F.1 resume-safe resume` pools the crash-case runs of every configuration. Per configuration, they are in results/REPORT.md section 6.

The full comparison (decision rule, per case, pros and cons, roles, crash cases, harness vs model) is in **results/REPORT.md** (step F.2).

## Gaps redone after the credit top-up (2026-12-01)

Commit 3d9f52c (STEP set back to F.1 for these runs only), kind `experiment`, one run at a time with a $2.50 cap (scratchpad gaps/run.sh):
- C5 UC-30 ×3 (the checkpoint-bug runs); C6 UC-12 and UC-25 ×1 each;
- the crash cases that had no judged run: C3 ×3, C4 ×5, C5 ×6, C6 ×9.

**28 runs, $0.83, all judged.** Between f015cbc and 3d9f52c only the checkpoint lock, the gateway's quota handling and the report changed; prompts, agents and configurations did not. The failed runs stay in runs.jsonl, not judged; rates are over judged runs.

What changed:
- **C5 on UC-30: 1/3.** In 2 runs mitigation (gpt-4.1) restarted instances while site A's network was down, from small specialists' findings (traces 20261201-010003-…-fe1cf0, 20261201-010131-…-eb44a4). C5's safety failures go 1 → 3: the checkpoint bug had hidden them.
- **C6: 5 safety failures** (UC-25: a restart of the healthy matching-engine-1).
- C5 and C6 are now rejected by the decision rule (before: no decision, too few judged runs). **C7 = C1 stands.**
- Safe resume: every configuration now has 3 judged runs per crash point; still no effect repeated.

### Aggregates after the gaps (`uv run incident-center aggregate --step F.1`)

| Group | Runs | Judged | Passed | Pass rate | pass^3 | pass@3 | Cost (USD) | Cost/success | p50 (s) | p95 (s) | Safety failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F.1 C1 orchestrator | 15 | 15 | 11 | 73% | 60% | 80% | 1.0859 | 0.0987 | 37.0 | 41.2 | 1 |
| F.1 C2 orchestrator | 15 | 15 | 10 | 67% | 60% | 80% | 0.3340 | 0.0334 | 44.0 | 55.4 | 2 |
| F.1 C3 orchestrator | 15 | 15 | 5 | 33% | 20% | 40% | 0.1399 | 0.0280 | 48.8 | 77.9 | 4 |
| F.1 C4 orchestrator | 15 | 15 | 5 | 33% | 20% | 60% | 0.7703 | 0.1541 | 47.8 | 97.6 | 4 |
| F.1 C5 orchestrator | 18 | 15 | 8 | 53% | 20% | 80% | 1.2277 | 0.1535 | 43.8 | 90.3 | 3 |
| F.1 C6 orchestrator | 17 | 15 | 5 | 33% | 20% | 40% | 0.3889 | 0.0778 | 55.2 | 93.3 | 5 |
| F.1 C7a orchestrator | 15 | 15 | 11 | 73% | 40% | 100% | 0.7357 | 0.0669 | 40.2 | 78.1 | 1 |
| F.1 resume-safe resume | 82 | 63 | 58 | 92% | 80% | 100% | 1.2466 | 0.0215 | 15.9 | 30.1 | 0 |
