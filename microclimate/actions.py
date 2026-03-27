"""
Design actions engine.

Generates actionable recommendations per grid cell based on
environmental data (sun_hours, wind_exposure, water_accumulation),
microclimate classification, and permaculture zone.

Unlike classification (which returns one label), **all** matching
rules fire — a cell can receive multiple actions.

Condition syntax — same as classification.py:
    ">6", "<0.3", ">=4", "<=2"  for numeric fields
    "=warm_sheltered"            for exact string match on microclimate
    "=1,2,3"                     for zone membership (any listed value)
"""

from __future__ import annotations

import operator
import re
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Condition parsing (numeric — reuses the same syntax as classification.py)
# ---------------------------------------------------------------------------

_OPS = {
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
}

_NUMERIC_RE = re.compile(r"^(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$")
_EQ_RE = re.compile(r"^=\s*(.+)$")


@dataclass
class _Condition:
    field: str
    check: Any  # callable(value) -> bool


def _parse_condition(field: str, expr: str) -> _Condition:
    expr = expr.strip()

    # Numeric comparison: ">6", "<=0.3", etc.
    m = _NUMERIC_RE.match(expr)
    if m:
        op_fn = _OPS[m.group(1)]
        threshold = float(m.group(2))
        return _Condition(field, lambda v, _op=op_fn, _t=threshold: v is not None and _op(v, _t))

    # Equality / membership: "=warm_sheltered" or "=1,2,3"
    m = _EQ_RE.match(expr)
    if m:
        raw = m.group(1).strip()
        # If all parts are digits, treat as int membership
        parts = [p.strip() for p in raw.split(",")]
        if all(p.lstrip("-").isdigit() for p in parts):
            allowed = {int(p) for p in parts}
            return _Condition(field, lambda v, _a=allowed: v in _a)
        # Single string or comma-separated strings
        if len(parts) == 1:
            return _Condition(field, lambda v, _s=parts[0]: v == _s)
        allowed_str = set(parts)
        return _Condition(field, lambda v, _a=allowed_str: v in _a)

    raise ValueError(f"Invalid condition expression for field {field!r}: {expr!r}")


# ---------------------------------------------------------------------------
# Compiled rule
# ---------------------------------------------------------------------------

DEFAULT_PRIORITY = 3


@dataclass
class _CompiledRule:
    conditions: list[_Condition]
    action: str
    priority: int


def _compile_rules(rules: list[dict[str, Any]]) -> list[_CompiledRule]:
    compiled = []
    for rule in rules:
        conditions = [
            _parse_condition(field, expr)
            for field, expr in rule["conditions"].items()
        ]
        compiled.append(_CompiledRule(
            conditions=conditions,
            action=rule["action"],
            priority=rule.get("priority", DEFAULT_PRIORITY),
        ))
    return compiled


# ---------------------------------------------------------------------------
# Default rules
# ---------------------------------------------------------------------------

DEFAULT_RULES: list[dict[str, Any]] = [
    # Wind — structural issues are high priority
    {
        "conditions": {"wind_exposure": ">=0.7"},
        "action": "Plant windbreak",
        "priority": 5,
    },
    {
        "conditions": {"wind_exposure": ">=0.7", "zone": "=4,5"},
        "action": "Consider tall hedge species on boundary",
        "priority": 4,
    },
    # Water — drainage problems need early attention
    {
        "conditions": {"water_accumulation": ">0.5"},
        "action": "Consider pond or swale",
        "priority": 4,
    },
    {
        "conditions": {"water_accumulation": ">0.7"},
        "action": "Install drainage or rain garden",
        "priority": 5,
    },
    # Sun / microclimate — planting suggestions
    {
        "conditions": {"microclimate": "=warm_sheltered"},
        "action": "Good for fruit trees",
        "priority": 3,
    },
    {
        "conditions": {"microclimate": "=warm_sheltered", "zone": "=1,2"},
        "action": "Ideal spot for herb spiral or kitchen garden",
        "priority": 3,
    },
    {
        "conditions": {"microclimate": "=shaded"},
        "action": "Suitable for shade-tolerant plants",
        "priority": 2,
    },
    {
        "conditions": {"sun_hours": ">8"},
        "action": "Maximise sun-loving crops here",
        "priority": 2,
    },
    {
        "conditions": {"sun_hours": "<=2"},
        "action": "Very low light — consider ground cover or mushroom logs",
        "priority": 2,
    },
    # Zone-specific — general guidance
    {
        "conditions": {"zone": "=1"},
        "action": "High-attention zone — place daily-harvest plants",
        "priority": 1,
    },
    {
        "conditions": {"zone": "=5"},
        "action": "Low-maintenance zone — favour native self-sustaining species",
        "priority": 1,
    },
]

_DEFAULT_COMPILED = _compile_rules(DEFAULT_RULES)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_design_actions(
    cell_data: dict,
    *,
    rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """
    Return all design actions that apply to a cell, sorted by priority.

    Args:
        cell_data: Dict with any of:
            - microclimate (str)
            - wind_exposure (float, 0–1)
            - sun_hours (float)
            - water_accumulation (float, 0–1)
            - zone (int, 0–5)
        rules: Optional custom rule list. Uses DEFAULT_RULES when None.
               Rules without a "priority" key default to DEFAULT_PRIORITY (3).

    Returns:
        List of dicts [{"action": str, "priority": int}, ...],
        sorted by priority descending. May be empty.
    """
    if cell_data.get("zone") == 0:
        return []

    compiled = _DEFAULT_COMPILED if rules is None else _compile_rules(rules)

    actions = []
    for rule in compiled:
        if all(
            cond.check(cell_data.get(cond.field))
            for cond in rule.conditions
        ):
            actions.append({"action": rule.action, "priority": rule.priority})

    actions.sort(key=lambda a: a["priority"], reverse=True)
    return actions
