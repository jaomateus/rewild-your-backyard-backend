import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def search_species(scientific_name):
    """Search Trefle for a species by scientific name. Returns first match or None."""
    try:
        resp = requests.get(
            f"{settings.TREFLE_BASE_URL}/species/search",
            params={"q": scientific_name, "token": settings.TREFLE_API_TOKEN},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        return data[0] if data else None
    except Exception:
        logger.warning("Trefle search failed for %s", scientific_name, exc_info=True)
        return None


def get_species_detail(trefle_id):
    """Fetch full species detail from Trefle. Returns data dict or None."""
    try:
        resp = requests.get(
            f"{settings.TREFLE_BASE_URL}/species/{trefle_id}",
            params={"token": settings.TREFLE_API_TOKEN},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json().get("data")
    except Exception:
        logger.warning("Trefle detail failed for ID %s", trefle_id, exc_info=True)
        return None


def map_light_to_sun(light):
    """Map Trefle light value (0-10) to sun exposure categories."""
    if light is None:
        return []
    if light <= 3:
        return ["full_shade"]
    if light <= 6:
        return ["partial_shade"]
    return ["full_sun"]


def map_humidity_to_water(humidity):
    """Map Trefle atmospheric_humidity (0-10) to water needs."""
    if humidity is None:
        return "medium"
    if humidity <= 3:
        return "low"
    if humidity <= 6:
        return "medium"
    return "high"
