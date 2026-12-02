import re

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def quote_identifier_path(value):
    parts = value.split(".")
    if not parts or any(not IDENT_RE.match(part) for part in parts):
        raise CommandError(f"نام جدول/فیلد نامعتبر است: {value}")
    return ".".join(connection.ops.quote_name(part) for part in parts)


class Command(BaseCommand):
    help = (
        "Copy/normalize a Tehran district polygon layer from a PostGIS staging table "
        "into webgis_tehrandistrict without requiring GDAL in Django."
    )

    def add_arguments(self, parser):
        parser.add_argument("--source-table", required=True, help="مثال: public.tehran_districts_raw")
        parser.add_argument("--number-field", required=True, help="فیلد شماره منطقه")
        parser.add_argument("--name-field", default="", help="فیلد نام منطقه (اختیاری)")
        parser.add_argument("--geom-field", default="geom", help="فیلد هندسه")
        parser.add_argument(
            "--source-srid",
            type=int,
            default=0,
            help="فقط وقتی SRID هندسه خام صفر است مقدار بدهید، مثلاً 4326 یا 32639.",
        )

    def handle(self, *args, **options):
        table = quote_identifier_path(options["source_table"])
        number_field = quote_identifier_path(options["number_field"])
        geom_field = quote_identifier_path(options["geom_field"])
        name_field = quote_identifier_path(options["name_field"]) if options["name_field"] else None
        source_srid = options["source_srid"]

        raw_geom = geom_field
        if source_srid:
            raw_geom = f"CASE WHEN ST_SRID({geom_field}) = 0 THEN ST_SetSRID({geom_field}, {source_srid}) ELSE {geom_field} END"

        name_select = (
            f"MAX(NULLIF(TRIM({name_field}::text), '')) OVER (PARTITION BY ({number_field})::integer)"
            if name_field
            else "NULL::text"
        )

        sql = f"""
            WITH normalized AS (
                SELECT
                    ({number_field})::integer AS district_number,
                    {name_select} AS district_name,
                    ST_Multi(
                        ST_Transform(
                            ST_CollectionExtract(ST_MakeValid({raw_geom}), 3),
                            4326
                        )
                    ) AS geom_4326
                FROM {table}
                WHERE {geom_field} IS NOT NULL
                  AND ({number_field})::text ~ '^[0-9]+$'
            ), aggregated AS (
                SELECT
                    district_number,
                    MAX(district_name) AS district_name,
                    ST_Multi(ST_UnaryUnion(ST_Collect(geom_4326))) AS geom
                FROM normalized
                WHERE district_number BETWEEN 1 AND 22
                GROUP BY district_number
            )
            INSERT INTO webgis_tehrandistrict (number, name, is_enabled, geom)
            SELECT
                district_number,
                COALESCE(district_name, 'منطقه ' || district_number::text),
                TRUE,
                geom
            FROM aggregated
            ORDER BY district_number;
        """

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("TRUNCATE TABLE webgis_tehrandistrict RESTART IDENTITY CASCADE")
                cursor.execute(sql)
                cursor.execute(
                    "SELECT COUNT(*), COUNT(*) FILTER (WHERE geom IS NOT NULL) FROM webgis_tehrandistrict"
                )
                count, with_geom = cursor.fetchone()

        self.stdout.write(self.style.SUCCESS(f"{count} منطقه وارد شد؛ {with_geom} هندسه معتبر دارد."))
        if count != 22:
            self.stdout.write(
                self.style.WARNING(
                    "تعداد مناطق ۲۲ نیست. نام فیلد شماره منطقه یا داده خام را بررسی کنید."
                )
            )
