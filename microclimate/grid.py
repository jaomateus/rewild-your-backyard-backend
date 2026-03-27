"""
Grid generation for microclimate simulation.

Divides a site polygon into square grid cells using a projected CRS
for accurate metric distances, then converts back to WGS84.
"""

import numpy as np
from shapely import wkt as shapely_wkt
from shapely.geometry import box
from shapely.ops import transform as shapely_transform
from shapely.prepared import prep
from django.contrib.gis.geos import GEOSGeometry
import pyproj


_transformer_to_3857 = pyproj.Transformer.from_crs(
    "EPSG:4326", "EPSG:3857", always_xy=True
)
_transformer_to_4326 = pyproj.Transformer.from_crs(
    "EPSG:3857", "EPSG:4326", always_xy=True
)


def _to_shapely(geos_polygon):
    """Convert a GEOSGeometry (SRID 4326) to a Shapely geometry in EPSG:3857."""
    shapely_geom = shapely_wkt.loads(geos_polygon.wkt)
    return shapely_transform(_transformer_to_3857.transform, shapely_geom)


def _to_geos(shapely_geom):
    """Convert a Shapely geometry in EPSG:3857 back to GEOSGeometry (SRID 4326)."""
    wgs84_geom = shapely_transform(_transformer_to_4326.transform, shapely_geom)
    return GEOSGeometry(wgs84_geom.wkt, srid=4326)


def generate_grid(polygon, cell_size=1.0):
    """
    Generate square grid cells that intersect the given polygon.

    Args:
        polygon: A Django GEOSGeometry Polygon (SRID 4326).
        cell_size: Side length of each grid cell in meters (default 1m).

    Returns:
        List of dicts with keys: polygon (GEOSGeometry), row (int), col (int).
    """
    projected = _to_shapely(polygon)
    prepared_poly = prep(projected)

    minx, miny, maxx, maxy = projected.bounds

    # Align grid origin to cell_size for deterministic, reproducible grids
    origin_x = np.floor(minx / cell_size) * cell_size
    origin_y = np.floor(miny / cell_size) * cell_size

    xs = np.arange(origin_x, maxx, cell_size)
    ys = np.arange(origin_y, maxy, cell_size)

    cells = []
    for col_idx, x in enumerate(xs):
        for row_idx, y in enumerate(ys):
            cell = box(x, y, x + cell_size, y + cell_size)
            if prepared_poly.intersects(cell):
                cells.append({
                    "polygon": _to_geos(cell),
                    "row": row_idx,
                    "col": col_idx,
                })

    return cells
