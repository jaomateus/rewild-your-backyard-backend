from django.contrib.gis.geos import GEOSGeometry
import json

from projects.models import Project


def create_project(user_id, name):
    return Project.objects.create(user_id=user_id, name=name)


def save_polygon(project, geojson):
    """Save GeoJSON polygon and calculate area in square meters."""
    geom = GEOSGeometry(json.dumps(geojson), srid=4326)
    project.polygon = geom
    # Transform to Web Mercator for area calculation
    geom_mercator = geom.clone()
    geom_mercator.transform(3857)
    project.area_m2 = round(geom_mercator.area, 2)
    project.save()
    return project
