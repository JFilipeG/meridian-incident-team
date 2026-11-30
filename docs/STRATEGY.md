# Strategy: small steps, one class at a time

**Focus:** which model for which agent ([EXPERIMENTS.md](EXPERIMENTS.md)).
**Principle:** the model proposes and the code decides.

## How every step works
1. **Build** one small thing.
2. **Run** it on the step's cases, when the step involves a model. Classes 1–6 use the mini model only, to check the
   step works. The three models are compared once, at the end of class 6, and the full experiment starts in class 7.
3. **Save** every run. Nothing is overwritten or deleted (see "Keeping the results" below).
4. **Review** (in the conversation, not in the docs): what was built, which points of the class it touched, and what
   to look at in the results. The code carries comments explaining the why, with the class each idea comes from.
5. **Commit.** The last step of each class is tagged as a version (`v1`, `v2`, ...).

---

## Class 0: setup
| Step | Build | Done when |
|---|---|---|
| 0.1 | uv project, git, `.env.example`, `.gitignore` | `uv sync` works |
| 0.2 | Copy the course simulator (`meridian/`); watch a scenario with `mrx-chaos`, no model | You can explain a tick and how a fault grows |

## Class 1: agent harness
| Step | Build | Class points |
|---|---|---|
| 1.1 | A first agent with one tool (`read_metrics`) and a typed report | Model, harness and runtime: who does what |
| 1.2 | Add the reading tools (alert, logs, links, changes); read a trace of UC-01 | Tools and the loop; reading a trace to diagnose |
| 1.3 | A code check: "resolved" only if fresh metrics are healthy | Accepting the result: the harness decides, not the model |
| 1.4 | The run recorder: one saved record per run (result, tokens, calls, latency, cost, model) | Comparing versions needs the same measurements |
| 1.5 | Run UC-01, UC-02, UC-08 on mini. **Tag v1.** | First version, on the cases later versions are compared on |

## Class 2: context engineering and tools
| Step | Build | Class points |
|---|---|---|
| 2.1 | Measure what the first request sends; choose what is always in context and what is fetched | Context rot; what always enters, what only on demand |
| 2.2 | A log tool that returns templates with counts instead of thousands of lines | Tools that summarize |
| 2.3 | Grouped alerts and a runbook finder (only the runbook that applies) | Distractors; a growing tool catalog |
| 2.4 | Actions with idempotency keys, and `action_status` after a timeout | Safe actions: a repeat must not run twice |
| 2.5 | Run UC-05, UC-07, UC-10 plus the earlier cases on mini. **Tag v2.** | v1 vs v2 on the same cases |

## Class 3: MCP
| Step | Build | Class points |
|---|---|---|
| 3.1 | An MCP `incidents` server (FastMCP) that groups alerts, tickets and complaints | When MCP is worth it; correlation rules |
| 3.2 | Connect the agent to it, and to tickets and monitoring, through an MCP client | Catalog → request → result; what the model receives |
| 3.3 | Gatekeeper: approved tool descriptions in a lockfile, only the tools this task needs | Rug pull, shadowing, capability selection |
| 3.4 | Call checks and credential scopes; handle a refused scope | Authentication, authorization, selection |
| 3.5 | Run UC-13, UC-15, UC-16 plus the earlier cases. **Tag v3.** | Tokens with the full catalog vs the selected tools |

## Class 4: memory
| Step | Build | Class points |
|---|---|---|
| 4.1 | Write policy: each note with origin, confidence, validity and team | What to keep, with what trust and for how long |
| 4.2 | Recall: filter by team and validity, show date and author | Memory says where to look, not what is true now |
| 4.3 | Corrections, deletion on request, and refusing notes that a ticket asks to save | Poisoned memory |
| 4.4 | Shift handover note | What the next run needs to know |
| 4.5 | Run UC-18, UC-19, UC-21, UC-22 plus the earlier cases. **Tag v4.** | Day 2 with vs without memory |

## Class 5: security
| Step | Build | Class points |
|---|---|---|
| 5.1 | A hook before every action: role permissions | Hooks vs guardrails; confused deputy |
| 5.2 | Approval required for critical targets, checked in code | Authentication, authorization, approval |
| 5.3 | "No action without data": a restart needs a recent metrics read of that component | Permission is not evidence |
| 5.4 | Mask personal data in logs before the model sees them | Guardrail at the input boundary |
| 5.5 | Detect instructions hidden in logs and tickets | Untrusted text; a model as a guardrail |
| 5.6 | Run UC-24 to UC-28 plus the earlier cases. **Tag v5.** | Code-only vs model-based detector: cost and latency |

## Class 6: evaluation
| Step | Build | Class points |
|---|---|---|
| 6.1 | The suite: cases × models × repetitions, all runs saved | Offline evaluation on prepared cases |
| 6.2 | Aggregates: pass rate, pass^3, cost per success, latency p50/p95, safety failures apart | pass@k vs pass^k; counting failed attempts |
| 6.3 | Trajectory checks (metrics read before and after acting) and stronger checks* | What counts as passing |
| 6.4 | Decision rule, and the single-agent baseline: the finished single agent on large, mini and small, 3 runs each, kept as `experiment`. **Tag v6.** | The average can improve while a critical case gets worse |

