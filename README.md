# Final project — Meridian incident-response system (Course 2: Agentic AI)

Status: planning. Deadline: **30 November, 23:59**. Theme: the common proposal (Meridian Exchange).

## Gist

An incident-response system for the fictional Meridian Exchange (Python simulator, provided in
`../gen-ai-course/meridian/`). It must **investigate** incidents from several sources (alerts, tickets, complaints),
**execute authorized mitigations**, and **confirm recovery with evidence**. Actions on critical components
(`matching-engine`, `reference-db`) need approval.

The model proposes; the code decides (permissions, approvals, validation, verification of effects).

**Focus:** which model for which agent. The same five-agent team (orchestrator, network, database, mitigation,
reviewer) runs on the same cases with different model assignments, from all-large to small per role. Every run's
metrics are saved, and the final report weighs the pros and cons of each configuration.
See [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Minimum requirements (from the project PDF)

| Area | Must have |
|---|---|
| Main flow | End to end, request → verified result; selected context; controlled response to missing info, invalid output, service failure |
| Tools + MCP | Clear tool contracts; one working MCP integration with capability selection; structured outputs validated in code |
| Memory | State across runs with origin, validity, correction, isolation |
| Coordination | Orchestrator + at least 2 specialists with distinct roles; integrated results |
| Verifiable effects | Run an action (simulated is fine) and confirm the consequence before concluding or repeating |
| Permissions | Limits enforced in code; PII protected; approval where required |
| Resume | Persist work state; resume after interruption, re-validating permissions and effects |
| Environment | Synthetic data OK; local data to test external failures; keys only in `.env` |

## Grading

1. Task completion — multi-source case, verified result, controlled failure handling
2. Control and security — authorized action confirmed; improper action refused
3. Coordination and resume — integrated results, inter-specialist failure detected, interruption recovered without repeating effects
4. Justified evolution — baseline vs. versions on the same cases/initial state; new cases, regressions, limits
5. Engineering clarity — runs from README on a clean clone; decisions backed by traces/results

## Deliverables

Proposal (problem, user, flow, diagram) · repo (code, deps + lock, `.env.example`, milestone versions) ·
README (setup, architecture, policies, decisions, limitations, demo, AI-assistant use declared) ·
cases and results (inputs, expected vs. obtained, comparisons, traces, version/model/limits).
Unit tests and from-scratch metrics are **not** required.

## Plan

Built step by step, one step per class: see [docs/STRATEGY.md](docs/STRATEGY.md).

Source material: `../Aulas/` (slides, sessions 1–7), `../project/Projeto Agentic AI.pdf`,
`../gen-ai-course/` (labs, sessions 1–9, simulator).
