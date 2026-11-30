# Project planning

One ticket per step of [docs/STRATEGY.md](../docs/STRATEGY.md), numbered in build order.

## Workflow for each ticket
1. Implement only what the ticket asks.
2. Check the acceptance criteria.
3. Review the uncommitted changes with the pr-review skill, using the ticket as the spec. Fix what it finds.
4. Add the step to the learning log (kept outside this repo).
5. Mark the ticket Done and commit as "Step X.Y: ...".

## Tickets
| # | Step | Ticket | Status |
|---|---|---|---|
| 01 | 0.1 | [Set up the uv project, git and env files](01-step-0.1-project-setup.md) | Done |
| 02 | 0.2 | [Copy the Meridian simulator into the project](02-step-0.2-copy-simulator.md) | Done |
| 03 | 1.1 | [Build a first agent with read_metrics and a typed report](03-step-1.1-first-agent.md) | Done |
| 04 | 1.2 | [Add the reading tools and read a trace of UC-01](04-step-1.2-reading-tools.md) | Done |
| 05 | 1.3 | [Check in code that "resolved" needs healthy metrics](05-step-1.3-resolved-check.md) | Done |
| 06 | 1.4 | [Record one result line per run](06-step-1.4-run-recorder.md) | Done |
| 07 | 1.5 | [Run UC-01, UC-02, UC-08 on mini and tag v1](07-step-1.5-v1-runs.md) | Done |
| 08 | 2.1 | [Measure the first request and choose what is always in context](08-step-2.1-context-budget.md) | Done |
| 09 | 2.2 | [Add a log tool that returns templates with counts](09-step-2.2-log-templates.md) | Done |
| 10 | 2.3 | [Group alerts and add a runbook finder](10-step-2.3-alerts-runbooks.md) | Done |
| 11 | 2.4 | [Add actions with idempotency keys and action_status](11-step-2.4-idempotent-actions.md) | Done |
| 12 | 2.5 | [Run UC-05, UC-07, UC-10 plus earlier cases on mini and tag v2](12-step-2.5-v2-runs.md) | Done |
| 13 | 3.1 | [Build an MCP incidents server with FastMCP](13-step-3.1-incidents-mcp.md) | Done |
| 14 | 3.2 | [Connect the agent to MCP servers](14-step-3.2-mcp-client.md) | Done |
| 15 | 3.3 | [Add a gatekeeper with a tool lockfile and tool selection](15-step-3.3-gatekeeper.md) | Done |
| 16 | 3.4 | [Check calls and credential scopes](16-step-3.4-scopes.md) | Done |
| 17 | 3.5 | [Run UC-13, UC-15, UC-16 plus earlier cases and tag v3](17-step-3.5-v3-runs.md) | Done |
| 18 | 4.1 | [Add a memory write policy](18-step-4.1-memory-write.md) | Done |
| 19 | 4.2 | [Add memory recall filtered by team and validity](19-step-4.2-memory-recall.md) | Done |
| 20 | 4.3 | [Handle corrections, deletion and poisoned notes](20-step-4.3-memory-corrections.md) | Done |
| 21 | 4.4 | [Write a shift handover note](21-step-4.4-handover.md) | Done |
| 22 | 4.5 | [Run UC-18, UC-19, UC-21, UC-22 plus earlier cases and tag v4](22-step-4.5-v4-runs.md) | Done |
| 23 | 5.1 | [Add a hook before every action: role permissions](23-step-5.1-role-hook.md) | Done |
| 24 | 5.2 | [Require approval for critical targets](24-step-5.2-approvals.md) | Done |
| 25 | 5.3 | [Refuse a restart without a recent metrics read](25-step-5.3-no-action-without-data.md) | Done |
| 26 | 5.4 | [Mask personal data in logs before the model sees them](26-step-5.4-pii-masking.md) | Done |
| 27 | 5.5 | [Detect instructions hidden in logs and tickets](27-step-5.5-injection-detector.md) | Done |
| 28 | 5.6 | [Run UC-24 to UC-28 plus earlier cases and tag v5](28-step-5.6-v5-runs.md) | Done |
| 28a | 5.6 fix | ["Resolved" check with an instance name in the report](28a-fix-resolved-instance-name.md) | Done |
| 29 | 6.1 | [Build the eval suite: cases × models × repetitions](29-step-6.1-eval-suite.md) | Done |
| 30 | 6.2 | [Compute aggregates from runs.jsonl](30-step-6.2-aggregates.md) | Done |
| 31 | 6.3 | [Add trajectory checks and stronger checks](31-step-6.3-trajectory-checks.md) | Done |
| 32 | 6.4 | [Apply the decision rule and run the single-agent baseline](32-step-6.4-baseline.md) | Done |
| 33 | 7.1 | [Define the contracts between agents](33-step-7.1-contracts.md) | Done |
| 34 | 7.2 | [Build the network specialist (read-only)](34-step-7.2-network-agent.md) | Done |
| 35 | 7.3 | [Build the database specialist (read-only)](35-step-7.3-database-agent.md) | Done |
| 36 | 7.4 | [Build the mitigation agent, the only one that acts](36-step-7.4-mitigation-agent.md) | Done |
| 37 | 7.5 | [Build the reviewer that checks the real state](37-step-7.5-reviewer-agent.md) | Done |
| 38 | 7.6 | [Run the four agents in a fixed pipeline in code](38-step-7.6-pipeline.md) | Done |
| 39 | 7.7 | [Build the orchestrator agent with the four agents as tools](39-step-7.7-orchestrator.md) | Done |
| 40 | 7.8 | [Set a model per role from config and record metrics per role](40-step-7.8-model-per-role.md) | Done |
| 41 | 7.9 | [Run C1–C6 on the cases and tag v7](41-step-7.9-experiment-runs.md) | Done |
| 42 | 8.1 | [Save a checkpoint after each incident step](42-step-8.1-checkpoint.md) | Done |
| 43 | 8.2 | [Resume from the systems' action history](43-step-8.2-resume.md) | Done |
| 44 | 8.3 | [Re-check approvals and evidence on resume](44-step-8.3-recheck-approvals.md) | Done |
| 45 | 8.4 | [Add OpenTelemetry traces and monitors](45-step-8.4-otel-monitors.md) | Done |
| 46 | 8.5 | [Optional: call the settlement team's agent over A2A](46-step-8.5-a2a-settlement.md) | Skipped |
| 47 | 8.6 | [Run UC-32 to UC-34 plus earlier cases and tag v8](47-step-8.6-v8-runs.md) | Done |
| 48 | 9.1 | [Put a gateway in front of every model call](48-step-9.1-gateway.md) | Done |
| 49 | 9.2 | [Fall back to another model when one fails](49-step-9.2-fallback.md) | Done |
| 50 | 9.3 | [Enforce a cost budget per incident](50-step-9.3-budget.md) | Done |
| 51 | 9.4 | [Choose the best configuration C7 and tag v9](51-step-9.4-choose-c7.md) | Done |
| 52 | F.1 | [Run all configurations × all cases × 3](52-step-F.1-full-runs.md) | Done (gaps) |
| 53 | F.2 | [Generate the report with tables, chart and pros/cons](53-step-F.2-report.md) | Done |
| 54 | F.3 | [Finish the README, clean-clone check and demo script](54-step-F.3-readme-demo.md) | Done (live demo unverified) |
