"""Step 2.2: group log lines into templates with counts, instead of sending raw lines to the model.

Class 2, tools that summarize: in v1, `read_logs` results were about half of what each UC-01 run re-sent to the
model (step 2.1). On a noisy morning a component writes ~1,000 lines in two hours, almost all routine
("trade executed symbol=... qty=..."). The model needs the shape of the logs (which messages exist, how often, since
when, on which instance) and one real example of each, not every line. The grouping is plain code: no extra model
call, the same answer every time, and nothing to pay per line.

A template is the message with its variable parts masked (numbers, ids, addresses, key=value values). Lines with the
same template are one group. Each group gets a short stable id, so the agent can ask for its raw lines.
Masking also hides values that change over time, so each group keeps its first and its latest real line.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any

MAX_TEMPLATES = 30  # "a few dozen" at most per answer (ticket 09); the rest are counted, not listed
LEVEL_ORDER = {"ERROR": 0, "WARN": 1, "INFO": 2, "DEBUG": 3}

# Order matters: key=value first (its value may hold an id or a number), then addresses and ids, then any number.
_VARIABLES = [
    (re.compile(r"=\S+"), "=<*>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
    (re.compile(r"\b[A-Z][A-Z0-9]*-[A-Z0-9-]*\d[A-Z0-9-]*\b"), "<id>"),
    (re.compile(r"\d+(?:\.\d+)?"), "<n>"),
]
_LEVEL_PREFIX = re.compile(r"^(ERROR|WARN|INFO|DEBUG)\s+")


def template_of(message: str) -> str:
    """The message with its variable parts masked. 'WARN  GC pause 479ms heap=90%' -> 'GC pause <n>ms heap=<*>'."""
    text = _LEVEL_PREFIX.sub("", message)  # the level is kept as its own field
    for pattern, placeholder in _VARIABLES:
        text = pattern.sub(placeholder, text)
    return text


def template_id(level: str, template: str) -> str:
    """Short and stable: the same template has the same id in every call and every run of a scenario."""
    return "t" + hashlib.sha1(f"{level}|{template}".encode("utf-8")).hexdigest()[:7]


def summarize(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Group raw lines (as the simulator returns them) into templates.

    Ordered by level (ERROR, WARN, INFO, DEBUG), then rare before frequent, then most recent first. Errors and
    warnings are where causes usually show; a message seen a few times is more likely the clue than one repeated
    hundreds of times (routine traffic). So when there are more than MAX_TEMPLATES, the frequent routine templates
    are the ones left out, and `templates_omitted` says how many.
    """
    groups: dict[str, dict[str, Any]] = {}
    instances: dict[str, set[str]] = defaultdict(set)
    for line in lines:
        template = template_of(line["message"])
        tid = template_id(line["level"], template)
        group = groups.get(tid)
        if group is None:
            group = groups[tid] = {
                "template_id": tid,
                "level": line["level"],
                "template": template,
                "count": 0,
                "first_seen": line["time"],
                "last_seen": line["time"],
                "first_example": line["message"],
                "first_ref": line["ref"],
            }
        group["count"] += 1
        group["last_seen"] = line["time"]  # lines arrive oldest first
        # First AND latest example: masking hides the values, and a trend is often the clue (heap=90% at the start,
        # heap=98% now). One example would show a single value and lose the direction.
        group["last_example"] = line["message"]
        group["last_ref"] = line["ref"]
        group["last_tick"] = line["tick"]
        if line.get("instance"):
            instances[tid].add(line["instance"])

    ordered = sorted(groups.values(), key=lambda g: (LEVEL_ORDER.get(g["level"], 9), g["count"], -g["last_tick"]))
    for group in ordered:
        group["instances"] = sorted(instances[group["template_id"]])
        del group["last_tick"]  # used for ordering only
    shown = ordered[:MAX_TEMPLATES]
    return {
        "total_lines": len(lines),
        "distinct_templates": len(ordered),
        "templates_omitted": len(ordered) - len(shown),
        "templates": shown,
    }


def lines_of_template(lines: list[dict[str, Any]], tid: str, limit: int) -> dict[str, Any]:
    """The raw lines of one template, newest last, at most `limit`."""
    matching = [line for line in lines if template_id(line["level"], template_of(line["message"])) == tid]
    selected = matching[-limit:]
    return {
        "template_id": tid,
        "total_matching": len(matching),
        "returned": len(selected),
        "lines": [{k: line[k] for k in ("time", "instance", "level", "message", "ref")} for line in selected],
    }
