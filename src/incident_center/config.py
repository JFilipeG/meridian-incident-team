"""Model configuration: turn a tier (L, M, S) into a PydanticAI model string.

Class 1 split an agent into model + harness + runtime. Keeping the model in a config file makes that split real:
the harness (instructions, tools, output type) stays the same while the model changes, which is exactly the
comparison this project is about. From step 7.8 this file also maps each role to a tier.
"""

from __future__ import annotations

from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODELS_FILE = PROJECT_ROOT / "configs" / "models.yaml"


def resolve_model(tier: str | None = None) -> str:
    """Return the model string for a tier, or for the default tier when none is given.

    An unknown tier is an error, not a silent fallback: a run on the wrong model would corrupt the comparison.
    """
    config = yaml.safe_load(MODELS_FILE.read_text(encoding="utf-8"))
    tier = tier or config["default_tier"]
    tiers = config["tiers"]
    if tier not in tiers:
        raise ValueError(f"Unknown model tier {tier!r}; use one of {', '.join(tiers)} (configs/models.yaml)")
    return tiers[tier]
