"""Sun exposure simulation for the microclimate engine.

Computes how much sun each grid cell receives over a single day by
checking shadow intersections at each hour.

Algorithm:
1. Loop over hours 6–20 (local solar time approximation).
2. For each hour, compute the sun position. Skip if sun is below horizon.
3. Project shadows for every feature (geometry + height).
4. Merge all shadow polygons into a single union geometry.
5. For each grid cell, check intersection with the shadow union.
6. Aggregate: sun_hours and shade_ratio per cell.

All geometries must be in a projected CRS with metre units (EPSG:3857).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.prepared import prep

from microclimate.shadows import project_shadow
from microclimate.solar import get_sun_position


@dataclass
class Feature:
    """An obstacle that casts shadows (tree, building, wall, etc.)."""
    geometry: BaseGeometry  # footprint in metres (EPSG:3857)
    height: float           # height in metres


@dataclass
class CellExposure:
    """Sun exposure result for a single grid cell."""
    sun_hours: float
    shade_ratio: float


def compute_sun_exposure(
    grid_cells: list[BaseGeometry],
    features: list[Feature],
    latitude: float,
    longitude: float,
    date: datetime,
    time_step: float = 1.0,
) -> list[CellExposure]:
    """Compute sun exposure for each grid cell over a single day.

    Args:
        grid_cells: Cell geometries in EPSG:3857 (metre CRS).
        features: Obstacles with geometry (EPSG:3857) and height.
        latitude: Site latitude in degrees.
        longitude: Site longitude in degrees.
        date: Date to simulate (only the date part is used; must be tz-aware).
        time_step: Time between samples in hours (default 1.0).

    Returns:
        List of CellExposure, one per grid cell, in the same order.
    """
    start_hour = 6
    end_hour = 20
    minutes = []
    current = start_hour * 60
    step_minutes = int(time_step * 60)
    while current <= end_hour * 60:
        minutes.append(current)
        current += step_minutes

    # --- Step 1: Compute shadow unions for each hour ---
    step_shadows: list[BaseGeometry | None] = []

    for minute in minutes:
        h, m = divmod(minute, 60)
        dt = datetime(
            date.year, date.month, date.day,
            h, m, 0, tzinfo=timezone.utc,
        )
        sun = get_sun_position(latitude, longitude, dt)

        if sun["altitude"] <= 0:
            step_shadows.append(None)
            continue

        # Project shadow for each feature and merge
        shadows = []
        for feature in features:
            shadow = project_shadow(
                feature.geometry,
                feature.height,
                sun["azimuth"],
                sun["altitude"],
            )
            if shadow is not None:
                shadows.append(shadow)

        if shadows:
            step_shadows.append(unary_union(shadows))
        else:
            step_shadows.append(None)

    # --- Step 2: Count daylight steps (sun above horizon) ---
    daylight_steps = sum(1 for s in step_shadows if s is not None)

    if daylight_steps == 0:
        return [CellExposure(sun_hours=0.0, shade_ratio=1.0)] * len(grid_cells)

    # Prepare shadow geometries for fast intersection checks
    prepared_shadows = []
    for shadow in step_shadows:
        if shadow is not None:
            prepared_shadows.append(prep(shadow))
        else:
            prepared_shadows.append(None)

    # --- Step 3: For each cell, count shaded vs sun steps ---
    results: list[CellExposure] = []

    for cell in grid_cells:
        shaded_steps = 0

        for p_shadow in prepared_shadows:
            if p_shadow is None:
                continue
            if p_shadow.intersects(cell):
                shaded_steps += 1

        sun_steps = daylight_steps - shaded_steps
        sun_hours = sun_steps * time_step
        shade_ratio = shaded_steps / daylight_steps

        results.append(CellExposure(
            sun_hours=round(sun_hours, 2),
            shade_ratio=round(shade_ratio, 4),
        ))

    return results


# Representative dates for seasonal analysis — one per astronomical season.
# These capture the extremes (solstices) and midpoints (equinoxes) of the
# solar arc, giving a good year-round average without simulating every day.
# Representative dates with weights — summer is weighted higher because the
# growing season matters most for plant planning; winter is slightly lower
# because fewer species are actively growing.  Weights sum to 1.0.
SEASONAL_DATES = [
    ((3, 21),  0.25),  # spring equinox
    ((6, 21),  0.30),  # summer solstice
    ((9, 23),  0.25),  # autumn equinox
    ((12, 21), 0.20),  # winter solstice
]


def compute_seasonal_sun_exposure(
    grid_cells: list[BaseGeometry],
    features: list[Feature],
    latitude: float,
    longitude: float,
    year: int = 2025,
    time_step: float = 1.0,
) -> list[CellExposure]:
    """Compute weighted year-round sun exposure from 4 seasonal snapshots.

    Runs ``compute_sun_exposure`` for each equinox/solstice and combines the
    per-cell values using season-specific weights (summer heaviest, winter
    lightest) to better reflect growing-season relevance.

    Args:
        grid_cells: Cell geometries in EPSG:3857.
        features: Obstacles with geometry and height.
        latitude: Site latitude in degrees.
        longitude: Site longitude in degrees.
        year: Year to use for the simulation dates.
        time_step: Time between samples in hours (passed through).

    Returns:
        List of CellExposure with weighted-average values, one per grid cell.
    """
    n_cells = len(grid_cells)

    total_sun_hours = [0.0] * n_cells
    total_shade_ratio = [0.0] * n_cells

    for (month, day), weight in SEASONAL_DATES:
        date = datetime(year, month, day, tzinfo=timezone.utc)
        results = compute_sun_exposure(
            grid_cells, features, latitude, longitude, date, time_step,
        )
        for i, cell_result in enumerate(results):
            total_sun_hours[i] += cell_result.sun_hours * weight
            total_shade_ratio[i] += cell_result.shade_ratio * weight

    return [
        CellExposure(
            sun_hours=round(total_sun_hours[i], 2),
            shade_ratio=round(total_shade_ratio[i], 4),
        )
        for i in range(n_cells)
    ]
