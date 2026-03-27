import hashlib

from plants.services.ai_suggestions import generate_plant_suggestions
from plants.services.enrichment import enrich_plant
from recommendations.models import Recommendation


def hash_env(env):
    """Create a hash of environmental data to detect changes."""
    key = (
        f"{env.climate_zone}:{env.soil_type}:{env.soil_ph}:"
        f"{env.rainfall_mm_year}:{env.avg_temp}:{env.slope}:{env.sun_exposure}"
    )
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def recommend_plants(project):
    env = project.environmental_data

    # Check cache: skip AI if recommendations exist and env hasn't changed
    env_hash = hash_env(env)
    existing = project.recommendations.first()
    if existing and existing.env_hash == env_hash:
        return list(project.recommendations.select_related("plant").all())

    # AI generates suggestions
    suggestions = generate_plant_suggestions(env)

    # Enrich each via Trefle (cached per plant)
    plants_with_reasons = []
    for s in suggestions:
        plant = enrich_plant(s["scientific_name"], s)
        plants_with_reasons.append((plant, s.get("reason", "")))

    # Replace old recommendations
    project.recommendations.all().delete()
    recs = [
        Recommendation(
            project=project,
            plant=plant,
            score=1.0 - (i * 0.03),
            reason=reason,
            env_hash=env_hash,
        )
        for i, (plant, reason) in enumerate(plants_with_reasons)
    ]
    return Recommendation.objects.bulk_create(recs)
