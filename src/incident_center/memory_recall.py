"""Step 4.2: recall. What earlier shifts of the same team wrote, presented so the model does not simply believe it.

Class 4, memory says where to look, not what is true now: a note was true when someone wrote it. So recall
  - returns only the agent's own team's notes (a team's notes are written for its systems and its people);
  - drops expired notes (valid_until passed, set by the write policy, step 4.1), superseded ones, and notes dated
    after "now" (a store shared across scenarios can hold notes from a later day);
  - shows, for each note, who wrote it and when, how old it is, its origin and confidence, and the changes made to
    its component since it was written: a change after the note is the first reason it may be wrong;
  - puts the most trusted first and returns at most LIMIT notes (each note costs tokens on every later call).
A note with no valid_until (seeded by an older shift, before the write policy) is returned but flagged.

Not here yet: flagging notes that disagree, and corrections (step 4.3).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from meridian.memory import MemoryStore

LIMIT = 5
REMINDER = (
    "Memory says where to look, not what is true now. Check the current metrics and changes before acting on a "
    "note; if they disagree, the current state wins."
)
_FORMAT = "%Y-%m-%d %H:%M"


def _age_days(created_at: str, now: str) -> int:
    return (datetime.strptime(now, _FORMAT) - datetime.strptime(created_at, _FORMAT)).days


def recall_notes(store: MemoryStore, *, team: str, now: str, query: str, changes: list[dict[str, Any]]) -> dict[str, Any]:
    """Current notes of `team` matching `query`, most trusted first.

    now: the simulated time of the call ("YYYY-MM-DD HH:MM"). changes: [{change_id, component, description, at}]
    already applied to the system, used to say which notes were written before a change to their component.
    """
    # The store filters team and status in SQL; validity and time are checked here, against the simulated clock.
    found = store.search(text=query, team=team, limit=100)
    expired = [r for r in found if r.valid_until and r.valid_until <= now]
    future = [r for r in found if r.created_at > now and r not in expired]
    current = [r for r in found if r not in expired and r not in future]
    current.sort(key=lambda r: (r.confidence, r.created_at), reverse=True)

    notes = []
    for record in current[:LIMIT]:
        since = [
            f"{c['change_id']} ({c['at']}): {c['description']}"
            for c in changes
            if c["component"] == record.subject and record.created_at < c["at"] <= now
        ]
        notes.append(
            {
                "memory_id": record.memory_id,
                "content": record.content,
                "kind": record.kind,
                "subject": record.subject,
                "written": record.created_at,
                "author": record.author,
                "age_days": _age_days(record.created_at, now),
                "source": f"{record.source_type}: {record.source_ref}",
                "confidence": record.confidence,
                "valid_until": record.valid_until or "none (no review date: verify before use)",
                # Empty list = no known change since; not a proof the note is still right.
                "changes_since_written": since,
            }
        )
    return {
        "notes": notes,
        "not_shown": {"expired": len(expired), "dated_later": len(future), "over_limit": max(0, len(current) - LIMIT)},
        "reminder": REMINDER,
    }
