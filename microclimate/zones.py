"""
Permaculture zone assignment based on distance from house.

Zones 1–5 are assigned to each grid cell based on the distance
from the cell's centroid to the house location.
"""

from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from microclimate.models import GridCell

# Default thresholds in meters: zone 1 < 5m, zone 2 < 15m, zone 3 < 30m, zone 4 < 50m, zone 5 = rest
DEFAULT_ZONE_THRESHOLDS = [5, 15, 30, 50]


def assign_permaculture_zones(grid_cells, house_location, thresholds=None,
                              house_geometry=None):
    """
    Assign a permaculture zone (0–5) to each grid cell based on
    centroid distance to the house.

    Zone 0 is reserved for cells that intersect the house footprint.

    Args:
        grid_cells: QuerySet or list of GridCell instances (polygon in SRID 4326).
        house_location: A GEOSGeometry Point (SRID 4326) representing the house.
        thresholds: List of 4 distance cutoffs in meters [z1, z2, z3, z4].
                    Cells beyond the last threshold get zone 5.
        house_geometry: Optional GEOSGeometry Polygon (SRID 4326) for the house
                        footprint. Cells intersecting it get zone 0.

    Returns:
        List of dicts: [{"cell": GridCell, "zone": int}, ...]
    """
    if thresholds is None:
        thresholds = DEFAULT_ZONE_THRESHOLDS

    if len(thresholds) != 4:
        raise ValueError("thresholds must have exactly 4 values (for zones 1–4 boundaries)")

    # Project house location to Web Mercator for metric distance
    house_3857 = house_location.clone()
    house_3857.transform(3857)

    results = []
    for cell in grid_cells:
        # Zone 0: cell overlaps the house footprint
        if house_geometry is not None and cell.polygon.intersects(house_geometry):
            results.append({"cell": cell, "zone": 0})
            continue

        centroid = cell.polygon.centroid
        centroid_3857 = centroid.clone()
        centroid_3857.transform(3857)

        distance_m = centroid_3857.distance(house_3857)

        zone = 5
        for i, cutoff in enumerate(thresholds):
            if distance_m < cutoff:
                zone = i + 1
                break

        results.append({"cell": cell, "zone": zone})

    return results


def assign_and_save_zones(project, house_location, thresholds=None,
                          house_geometry=None):
    """
    Assign zones to all grid cells of a project and persist the zone value.

    Args:
        project: A Project instance.
        house_location: GEOSGeometry Point (SRID 4326).
        thresholds: Optional list of 4 distance cutoffs in meters.

    Returns:
        List of updated GridCell instances.
    """
    grid_cells = list(GridCell.objects.filter(project=project))
    zone_assignments = assign_permaculture_zones(
        grid_cells, house_location, thresholds, house_geometry=house_geometry,
    )

    for assignment in zone_assignments:
        assignment["cell"].zone = assignment["zone"]

    GridCell.objects.bulk_update(
        [a["cell"] for a in zone_assignments],
        fields=["zone"],
    )

    return [a["cell"] for a in zone_assignments]
