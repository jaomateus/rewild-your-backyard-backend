from django.contrib.gis.db import models


class Guild(models.Model):
    """
    A permaculture plant guild — a group of plants that thrive together
    under specific microclimate and zone conditions.
    """
    name = models.CharField(max_length=255, unique=True)
    conditions = models.JSONField(
        help_text=(
            'Matching conditions, e.g. {"microclimate": "warm_sheltered", "zone": [1, 2]}'
        ),
    )
    plants = models.ManyToManyField("plants.Plant", related_name="guilds", blank=True)
    priority = models.IntegerField(
        default=0,
        help_text="Higher priority guilds are evaluated first during matching.",
    )

    class Meta:
        ordering = ["-priority", "name"]

    def __str__(self):
        return self.name


class GridCell(models.Model):
    """
    A single grid cell within a project's polygon.

    Cells are generated once when analysis is triggered and stored
    so that simulation results can reference them by FK.
    """
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="grid_cells",
    )
    polygon = models.PolygonField(srid=4326)
    row = models.PositiveIntegerField()
    col = models.PositiveIntegerField()
    zone = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Permaculture zone (1–5) based on distance from house.",
    )

    class Meta:
        unique_together = ("project", "row", "col")
        indexes = [
            models.Index(fields=["project"]),
        ]

    def __str__(self):
        return f"Cell({self.row},{self.col}) of Project {self.project_id}"
