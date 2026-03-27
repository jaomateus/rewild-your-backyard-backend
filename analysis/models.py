from django.db import models
from projects.models import Project


class EnvironmentalData(models.Model):
    project = models.OneToOneField(
        Project, on_delete=models.CASCADE, related_name="environmental_data"
    )
    climate_zone = models.CharField(max_length=10)
    soil_type = models.CharField(max_length=50)
    soil_ph = models.FloatField(null=True)
    rainfall_mm_year = models.FloatField()
    avg_temp = models.FloatField()
    slope = models.FloatField()
    sun_exposure = models.CharField(max_length=50)

    def __str__(self):
        return f"EnvironmentalData for {self.project.name}"
