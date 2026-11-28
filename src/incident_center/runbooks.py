"""Step 2.3: find the one runbook that applies, instead of handing the agent the whole library.

Class 2, a growing catalog and distractors: the runbook library has an old procedure next to the current one
(order-gateway-latency v1 for 2.3.x, v2 for 2.4.x). v1 says to restart the whole service; since 2.4 that drops every
member session. Shown both, a model can follow the wrong one. The finder decides in code, from the version actually
running, and returns one runbook or none.
"""

from __future__ import annotations

import fnmatch
import re
from typing import Any


def _words(text: str) -> set[str]:
    """Lower-case words with a trailing plural 's' removed, so 'delay' matches 'delays'."""
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in re.findall(r"[a-z]+", text.lower())}


def applies(runbook: dict[str, Any], component: str, version: str) -> bool:
    """`applies_to` is "<component> <version pattern>", e.g. "order-gateway 2.4.x"; x matches any part."""
    name, _, pattern = runbook["applies_to"].partition(" ")
    return name == component and fnmatch.fnmatch(version, pattern.replace("x", "*"))


def find_runbook(runbooks: list[dict[str, Any]], component: str, version: str, symptom: str) -> dict[str, Any]:
    """The runbook for this component, at the version running, whose name or title mentions the symptom.

    Returns {"runbook": {...}} or {"runbook": None, ...} with the names that exist for the component, so the agent
    can try another symptom word instead of guessing. Never returns more than one runbook.
    """
    current = [r for r in runbooks if applies(r, component, version)]
    wanted = _words(symptom)
    matching = [r for r in current if wanted & _words(r["name"] + " " + r["text"].splitlines()[0])]
    if not matching:
        return {
            "runbook": None,
            "component": component,
            "running_version": version,
            "available_for_component": sorted({r["name"] for r in current}),
        }
    best = max(matching, key=lambda r: r["version"])  # two versions of one procedure: the newer applies
    return {"runbook": {**best, "running_version": version}}
