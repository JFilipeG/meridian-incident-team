"""Step 8.4: OpenTelemetry spans for every run, written to a local file (results/spans/<run_id>.jsonl).

Class 8, logs vs metrics vs traces: a run record says how a run ended; a trace (one span per agent run, model call
and tool call, nested) says how it got there, and which agent spent what. PydanticAI emits the spans
(`Agent.instrument_all`, OpenTelemetry GenAI conventions: gen_ai.agent.name, gen_ai.request.model,
gen_ai.usage.*); this module only decides where they go and what they may contain.

Class 5, personal data in spans: `include_content=False`, so no prompt, instruction, tool argument, tool result or
answer text is in a span: only names, models, token counts and the shape of the messages. On top of that, only a
short list of attributes is written (KEPT): a span file cannot leak what it does not keep. (Logs reach the model
masked, step 5.4, but spans would be read by other people and kept longer: they carry no text at all.)

No collector or backend: the project is not deployed. The exporter writes one JSON line per finished span to the
file of the run in progress (`begin`/`end` switch the file between runs of one process, e.g. an eval suite).
Course lab: gen-ai-course 08-agents-in-production lab/record.py (commit 090dde4), the team recorded with OTel.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from genai_prices import Usage, calc_price
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings

from incident_center.config import PROJECT_ROOT

SPANS_DIR = PROJECT_ROOT / "results" / "spans"

# The attributes a span file keeps: who (agent), which model, what it cost, which tool. Anything else is dropped,
# also the content-free message shapes and tool schemas (large, and nothing the analysis needs).
KEPT = (
    "gen_ai.operation.name",
    "gen_ai.agent.name",
    "gen_ai.agent.call.id",
    "gen_ai.request.model",
    "gen_ai.response.model",
    "gen_ai.tool.name",
    "gen_ai.usage.input_tokens",
    "gen_ai.usage.output_tokens",
    "gen_ai.usage.cache_read_tokens",
    "gen_ai.usage.details.cache_read_tokens",
    "gen_ai.aggregated_usage.input_tokens",
    "gen_ai.aggregated_usage.output_tokens",
)


class RunSpanExporter(SpanExporter):
    """Writes each finished span as one JSON line to `path` (the current run's file); drops spans when no run is
    open (e.g. an agent used outside a recorded run)."""

    def __init__(self) -> None:
        self.path: Path | None = None

    def export(self, spans: Any) -> SpanExportResult:
        if self.path is None:
            return SpanExportResult.SUCCESS
        with self.path.open("a", encoding="utf-8") as f:
            for span in spans:
                f.write(json.dumps(as_dict(span)) + "\n")
        return SpanExportResult.SUCCESS


def as_dict(span: ReadableSpan) -> dict[str, Any]:
    attributes = dict(span.attributes or {})
    return {
        "name": span.name,
        "span_id": f"{span.context.span_id:016x}",
        "parent_id": f"{span.parent.span_id:016x}" if span.parent else None,
        "trace_id": f"{span.context.trace_id:032x}",
        "start_ns": span.start_time,
        "end_ns": span.end_time,
        "status": span.status.status_code.name,
        "attributes": {key: attributes[key] for key in KEPT if key in attributes},
    }


_exporter = RunSpanExporter()
_installed = False


def begin(run_id: str) -> Path:
    """Start writing spans to results/spans/<run_id>.jsonl. Instruments every agent once per process."""
    global _installed
    if not _installed:
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(_exporter))  # simple: written as each span ends, no batching
        Agent.instrument_all(InstrumentationSettings(tracer_provider=provider, include_content=False))
        _installed = True
    SPANS_DIR.mkdir(parents=True, exist_ok=True)
    _exporter.path = SPANS_DIR / f"{run_id}.jsonl"
    _exporter.path.write_text("", encoding="utf-8")
    return _exporter.path


def end() -> Path | None:
    path, _exporter.path = _exporter.path, None
    return path


def read_spans(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path) if Path(path).is_absolute() else PROJECT_ROOT / path
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def usage_by_agent(spans: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Model calls, tokens and cost per agent name, from the run's chat spans. Cost from genai-prices (the same
    table PydanticAI uses for the run record), per call, by the model that answered."""
    usage: dict[str, dict[str, Any]] = defaultdict(lambda: {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "agent_runs": set()})
    for span in spans:
        a = span["attributes"]
        if a.get("gen_ai.operation.name") != "chat":
            continue
        entry = usage[a.get("gen_ai.agent.name", "?")]
        tokens_in, tokens_out = a.get("gen_ai.usage.input_tokens", 0), a.get("gen_ai.usage.output_tokens", 0)
        cached = a.get("gen_ai.usage.details.cache_read_tokens") or a.get("gen_ai.usage.cache_read_tokens") or 0
        entry["model_calls"] += 1
        entry["input_tokens"] += tokens_in
        entry["output_tokens"] += tokens_out
        entry["agent_runs"].add(a.get("gen_ai.agent.call.id"))
        model = str(a.get("gen_ai.response.model") or a.get("gen_ai.request.model") or "")
        if entry["cost_usd"] is None:
            continue  # an earlier call had no known price: the total stays unknown, never silently too low
        try:
            entry["cost_usd"] += float(calc_price(Usage(input_tokens=tokens_in, output_tokens=tokens_out, cache_read_tokens=cached), model_ref=model, provider_id="openai").total_price)
        except Exception:  # noqa: BLE001 - genai-prices does not know this model (e.g. a scripted test model)
            entry["cost_usd"] = None
    return {name: {**entry, "agent_runs": len(entry["agent_runs"])} for name, entry in usage.items()}
