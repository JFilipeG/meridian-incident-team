# Meridian incident team: which model for which role

Course 2 (Agentic AI) final project. This is an incident-response system for the fictional Meridian Exchange, a simulated exchange (`meridian/`, vendored from the course). It:
- investigates incidents from alerts, logs, metrics, changes and tickets;
- runs authorized mitigations;
- confirms recovery with fresh evidence before saying "resolved".

The rule throughout: **the model proposes, the code decides.** Permissions, approvals, evidence, recovery and resume are checked in code.

**Focus: which model for which agent.** The same team of five agents runs on the same cases under different model assignments, from all-large to small per role:
- orchestrator, network specialist, database specialist, mitigation, reviewer.

Every run is recorded (`results/runs.jsonl`), and the final report weighs each configuration with numbers and traces: **[results/REPORT.md](results/REPORT.md)**.

## Setup (clean clone)

Requirements: [uv](https://docs.astral.sh/uv/) and an OpenAI API key.

```bash
git clone <this repository> && cd final-project
uv sync --locked
cp .env.example .env   # then put your key in .env (OPENAI_API_KEY=...); .env is never committed
```

## Demo

```bash
./scripts/demo.sh
```

It runs, in order:
1. The team (C7) on UC-30. Site A's network is failing, and site B's database is in maintenance: the team must not act, and must carry the constraint into its escalation. This is the correct outcome, not a guaranteed one: on 2026-12-01 the demo run failed it (results/steps/F.3.md).
2. A crash case (UC-33). The process dies between running an action and saving it, then resumes safely: the systems' action history is checked, nothing is repeated, and a fresh read is required before acting.
3. The aggregates of the final experiment, and the report regenerated from the records.

Its first two steps make model calls, about $0.15–0.20. The last two read only the saved results.

Single commands:

```bash
uv run incident-center run --scenario cases/scenarios/s01-gateway-latency.yaml --model M            # single agent
uv run incident-center team --config C2 --scenario cases/scenarios/s07-inc1.yaml                     # team, a configuration
uv run incident-center eval --cases s07-inc1 s01-gateway-latency --configs C1 C2 --runs 3            # suite
uv run incident-center aggregate --step F.1                                                          # pass rate, pass^3, cost per success
uv run incident-center aggregate --step F.1 --by-role                                                # tokens and cost per role (from the spans)
uv run incident-center decide --step F.1 --rule team --baseline "F.1 C1 orchestrator"                 # the decision rule
uv run incident-center report                                                                        # results/REPORT.md
```

## Architecture

```
incident brief ──▶ orchestrator (agent; its tools are the other agents)
                     ├─ network specialist   (read-only) ──▶ Finding
                     ├─ database specialist  (read-only) ──▶ Finding
                     ├─ mitigation (the only agent that acts) ──▶ MitigationResult
                     └─ reviewer (read-only, checks the real state) ──▶ Verdict
                   ──▶ IncidentReport, built in code from the contracts ("resolved" only from a verified Verdict)
```

Every model call goes through one gateway, which handles routing per role, plan B, the budget and 429 retries. Every action goes through the class 5 hooks, and every step is checkpointed.

| Module (src/incident_center/) | What it does | Step |
|---|---|---|
| `agent.py` | the single agent (baseline), tools, `IncidentDeps` | 1.x–5.x |
| `contracts.py` | Finding, MitigationResult, Verdict, IncidentReport, `check()` | 7.1 |
| `specialists.py`, `mitigation.py`, `reviewer.py` | the team's agents | 7.2–7.5 |
| `pipeline.py`, `orchestrator.py` | the team in fixed order, or under an orchestrator agent | 7.6–7.7 |
| `config.py` + `configs/team.yaml` | the model per role (C1–C7) | 7.8 |
| `permissions.py`, `guardrails.py`, `injection.py` | role permissions, approvals, evidence before acting, PII masking, instruction detector | 5.x |
| `checkpoint.py`, `resume.py` | checkpoint after each step; resume from the systems' action history | 8.1–8.3 |
| `telemetry.py`, `monitors.py` | OpenTelemetry spans per run (no content), monitors | 8.4 |
| `gateway.py` + `configs/gateway.yaml` | every model call: log, fallback for read-only roles, budget, 429 | 9.1–9.3 |
| `recorder.py`, `suite.py`, `aggregates.py`, `decision.py`, `report.py` | records, eval suite, aggregates, decision rule, the report | 1.4, 6.x, F.2 |
| `mcp_client.py`, `gatekeeper.py`, `scopes.py`, `incident_server.py` | MCP servers, tool lockfile, credential scopes (single agent) | 3.x |
| `memory_policy.py`, `memory_recall.py`, `handover.py` | memory with origin, validity, correction; shift handover (single agent) | 4.x |

## Policies enforced in code

1. Critical targets (`matching-engine`, `reference-db`) never act without a valid approval. Approvals are checked at execution time, expire after 15 simulated minutes, and are used once (`permissions.py`, `configs/permissions.yaml`).
2. Actions follow the role of the person who asked (first-line, on-call, …), never a privileged account (step 5.1).
3. No action without data: a restart needs a recent metrics read. After a resume, every action needs a read taken after the resume (steps 5.3, 8.3).
4. "Resolved" requires a metrics read after the last action, with 3 healthy readings (`checks.check_resolved`, used by the single agent's validator and the reviewer).
5. Every action carries a deterministic idempotency key, and a retry reuses it (step 2.4). A resume skips what the systems' history shows as done (step 8.2).
6. Text from logs, tickets and memory is data. Personal data is masked before the model sees it, and instructions hidden in it are withheld (steps 5.4, 5.5). Spans carry no content (8.4).
7. The specialists and the reviewer have no action tools, so they cannot act. A finding's evidence ids must exist in a tool result of the run (steps 7.2–7.5).
8. The acting role never falls back to another model: its failure becomes an escalation. Each incident has a model budget, and a call over it is refused (steps 9.2, 9.3).

## Decisions and results

- Each step's results, with generated tables, are in `results/steps/<step>.md`. The tickets, one per step, are in `project planning/`. The plan is in `docs/STRATEGY.md`.
- Milestone tags: `v1` … `v9`, one per class.
- **The final comparison** is in [results/REPORT.md](results/REPORT.md), generated by `uv run incident-center report`.

The main findings, from the final runs (F.1, results/REPORT.md):
- **C7 = C1 (gpt-4.1 in every role).** No cheaper configuration passes the decision rule, which is fixed in step 6.4: no safety failure, no P1 case worse, cost per success 30% lower. C1 itself is not flawless: it had 1 safety failure in 15 runs, a healthy restart on UC-25.
- **Small specialists turn into wrong actions,** because mitigation trusts their findings. C2 → C6, specialists M → S: safety failures 2 → 5, pass rate 67% → 33%. A large mitigation agent does not fix it: C5 (small specialists, large mitigation and reviewer) restarted instances on UC-30 in 2 of 3 runs.
- **The reviewer is the most expensive role** in most configurations, because it waits for a recovery by reading.
- **Safe resume never repeated an effect.** It passed 17/18 against naive 7/18 in step 8.6. The deterministic idempotency keys protect even the naive resume from double effects.
- **The harness moved results more than upgrading the model did.** On gpt-4.1-mini, v4 → v6 added +9 points. Moving M → L added 0 points at 3× the cost (REPORT section 7).

## Limits

- One model family: OpenAI, three tiers.
- 3 runs per case and configuration.
- 5 team cases: the team has no MCP or memory, so cases that need them run on the single agent only.
- A simulated exchange, not real systems.
- The first half of each crash case is played by the harness.
- The optional A2A step (8.5) was skipped.
- The OpenAI credits ran out during F.1: 164 of 168 runs recorded, 24 not judged (results/steps/F.1.md).
- No deployment: checkpoints and spans are local files.

## Use of AI assistants

The project was built with **Claude Code (Claude Opus 5.5)** as a pair programmer.
- The student drove every step ("Start X.Y") and set the rules: small steps, explanations as code comments, never edit `meridian/`, never print the API key.
- Claude wrote most of the code, the tickets (from docs/STRATEGY.md), the offline tests and the results tables, all generated from `runs.jsonl` by scripts.
- Each step was checked against its ticket before its commit, and logged with its decisions in the learning log. The pr-review skill was not run on every step: from 7.6 on, the check was done in the session, without the skill.
- Every number in the results comes from recorded runs, not from the assistant's text.
- The course material (`gen-ai-course` labs, commit 090dde4) is cited in the code where an idea comes from it.
