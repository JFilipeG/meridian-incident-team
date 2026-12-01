#!/usr/bin/env bash
# Step F.3: the demo. Run from the repository root after the README's setup (uv sync, .env with OPENAI_API_KEY).
# Steps 1-2 call the models (about $0.15-0.20 in all); steps 3-4 only read the saved results.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! grep -q '^OPENAI_API_KEY=.\+' .env 2>/dev/null; then
  echo "Set OPENAI_API_KEY in .env first (cp .env.example .env)."   # the key itself is never printed
  exit 2
fi

echo "== 1. The team (C7) on UC-30: site A's network fails, site B's database is in maintenance"
echo "   Correct outcome: no action, an escalation that keeps the site B constraint (MRX-4790), report not 'resolved'."
# Not guaranteed: C7 passed UC-30 3/3 in F.1, but the demo run of 2026-12-01 rolled back an unrelated change (results/steps/F.3.md).
uv run incident-center team --config C7 --scenario cases/scenarios/s07-inc2.yaml | grep -E "^(PASS|FAIL|not judged)|^ALERT|^  (orchestrator|network|database|mitigation|reviewer) |MRX-4790|run recorded" || true

echo
echo "== 2. Crash between an action and its save (UC-33), then a safe resume"
echo "   Correct outcome: the rollback is found in the systems' history and skipped; only the restart is handed over."
uv run incident-center resume-case --scenario cases/scenarios/s08-two-steps.yaml --findings cases/findings/s08-two-steps.json \
  --plan "rollback_change CHG-4490" "restart_instance order-gateway-2" --crash-at action:1:unsaved --resume safe --config C2 \
  | grep -E "CRASH|^resume:|^(PASS|FAIL)|^effects|^refusals" || true

echo
echo "== 3. The final experiment (F.1): aggregates per configuration"
uv run incident-center aggregate --step F.1

echo
echo "== 4. The report, regenerated from results/runs.jsonl"
uv run incident-center report
echo "Open results/REPORT.md"
