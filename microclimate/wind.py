"""Wind exposure simulation for the microclimate engine.

Estimates how exposed each grid cell is to wind by computing "wind shadow"
zones behind obstacles (features).

Model:
- Each feature blocks wind and creates a sheltered zone downwind.
- Wind shadow length = height * shadow_multiplier (default 15).
- Wind shadow direction = downwind (opposite the wind origin).
- Cells inside one or more wind shadows get reduced exposure.
- Distance-based decay: reduction is strongest near the feature and
  fades linearly to zero at the shadow edge.
  d_norm = distance_to_feature / shadow_length  (clamped to [0, 1])
  reduction = base_reduction * (1 - d_norm)
  exposure *= (1 - reduction)
- Multiple shadows stack multiplicatively.

Coordinate convention (wind_direction):
  Same as sun azimuth: 0 = North, 90 = East, etc. (clockwise from North).
  Represents the direction wind comes FROM.

Assumptions:
- Flat terrain.
- All geometries in projected CRS with metre units (EPSG:3857).
- Uniform feature height (no tapering).
- No turbulence, vortex effects, or acceleration around obstacles.
- Wind shadow is a simple extruded polygon (convex hull of footprint + translated footprint).
"""

import math
from dataclasses import dataclass

from shapely import affinity
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.prepared import prep

from microclimate.sun_exposure import Feature


@dataclass
class CellWindExposure:
    """Wind exposure result for a single grid cell."""
    wind_exposure: float  # 0.0 (fully sheltered) to 1.0 (fully exposed)


def project_wind_shadow(
    geometry: BaseGeometry,
    height: float,
    wind_direction: float,
    shadow_multiplier: float = 15.0,
) -> BaseGeometry:
    """Compute the wind shadow polygon behind a feature.

    The shadow extends downwind (opposite the wind origin direction),
    reusing the same bearing-to-offset math as sun shadow projection.

    Args:
        geometry: Feature footprint in metre CRS (EPSG:3857).
        height: Feature height in metres.
        wind_direction: Direction wind comes FROM in degrees
            (0 = North, clockwise).
        shadow_multiplier: Shadow length = height * this value (default 15).

    Returns:
        Wind shadow polygon (shapely geometry).
    """
    shadow_length = height * shadow_multiplier

    # Shadow extends downwind (opposite the wind origin)
    downwind_bearing = wind_direction + 180.0
    bearing_rad = math.radians(downwind_bearing)
    dx = shadow_length * math.sin(bearing_rad)
    dy = shadow_length * math.cos(bearing_rad)

    shadow_tip = affinity.translate(geometry, xoff=dx, yoff=dy)
    return unary_union([geometry, shadow_tip]).convex_hull


def compute_wind_exposure(
    grid_cells: list[BaseGeometry],
    features: list[Feature],
    wind_direction: float,
    shadow_multiplier: float = 15.0,
    base_reduction: float = 0.5,
) -> list[CellWindExposure]:
    """Compute wind exposure for each grid cell with distance-based decay.

    For each cell inside a feature's wind shadow, the reduction decays
    linearly with distance from the feature:

        d_norm = distance(cell_centroid, feature_geometry) / shadow_length
        reduction = base_reduction * (1 - d_norm)
        exposure *= (1 - reduction)

    Close to the feature the full base_reduction applies; at the shadow
    edge the reduction fades to zero.  Multiple shadows stack
    multiplicatively.

    Args:
        grid_cells: Cell geometries in EPSG:3857.
        features: Obstacles with geometry (EPSG:3857) and height.
        wind_direction: Direction wind comes FROM in degrees
            (0 = North, clockwise).
        shadow_multiplier: Wind shadow length = height * this (default 15).
        base_reduction: Maximum reduction right behind the feature
            (default 0.5).  At distance 0 the cell gets
            exposure *= (1 - base_reduction).

    Returns:
        List of CellWindExposure, one per grid cell, in the same order.
    """
    if not features:
        return [CellWindExposure(wind_exposure=1.0)] * len(grid_cells)

    # Pre-compute shadow data per feature
    shadow_data: list[tuple] = []  # (prepared_shadow, feature_geom, shadow_length)
    for feature in features:
        shadow_length = feature.height * shadow_multiplier
        shadow = project_wind_shadow(
            feature.geometry,
            feature.height,
            wind_direction,
            shadow_multiplier,
        )
        shadow_data.append((prep(shadow), feature.geometry, shadow_length))

    # Pre-compute cell centroids (cheap — avoids recomputing per feature)
    centroids = [cell.centroid for cell in grid_cells]

    # For each cell, apply distance-decayed reduction from each shadow
    results: list[CellWindExposure] = []
    for cell, centroid in zip(grid_cells, centroids):
        exposure = 1.0
        for p_shadow, feat_geom, shadow_length in shadow_data:
            if not p_shadow.intersects(cell):
                continue
            dist = centroid.distance(feat_geom)
            d_norm = min(dist / shadow_length, 1.0)
            reduction = base_reduction * (1.0 - d_norm)
            exposure *= (1.0 - reduction)
        results.append(CellWindExposure(wind_exposure=round(exposure, 4)))

    return results
