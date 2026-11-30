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

**Not verified on the clean clone:** the demo's first two parts, which call the models. The OpenAI account ran out of credits during F.1 (results/steps/F.1.md), so they cannot run until credits are added.

The same two commands ran earlier the same day on this code's ancestors:
- the team on UC-30 (steps 7.6–7.9, F.1);
- `resume-case` UC-33 safe (steps 8.2, 8.6).
