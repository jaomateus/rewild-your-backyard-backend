"""Export simulation results as GeoJSON for Mapbox frontend rendering.

Converts GridCell querysets with computed environmental data into a
GeoJSON FeatureCollection.  Cell polygons are already stored in
EPSG:4326, so no reprojection is needed.
"""

from __future__ import annotations

import json
from typing import Any

from microclimate.models import GridCell


def _polygon_to_coords(geom) -> list:
    """Convert a GEOSGeometry Polygon to GeoJSON coordinate rings."""
    return [list(ring) for ring in geom.coords]


def _round_coords(rings: list, precision: int = 6) -> list:
    """Round coordinate values to *precision* decimal places."""
    return [
        [(round(x, precision), round(y, precision)) for x, y in ring]
        for ring in rings
    ]


ALL_PROPERTY_KEYS = (
    "sun_hours",
    "wind_exposure",
    "water_accumulation",
    "microclimate",
    "zone",
)


def export_to_geojson(
    grid_cells: list[GridCell] | Any,
    cell_data: dict[int, dict[str, Any]],
    *,
    coord_precision: int = 6,
    include_properties: list[str] | None = None,
) -> dict:
    """Build a GeoJSON FeatureCollection from grid cells and simulation data.

    Args:
        grid_cells: Iterable of :class:`GridCell` instances (queryset or list).
        cell_data: Mapping of ``GridCell.pk`` → property dict.  Expected keys
            per cell: ``sun_hours``, ``wind_exposure``, ``water_accumulation``,
            ``microclimate``, ``zone``.  Missing keys default to ``None``.
        coord_precision: Decimal places for coordinates (default 6 ≈ 11 cm).
        include_properties: Property names to include.  ``None`` includes all.

    Returns:
        A GeoJSON ``FeatureCollection`` dict ready for ``json.dumps()`` or
        direct use in a GraphQL resolver.
    """
    keys = tuple(include_properties) if include_properties is not None else ALL_PROPERTY_KEYS

    features: list[dict] = []
    for cell in grid_cells:
        props = cell_data.get(cell.pk, {})
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": _round_coords(
                    _polygon_to_coords(cell.polygon),
                    coord_precision,
                ),
            },
            "properties": {
                key: props.get(key) for key in keys
            },
        }
        features.append(feature)

    return {
        "type": "FeatureCollection",
        "features": features,
    }


def export_to_geojson_string(
    grid_cells,
    cell_data: dict[int, dict[str, Any]],
    **kwargs,
) -> str:
    """Convenience wrapper that returns a compact JSON string."""
    return json.dumps(
        export_to_geojson(grid_cells, cell_data, **kwargs),
        separators=(",", ":"),
    )
