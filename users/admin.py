from django.contrib import admin
from django.contrib.auth.hashers import identify_hasher
from .models import User


def _is_hashed(value):
    try:
        identify_hasher(value)
        return True
    except ValueError:
        return False


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("username", "first_name", "last_name", "email", "phone", "role", "is_active")
    list_filter = ("role", "is_active")
    search_fields = ("username", "first_name", "last_name", "email", "phone")

    def save_model(self, request, obj, form, change):
        if obj.password and not _is_hashed(obj.password):
            obj.set_password(obj.password)
        super().save_model(request, obj, form, change)
