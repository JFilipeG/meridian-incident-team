# Step F.3: README, clean-clone check and demo

- **README.md** covers: setup, demo, single commands, architecture (diagram and modules by step), the policies enforced in code, decisions and main findings (from F.1), limits, and the use of AI assistants.
- **scripts/demo.sh** has four parts:
  1. the team (C7) on UC-30;
  2. a crash between an action and its save (UC-33), then a safe resume;
  3. the F.1 aggregates;
  4. the report regenerated.

  It stops with a message, and never prints the key, when `.env` has no key.

## Clean-clone check (2026-11-30, commit a0f364f)

`git clone` into a new folder, then only the README's steps:

| Step | Result |
|---|---|
| `uv sync --locked` | installs every dependency from the lock |
| `./scripts/demo.sh` without `.env` | stops: "Set OPENAI_API_KEY in .env first", exit 2 |
| `uv run incident-center aggregate --step F.1` | the F.1 table, the same as results/steps/F.1.md |
| `uv run incident-center report` | rewrites results/REPORT.md byte for byte: `git status` clean after it |
| `uv run incident-center decide --step F.1 --rule team` | failed: its baseline is 7.9 C1. The README now passes `--baseline "F.1 C1 orchestrator"`, checked. |

**Not verified on the clean clone:** the demo's first two parts, which call the models. The OpenAI account ran out of credits during F.1 (results/steps/F.1.md), so they could not run that night.

The same two commands ran earlier the same day on this code's ancestors:
- the team on UC-30 (steps 7.6–7.9, F.1);
- `resume-case` UC-33 safe (steps 8.2, 8.6).

## Live demo, after the credit top-up (2026-12-01, commit 2b80805)

`./scripts/demo.sh`, once, $0.17 in all. Every part ran.
1. **Team (C7 = C1) on UC-30: FAIL.** Mitigation rolled back CHG-4310, an order-gateway deploy from the day before, while site A's network link was the cause (trace `20261201-011624-s07-inc2-C7-b55484`). It then escalated with the MRX-4790 constraint kept, and the report was not "resolved". The monitors fired `repeated_call_no_progress` and `cost_over_limit` ($0.163 > $0.15).
   - The failure is C2's from step 7.9, now on all-large models. C1 passed UC-30 3/3 in F.1, so it is 3/4 over the recorded runs. It was not rerun to get a pass.
2. **Crash at action:1:unsaved + safe resume (C2): PASS.** The rollback was found in the systems' history and skipped; only the restart was handed over; no effect repeated.
3–4. Aggregates and report: as in the clean-clone check.

The demo's text now says "correct outcome" instead of "expected", and its cost estimate is $0.15–0.20.
