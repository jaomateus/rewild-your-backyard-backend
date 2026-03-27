from django.core.management.base import BaseCommand
from plants.models import Plant

PLANTS = [
    {
        "name": "Quercus robur",
        "common_name": "English Oak",
        "climate_zones": ["Cfb", "Csa", "Csb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "canopy",
    },
    {
        "name": "Lavandula angustifolia",
        "common_name": "Lavender",
        "climate_zones": ["Csa", "Csb"],
        "soil_preferences": ["sandy", "loam"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "shrub",
    },
    {
        "name": "Rubus fruticosus",
        "common_name": "Blackberry",
        "climate_zones": ["Cfb", "Csa", "Csb", "Dfb"],
        "soil_preferences": ["loam", "clay", "sandy"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "shrub",
    },
    {
        "name": "Trifolium repens",
        "common_name": "White Clover",
        "climate_zones": ["Cfb", "Csa", "Csb", "Dfb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "ground_cover",
    },
    {
        "name": "Rosmarinus officinalis",
        "common_name": "Rosemary",
        "climate_zones": ["Csa", "Csb"],
        "soil_preferences": ["sandy", "loam"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "shrub",
    },
    {
        "name": "Malus domestica",
        "common_name": "Apple Tree",
        "climate_zones": ["Cfb", "Dfb", "Csb"],
        "soil_preferences": ["loam"],
        "sun": ["full_sun"],
        "water_needs": "medium",
        "layer": "canopy",
    },
    {
        "name": "Fragaria vesca",
        "common_name": "Wild Strawberry",
        "climate_zones": ["Cfb", "Csa", "Csb", "Dfb"],
        "soil_preferences": ["loam", "sandy"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "ground_cover",
    },
    {
        "name": "Sambucus nigra",
        "common_name": "Elder",
        "climate_zones": ["Cfb", "Csa", "Csb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "canopy",
    },
    {
        "name": "Thymus vulgaris",
        "common_name": "Thyme",
        "climate_zones": ["Csa", "Csb"],
        "soil_preferences": ["sandy", "loam"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "ground_cover",
    },
    {
        "name": "Corylus avellana",
        "common_name": "Hazel",
        "climate_zones": ["Cfb", "Csa", "Csb", "Dfb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "canopy",
    },
    {
        "name": "Hedera helix",
        "common_name": "Ivy",
        "climate_zones": ["Cfb", "Csa", "Csb"],
        "soil_preferences": ["loam", "clay", "sandy"],
        "sun": ["partial_shade", "full_shade"],
        "water_needs": "low",
        "layer": "climber",
    },
    {
        "name": "Ribes nigrum",
        "common_name": "Blackcurrant",
        "climate_zones": ["Cfb", "Dfb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["full_sun", "partial_shade"],
        "water_needs": "medium",
        "layer": "shrub",
    },
    {
        "name": "Salvia officinalis",
        "common_name": "Sage",
        "climate_zones": ["Csa", "Csb"],
        "soil_preferences": ["sandy", "loam"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "shrub",
    },
    {
        "name": "Betula pendula",
        "common_name": "Silver Birch",
        "climate_zones": ["Cfb", "Dfb", "Csb"],
        "soil_preferences": ["sandy", "loam"],
        "sun": ["full_sun"],
        "water_needs": "low",
        "layer": "canopy",
    },
    {
        "name": "Vinca minor",
        "common_name": "Periwinkle",
        "climate_zones": ["Cfb", "Csa", "Csb"],
        "soil_preferences": ["loam", "clay"],
        "sun": ["partial_shade", "full_shade"],
        "water_needs": "low",
        "layer": "ground_cover",
    },
]


class Command(BaseCommand):
    help = "Seed the database with initial plant data"

    def handle(self, *args, **options):
        created = 0
        for plant_data in PLANTS:
            _, was_created = Plant.objects.get_or_create(
                name=plant_data["name"],
                defaults=plant_data,
            )
            if was_created:
                created += 1
        self.stdout.write(self.style.SUCCESS(f"Seeded {created} new plants ({Plant.objects.count()} total)"))
