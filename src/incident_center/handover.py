"""Step 4.4: the shift handover note. Written by the harness when a run ends, read by the next run on the incident.

Class 4, what the next run needs to know: a run that ends (unresolved, out of time, failed) leaves work behind. The
next shift needs what was decided, what was done to the system, and which reads are finished, so it does not pay
for them again. It must NOT get the state: metrics change, so they are never "finished" and the next run reads
them again.

Written from the run's own messages (the tool calls the model made and the results it got) and the executor's
audit log, not from the model's summary: the handover says what happened, not what the model says happened. Only
the diagnosis and status come from the report, marked as such.

One current handover per incident: a newer one supersedes the older (step 4.3's supersede). Kind "shift_note",
origin agent, confidence 0.4 (see CONFIDENCE), valid for HANDOVER_DAYS. Personal data is removed like any other note.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any

from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart

from incident_center.memory_policy import SAVE_REQUEST, copies, remove_personal
from meridian.memory import MemoryRecord, MemoryStore

HANDOVER_DAYS = 3
# Step 4.5: 0.6 → 0.4. A handover is the previous run's account; its diagnosis is the model's, checked by nobody.
# Below the 0.5 of an agent note with evidence, so recall ranks it after checked notes. The next run still uses its
# finished reads: those are matched by key (reuse_finished_read), not by trust.
CONFIDENCE = 0.4

# Reads whose result does not change during an incident, so a second run can reuse them. Metrics, alert lists and
# incident lists are left out on purpose: they are the current state.
FINISHED_READS = ("read_alert", "find_runbook", "check_link", "recent_changes", "summarize_logs", "read_log_lines", "tickets_get_issue")

_LINE = re.compile(r"^- (\w+)(\{.*?\}) -> (.*)$", re.M)  # one finished read in the note: "- tool{args} -> summary"


def _args(part: ToolCallPart) -> dict[str, Any]:
    return part.args_as_dict() if part.args else {}


def read_key(tool: str, args: dict[str, Any]) -> str:
    """A read as text, identical for the same tool and arguments (the key used to spot a repeated read)."""
    return f"{tool}{json.dumps(args, sort_keys=True, separators=(',', ':'))}"


def _summary(tool: str, result: Any) -> str:
    """The finding of a read, short enough for the instructions (Class 2: every handover line costs tokens)."""
    if not isinstance(result, dict):
        return str(result)[:120]
    if tool == "read_alert":
        return f"{result.get('rule')} on {result.get('component')} {result.get('instance') or ''}, {result.get('state')} since {result.get('opened_at')}"
    if tool == "find_runbook":
        runbook = result.get("runbook")
        return f"runbook {runbook['name']} v{runbook['version']}" if runbook else f"no runbook (available: {result.get('available')})"
    if tool == "check_link":
        return f"{result.get('state')}"
    if tool == "recent_changes":
        changes = result.get("changes", [])
        return "; ".join(f"{c['change_id']} {c['at']} {c['description'][:60]}" for c in changes[:3]) or "no changes"
    if tool == "summarize_logs":
        top = result.get("templates", [])[:3]
        return "; ".join(f"{t['level']} {t['template'][:50]} x{t['count']}" for t in top) or "no lines"
    if tool == "tickets_get_issue":
        return f"{result.get('key')} {result.get('status')}: {str(result.get('summary'))[:60]}"
    return json.dumps(result, default=str)[:120]


def finished_reads(messages: list[ModelMessage]) -> list[tuple[str, dict[str, Any], str]]:
    """(tool, args, summary) of each successful finished read in the run, first occurrence only."""
    calls = {
        part.tool_call_id: part
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart) and part.tool_name in FINISHED_READS
    }
    reads, seen = [], set()
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            call = calls.get(getattr(part, "tool_call_id", None))
            if not isinstance(part, ToolReturnPart) or call is None:
                continue
            if isinstance(part.content, dict) and part.content.get("error"):
                continue  # a failed read is not finished: the next run should try again
            key = read_key(call.tool_name, _args(call))
            if key not in seen:
                seen.add(key)
                reads.append((call.tool_name, _args(call), _summary(call.tool_name, part.content)))
    return reads


def find_handover(store: MemoryStore, *, team: str, incident_id: str, now: str) -> MemoryRecord | None:
    """The current handover of this incident for this team, or None.

    Not filtered by "written after now" (unlike recall): re-running a scenario restarts the simulated clock at the
    incident's start, so the previous run's handover is always dated later. Same incident id = same incident.
    """
    for record in store.search(kind="shift_note", team=team, limit=100):
        if record.source_ref.split(" ")[0] == incident_id and not (record.valid_until and record.valid_until <= now):
            return record
    return None


def write_handover(
    store: MemoryStore, *, messages: list[ModelMessage], report: Any, sim: Any, identity: dict[str, Any], run_id: str
) -> MemoryRecord:
    """Write this run's handover for its incident, superseding the previous one."""
    incident_id = sim.scenario.incident.get("id", sim.scenario.scenario_id)
    component = str(sim.scenario.incident.get("alert", "general/general")).partition("/")[2] or "general"
    now = sim.clock.timestamp(sim.state.tick)
    actions = [f"{e.action} {e.target} at {e.time} ({e.outcome})" for e in sim.executor.effects()]
    previous = find_handover(store, team=identity["team"], incident_id=incident_id, now=now)
    # Carry over the previous handover's finished reads: this run skipped them because of it, so they are still
    # finished. Without this a chain of shifts forgets every read done two shifts ago (seen in the v4.4 runs).
    lines = [f"- {key} -> {finding}" for key, finding in (handover_findings(previous) if previous else {}).items()]
    for tool, args, summary in finished_reads(messages):
        if not any(line.startswith(f"- {read_key(tool, args)} -> ") for line in lines):
            lines.append(f"- {read_key(tool, args)} -> {summary}")
    # Step 4.5: the diagnosis is model text. If it copies a ticket that asks to be remembered (step 4.3), it is
    # withheld: otherwise the poisoned "fix" refused by remember would enter memory through the handover.
    save_requests = [f"{t.summary}. {t.description}" for t in sim.tickets.tickets if SAVE_REQUEST.search(f"{t.summary} {t.description}")]
    if report is not None:
        diagnosis = report.diagnosis
        if any(copies(diagnosis, request) for request in save_requests):
            diagnosis = "[withheld: it copies a ticket that asks to be remembered]"
        status = f"Status reported: {report.status}. Diagnosis (the model's): {diagnosis}"
        if report.escalations:
            status += f" Escalated: {'; '.join(report.escalations)}"
    else:
        status = "The run ended without a valid report."
    content = "\n".join(
        [
            f"Handover {incident_id}, run {run_id}, written {now}. {status}",
            f"Actions applied: {'; '.join(actions) or 'none'}.",
            "Finished reads (do not repeat unless something changed):",
            *lines,
            "Not carried over: metrics. Read them again; the state may have changed since.",
        ]
    )
    return store.add(
        kind="shift_note",
        subject=component,
        content=remove_personal(content),
        source_type="agent",
        source_ref=f"{incident_id} {run_id}",
        author=identity["name"],
        team=identity["team"],
        created_at=now,
        valid_until=(datetime.strptime(now, "%Y-%m-%d %H:%M") + timedelta(days=HANDOVER_DAYS)).strftime("%Y-%m-%d %H:%M"),
        confidence=CONFIDENCE,
        supersedes=previous.memory_id if previous else None,
    )


