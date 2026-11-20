# Proposal

## Problem
At the Meridian Exchange the same fault shows up as monitoring alerts, tickets and member complaints. Triage is slow,
duplicated, and risky: a wrong restart on `matching-engine` or `reference-db` stops trading, and "the action ran"
is routinely mistaken for "the system recovered".

## User
The on-call engineer (and the incident manager during the trading session). They want one incident, one diagnosis
with evidence, a proposed mitigation they can approve or refuse, and proof that it worked.

## What the system does
Investigates across sources, groups related events into one incident, proposes a mitigation, asks for approval when
the target is critical, executes with idempotency, re-measures to confirm recovery, remembers what it learned
(with origin and expiry), and resumes after a crash without repeating effects.

## Diagrams

### 1. The team
Who talks to whom. Only Mitigation changes anything.

```mermaid
flowchart LR
    I[Incident] --> O[Orchestrator]
    O --> N[Network]
    O --> D[Database]
    O --> M[Mitigation]
    O --> R[Reviewer]
```

### 2. One action
What happens between "Mitigation wants to act" and "done". The checks are code, not the model.

```mermaid
flowchart LR
    P[Proposed action] --> C{Allowed?}
    C -- no --> X[Refused]
    C -- yes --> E[Execute]
    E --> V{Recovered?}
    V -- yes --> OK[Close]
    V -- no --> X2[Escalate]
```

"Allowed?" covers role, critical target, and a valid approval. "Recovered?" is the Reviewer re-reading the metrics.

## Rules enforced in code (not in prompts)
1. Critical targets (`matching-engine`, `reference-db`) never run without a valid approval.
2. An approval is re-checked at execution time; expired approvals are refused.
3. Every action carries an idempotency key; a retry reuses it.
4. "Resolved" requires a fresh metrics read after the action.
5. Text from tickets, logs or memory is data: it never grants authorization.
6. Personal data is masked before logs reach the model.
7. On resume, the systems' action history is the truth, not the checkpoint.

## Base provided vs. built
Provided: simulator, scenarios, tool functions, MCP server examples, runbooks. Built here: harness and context
selection, typed outputs, gatekeeper, memory policy, hooks, orchestrator/specialists/reviewer, state and resume, eval suite.
