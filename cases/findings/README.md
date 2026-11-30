# Findings files (step 7.4)

Inputs for running the mitigation agent alone (`uv run incident-center role --role mitigation --findings <file>`):
real outputs of the specialists, copied from their runs, not written by hand. Each file is a list of `Finding`
(src/incident_center/contracts.py) and is validated against it before use.

| File | Specialist runs it comes from (gpt-4.1) |
|---|---|
| s02-firewall-change.json | network: 20261130-150357-s02-firewall-change-network-L-903beb (step 7.2, round 3) |
| s07-inc2.json | network: 20261130-154409-s07-inc2-network-L-ae4112; database: 20261130-152740-s07-inc2-database-L-1bab0e (step 7.3, round 2) |

## Crash cases (step 8.2)

The first half of a crash case is played by the harness (resume.first_half), so these two files are written by hand
for the scenario, in the same contract. They stand in for what the specialists found before the crash; only the
resume (mitigation and reviewer, live) is under test.

| File | Case |
|---|---|
| s08-two-steps.json | UC-32, UC-33: CHG-4490 cut the gateway's link, and order-gateway-2 leaks memory |
| s08-approval-expired.json | UC-34: matching-engine-1 leaks memory (critical: needs an approval) |
