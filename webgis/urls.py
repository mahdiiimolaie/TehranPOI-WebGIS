from django.urls import path
from . import views

app_name = "webgis"

urlpatterns = [
    path("map/", views.map_view, name="map"),
    path("api/places/", views.places_geojson, name="places_geojson"),
    path("api/places/nearby/", views.nearby_places, name="nearby_places"),
    path("api/places/<int:pk>/", views.place_detail_json, name="place_detail_json"),
    path("api/districts/statistics/", views.district_statistics_geojson, name="district_statistics"),
    path("api/statistics/", views.statistics_geojson, name="statistics_geojson"),
    path("api/districts/boundaries/", views.district_boundaries_wfs, name="district_boundaries"),
]
