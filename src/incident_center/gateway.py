"""Step 9.1: the gateway, one place every model call of a run goes through.

Class 9, a gateway in front of every model call: `model_for(role, model)` is the only way the project builds a
model for an agent (every agent builder and the model instruction detector call it), so every call can be routed,
logged, and later (9.2-9.3) given a plan B, admitted against a budget and retried on a rate limit, in one place,
whatever the agent. It is a PydanticAI WrapperModel in our own code, not LiteLLM or a hosted gateway: the project is
not deployed, and the per-role config of step 7.8 is already the routing table (configs/team.yaml: the role decides
the model; "no model" is the code path where one exists, e.g. the code instruction detector of step 5.5).

No response cache (class 9, "cache only while the answer is still true"): an agent's answer depends on the live state
of the systems at that minute (metrics, links, approvals). The same prompt later must be answered again; a stored
answer would be an old reading presented as a new one. The decision is written in docs/EXPERIMENTS.md.

Step 9.2, plan B (class 9): a read-only role falls back to another model when its model fails (PydanticAI's
FallbackModel, configs/gateway.yaml). Mitigation, the only role that acts (and the single agent, which acts too),
has no fallback: each role's model is chosen by its results for that job, and an action decided by a model nobody
evaluated for it breaks that rule. Its failure becomes an escalation to a person (pipeline.py), not an action. The
model that really answered is logged per call, and a run answered by a fallback is grouped apart (aggregates.py).

Step 9.3, admit (class 9: accept, wait or refuse): before each call the gateway checks what the incident has spent
against its budget (configs/gateway.yaml, or --budget); over it, the call is refused (BudgetExceeded) and the team
stops and escalates (pipeline.py). A rate limit (429) is not a failed model: the gateway waits and sends the same call
again (with the same messages, so nothing is decided twice), and FallbackModel is told not to switch on a 429.
"""

from __future__ import annotations

import re
import asyncio
from dataclasses import dataclass, field
from typing import Any

import yaml
from genai_prices import Usage, calc_price
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError, ModelQuotaExceededError
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import Model, infer_model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.wrapper import WrapperModel

from incident_center.config import PROJECT_ROOT, resolve_model

GATEWAY_FILE = PROJECT_ROOT / "configs" / "gateway.yaml"


class BudgetExceeded(Exception):
    """The incident's model budget is spent: the call was refused before it was sent (step 9.3)."""


def load_gateway_config() -> dict[str, Any]:
    return yaml.safe_load(GATEWAY_FILE.read_text(encoding="utf-8"))


@dataclass
class GatewayRun:
    """What the gateway knows about the run in progress: every call it let through."""

    run_id: str
    spent_usd: float = 0.0
    calls: list[dict[str, Any]] = field(default_factory=list)
    simulate: dict[str, str] = field(default_factory=dict)  # role -> "fail" | "429": a simulated failure (tests)
    budget_usd: float | None = None  # step 9.3
    stopped: str | None = None  # why the gateway refused a call (the budget), if it did

    def summary(self) -> dict[str, Any]:
        """For the run record: calls per role and the model that answered, and the spend."""
        per: dict[str, dict[str, int]] = {}
        for call in self.calls:
            per.setdefault(call["role"], {}).setdefault(call["answered"], 0)
            per[call["role"]][call["answered"]] += 1
        fallbacks = sorted({f"{c['role']}={c['answered']}" for c in self.calls if c["fallback"]})
        return {
            "calls": len(self.calls),
            "by_role": per,
            "fallback_used": fallbacks,
            "retries_429": sum(c.get("retries_429", 0) for c in self.calls),
            "spent_usd": round(self.spent_usd, 6),
            "budget_usd": self.budget_usd,
            "stopped": self.stopped,
        }


_current: GatewayRun | None = None


def begin(run_id: str, simulate: dict[str, str] | None = None, budget_usd: float | None = None) -> GatewayRun:
    """Open the gateway for one run (one incident). `simulate`: role -> "fail" or "429", to test plan B and the
    rate-limit wait without an outage. `budget_usd`: this incident's budget (default: configs/gateway.yaml)."""
    global _current
    budget = budget_usd if budget_usd is not None else load_gateway_config().get("budget_usd_per_incident")
    _current = GatewayRun(run_id, simulate=simulate or {}, budget_usd=budget)
    return _current


def end() -> GatewayRun | None:
    global _current
    run, _current = _current, None
    return run


def _price(response: ModelResponse) -> float:
    usage = response.usage
    try:
        return float(calc_price(Usage(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, cache_read_tokens=usage.cache_read_tokens), model_ref=response.model_name or "", provider_id="openai").total_price)
    except Exception:  # noqa: BLE001 - a model genai-prices does not know (a scripted test model): no price
        return 0.0


