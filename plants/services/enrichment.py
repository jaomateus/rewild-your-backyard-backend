import logging

from plants.models import Plant
from plants.services.trefle_client import (
    search_species,
    get_species_detail,
    map_light_to_sun,
    map_humidity_to_water,
)

logger = logging.getLogger(__name__)


def enrich_plant(scientific_name, ai_suggestion):
    """
    Look up or create a Plant record. If not cached, try Trefle for enrichment.
    Falls back to AI-only data if Trefle fails or has no match.
    """
    # Cache hit: plant already exists
    existing = Plant.objects.filter(name=scientific_name).first()
    if existing:
        return existing

    # Try Trefle enrichment
    image_url = None
    trefle_id = None
    sun = ai_suggestion.get("sun", [])
    water_needs = ai_suggestion.get("water_needs", "medium")

    search_result = search_species(scientific_name)
    if search_result:
        trefle_id = search_result.get("id")
        image_url = search_result.get("image_url")

        # Fetch detailed growth data
        if trefle_id:
            detail = get_species_detail(trefle_id)
            if detail:
                growth = detail.get("growth") or {}
                light = growth.get("light")
                humidity = growth.get("atmospheric_humidity")

                if light is not None:
                    sun = map_light_to_sun(light)
                if humidity is not None:
                    water_needs = map_humidity_to_water(humidity)

                # Prefer detail image over search image
                if detail.get("image_url"):
                    image_url = detail["image_url"]

    return Plant.objects.create(
        name=scientific_name,
        common_name=ai_suggestion.get("common_name", scientific_name),
        climate_zones=ai_suggestion.get("climate_zones", []),
        soil_preferences=ai_suggestion.get("soil_preferences", []),
        sun=sun if sun else ["full_sun"],
        water_needs=water_needs,
        layer=ai_suggestion.get("layer", "shrub"),
        image_url=image_url,
        trefle_id=trefle_id,
        description=ai_suggestion.get("reason", ""),
    )
