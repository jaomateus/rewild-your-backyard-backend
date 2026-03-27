from django.db import models
from projects.models import Project
from plants.models import Plant


class Recommendation(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="recommendations"
    )
    plant = models.ForeignKey(Plant, on_delete=models.CASCADE)
    score = models.FloatField()
    reason = models.TextField()
    env_hash = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["-score"]

    def __str__(self):
        return f"{self.plant.common_name} for {self.project.name} ({self.score})"
