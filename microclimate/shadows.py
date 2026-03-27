"""Shadow projection for the microclimate simulation engine.

Math overview:
- Shadow length = height / tan(sun_altitude)
- Shadow falls *opposite* the sun: bearing = azimuth + 180°
- Each vertex of the input geometry is translated by (shadow_dx, shadow_dy)
  to produce the "ground shadow tip" polygon.
- The final shadow is the union of the original footprint and the projected
  tip polygon — this represents the full area in shadow.

Coordinate convention (azimuth):
  0° = North, 90° = East, 180° = South, 270° = West (clockwise from North).

Assumptions:
- Flat terrain (no slope compensation).
- Geometry is in a projected CRS with metre units (e.g. EPSG:3857).
  Callers must reproject before calling if needed.
- The object has uniform height (flat roof / wall top).
"""

import math
from typing import Optional

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely import affinity


def project_shadow(
    geometry: BaseGeometry,
    height: float,
    azimuth: float,
    altitude: float,
    max_shadow_length: float = 50.0,
) -> Optional[Polygon]:
    """Compute the shadow polygon cast by *geometry* given a sun position.

    Args:
        geometry: Footprint of the object (shapely geometry, metre CRS).
        height: Object height in metres.
        azimuth: Sun azimuth in degrees (0 = North, clockwise).
        altitude: Sun altitude in degrees above the horizon.
        max_shadow_length: Cap in metres (default 50). Shadows longer than
            this are clamped to prevent runaway geometry at low sun angles.

    Returns:
        Shadow polygon (shapely), or ``None`` when the sun is at or below
        the horizon (altitude <= 0).
    """
    if altitude <= 0:
        return None

    # Shadow length on the ground
    altitude_rad = math.radians(altitude)
    shadow_length = height / math.tan(altitude_rad)
    shadow_length = min(shadow_length, max_shadow_length)

    # Shadow direction is opposite the sun
    shadow_bearing = azimuth + 180.0

    # Convert bearing to dx/dy (math convention: 0° = East, CCW)
    # Bearing 0° = North = +y, 90° = East = +x
    bearing_rad = math.radians(shadow_bearing)
    dx = shadow_length * math.sin(bearing_rad)
    dy = shadow_length * math.cos(bearing_rad)

    # Translate the geometry to get the shadow tip footprint
    shadow_tip = affinity.translate(geometry, xoff=dx, yoff=dy)

    # Full shadow = union of original footprint and translated tip
    shadow = unary_union([geometry, shadow_tip])

    # Convex hull gives a cleaner result for simple footprints
    return shadow.convex_hull
