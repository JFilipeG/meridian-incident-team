"""Step 5.4: guardrails, checks on the content that goes into the model. Here: personal data masked in tool results.

Class 5, hooks vs guardrails: the permission hook (permissions.py) decides whether an action may happen. A guardrail
looks at text. This one sits at the input boundary: every tool result (logs, tickets, MCP answers, recalled notes) is
masked after the tool ran and before the model reads it. Logs keep the raw lines and the simulator's trace keeps the
raw result (the record of what happened); only what is sent to the model provider changes.

Why mask and not drop: the line is still the evidence ("Gateway timeout ... callback ..."), only the identifiers go.
The technical evidence (source_ref, instance and change ids, template ids, times, numbers) does not match these
patterns and stays as it was.

The patterns are the course lab's (gen-ai-course 05-security/lab/guardrails.py, commit 090dde4): e-mails, account
numbers, phone numbers. They are an illustration, not a complete personal-data detector: a bare name is not caught.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic_ai.messages import ModelMessage, ModelRequest

PERSONAL_DATA = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\bACC-\d{6}\b"), "[account]"),
    (re.compile(r"\+\d{1,3}(?: ?\d{2,4}){2,4}\b|\b\d{3} ?\d{3} ?\d{3}\b"), "[phone]"),
)


def mask_text(text: str) -> tuple[str, int]:
    """The text with personal data replaced, and how many replacements were made."""
    total = 0
    for pattern, replacement in PERSONAL_DATA:
        text, count = pattern.subn(replacement, text)
        total += count
    return text, total


def mask_value(value: Any) -> tuple[Any, int]:
    """Mask every string inside a tool result (dicts and lists walked recursively). Numbers and keys are left alone."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        masked, total = {}, 0
        for key, item in value.items():
            masked[key], count = mask_value(item)
            total += count
        return masked, total
    if isinstance(value, list | tuple):
        items = [mask_value(item) for item in value]
        return type(value)(item for item, _ in items), sum(count for _, count in items)
    return value, 0


async def mask_tool_result(ctx: Any, *, call: Any, tool_def: Any, args: Any, result: Any) -> Any:
    """after_tool_execute hook: what the model receives is the masked result. Runs for every tool, MCP ones included."""
    masked, count = mask_value(result)
    ctx.deps.personal_data_masked += count
    return masked


def personal_data_in_requests(messages: list[ModelMessage]) -> int:
    """Personal data found in what was sent to the model: instructions, prompt, tool results, every request.

    Not circular with the masking: tool results are masked, but data could still arrive another way (the prompt,
    the handover or memory in the instructions). Counted per match, with the same patterns.
    """
    total = 0
    for message in messages:
        if isinstance(message, ModelRequest):
            texts = [message.instructions or ""] + [str(getattr(part, "content", "")) for part in message.parts]
            total += sum(mask_text(text)[1] for text in texts)
    return total
