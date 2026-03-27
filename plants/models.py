from django.db import models


class Plant(models.Model):
    name = models.CharField(max_length=255)
    common_name = models.CharField(max_length=255)
    climate_zones = models.JSONField()
    soil_preferences = models.JSONField()
    sun = models.JSONField()
    water_needs = models.CharField(max_length=50)
    layer = models.CharField(max_length=50)
    image_url = models.URLField(max_length=500, blank=True, null=True)
    trefle_id = models.IntegerField(unique=True, null=True, blank=True)
    description = models.TextField(blank=True, default="")

    def __str__(self):
        return f"{self.common_name} ({self.name})"
