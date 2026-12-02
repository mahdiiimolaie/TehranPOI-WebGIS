from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Place",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=150, verbose_name="نام مکان")),
                ("category", models.CharField(choices=[("PARK", "پارک"), ("AMUSEMENT", "شهربازی"), ("RECREATIONAL", "مجموعه تفریحی"), ("FOREST", "بوستان جنگلی"), ("OTHER", "سایر")], default="PARK", max_length=30, verbose_name="دسته‌بندی")),
                ("description", models.TextField(blank=True, verbose_name="توضیحات")),
                ("address", models.CharField(blank=True, max_length=255, verbose_name="آدرس")),
                ("price", models.PositiveIntegerField(default=0, help_text="برای پارک‌های رایگان مقدار ۰ وارد شود.", verbose_name="هزینه/بلیت")),
                ("phone", models.CharField(blank=True, max_length=30, verbose_name="تلفن")),
                ("image", models.ImageField(blank=True, null=True, upload_to="places/", verbose_name="تصویر")),
                ("latitude", models.FloatField(blank=True, null=True, verbose_name="عرض جغرافیایی")),
                ("longitude", models.FloatField(blank=True, null=True, verbose_name="طول جغرافیایی")),
                ("status", models.CharField(choices=[("ACTIVE", "فعال"), ("TEMP_CLOSED", "موقتاً تعطیل"), ("UNDER_REPAIR", "در حال تعمیر"), ("UNKNOWN", "نامشخص")], default="ACTIVE", max_length=30, verbose_name="وضعیت")),
                ("is_enabled", models.BooleanField(default=True, verbose_name="نمایش در سایت")),
                ("created_time", models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت")),
                ("updated_time", models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")),
            ],
            options={
                "verbose_name": "مکان تفریحی",
                "verbose_name_plural": "پارک‌ها و اماکن تفریحی",
                "ordering": ["-created_time"],
            },
        ),
        migrations.CreateModel(
            name="Comment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, verbose_name="نام")),
                ("text", models.TextField(verbose_name="متن نظر")),
                ("rating", models.PositiveSmallIntegerField(default=5, verbose_name="امتیاز")),
                ("is_enabled", models.BooleanField(default=False, verbose_name="تأیید شده")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت")),
                ("place", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comments", to="places.place")),
            ],
            options={
                "verbose_name": "نظر",
                "verbose_name_plural": "نظرات",
                "ordering": ["-created_at"],
            },
        ),
        migrations.RunSQL(
            sql="""
            CREATE EXTENSION IF NOT EXISTS postgis;
            ALTER TABLE places_place
            ADD COLUMN IF NOT EXISTS geom geometry(Point,4326)
            GENERATED ALWAYS AS (
                CASE
                    WHEN longitude IS NOT NULL AND latitude IS NOT NULL
                    THEN ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)
                    ELSE NULL
                END
            ) STORED;
            CREATE INDEX IF NOT EXISTS places_place_geom_gix
            ON places_place USING GIST (geom);
            """,
            reverse_sql="""
            DROP INDEX IF EXISTS places_place_geom_gix;
            ALTER TABLE places_place DROP COLUMN IF EXISTS geom;
            """,
        ),
    ]
