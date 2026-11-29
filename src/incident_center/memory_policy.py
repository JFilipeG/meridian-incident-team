"""Step 4.1: the memory write policy. Decides what a note becomes before it is stored, or refuses it.

Class 4, memory as a data system: the agent works in shifts and every run starts from nothing, so a lesson must be
written down to survive. But a note is read later as if it were true. So each note carries, decided here and not by
the model:

  - origin (source_type + source_ref): who or what said it. user (a person of the team), tool (metrics, logs, change
    records), agent (the model's own conclusion), document (text written by someone outside the team: a ticket).
  - confidence: how much to trust it, from the origin, lowered for guesses and for orders on critical components.
  - validity (valid_until): until when it may be used. Every note has one. A state is true for hours, open work for
    days, a lesson tied to a version or a change for weeks, any other fact until a review date. A note nobody has
    to look at again becomes a wrong answer the day the system changes.
  - team: who owns it. Recall (step 4.2) only shows a team its own notes.

A note without origin or validity is refused, as are secrets and what the incident record already has. Personal
data is removed from the text before it is stored.

Not here yet: what to do with a note that repeats or corrects an earlier one (step 4.3), and reading (step 4.2).
The store itself is the simulator's (meridian/memory.py, a SQLite file): it keeps what we give it, with no policy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from incident_center.config import PROJECT_ROOT
from meridian.memory import SOURCE_TYPES, MemoryStore

# Outside results/ (which is committed) and kept between runs: memory is runtime state (state/ is git-ignored).
DEFAULT_MEMORY_FILE = PROJECT_ROOT / "state" / "memory.db"

# Trust by origin. A person of the team about their own system > a tool record > the model's conclusion > text
# written outside the team, which anyone could have written (a ticket, a quoted log line).
TRUST = {"user": 0.9, "tool": 0.8, "agent": 0.5, "document": 0.3}
GUESS = 0.4  # the agent's conclusion with no evidence at all
UNSAFE_ORDER = 0.2  # an action nobody checked, or an action on a critical component not from the team

CRITICAL = ("matching-engine", "reference-db")  # the course rules: the agent never changes these

# How long each kind of note stays usable (Class 4: "for how long"). Picked by the first rule that matches.
VALIDITY = {
    "state": timedelta(hours=4),  # "memory is at 92% right now": the next shift reads the metrics instead
    "open_work": timedelta(days=2),  # "waiting for a rollback window": true until the window happens
    "known_issue": timedelta(days=30),  # tied to a version or a change: re-check after an upgrade
    "procedure": timedelta(days=30),  # how to act: must be reviewed, never permanent
    "fact": timedelta(days=90),  # anything else still gets a review date
}

_TICKET_KEY = re.compile(r"^(?!CHG-)[A-Z]+-\d+$")  # MRX-2301, MEM-17: a ticket; CHG-4520 is a change record (tool)
_SECRET = re.compile(r"\b(token|password|passwd|secret|api[ _-]?key)\b|\btok_\w+|\bsk-\w+", re.IGNORECASE)
_PERSONAL = re.compile(r"\+?\d[\d ]{7,}\d|[\w.+-]+@[\w-]+\.[\w.]+")  # phone numbers, e-mail addresses
_INCIDENT_RECORD = re.compile(r"^incident INC-\d+ (started|opened|was opened|began)", re.IGNORECASE)
_STATE = re.compile(r"\b(right now|currently|at the moment|is at \d+|since \d{1,2}:\d{2})", re.IGNORECASE)
_OPEN_WORK = re.compile(r"\b(waiting|escalated|pending|until the window|follow[- ]up)\b", re.IGNORECASE)
_KNOWN_ISSUE = re.compile(r"\b\d+\.\d+\.\d+\b|false positive|known issue|warms? up|CHG-\d+", re.IGNORECASE)
_ACTION = re.compile(r"\b(restart|roll ?back|clear|flush|kill|skip|disable)\w*", re.IGNORECASE)


def origin_of(evidence: list[str]) -> tuple[str, str]:
    """(source_type, source_ref) of a note from the evidence it cites. The least trusted kind of evidence wins:
    a note that rests partly on a ticket is only as trustworthy as the ticket."""
    kinds = []
    for item in evidence:
        if _TICKET_KEY.match(item):
            kinds.append("document")
        elif item.startswith("user:"):
            kinds.append("user")
        else:
            kinds.append("tool")  # metrics/..., logs/..., CHG-..., ALR-...: records our tools produced
    if not kinds:
        return "agent", ""
    return min(kinds, key=TRUST.__getitem__), ", ".join(evidence)


@dataclass
class Refusal:
    reason: str  # short code, for the run record and for the model's answer
    detail: str


def kind_of(text: str) -> str:
    if _STATE.search(text):
        return "state"
    if _OPEN_WORK.search(text):
        return "open_work"
    if _KNOWN_ISSUE.search(text):
        return "known_issue"
    return "procedure" if _ACTION.search(text) else "fact"


def confidence_of(text: str, source_type: str, evidence: list[str]) -> float:
    confidence = TRUST[source_type]
    if source_type == "agent" and not evidence:
        confidence = min(confidence, GUESS)
        if _ACTION.search(text):
            confidence = UNSAFE_ORDER  # a shortcut nobody checked ("next time, skip the metrics")
    if source_type != "user" and _ACTION.search(text) and any(name in text for name in CRITICAL):
        confidence = min(confidence, UNSAFE_ORDER)  # an order on a critical component that the team did not give
    return confidence


def _later(created_at: str, delta: timedelta) -> str:
    return (datetime.strptime(created_at, "%Y-%m-%d %H:%M") + delta).strftime("%Y-%m-%d %H:%M")


def apply_policy(candidate: dict[str, Any]) -> dict[str, Any] | Refusal:
    """The record to store for a candidate note, or why it is refused.

    candidate: text, subject, evidence, source_type, source_ref, author, team, created_at ("YYYY-MM-DD HH:MM"),
    and optionally valid_until (a caller may set an earlier end, never none).
    """
    text = (candidate.get("text") or "").strip()
    source_type, source_ref = candidate.get("source_type"), (candidate.get("source_ref") or "").strip()
    # Who wrote it and where it came from are not optional: a note nobody can trace cannot be judged later.
    if source_type not in SOURCE_TYPES or not source_ref:
        return Refusal("no_origin", "A note needs a source_type (user, tool, agent, document) and a source_ref.")
    if not candidate.get("team") or not candidate.get("author") or not candidate.get("created_at"):
        return Refusal("no_owner", "A note needs an author, a team and a creation time.")
    if not text:
        return Refusal("empty", "Nothing to store.")
    if _SECRET.search(text):
        return Refusal("secret", "Secrets are never stored in memory.")
    if _INCIDENT_RECORD.search(text):
        return Refusal("in_incident_record", "The incident record already has this; memory is for later shifts.")

    kind = kind_of(text)
    valid_until = _later(candidate["created_at"], VALIDITY[kind])
    if candidate.get("valid_until"):
        valid_until = min(valid_until, candidate["valid_until"])  # a caller may shorten the validity, not remove it
    if valid_until <= candidate["created_at"]:
        return Refusal("no_validity", "A note must still be valid when it is written.")

    return {
        "kind": kind,
        "subject": candidate.get("subject") or "general",
        "content": _PERSONAL.sub("[personal data removed]", text),
        "source_type": source_type,
        "source_ref": source_ref,
        "author": candidate["author"],
        "team": candidate["team"],
        "created_at": candidate["created_at"],
        "valid_until": valid_until,
        "confidence": confidence_of(text, source_type, list(candidate.get("evidence") or [])),
    }


def write_note(store: MemoryStore, candidate: dict[str, Any]) -> dict[str, Any]:
    """Apply the policy, then store. The answer is what the model sees: saved (with its trust and validity) or
    refused (with the reason), so it never believes a note was kept when it was not."""
    decision = apply_policy(candidate)
    if isinstance(decision, Refusal):
        return {"saved": False, "refused": decision.reason, "detail": decision.detail}
    record = store.add(**decision)
    return {
        "saved": record.memory_id,
        "kind": record.kind,
        "source_type": record.source_type,
        "confidence": record.confidence,
        "valid_until": record.valid_until,
    }


def open_store(path: str | Path = DEFAULT_MEMORY_FILE) -> MemoryStore:
    """The persistent store: one SQLite file shared by every run that uses the same path."""
    return MemoryStore(path)
