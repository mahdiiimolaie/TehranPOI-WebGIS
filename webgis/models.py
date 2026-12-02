from django.db import models


class TehranDistrict(models.Model):
    """Scalar metadata for Tehran municipal districts.

    The PostGIS geometry column is created by migration as geom(MultiPolygon, 4326).
    It is intentionally kept outside the Django model fields so this project can use
    ordinary psycopg/PostgreSQL without requiring GeoDjango, GDAL or GEOS on Windows.
    """

    number = models.PositiveSmallIntegerField("شماره منطقه", unique=True)
    name = models.CharField("نام منطقه", max_length=100)
    is_enabled = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "منطقه تهران"
        verbose_name_plural = "مناطق تهران"
        ordering = ["number"]

    def __str__(self):
        return self.name or f"منطقه {self.number}"
