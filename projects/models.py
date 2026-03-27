from django.contrib.gis.db import models


class Project(models.Model):
    user_id = models.CharField(max_length=255)
    name = models.CharField(max_length=255)
    polygon = models.PolygonField(null=True, blank=True, srid=4326)
    area_m2 = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
