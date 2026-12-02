from django.db import models
from django.contrib.auth.hashers import check_password, make_password


class User(models.Model):
    ROLE_CHOICES = [
        ("ADMIN", "مدیر"),
        ("VISITOR", "کاربر عادی"),
    ]

    first_name = models.CharField("نام", max_length=50)
    last_name = models.CharField("نام خانوادگی", max_length=50)
    username = models.CharField("نام کاربری", max_length=50, unique=True)
    password = models.CharField("رمز عبور", max_length=128)
    email = models.EmailField("ایمیل", unique=True)
    phone = models.CharField("شماره تماس", max_length=20, blank=True)
    birth_date = models.DateField("تاریخ تولد", null=True, blank=True)
    role = models.CharField("نقش", max_length=10, choices=ROLE_CHOICES, default="VISITOR")
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "کاربر سامانه"
        verbose_name_plural = "کاربران سامانه"

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.username

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
