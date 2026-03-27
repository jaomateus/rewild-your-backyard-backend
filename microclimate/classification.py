"""Microclimate classification engine.

Converts per-cell environmental data (sun_hours, wind_exposure,
water_accumulation) into a single microclimate category string.

Rules are evaluated top-to-bottom; the first rule whose conditions all
match wins.  If no rule matches, the fallback is "neutral".

Condition syntax (strings):
    ">6"   → value > 6
    "<0.3" → value < 0.3
    ">=4"  → value >= 4
    "<=2"  → value <= 2

Each rule is a dict with:
    "conditions": {field_name: threshold_string, ...}
    "result":     microclimate label (str)
"""

from __future__ import annotations

import operator
import re
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Condition parsing
# ---------------------------------------------------------------------------

_OPS = {
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
}

_CONDITION_RE = re.compile(r"^(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$")


def _parse_condition(expr: str) -> tuple:
    """Return (operator_fn, threshold) from a condition string like '>6'."""
    m = _CONDITION_RE.match(expr.strip())
    if not m:
        raise ValueError(f"Invalid condition expression: {expr!r}")
    return _OPS[m.group(1)], float(m.group(2))


# ---------------------------------------------------------------------------
# Default rules — edit this list to change classification behaviour
# ---------------------------------------------------------------------------

DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "conditions": {"water_accumulation": ">0.5"},
        "result": "wet",
    },
    {
        "conditions": {"sun_hours": ">6", "wind_exposure": "<0.3"},
        "result": "warm_sheltered",
    },
    {
        "conditions": {"sun_hours": "<=3"},
        "result": "shaded",
    },
    {
        "conditions": {"wind_exposure": ">=0.7"},
        "result": "exposed",
    },
]

FALLBACK = "neutral"

# ---------------------------------------------------------------------------
# Compiled rule (internal)
# ---------------------------------------------------------------------------


@dataclass
class _CompiledCondition:
    field: str
    op: Any  # operator function
    threshold: float


@dataclass
class _CompiledRule:
    conditions: list[_CompiledCondition]
    result: str


def _compile_rules(rules: list[dict[str, Any]]) -> list[_CompiledRule]:
    compiled = []
    for rule in rules:
        conditions = []
        for field, expr in rule["conditions"].items():
            op_fn, threshold = _parse_condition(expr)
            conditions.append(_CompiledCondition(field, op_fn, threshold))
        compiled.append(_CompiledRule(conditions=conditions, result=rule["result"]))
    return compiled


# Pre-compile default rules so repeated calls skip parsing overhead.
_DEFAULT_COMPILED = _compile_rules(DEFAULT_RULES)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@dataclass
class CellData:
    """Input data for a single grid cell.

    All fields accept ``None`` to indicate missing data.  A ``None``
    value causes any rule condition on that field to evaluate as False
    (the rule simply won't match).
    """
    sun_hours: float | None = None
    wind_exposure: float | None = None
    water_accumulation: float | None = None


def classify_microclimate(
    cell_data: CellData,
    *,
    rules: list[dict[str, Any]] | None = None,
) -> str:
    """Classify a cell's microclimate based on its environmental data.

    Rules are evaluated **in order**; the first rule whose conditions all
    match is returned.  If no rule matches, returns the fallback
    ("neutral").

    Args:
        cell_data: Environmental measurements for one cell.
        rules: Optional custom rule list.  When ``None`` (default),
            uses ``DEFAULT_RULES``.

    Returns:
        Microclimate label string (e.g. "warm_sheltered", "shaded").
    """
    compiled = _DEFAULT_COMPILED if rules is None else _compile_rules(rules)
    values = {
        "sun_hours": cell_data.sun_hours,
        "wind_exposure": cell_data.wind_exposure,
        "water_accumulation": cell_data.water_accumulation,
    }

    for rule in compiled:
        if all(
            values.get(cond.field) is not None
            and cond.op(values[cond.field], cond.threshold)
            for cond in rule.conditions
        ):
            return rule.result

    return FALLBACK
