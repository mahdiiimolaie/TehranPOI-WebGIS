from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Place(models.Model):
    CATEGORY_CHOICES = [
        ("PARK", "پارک"),
        ("AMUSEMENT", "شهربازی"),
        ("RECREATIONAL", "مجموعه تفریحی"),
        ("FOREST", "بوستان جنگلی"),
        ("OTHER", "سایر"),
    ]

    STATUS_CHOICES = [
        ("ACTIVE", "فعال"),
        ("TEMP_CLOSED", "موقتاً تعطیل"),
        ("UNDER_REPAIR", "در حال تعمیر"),
        ("UNKNOWN", "نامشخص"),
    ]

    title = models.CharField("نام مکان", max_length=150)
    category = models.CharField(
        "دسته‌بندی", max_length=30, choices=CATEGORY_CHOICES, default="PARK"
    )
    description = models.TextField("توضیحات", blank=True)
    address = models.CharField("آدرس", max_length=255, blank=True)
    price = models.PositiveIntegerField(
        "هزینه/بلیت",
        default=0,
        help_text="برای پارک‌های رایگان مقدار ۰ وارد شود.",
    )
    phone = models.CharField("تلفن", max_length=30, blank=True)
    image = models.ImageField("تصویر", upload_to="places/", blank=True, null=True)
    latitude = models.FloatField("عرض جغرافیایی", null=True, blank=True)
    longitude = models.FloatField("طول جغرافیایی", null=True, blank=True)
    status = models.CharField(
        "وضعیت", max_length=30, choices=STATUS_CHOICES, default="ACTIVE"
    )
    is_enabled = models.BooleanField("نمایش در سایت", default=True)
    created_time = models.DateTimeField("زمان ثبت", auto_now_add=True)
    updated_time = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        verbose_name = "مکان تفریحی"
        verbose_name_plural = "پارک‌ها و اماکن تفریحی"
        ordering = ["-created_time"]

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    def __str__(self):
        return self.title


class Comment(models.Model):
    place = models.ForeignKey(
        Place, on_delete=models.CASCADE, related_name="comments"
    )
    name = models.CharField("نام", max_length=100)
    text = models.TextField("متن نظر")
    # Kept for backwards compatibility with the previous semester project.
    # The new independent star-rating system uses Rating below.
    rating = models.PositiveSmallIntegerField("امتیاز", default=5)
    is_enabled = models.BooleanField("تأیید شده", default=False)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "نظر"
        verbose_name_plural = "نظرات"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} - {self.place.title}"


class Rating(models.Model):
    place = models.ForeignKey(
        Place, on_delete=models.CASCADE, related_name="ratings"
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="place_ratings"
    )
    score = models.PositiveSmallIntegerField(
        "امتیاز",
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        verbose_name = "امتیاز مکان"
        verbose_name_plural = "امتیازهای مکان‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=["place", "user"], name="unique_place_rating_per_user"
            )
        ]
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.user.username} → {self.place.title}: {self.score}"