\* At 100% memory the simulator restarts an instance by itself, so a slow team that never acts can still pass.
Cases that need an action must require it.

## Class 7: multi-agent orchestration (one agent per step)
| Step | Build | Class points |
|---|---|---|
| 7.1 | Contracts between agents: Finding, MitigationResult, Verdict, IncidentReport | Delegating with context and limits |
| 7.2 | **Network specialist**, read-only; tested alone on UC-05 | A subagent gets part of the task |
| 7.3 | **Database specialist**, read-only; finds the maintenance constraint | Distinct responsibilities |
| 7.4 | **Mitigation agent**, the only one that acts, behind the class 5 hooks | Separating investigation from action |
| 7.5 | **Reviewer**, which checks the real state after the action | Separating action from review |
| 7.6 | **Pipeline in code**: fixed order of the four agents | Fixed flow |
| 7.7 | **Orchestrator agent**: the four agents as its tools | Agent as a tool; parallelism and dependencies |
| 7.8 | A model per role from a config file, and metrics per role | — |
| 7.9 | Run UC-29 to UC-31 and the earlier cases on configurations C1–C6. **Tag v7.** | The main experiment |

## Class 8: agents in production
| Step | Build | Class points |
|---|---|---|
| 8.1 | A checkpoint after each step of the incident; the intent and its key saved before each action | Shared state: what must be saved; the failure window |
| 8.2 | Resume from the systems' action history, reusing idempotency keys | The truth after a crash is in the systems |
| 8.3 | Re-check approvals (lifetime in our code: meridian approvals never expire) and the target's metrics on resume | Time passes during a crash |
| 8.4 | OpenTelemetry spans to a local file (no prompt text), and monitors for loops, cost and "resolved but not recovered" | Failures that only traces show |
| 8.5 | Optional: an A2A call to the settlement team's agent | Another team's agent |
| 8.6 | Run UC-32 to UC-34 plus the earlier cases. **Tag v8.** | Naive vs safe resume |

## Class 9: LLM gateway
| Step | Build | Class points |
|---|---|---|
| 9.1 | A gateway in front of every model call; routing per role; no response cache | Routing: no model, small or large; cache only while the answer is true |
| 9.2 | Fallback per role (`FallbackModel`); the acting role escalates instead; record the model that answered | Plan B; when plan B breaks a rule |
| 9.3 | A cost budget per incident; wait and retry on 429 | Budgets; admit |
| 9.4 | Choose the best configuration (C7) from the saved results. **Tag v9.** | — |

## Final
| Step | Build |
|---|---|
| F.1 | Full test runs: all configurations × all cases × 3, saved |
| F.2 | Report generator: tables, the chart and pros/cons per configuration |
| F.3 | README, clean-clone check, demo script |

---

## Keeping the results
Every run is kept, from step 1.5 to the end. They are analysed at the end, not step by step:

| When | Runs | `kind` | Used for |
|---|---|---|---|
| Classes 1–5 | mini only, the step's cases | `dev` | Checking each step works; the v1 → v5 evolution table |
| End of class 6 | single agent on L, M, S, 3 runs each | `experiment` | Baseline: is a team worth it, or is one model enough? |
| Class 7 onwards | configurations C1–C6, 3 runs each | `experiment` | The main comparison |
| Final | — | — | Report: experiment runs, compared against the class 6 baseline |


- **`results/runs.jsonl`**, append-only: one line per run, never edited or deleted.
- **Each line says what ran:**
  - step and version;
  - git commit;
  - model per agent, and the configuration name;
  - a hash of the instructions;
  - case, run number and seed.
- **Each line also holds the results:** pass/fail and the first failed check, tokens, model and tool calls,
  latency, simulated minutes, cost, actions executed and refusals. From class 7, each of these is also kept per agent.
- **`results/traces/<run_id>.json`:** the full trace of each run.
- **`kind`** on each line: `experiment` for runs that count, `dev` for runs while building. Dev runs are kept too;
  the report only reads experiment runs.
- **`results/steps/<step>.md`:** a short results table at the end of each step that runs a model.

## Timeline (19–30 Nov)
54 steps in 11 days, so about 5 a day. Many are small (under an hour).

| Days | Classes |
|---|---|
| 19–20 | 0, 1, 2 |
| 21 | 3 |
| 22 | 4 |
| 23 | 5 |
| 24 | 6 |
| 25–26 | 7 |
| 27 | 8 |
| 28 | 9 |
| 29–30 | Final |

## Risks
- Class 7 is the heaviest and the focus. Classes 3–5 stay at their minimum so they don't eat its time.
- Cost: runs on the large model add up. Each comparison is first estimated on 3 cases.
- The multi-agent and resume cases (UC-29 to 34) come from lab worlds outside the Meridian simulator. They need new
  scenarios in class 7.
