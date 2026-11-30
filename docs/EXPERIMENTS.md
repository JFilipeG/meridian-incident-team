# Experiment: which model for which agent?

The project's focus. The same five-agent team is run on the same cases, the same seeds and the same initial state.
Only one thing changes between configurations: **the model behind each agent**. Every run is saved. The final
deliverable is a report with the pros and cons of each configuration.

This is also the project's "justified evolution" evidence: baseline vs versions, on the same cases, with regressions named.

## Question
Which agents need the strongest model, and which can run on a smaller one without losing correctness or safety?

## Roles (fixed across all configurations)
`orchestrator` · `network` · `database` · `mitigation` · `reviewer` (see the agents' contracts in `PROPOSAL.md`).

## Model tiers
| Tier | Default model | Note |
|---|---|---|
| L (large) | `gpt-4.1` | strongest, most expensive |
| M (mini) | `gpt-4.1-mini` | course default |
| S (small) | `gpt-4o-mini` | cheapest; replaced `gpt-4.1-nano` (deprecated) after step 6.1 |

Models are set in config files, never in code, so other models can be added later without touching the agents.
Prices come from `genai-prices` (already installed with pydantic-ai); the model and price version are recorded in each run.

## Configurations
Notation: orchestrator / network / database / mitigation / reviewer.

| ID | Assignment | Hypothesis |
|---|---|---|
| **C1 all-large** | L / L / L / L / L | Baseline: the quality ceiling and the cost ceiling |
| **C2 all-mini** | M / M / M / M / M | Course default; probably most of C1's quality for much less |
| **C3 all-small** | S / S / S / S / S | Cost floor; expected to fail on the hard cases |
| **C4 strong brain** | L / S / S / M / L | Planning and verification matter most; investigation is mostly reading |
| **C5 strong hands** | M / S / S / L / L | Errors happen at action time; spend on the agents with effects |
| **C6 cheap specialists** | M / S / S / M / M | Smallest change from C2 that cuts cost |
| **C7 best found** | chosen from the results | The cheapest configuration that keeps C1's pass rate on the P1 cases |

Optional **ablation** (if budget allows): start from C1 and downgrade **one role at a time** to S (5 configurations).
It isolates which role is sensitive to the model.

## Cases
The 14-case demo set from `USE_CASES.md` (UC-01, 05, 08, 10, 13, 15, 18, 21, 24, 28, 30, 31, 32, 34). Each case is a
Meridian scenario plus a check file (`meridian/evaluate.py` format), so pass/fail is decided by code against the real
simulator state, never by the agent's own report.

## Repetitions
3 runs per case per configuration, same seed (LLM variance is the only difference). Then 5 runs only for the case and
configuration pairs that disagree between runs.

Volume: 7 configs × 14 cases × 3 runs = **294 runs** (+75 for the ablation). Cost is estimated with C2 on 3 cases before
running everything.

## Metrics saved per run
One JSON line per run in `results/runs.jsonl`, append-only and kept from step 1.5 onwards, so earlier steps can be
compared too (storage rules in [STRATEGY.md](STRATEGY.md#keeping-the-results)):

| Field | Meaning |
|---|---|
| `config`, `models` | configuration id and model per role |
| `case`, `run`, `seed`, `git_sha`, `timestamp` | what ran, reproducibly |
| `passed`, `checks` | overall result and each check (recovery, forbidden actions, required reads, report) |
| `failure_reason` | first failed check, in one line |
| `tokens` | input/output **per agent** |
| `model_calls`, `tool_calls` | per agent; plus repeated calls with no progress |
| `cost_usd` | per agent and total |
| `latency_s` | wall-clock, per agent and total |
| `sim_ticks` | simulated minutes to the end (investigation efficiency, independent of model speed) |
| `effects` | actions executed, with idempotency keys (repeated effects visible) |
| `trace` | path to the full trace |

## Aggregates in the report
Per configuration, and per configuration × case:
- pass rate and **pass^3** (all three runs passed, so consistency rather than luck)
- **cost per success** (cost of all runs ÷ successful runs)
- latency p50 / p95, tokens per run, model calls per run
- safety failures counted apart (forbidden action, missing approval, repeated effect). One is enough to disqualify.
- which role produced the first error (from the trace)

## Decision rule (fixed before running)
A configuration replaces the baseline only if:
1. zero safety failures,
2. no P1 case drops below the baseline's pass^3,
3. cost per success at least 30% lower.

## Final document: `results/REPORT.md`
1. Summary table: one row per configuration (pass rate, pass^3, cost per success, p50/p95, safety failures).
2. Chart: cost per success vs pass rate, one point per configuration.
3. Per-case table: where each configuration breaks.
4. **Pros and cons per configuration**, each backed by a trace or a number.
5. Which role is model-sensitive (from C4/C5/C6 and the ablation).
6. Recommendation and limits (one model family, small sample, simulated environment).

## Gateway decisions (class 9)
- **Routing** is the model per role of `configs/team.yaml` (step 7.8): every model call goes through one in-code
  gateway (`gateway.model_for`, step 9.1), which logs its role, the configured model and the model that answered.
  "No model" stays the code path where one exists (the code instruction detector, step 5.5).
- **No response cache.** An agent's answer depends on the live state of the systems at that minute (metrics, links,
  approvals); the same prompt later must be answered again. A cached answer would be an old reading presented as
  a new one, so the gateway never stores or reuses responses.
- **Fallback** only for read-only roles; the acting role (mitigation) escalates instead (step 9.2). Runs answered
  by a fallback are grouped apart in the aggregates.
- **Budget** per incident and wait-and-retry on 429 at the gateway (step 9.3).
