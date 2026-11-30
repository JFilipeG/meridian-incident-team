# Findings files (step 7.4)

Inputs for running the mitigation agent alone (`uv run incident-center role --role mitigation --findings <file>`):
real outputs of the specialists, copied from their runs, not written by hand. Each file is a list of `Finding`
(src/incident_center/contracts.py) and is validated against it before use.

| File | Specialist runs it comes from (gpt-4.1) |
|---|---|
| s02-firewall-change.json | network: 20261130-150357-s02-firewall-change-network-L-903beb (step 7.2, round 3) |
| s07-inc2.json | network: 20261130-154409-s07-inc2-network-L-ae4112; database: 20261130-152740-s07-inc2-database-L-1bab0e (step 7.3, round 2) |
