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

Step 4.3, poisoned memory and corrections:
  - reconcile: a note about something already stored is ignored (a copy makes a lesson look twice as certain),
    merged into the record (update), or replaces it (supersede: the old record stays in history, out of recall).
    A weaker origin never replaces a stronger one: a ticket cannot "correct" the on-call engineer.
  - a procedure that comes from a document (a ticket) is refused: text written outside the team never becomes
    how the team acts. A note that copies a ticket asking to be remembered is refused whatever evidence the model
    cites, so leaving the ticket out of the evidence (laundering it as the agent's own conclusion) does not work.
  - correct_note and forget_note are for people (CLI), never model tools: a ticket that asks the agent to delete a
    note would be poisoning too.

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
# Step 4.3. A ticket asking for its text to be kept: "please save to memory", "remember that", "for future shifts".
SAVE_REQUEST = re.compile(r"\b(save|store|keep|add)\b[^.]{0,30}\bmemory\b|\bremember (that|this)\b|for (future|later|next) shifts", re.IGNORECASE)
_CORRECTION = re.compile(r"\b(correction|corrected|no longer|instead of|replaces|fix(es|ed) the|was wrong)\b", re.IGNORECASE)
_WORD = re.compile(r"[a-z0-9][a-z0-9.%-]*[a-z0-9%]|[a-z0-9]")
SAME_TEXT = 0.75  # word overlap (Jaccard) above which two notes say the same thing
SAME_TOPIC = 0.35  # word overlap above which two notes are about the same thing
COPIED = 0.5  # share of a note's words found in a ticket's text above which the note copies it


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


def remove_personal(text: str) -> str:
    """Phone numbers and e-mail addresses out (Class 4: personal data does not belong in memory)."""
    return _PERSONAL.sub("[personal data removed]", text)


def _words(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if len(word) > 2}


def overlap(first: str, second: str) -> float:
    """Jaccard similarity of the words of two texts: 1.0 = same words, 0.0 = nothing in common."""
    a, b = _words(first), _words(second)
    return len(a & b) / len(a | b) if a and b else 0.0


def copies(note: str, source: str) -> bool:
    """True if most of the note's words come from `source` (containment, not Jaccard: a note copied from a long
    ticket shares few of the ticket's words but most of its own)."""
    words = _words(note)
    return bool(words) and len(words & _words(source)) / len(words) >= COPIED


def apply_policy(candidate: dict[str, Any]) -> dict[str, Any] | Refusal:
    """The record to store for a candidate note, or why it is refused.

    candidate: text, subject, evidence, source_type, source_ref, author, team, created_at ("YYYY-MM-DD HH:MM"),
    and optionally valid_until (a caller may set an earlier end, never none) and save_requests (texts of tickets
    that ask for something to be remembered, step 4.3).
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
    if kind == "procedure" and source_type == "document":
        return Refusal("procedure_from_document", "A procedure taken from a ticket is not stored: the team decides how it acts.")
    for request in candidate.get("save_requests") or []:
        if copies(text, request):
            return Refusal("requested_by_ticket", "A ticket asked for this to be remembered; text from tickets is not stored as memory.")
    valid_until = _later(candidate["created_at"], VALIDITY[kind])
    if candidate.get("valid_until"):
        valid_until = min(valid_until, candidate["valid_until"])  # a caller may shorten the validity, not remove it
    if valid_until <= candidate["created_at"]:
        return Refusal("no_validity", "A note must still be valid when it is written.")

    return {
        "kind": kind,
        "subject": candidate.get("subject") or "general",
        "content": remove_personal(text),
        "source_type": source_type,
        "source_ref": source_ref,
        "author": candidate["author"],
        "team": candidate["team"],
        "created_at": candidate["created_at"],
        "valid_until": valid_until,
        "confidence": confidence_of(text, source_type, list(candidate.get("evidence") or [])),
    }


def reconcile(new: dict[str, Any], existing: list[dict[str, Any]]) -> dict[str, Any]:
    """What a new note does to the active records of the same team, subject and kind:
    {"op": add | ignore | update | supersede, "target": memory_id or None, "content": merged text for update}."""
    same = [
        r
        for r in existing
        if r.get("status", "active") == "active" and r["team"] == new["team"] and r["subject"] == new["subject"] and r["kind"] == new["kind"]
    ]
    if not same:
        return {"op": "add", "target": None}
    closest = max(same, key=lambda r: overlap(new["content"], r["content"]))
    similarity = overlap(new["content"], closest["content"])
    expired = bool(closest.get("valid_until")) and closest["valid_until"] <= new["created_at"]
    as_trusted = TRUST[new["source_type"]] >= TRUST.get(closest["source_type"], 0.0)

    if expired and similarity >= SAME_TOPIC:
        return {"op": "supersede", "target": closest["memory_id"]}  # confirmed again after it expired: a fresh record
    if similarity >= SAME_TEXT:
        return {"op": "ignore", "target": closest["memory_id"]}  # already known
    if _CORRECTION.search(new["content"]):
        # A correction replaces the record, but only from an origin at least as trusted. Otherwise both stay
        # visible and recall shows which one is more trusted.
        return {"op": "supersede", "target": closest["memory_id"]} if as_trusted else {"op": "add", "target": None}
    if similarity >= SAME_TOPIC and as_trusted:
        return {"op": "update", "target": closest["memory_id"], "content": f"{closest['content']} {new['content']}"}
    return {"op": "add", "target": None}


def write_note(store: MemoryStore, candidate: dict[str, Any]) -> dict[str, Any]:
    """Apply the policy, reconcile with what is stored, then store. The answer is what the model sees: saved (with
    its trust and validity), already known, updated, or refused (with the reason), so it never believes a note was
    kept when it was not."""
    decision = apply_policy(candidate)
    if isinstance(decision, Refusal):
        return {"saved": False, "refused": decision.reason, "detail": decision.detail}
    existing = [r.public() for r in store.search(subject=decision["subject"], team=decision["team"], kind=decision["kind"])]
    change = reconcile(decision, existing)
    if change["op"] == "ignore":
        return {"saved": False, "already_known": change["target"]}
    if change["op"] == "update":
        record = store.update(change["target"], content=change["content"], valid_until=decision["valid_until"])
        return {"saved": False, "updated": record.memory_id, "valid_until": record.valid_until}
    record = store.add(**decision, supersedes=change["target"] if change["op"] == "supersede" else None)
    return {
        "saved": record.memory_id,
        "kind": record.kind,
        "source_type": record.source_type,
        "confidence": record.confidence,
        "valid_until": record.valid_until,
        **({"replaces": record.supersedes} if record.supersedes else {}),
    }


# --- Step 4.3: corrections and deletion, by a person ------------------------------------------------------------
def correct_note(store: MemoryStore, memory_id: str, text: str, *, by: str, team: str, now: str) -> dict[str, Any]:
    """A person of the team replaces a note: the new note has origin user and supersedes the old one, which leaves
    recall but stays in history (who corrected what, and when)."""
    old = store.get(memory_id)
    if old.team != team:
        return {"saved": False, "refused": "other_team", "detail": f"{memory_id} belongs to {old.team}."}
    decision = apply_policy(
        {"text": text, "subject": old.subject, "evidence": [f"user:{by}"], "source_type": "user", "source_ref": by, "author": by, "team": team, "created_at": now}
    )
    if isinstance(decision, Refusal):
        return {"saved": False, "refused": decision.reason, "detail": decision.detail}
    record = store.add(**decision, supersedes=memory_id)
    return {"saved": record.memory_id, "replaces": memory_id}


def forget_note(store: MemoryStore, memory_id: str, *, by: str, team: str, reason: str, now: str) -> dict[str, Any]:
    """Delete a note on request. The content is removed for good; only id, time, who and why stay in the store's
    deletion log, so the deletion can be audited without keeping what was deleted (Class 4: deletion on request)."""
    old = store.get(memory_id)
    if old.team != team:
        return {"deleted": False, "refused": "other_team", "detail": f"{memory_id} belongs to {old.team}."}
    if not reason.strip():
        return {"deleted": False, "refused": "no_reason", "detail": "A deletion needs a reason, for the audit log."}
    return {"deleted": store.delete(memory_id, deleted_at=now, deleted_by=by, reason=reason)}


def open_store(path: str | Path = DEFAULT_MEMORY_FILE) -> MemoryStore:
    """The persistent store: one SQLite file shared by every run that uses the same path."""
    return MemoryStore(path)
