"""Meridian Exchange incident-response system.

Built step by step, one class at a time (docs/STRATEGY.md). The guiding rule, from class 1 onwards:
the model proposes, the code decides.
"""

# The STRATEGY.md step the harness is at. Bumped in each step's commit; recorded on every run (results/runs.jsonl)
# so results can be grouped by step. The git commit says exactly which code ran; this says which step it was.
# F.1 gaps (after F.3): the runs F.1 lost to the credit outage are redone as F.1 runs, so they join F.1's groups. Their
# git_commit (later than f015cbc) shows they ran after; nothing a model sees changed in between (prompts, agents, configs).
STEP = "F.1"
