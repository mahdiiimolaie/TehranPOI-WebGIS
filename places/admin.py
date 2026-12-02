from django.contrib import admin

from .models import Comment, Place, Rating


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "status", "is_enabled", "updated_time")
    list_filter = ("category", "status", "is_enabled")
    search_fields = ("title", "address", "description")
    readonly_fields = ("created_time", "updated_time")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("name", "place", "is_enabled", "created_at")
    list_filter = ("is_enabled",)
    search_fields = ("name", "text", "place__title")


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ("place", "user", "score", "updated_at")
    list_filter = ("score",)
    search_fields = ("place__title", "user__username")
    readonly_fields = ("created_at", "updated_at")
