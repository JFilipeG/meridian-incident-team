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


TEAM_FILE = PROJECT_ROOT / "configs" / "team.yaml"


def team_configuration(config_id: str) -> tuple[str, dict[str, str]]:
    """Step 7.8: the mode and the model per role of a team configuration (configs/team.yaml), e.g. "C4".

    Every role must have a tier: a configuration missing one would run that role on some default and the comparison
    would say it ran on something it did not. Unknown ids and tiers are errors before any run starts.
    """
    config = yaml.safe_load(TEAM_FILE.read_text(encoding="utf-8"))
    configurations = config["configurations"]
    if config_id not in configurations:
        raise ValueError(f"Unknown team configuration {config_id!r}; use one of {', '.join(configurations)} (configs/team.yaml)")
    tiers = configurations[config_id]
    if missing := [role for role in config["roles"] if role not in tiers]:
        raise ValueError(f"Configuration {config_id} has no tier for {', '.join(missing)} (configs/team.yaml)")
    mode = tiers.get("mode", config["mode"])
    return mode, {role: resolve_model(tiers[role]) for role in config["roles"]}
