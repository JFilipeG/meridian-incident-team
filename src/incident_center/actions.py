"""Step 2.4: the agent's first actions, each with an idempotency key derived from the intent.

Class 2, safe actions: a repeated request must not run twice. Repeats happen: the model asks again in a later turn,
a response is lost (the executor applied the restart but its answer never came back), a run is retried. The executor
remembers keys: the same key for the same action returns the recorded result with no new effect.

Who chooses the key matters. A key the model invents can differ between two requests for the same thing (it forgets,
or phrases it differently), and then the protection is gone. Here the key is built in code from the intent:
incident + action + target (+ attempt). Asking for the same thing twice gives the same key, whatever the model says.

"One intent, one key" is wrong when the same action is really needed again (a leak comes back after a restart). That
second restart must be asked for on purpose: `attempt=2` gives a new key.
"""

from __future__ import annotations

from typing import Any

# A new attempt of the same action needs the previous one completed at least this many simulated minutes ago: time
# for the first restart to finish (a few minutes) and for fresh metrics to show the problem came back.
REATTEMPT_MIN_TICKS = 10


def intent_key(incident_id: str, action: str, target: str, attempt: int = 1) -> str:
    """Same intent → same key. 'INC-2041:restart_instance:order-gateway-2:1'."""
    return f"{incident_id}:{action}:{target}:{attempt}"


def after_action(result: dict[str, Any], key: str) -> dict[str, Any]:
    """Add the key to every action result. On a timeout, tell the model what to do instead of repeating.

    The executor's timeout means "applied or not, unknown". Repeating blindly is the mistake this step prevents (the
    key would make the repeat harmless, but it would still read as a second attempt in the trace and the report).
    """
    if "timeout" in str(result.get("error", "")).lower():  # the simulator's ActionTimeout message
        return {
            **result,
            "idempotency_key": key,
            "next_step": f"Unknown whether it ran. Call action_status with idempotency_key={key!r} before anything else.",
        }
    return {**result, "idempotency_key": key}


def reattempt_refusal(previous: dict[str, Any], attempt: int, now_tick: int) -> str | None:
    """Why attempt `attempt` must not run yet, given action_status of attempt-1, or None if it may.

    Without this, attempt=2 is an easy way around the key: after a timeout the first restart HAS run (the response was
    lost), and a model that asks for attempt=2 would restart a second time. Checked offline: that run failed UC-10.
    """
    if previous.get("status") not in ("completed", "already_applied"):
        return f"attempt {attempt - 1} has no completed action (status {previous.get('status')}); use attempt={attempt - 1}"
    waited = now_tick - previous["tick"]
    if waited < REATTEMPT_MIN_TICKS:
        return (
            f"attempt {attempt - 1} completed at {previous['time']}, {waited} min ago. Wait at least "
            f"{REATTEMPT_MIN_TICKS} min and confirm with read_metrics that the problem came back before attempt={attempt}"
        )
    return None
