"""Smoke portfolio B: shares simplify+smt arm with baseline, adds qfnia arm."""

from initial import (  # noqa: F401 — EVOLVE template reuse
    AVAILABLE_TACTICS,
    MAX_ARMS,
    MAX_TACTICS_PER_ARM,
    available_tactics_list,
    get_strategy as _base_get_strategy,
)

# Re-export subprocess entrypoints from initial for evaluate.py imports.
from initial import run_experiment, solve_instance, solve_single_arm  # noqa: F401


def get_strategy():
    return {
        "portfolio_arms": [
            ["simplify", "smt"],
            ["qfnia"],
        ]
    }


def _validate_arms(cfg: dict):
    from initial import _validate_arms as base_validate

    return base_validate(cfg)