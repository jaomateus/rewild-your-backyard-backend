import json
import re

import anthropic
from django.conf import settings


def generate_plant_suggestions(env):
    """
    Call Claude API with environmental data to get forest garden plant suggestions.
    Returns a list of dicts with: scientific_name, common_name, layer, reason, water_needs.
    """
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    env_description = (
        f"Climate zone: {env.climate_zone}\n"
        f"Soil type: {env.soil_type}\n"
        f"Soil pH: {env.soil_ph}\n"
        f"Annual rainfall: {env.rainfall_mm_year} mm\n"
        f"Average temperature: {env.avg_temp}°C\n"
        f"Slope: {env.slope}°\n"
        f"Sun exposure: {env.sun_exposure}"
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=(
            "You are a forest garden design assistant. Given environmental data for a site, "
            "suggest 15-20 plants suitable for a seven-layer forest garden "
            "(canopy, sub-canopy, shrub, herbaceous, ground_cover, climber, root). "
            "Use exact scientific binomial names (genus + species). "
            "Spread suggestions across multiple layers. "
            "Return ONLY a JSON array with no other text. Each item must have: "
            '"scientific_name", "common_name", "layer", "reason" (1 sentence why it fits), '
            '"water_needs" ("low", "medium", or "high").'
        ),
        messages=[
            {"role": "user", "content": f"Suggest plants for this site:\n\n{env_description}"}
        ],
    )

    text = next(b.text for b in response.content if b.type == "text")

    # Handle potential markdown code block wrapping
    json_match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if json_match:
        text = json_match.group(1)

    return json.loads(text.strip())
