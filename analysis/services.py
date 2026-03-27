from analysis.models import EnvironmentalData


def analyze_project(project):
    """MVP mock — returns hardcoded environmental data."""
    env, _created = EnvironmentalData.objects.update_or_create(
        project=project,
        defaults={
            "climate_zone": "Csa",
            "soil_type": "loam",
            "soil_ph": 6.5,
            "rainfall_mm_year": 800,
            "avg_temp": 18,
            "slope": 5,
            "sun_exposure": "full_sun",
        },
    )
    return env
