"""Step 8.1: a checkpoint of the incident, saved to a local file after each step of the team.

Class 8, shared state: what must be saved so the next shift (or the next process) can continue. The brief, each
agent's contract (Findings, MitigationResult, Verdict) and the plan: every action, with its idempotency key, its
status and its approval. Not the agents' conversations: a resumed agent starts fresh from the contracts, as any
agent of the team does (class 7, the handover is the contract).

Class 8, the failure window: an action is saved as `started`, with the key it is sent with, BEFORE it is called, and
as `done` after the result. A crash between the two leaves `started`: the checkpoint cannot say whether it ran, and
it does not pretend to know. Resume asks the systems (step 8.2). Saving only after the action would lose the key of
an action that ran, and a retry would build a new one.

Each save writes a temporary file and renames it over the old one (os.replace is atomic): a process killed in the
middle of a save leaves the previous checkpoint whole, never half a file. Local files only (state/checkpoints/): the
project is not deployed, so there is no shared store or lease to take (the lab's two-worker demo).

Crash injection (for steps 8.1-8.6 only): `crash_at` names a point (after:<role>, action:<n>:unsaved,
action:<n>:done, approval:<n>). There the run raises Crash (the harness then resumes in the same process, the
simulator standing in for the systems that outlive the crash) or, with `kill=True`, the process exits at once
(os._exit: no cleanup, no finally), which is what a real kill does.
Course lab: gen-ai-course 08-agents-in-production lab/room.py (commit 090dde4), the checkpoint and the crash.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from incident_center.config import PROJECT_ROOT

CHECKPOINT_DIR = PROJECT_ROOT / "state" / "checkpoints"
KILLED_EXIT_CODE = 137  # what a shell reports for a process killed with SIGKILL


class Crash(Exception):
    """An injected crash. Never caught by the team's error handling: it must stop the run, as a real crash would."""


class Checkpoint:
    def __init__(self, path: Path, data: dict[str, Any], crash_at: str | None = None, kill: bool = False) -> None:
        self.path = path
        self.data = data
        self.crash_at = crash_at
        self.kill = kill
        self._lock = threading.RLock()  # saves can come from parallel tool threads of one agent

    @classmethod
    def new(cls, run_id: str, incident_id: str, brief: dict[str, Any], crash_at: str | None = None, kill: bool = False) -> Checkpoint:
        data = {"run_id": run_id, "incident_id": incident_id, "brief": brief, "agents_done": [], "findings": [], "mitigation": None, "verdict": None, "plan": [], "saved_at": None, "last": None}
        checkpoint = cls(CHECKPOINT_DIR / f"{run_id}.json", data, crash_at, kill)
        checkpoint.save("started")
        return checkpoint

    @classmethod
    def load(cls, path: str | Path) -> Checkpoint:
        path = Path(path)
        return cls(path, json.loads(path.read_text(encoding="utf-8")))

    def save(self, last: str) -> None:
        """Write the whole checkpoint atomically. `last` says what the save records (the last finished thing).

        Fixed after F.1: two actions of one model response run in parallel threads, and both saved at once through
        the same temporary file; the second rename found it gone (FileNotFoundError, C5 on UC-30, 3 runs). Now one
        save at a time (a lock per checkpoint) and a temporary file of its own per save."""
        with self._lock:
            self.data["last"] = last
            self.data["saved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
            temporary.write_text(json.dumps(self.data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            os.replace(temporary, self.path)

    def crash_point(self, point: str) -> None:
        """Called at every named point of a run; crashes there if this run was told to."""
        if self.crash_at != point:
            return
        if self.kill:
            print(f"KILLED at {point}: checkpoint {self.path}", flush=True)
            os._exit(KILLED_EXIT_CODE)
        raise Crash(point)

    # --- what the team saves -------------------------------------------------------------------------------------

    def agent_done(self, role: str, output: BaseModel | None) -> None:
        """After an agent of the team returns (its contract, or None if it gave none)."""
        dumped = output.model_dump(mode="json") if output is not None else None
        if role in ("network", "database"):
            self.data["findings"] = [f for f in self.data["findings"] if f.get("role") != role] + ([dumped] if dumped else [])
        elif role in ("mitigation", "reviewer"):
            self.data["mitigation" if role == "mitigation" else "verdict"] = dumped
        self.data["agents_done"].append(role)
        self.save(f"{role} done")
        self.crash_point(f"after:{role}")

    def step(self, action: str, target: str) -> dict[str, Any] | None:
        """The plan step for an action and target that is not done yet, if any."""
        return next((s for s in self.data["plan"] if s["action"] == action and s["target"] == target and s["status"] != "done"), None)

    def approval(self, action: str, target: str, approval_ref: str, tick: int) -> None:
        """An approval was granted for a step: saved with the step, so a resume knows it exists (and its age)."""
        step = self.step(action, target) or self._add(action, target)
        step.update(status="approved", approval_ref=approval_ref, approval_tick=tick)
        self.save(f"approval {approval_ref} for step {step['step']}")
        self.crash_point(f"approval:{step['step']}")

    def action_started(self, action: str, target: str, key: str, approval_ref: str | None, tick: int) -> dict[str, Any]:
        """Before the action is called: its intent and its key, saved first (the failure window)."""
        step = self.step(action, target) or self._add(action, target)
        step.update(status="started", key=key, started_tick=tick)
        if approval_ref:
            step["approval_ref"] = approval_ref
        self.save(f"step {step['step']} started")
        return step

    def action_done(self, step: dict[str, Any], outcome: str, tick: int) -> None:
        self.crash_point(f"action:{step['step']}:unsaved")  # UC-33: it ran, and the process dies before saving it
        step.update(status="done", outcome=outcome, done_tick=tick)
        self.save(f"step {step['step']} done")
        self.crash_point(f"action:{step['step']}:done")  # UC-32: saved, then the process dies

    def _add(self, action: str, target: str) -> dict[str, Any]:
        step = {"step": len(self.data["plan"]) + 1, "action": action, "target": target, "key": None, "status": "planned", "approval_ref": None}
        self.data["plan"].append(step)
        return step
