"""Step 1.2: turn a run's messages into a trace you can read step by step.

Class 1: reading a trace is how you diagnose an agent. The final report says what the model *claims*; the trace
shows what it *did*: which tools it called, with which arguments, what came back, and what it concluded from it.
Typical things to look for: a tool never called, a wrong argument, an error the model ignored, a conclusion that
no tool result supports.

Two files per run in results/traces/:
  - <run_id>.md   readable: one numbered step per model response, with its tool calls and their results;
  - <run_id>.json the raw PydanticAI messages, so any run can be re-read or re-analysed later (step 1.4 builds on it).
"""

from __future__ import annotations

import json
from datetime import datetime
from uuid import uuid4
from pathlib import Path
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from incident_center.config import PROJECT_ROOT

TRACES_DIR = PROJECT_ROOT / "results" / "traces"
MAX_RESULT_CHARS = 1500  # long tool results are cut in the readable file only; the .json keeps them whole


def _short(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= MAX_RESULT_CHARS else f"{text[:MAX_RESULT_CHARS]} … [{len(text)} chars]"


def render_trace(messages: list[ModelMessage], title: str) -> str:
    """Markdown: the prompt, then for each model response its tool calls, then what the tools returned."""
    lines = [f"# {title}", ""]
    step = 0
    for message in messages:
        if isinstance(message, ModelResponse):
            # One model call. Its usage shows how the context grows: input tokens rise at every step because the
            # whole conversation so far is sent again (Class 2 measures and trims this).
            step += 1
            usage = message.usage
            lines.append(f"## Step {step}: model ({message.model_name}, in {usage.input_tokens} / out {usage.output_tokens} tokens)")
            for part in message.parts:
                if isinstance(part, ToolCallPart):
                    lines.append(f"- **calls** `{part.tool_name}({part.args_as_json_str()})`")
                elif isinstance(part, TextPart) and part.content.strip():
                    lines.append(f"- **says** {part.content.strip()}")
            lines.append("")
        elif isinstance(message, ModelRequest):
            for part in message.parts:
                if isinstance(part, UserPromptPart):
                    lines += ["**Prompt:** " + str(part.content), ""]
                elif isinstance(part, ToolReturnPart) and part.outcome != "success":
                    # A rejected call or report, sent back to the model with the reason (Class 1: typed output).
                    # PydanticAI 2.x reports output validation errors this way (outcome="retried"), not as
                    # RetryPromptPart, so it must be checked before the normal "returned" case below.
                    retry = f", attempt {part.retry.attempt}/{part.retry.max_retries}" if part.retry else ""
                    cause = part.retry.cause if part.retry else part.outcome
                    lines += [f"- **REJECTED {part.tool_name} ({cause}{retry}):** `{_short(part.content)}`", ""]
                elif isinstance(part, ToolReturnPart):
                    lines += [f"- **{part.tool_name} returned:** `{_short(part.content)}`", ""]
                elif isinstance(part, RetryPromptPart):
                    # A tool that raised ModelRetry (e.g. the "resolved" check of step 1.3).
                    lines += [f"- **REJECTED {part.tool_name or 'output'}:** {_short(part.model_response())}", ""]
    return "\n".join(lines)


def new_run_id(name: str) -> str:
    """A unique id for one run: <YYYYmmdd-HHMMSS>-<name>-<random6>. Names its trace files and its runs.jsonl line.

    Never reused: the timestamp orders runs, the random suffix keeps two runs in the same second apart
    (every run is kept; docs/STRATEGY.md "Keeping the results").
    """
    return f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{name}-{uuid4().hex[:6]}"


def save_trace(messages: list[ModelMessage], run_id: str, title: str) -> Path:
    """Write <run_id>.md and <run_id>.json to results/traces/ and return the .json path (the one runs.jsonl cites)."""
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    (TRACES_DIR / f"{run_id}.md").write_text(render_trace(messages, title), encoding="utf-8")
    path = TRACES_DIR / f"{run_id}.json"
    path.write_bytes(ModelMessagesTypeAdapter.dump_json(messages, indent=2))
    return path


def save_team_trace(roles: list[Any], run_id: str, title: str, delegations: list[dict[str, Any]] | None = None) -> Path:
    """Step 7.6: a team run's trace. The readable file has one section per agent, in the order they ran, so it is
    clear whose step is whose (one agent's "Step 1" is not another's). The .json keeps every message, in run order.
    `roles` are pipeline.RoleRun (role, model, outcome, messages)."""
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    sections = [f"# {title}", ""]
    if delegations:
        # Step 7.7: who called whom, first, so the order of the agents' sections below can be read against it.
        sections += ["## Who called whom", ""]
        sections += [f"{i}. {d['caller']} -> {d['callee']} (call {d['call']}, {d['sim_time']}): {d['outcome']}, {d['tool_calls']} tool calls. {d['note']}".rstrip() for i, d in enumerate(delegations, 1)]
        sections.append("")
    for role in roles:
        sections.append(render_trace(role.messages, f"{role.role} ({role.model}): {role.outcome}").replace("# ", "## ", 1).replace("\n## Step", "\n### Step"))
    (TRACES_DIR / f"{run_id}.md").write_text("\n".join(sections), encoding="utf-8")
    path = TRACES_DIR / f"{run_id}.json"
    path.write_bytes(ModelMessagesTypeAdapter.dump_json([m for role in roles for m in role.messages], indent=2))
    return path
