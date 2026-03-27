"""
Guild recommendation engine.

Matches grid cells to permaculture plant guilds based on
microclimate classification and permaculture zone.
"""

from __future__ import annotations

from typing import Any


def match_guild(cell_data: dict, guilds: list) -> dict | None:
    """
    Find the best matching guild for a single cell.

    Guilds are sorted by priority (descending) before evaluation.
    The first match wins. Guilds without a priority default to 0.

    Args:
        cell_data: Dict with keys:
            - "microclimate": str (e.g. "warm_sheltered")
            - "zone": int (0–5)
        guilds: List of guild objects (model instances or dicts).
                Each must have:
            - name (str)
            - conditions (dict with optional "microclimate" and "zone" keys)
            - plants (iterable of plant objects/dicts)
            - priority (int, optional — defaults to 0)

    Returns:
        Dict {"guild": name, "plants": [...]} for the best match,
        or None if no guild matches.
    """
    if cell_data.get("zone") == 0:
        return None

    sorted_guilds = sorted(guilds, key=_get_priority, reverse=True)

    for guild in sorted_guilds:
        if _guild_matches(cell_data, _get_conditions(guild)):
            return {
                "guild": _get_name(guild),
                "plants": _get_plants(guild),
            }

    return None


def match_guilds_for_cells(cells_data: list[dict], guilds: list) -> list[dict]:
    """
    Match guilds for multiple cells at once.

    Args:
        cells_data: List of cell dicts, each with "microclimate" and "zone".
        guilds: List of guild objects.

    Returns:
        List of dicts: [{"cell": cell_data, "guild": name, "plants": [...]}, ...]
        Cells with no match get guild=None, plants=[].
    """
    results = []
    for cell in cells_data:
        match = match_guild(cell, guilds)
        results.append({
            "cell": cell,
            "guild": match["guild"] if match else None,
            "plants": match["plants"] if match else [],
        })
    return results


# ---------------------------------------------------------------------------
# Internal helpers — work with both model instances and plain dicts
# ---------------------------------------------------------------------------

def _get_priority(guild) -> int:
    if isinstance(guild, dict):
        return guild.get("priority", 0)
    return getattr(guild, "priority", 0)


def _get_conditions(guild) -> dict:
    if isinstance(guild, dict):
        return guild.get("conditions", {})
    return guild.conditions


def _get_name(guild) -> str:
    if isinstance(guild, dict):
        return guild["name"]
    return guild.name


def _get_plants(guild) -> list:
    if isinstance(guild, dict):
        return guild.get("plants", [])
    # Model instance — queryset
    return list(guild.plants.all().values("id", "name", "common_name", "layer"))


def _guild_matches(cell_data: dict, conditions: dict) -> bool:
    """Check if a cell matches all of a guild's conditions."""
    # Microclimate condition
    if "microclimate" in conditions:
        required = conditions["microclimate"]
        cell_micro = cell_data.get("microclimate")
        if isinstance(required, list):
            if cell_micro not in required:
                return False
        elif cell_micro != required:
            return False

    # Zone condition
    if "zone" in conditions:
        required_zones = conditions["zone"]
        cell_zone = cell_data.get("zone")
        if isinstance(required_zones, list):
            if cell_zone not in required_zones:
                return False
        elif cell_zone != required_zones:
            return False

    return True
