"""Meridian Exchange incident-response system.

Built step by step, one class at a time (docs/STRATEGY.md). The guiding rule, from class 1 onwards:
the model proposes, the code decides.
"""

# The STRATEGY.md step the harness is at. Bumped in each step's commit; recorded on every run (results/runs.jsonl)
# so results can be grouped by step. The git commit says exactly which code ran; this says which step it was.
STEP = "5.6-fix"  # fix after 5.6 (ticket 28a): the UC-25 rerun, kept apart from the v5 runs
