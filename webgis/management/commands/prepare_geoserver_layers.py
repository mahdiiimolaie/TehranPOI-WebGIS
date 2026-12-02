from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Create/refresh the PostGIS view used by GeoServer for district density tiles."

    def handle(self, *args, **options):
        sql_path = Path(settings.BASE_DIR) / "geoserver" / "create_district_count_view.sql"
        sql = sql_path.read_text(encoding="utf-8")
        with connection.cursor() as cursor:
            cursor.execute(sql)
        self.stdout.write(
            self.style.SUCCESS(
                "View vw_tehran_district_place_counts آماده شد. آن را در GeoServer publish کنید."
            )
        )
