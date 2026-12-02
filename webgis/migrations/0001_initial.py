from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="TehranDistrict",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("number", models.PositiveSmallIntegerField(unique=True, verbose_name="شماره منطقه")),
                ("name", models.CharField(max_length=100, verbose_name="نام منطقه")),
                ("is_enabled", models.BooleanField(default=True, verbose_name="فعال")),
            ],
            options={
                "verbose_name": "منطقه تهران",
                "verbose_name_plural": "مناطق تهران",
                "ordering": ["number"],
            },
        ),
        migrations.RunSQL(
            sql="""
            ALTER TABLE webgis_tehrandistrict
            ADD COLUMN IF NOT EXISTS geom geometry(MultiPolygon, 4326);

            CREATE INDEX IF NOT EXISTS webgis_tehrandistrict_geom_gix
            ON webgis_tehrandistrict USING GIST (geom);
            """,
            reverse_sql="""
            DROP INDEX IF EXISTS webgis_tehrandistrict_geom_gix;
            ALTER TABLE webgis_tehrandistrict DROP COLUMN IF EXISTS geom;
            """,
        ),
    ]