def _bare(name: str) -> str:
    """A model name without its provider prefix or date: "openai:gpt-4.1-mini" and "gpt-4.1-mini-2025-04-14" are both
    "gpt-4.1-mini". A prefix test would say "gpt-4.1-mini-..." is "gpt-4.1"."""
    return re.sub(r"-\d{4}-\d{2}-\d{2}$", "", name.split(":")[-1])


def _is_rate_limit(error: BaseException) -> bool:
    # Fixed after F.1: an exhausted account ("no credits remaining") also answers 429, as ModelQuotaExceededError.
    # Waiting does not bring credits back, so it is not a rate limit: it fails at once (a service error).
    return isinstance(error, ModelHTTPError) and error.status_code == 429 and not isinstance(error, ModelQuotaExceededError)


class SimulatedFailure(WrapperModel):
    """Tests only. "fail" (step 9.2): every call answers HTTP 503, an unavailable model. "429" (step 9.3): the first
    call answers 429, rate limited; the next ones go through."""

    def __init__(self, wrapped: Model, kind: str = "fail") -> None:
        super().__init__(wrapped)
        self.kind = kind
        self.failed = 0

    async def request(self, messages, model_settings, model_request_parameters):  # type: ignore[override]
        if self.kind == "fail" or self.failed == 0:
            self.failed += 1
            raise ModelHTTPError(503 if self.kind == "fail" else 429, self.model_name, body="simulated by the gateway test")
        return await super().request(messages, model_settings, model_request_parameters)


class GatewayModel(WrapperModel):
    """Every model call of one role goes through here: logged with its role, the configured model and the model that
    answered (the provider's name for it), its tokens and cost."""

    def __init__(self, wrapped: Model, role: str, configured: str) -> None:
        super().__init__(wrapped)
        self.role = role
        self.configured = configured

    async def request(self, messages, model_settings, model_request_parameters):  # type: ignore[override]
        run = _current
        if run is not None and run.budget_usd is not None and run.spent_usd >= run.budget_usd:
            # Admit (step 9.3): refused before it is sent. The team stops and escalates; the reason is in the record.
            run.stopped = f"budget: ${run.spent_usd:.4f} spent of ${run.budget_usd:.2f} for this incident; a {self.role} call was refused"
            raise BudgetExceeded(run.stopped)
        policy = load_gateway_config()["rate_limit"]
        retries, wait = 0, policy["first_wait_s"]
        while True:
            try:
                response = await super().request(messages, model_settings, model_request_parameters)
                break
            except ModelAPIError as error:
                if not _is_rate_limit(error) or retries >= policy["max_retries"]:
                    raise
                retries += 1
                print(f"gateway: {self.role} rate limited (429): waiting {wait:.0f}s, then the same call again ({retries}/{policy['max_retries']})")
                await asyncio.sleep(wait)
                wait *= 2
        self._log(response, retries_429=retries)
        return response

    def _log(self, response: ModelResponse, **extra: Any) -> None:
        if _current is None:
            return  # outside a recorded run (e.g. a role run alone): nothing to log to
        cost = _price(response)
        _current.spent_usd += cost
        _current.calls.append({
            "role": self.role,
            "configured": self.configured,
            "answered": response.model_name or self.configured,
            # Step 9.2: a fallback answered when the model that answered is not the configured one.
            "fallback": _bare(response.model_name or self.configured) != _bare(self.configured),
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "cost_usd": cost,
            **extra,
        })


def model_for(role: str, model: str | Model) -> Model:
    """The model of one role, behind the gateway. The only place the project builds a model (step 9.1).

    `model` is a model string from configs/team.yaml / models.yaml ("openai:gpt-4.1-mini") or, in tests, a Model
    object (FunctionModel), which goes behind the gateway too.
    """
    config = load_gateway_config()
    configured = model if isinstance(model, str) else model.model_name
    primary = infer_model(model) if isinstance(model, str) else model
    if _current is not None and role in _current.simulate:
        primary = SimulatedFailure(primary, _current.simulate[role])
    # Step 9.2: plan B for read-only roles only; the fallback is another tier's model (configs/gateway.yaml).
    tier = _tier_of(configured)
    fallback_tier = None if role in config["acting_roles"] else config["fallback_tier"].get(tier)
    if fallback_tier:
        backup = infer_model(resolve_model(fallback_tier))
        # Fall back on a failed model, not on a rate limit (step 9.3): a 429 is waited out on the same model.
        fallback = FallbackModel(primary, backup, fallback_on=lambda error: isinstance(error, ModelAPIError) and not _is_rate_limit(error))
        return GatewayModel(fallback, role, configured)
    return GatewayModel(primary, role, configured)


def _tier_of(model: str) -> str | None:
    tiers = yaml.safe_load((PROJECT_ROOT / "configs" / "models.yaml").read_text(encoding="utf-8"))["tiers"]
    return next((tier for tier, name in tiers.items() if name == model), None)