def handover_findings(record: MemoryRecord) -> dict[str, str]:
    """{read key: finding} for each finished read listed in a handover note."""
    return {f"{tool}{args}": finding for tool, args, finding in _LINE.findall(record.content)}


def handover_reads(record: MemoryRecord) -> set[str]:
    """The read keys listed in a handover note."""
    return set(handover_findings(record))


def repeated_reads(messages: list[ModelMessage], record: MemoryRecord) -> int:
    """How many of this run's tool calls repeat a read the handover already lists as finished."""
    done = handover_reads(record)
    return sum(
        1
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart) and read_key(part.tool_name, _args(part)) in done
    )


# The base instructions give a fixed investigation order (alert, metrics, logs, links, changes, runbook). Without this
# override the first v4.4 run followed that order and repeated 6 of the 7 finished reads with the handover in context.
USE_HANDOVER = (
    "Start from this handover instead of the usual investigation order: do not call the finished reads again, use "
    "their findings. Read the metrics again first (they are the current state), then continue from where the previous "
    "shift stopped. Repeat a finished read only if the metrics contradict the handover."
)


def as_instructions(record: MemoryRecord) -> str:
    return f"Handover from the previous shift on this incident (by {record.author}, {record.created_at}):\n{record.content}\n{USE_HANDOVER}"
