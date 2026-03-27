from django.core.management.base import BaseCommand
from microclimate.models import Guild
from plants.models import Plant

GUILDS = [
    {
        "name": "Mediterranean Herb Spiral",
        "conditions": {"microclimate": "warm_sheltered", "zone": [1, 2]},
        "priority": 20,
        "plants": [
            "Lavandula angustifolia",
            "Rosmarinus officinalis",
            "Thymus vulgaris",
            "Salvia officinalis",
        ],
    },
    {
        "name": "Fruit Tree Guild",
        "conditions": {"microclimate": "warm_sheltered", "zone": [2, 3]},
        "priority": 15,
        "plants": [
            "Malus domestica",
            "Trifolium repens",
            "Fragaria vesca",
            "Lavandula angustifolia",
        ],
    },
    {
        "name": "Shade Forest Edge",
        "conditions": {"microclimate": "shaded", "zone": [3, 4]},
        "priority": 10,
        "plants": [
            "Corylus avellana",
            "Ribes nigrum",
            "Hedera helix",
            "Vinca minor",
        ],
    },
    {
        "name": "Windbreak Hedge",
        "conditions": {"microclimate": "exposed", "zone": [4, 5]},
        "priority": 10,
        "plants": [
            "Quercus robur",
            "Sambucus nigra",
            "Rubus fruticosus",
            "Corylus avellana",
        ],
    },
    {
        "name": "Wetland Edge Guild",
        "conditions": {"microclimate": "wet", "zone": [3, 4, 5]},
        "priority": 25,
        "plants": [
            "Sambucus nigra",
            "Rubus fruticosus",
            "Trifolium repens",
        ],
    },
    {
        "name": "Kitchen Garden",
        "conditions": {"microclimate": "neutral", "zone": [1, 2]},
        "priority": 5,
        "plants": [
            "Fragaria vesca",
            "Thymus vulgaris",
            "Rosmarinus officinalis",
            "Trifolium repens",
        ],
    },
    {
        "name": "Mixed Orchard",
        "conditions": {"microclimate": "neutral", "zone": [3, 4]},
        "priority": 5,
        "plants": [
            "Malus domestica",
            "Corylus avellana",
            "Trifolium repens",
            "Rubus fruticosus",
        ],
    },
    {
        "name": "Wild Boundary",
        "conditions": {"microclimate": "neutral", "zone": [5]},
        "priority": 5,
        "plants": [
            "Quercus robur",
            "Betula pendula",
            "Hedera helix",
            "Rubus fruticosus",
        ],
    },
]


class Command(BaseCommand):
    help = "Seed the database with example permaculture guilds"

    def handle(self, *args, **options):
        created = 0
        for guild_data in GUILDS:
            guild, was_created = Guild.objects.get_or_create(
                name=guild_data["name"],
                defaults={
                    "conditions": guild_data["conditions"],
                    "priority": guild_data.get("priority", 0),
                },
            )
            if was_created:
                created += 1
            # Link plants (idempotent)
            plants = Plant.objects.filter(name__in=guild_data["plants"])
            guild.plants.set(plants)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {created} new guilds ({Guild.objects.count()} total)"
            )
        )
