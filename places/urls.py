from django.urls import path
from . import views

app_name = "places"

urlpatterns = [
    path("", views.index, name="index"),
    path("places/", views.place_list, name="places"),
    path("place/<int:pk>/", views.place_detail, name="detail"),
    path("place/<int:pk>/rate/", views.rate_place, name="rate"),
    path("search/", views.place_search, name="search"),
    path("manage/create/", views.add_place, name="create"),
    path("manage/<int:pk>/edit/", views.place_edit, name="edit"),
    path("manage/<int:pk>/delete/", views.place_delete, name="delete"),
    path("manage/comments/", views.comments_manage, name="comments_manage"),
    path("manage/comment/<int:pk>/toggle/", views.comment_toggle, name="comment_toggle"),
    path("manage/comment/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    path("manage/stats/", views.stats_view, name="stats"),
    path("manage/export/csv/", views.export_places_csv, name="export_places"),
    path("manage/export/geojson/", views.export_places_geojson, name="export_geojson"),
]
