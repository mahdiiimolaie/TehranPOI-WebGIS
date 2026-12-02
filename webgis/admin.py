from django.contrib import admin

from .models import TehranDistrict


@admin.register(TehranDistrict)
class TehranDistrictAdmin(admin.ModelAdmin):
    list_display = ("number", "name", "is_enabled")
    list_filter = ("is_enabled",)
    search_fields = ("name",)
    ordering = ("number",)
