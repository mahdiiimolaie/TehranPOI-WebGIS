import json
import math
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

from django.conf import settings
from django.db import connection
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from places.models import Place
from .models import TehranDistrict
from .services import place_ids_in_district


def _is_admin(request):
    return (request.session.get("role") or "").upper() == "ADMIN"


def _visible_places(request):
    qs = Place.objects.all() if _is_admin(request) else Place.objects.filter(is_enabled=True)
    return qs.exclude(latitude__isnull=True).exclude(longitude__isnull=True)


def _valid_coordinate(lat, lng):
    return -90 <= lat <= 90 and -180 <= lng <= 180


def _fetch_wfs_feature_collection(wfs_url, layer_name, count=5000):
    """Read a GeoJSON FeatureCollection from GeoServer WFS 2.0."""
    if not wfs_url or not layer_name:
        raise RuntimeError("تنظیمات WFS کامل نیست.")

    query = urllib.parse.urlencode(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": layer_name,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": str(count),
        }
    )
    separator = "&" if "?" in wfs_url else "?"
    request_url = f"{wfs_url}{separator}{query}"
    geoserver_request = urllib.request.Request(
        request_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Sepehran-WebGIS/2.0",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(
            geoserver_request,
            timeout=getattr(settings, "GEOSERVER_REQUEST_TIMEOUT", 15),
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GeoServer درخواست WFS را نپذیرفت (HTTP {exc.code}).") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"ارتباط با GeoServer برقرار نشد: {exc.reason}") from exc
    except (TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("پاسخ WFS معتبر نیست یا زمان درخواست تمام شد.") from exc

    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise RuntimeError("خروجی GeoServer از نوع FeatureCollection نیست.")
    if not isinstance(payload.get("features"), list):
        raise RuntimeError("لیست Featureهای WFS معتبر نیست.")
    return payload


def _feature_primary_key(feature):
    properties = feature.get("properties") or {}
    for field_name in ("id", "pk", "place_id"):
        value = properties.get(field_name)
        try:
            if value is not None:
                return int(value)
        except (TypeError, ValueError):
            pass

    feature_id = str(feature.get("id") or "")
    if "." in feature_id:
        feature_id = feature_id.rsplit(".", 1)[-1]
    try:
        return int(feature_id)
    except (TypeError, ValueError):
        return None


def _serialize_place_feature(place, geometry=None, wfs_feature_id=""):
    if not geometry:
        geometry = {
            "type": "Point",
            "coordinates": [float(place.longitude), float(place.latitude)],
        }

    return {
        "type": "Feature",
        "id": wfs_feature_id or f"places_place.{place.id}",
        "geometry": geometry,
        "properties": {
            "id": place.id,
            "title": place.title,
            "category": place.category,
            "category_display": place.get_category_display(),
            "status": place.status,
            "status_display": place.get_status_display(),
            "address": place.address,
            "price": place.price,
            "is_enabled": place.is_enabled,
            "rating_avg": round(float(place.rating_avg), 1) if place.rating_avg is not None else None,
            "rating_count": place.rating_count,
            "detail_url": reverse("places:detail", args=[place.id]),
            "edit_url": reverse("places:edit", args=[place.id]) if getattr(place, "_request_is_admin", False) else "",
            "route_url": f"{reverse('webgis:map')}?place={place.id}",
            "image_url": place.image.url if place.image else "",
            "wfs_feature_id": wfs_feature_id,
        },
    }


def map_view(request):
    districts = TehranDistrict.objects.filter(is_enabled=True).order_by("number") if _is_admin(request) else []
    context = {
        "categories": Place.CATEGORY_CHOICES,
        "districts": districts,
        "geoserver_wms_url": getattr(settings, "GEOSERVER_WMS_URL", ""),
        "geoserver_layer": getattr(settings, "GEOSERVER_LAYER", ""),
        "district_wms_url": getattr(settings, "GEOSERVER_DISTRICT_WMS_URL", ""),
        "district_wms_layer": getattr(settings, "GEOSERVER_DISTRICT_LAYER", ""),
        "initial_place_id": (request.GET.get("place") or "").strip(),
        "route_to_id": (request.GET.get("route_to") or "").strip(),
    }
    return render(request, "webgis/map.html", context)


def places_geojson(request):
    """
    Return place points whose geometry is read from GeoServer WFS.

    Django remains responsible for permissions, filters, links and calculated
    rating fields.  GeoServer and Django read the same PostGIS table, so every
    create/update/delete made in the management forms is immediately visible
    in the WFS output without duplicating data.
    """
    qs = _visible_places(request)
    q = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    district = (request.GET.get("district") or "").strip()
    rating = (request.GET.get("rating") or "").strip()
    place_id = (request.GET.get("place") or "").strip()

    if place_id:
        try:
            qs = qs.filter(pk=int(place_id))
        except ValueError:
            qs = qs.none()
    else:
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(address__icontains=q)
                | Q(description__icontains=q)
            )
        if category:
            qs = qs.filter(category=category)
        if district and _is_admin(request):
            qs = qs.filter(id__in=place_ids_in_district(district))

    qs = qs.annotate(
        rating_avg=Avg("ratings__score"),
        rating_count=Count("ratings", distinct=True),
    )

    if rating:
        try:
            qs = qs.filter(rating_avg__gte=float(rating))
        except ValueError:
            qs = qs.none()

    places = list(qs.order_by("title"))
    is_admin = _is_admin(request)
    for place in places:
        place._request_is_admin = is_admin

    wfs_url = getattr(settings, "GEOSERVER_PLACE_WFS_URL", "").strip()
    wfs_layer = getattr(settings, "GEOSERVER_PLACE_WFS_LAYER", "").strip()
    fallback_enabled = getattr(settings, "GEOSERVER_PLACE_WFS_FALLBACK", True)

    features = []
    source = "GeoServer WFS"
    warning = ""

    try:
        wfs_payload = _fetch_wfs_feature_collection(wfs_url, wfs_layer)
        wfs_features = {}
        for feature in wfs_payload.get("features", []):
            pk = _feature_primary_key(feature)
            geometry = feature.get("geometry")
            if pk is None or not isinstance(geometry, dict):
                continue
            wfs_features[pk] = feature

        missing_geometry = 0
        for place in places:
            wfs_feature = wfs_features.get(place.id)
            if wfs_feature:
                features.append(
                    _serialize_place_feature(
                        place,
                        geometry=wfs_feature.get("geometry"),
                        wfs_feature_id=str(wfs_feature.get("id") or ""),
                    )
                )
            else:
                missing_geometry += 1
                features.append(_serialize_place_feature(place))

        if missing_geometry:
            source = "GeoServer WFS + PostGIS fallback"
            warning = f"هندسه {missing_geometry} مکان در پاسخ WFS نبود و از PostGIS تکمیل شد."
    except RuntimeError as exc:
        if not fallback_enabled:
            return JsonResponse(
                {"error": str(exc), "type": "FeatureCollection", "features": []},
                status=502,
                json_dumps_params={"ensure_ascii": False},
            )
        source = "PostGIS fallback"
        warning = str(exc)
        features = [_serialize_place_feature(place) for place in places]

    response = JsonResponse(
        {
            "type": "FeatureCollection",
            "features": features,
            "source": source,
            "warning": warning,
        },
        json_dumps_params={"ensure_ascii": False},
    )
    response["X-Place-Source"] = source
    return response


def place_detail_json(request, pk):
    place = get_object_or_404(_visible_places(request), pk=pk)
    aggregate = place.ratings.aggregate(avg=Avg("score"), count=Count("id"))
    return JsonResponse(
        {
            "id": place.id,
            "title": place.title,
            "category": place.get_category_display(),
            "status": place.get_status_display(),
            "address": place.address,
            "description": place.description,
            "latitude": place.latitude,
            "longitude": place.longitude,
            "rating_avg": round(float(aggregate["avg"]), 1) if aggregate["avg"] is not None else None,
            "rating_count": aggregate["count"] or 0,
            "detail_url": reverse("places:detail", args=[place.id]),
        },
        json_dumps_params={"ensure_ascii": False},
    )


def nearby_places(request):
    """Return the three nearest enabled places using PostGIS geography distance."""
    try:
        lat = float(request.GET.get("lat", ""))
        lng = float(request.GET.get("lng", ""))
    except (TypeError, ValueError):
        return JsonResponse({"results": [], "error": "مختصات نامعتبر است."}, status=400)

    if not _valid_coordinate(lat, lng):
        return JsonResponse({"results": [], "error": "مختصات نامعتبر است."}, status=400)

    sql = """
        SELECT
            p.id,
            p.title,
            p.category,
            p.address,
            p.latitude,
            p.longitude,
            p.image,
            ST_Distance(
                p.geom::geography,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
            ) AS distance_m,
            AVG(r.score)::float AS rating_avg,
            COUNT(r.id)::integer AS rating_count
        FROM places_place AS p
        LEFT JOIN places_rating AS r ON r.place_id = p.id
        WHERE p.is_enabled = TRUE AND p.geom IS NOT NULL
        GROUP BY p.id
        ORDER BY distance_m ASC
        LIMIT 3
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [lng, lat])
        columns = [col[0] for col in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

    category_labels = dict(Place.CATEGORY_CHOICES)
    results = []
    for row in rows:
        image_url = ""
        if row["image"]:
            image_url = f"{settings.MEDIA_URL}{row['image']}"
        results.append(
            {
                "id": row["id"],
                "title": row["title"],
                "category": category_labels.get(row["category"], row["category"]),
                "address": row["address"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "distance_m": round(float(row["distance_m"]), 1),
                "distance_km": round(float(row["distance_m"]) / 1000, 2),
                "rating_avg": round(float(row["rating_avg"]), 1) if row["rating_avg"] is not None else None,
                "rating_count": row["rating_count"] or 0,
                "image_url": image_url,
                "detail_url": reverse("places:detail", args=[row["id"]]),
                "route_url": f"{reverse('webgis:map')}?route_to={row['id']}",
            }
        )

    return JsonResponse({"results": results}, json_dumps_params={"ensure_ascii": False})

def district_statistics_geojson(request):
    """
    دریافت مناطق تهران و آمار آن‌ها از GeoServer از طریق WFS.

    مرورگر فقط به Django درخواست می‌فرستد و Django درخواست WFS را
    به GeoServer ارسال می‌کند. به این ترتیب CORS و دسترسی مستقیم
    مرورگر به GeoServer مسئله‌ساز نمی‌شود.
    """
    if not _is_admin(request):
        return JsonResponse(
            {"error": "دسترسی غیرمجاز"},
            status=403,
            json_dumps_params={"ensure_ascii": False},
        )

    wfs_url = getattr(
        settings,
        "GEOSERVER_DISTRICT_WFS_URL",
        "",
    ).strip()

    wfs_layer = getattr(
        settings,
        "GEOSERVER_DISTRICT_WFS_LAYER",
        "",
    ).strip()

    timeout = getattr(
        settings,
        "GEOSERVER_REQUEST_TIMEOUT",
        15,
    )

    if not wfs_url or not wfs_layer:
        return JsonResponse(
            {
                "error": (
                    "تنظیمات WFS مناطق در پروژه تعریف نشده است. "
                    "GEOSERVER_DISTRICT_WFS_URL و "
                    "GEOSERVER_DISTRICT_WFS_LAYER را بررسی کنید."
                )
            },
            status=503,
            json_dumps_params={"ensure_ascii": False},
        )

    query = urllib.parse.urlencode(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": wfs_layer,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": "50",
        }
    )

    separator = "&" if "?" in wfs_url else "?"
    request_url = f"{wfs_url}{separator}{query}"

    wfs_request = urllib.request.Request(
        request_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Sepehran-WebGIS/1.0",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(
            wfs_request,
            timeout=timeout,
        ) as response:
            raw_payload = response.read().decode("utf-8")

        payload = json.loads(raw_payload)

    except urllib.error.HTTPError as exc:
        try:
            geoserver_message = exc.read().decode(
                "utf-8",
                errors="replace",
            )
        except Exception:
            geoserver_message = ""

        return JsonResponse(
            {
                "error": "GeoServer درخواست WFS را نپذیرفت.",
                "status": exc.code,
                "details": geoserver_message[:500],
            },
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    except urllib.error.URLError as exc:
        return JsonResponse(
            {
                "error": "ارتباط با GeoServer برقرار نشد.",
                "details": str(exc.reason),
            },
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    except TimeoutError:
        return JsonResponse(
            {"error": "زمان پاسخ‌گویی GeoServer تمام شد."},
            status=504,
            json_dumps_params={"ensure_ascii": False},
        )

    except json.JSONDecodeError:
        return JsonResponse(
            {"error": "خروجی WFS از نوع JSON معتبر نیست."},
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    if not isinstance(payload, dict):
        return JsonResponse(
            {"error": "ساختار خروجی WFS نامعتبر است."},
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    if payload.get("type") != "FeatureCollection":
        return JsonResponse(
            {
                "error": "GeoServer یک FeatureCollection برنگرداند.",
                "response": payload,
            },
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    features = payload.get("features")

    if not isinstance(features, list):
        return JsonResponse(
            {"error": "لیست Featureهای WFS معتبر نیست."},
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    # نرمال‌سازی مقادیر آماری؛ تا در صورت null بودن، کد Leaflet خراب نشود.
    numeric_fields = (
        "number",
        "place_count",
        "parks",
        "amusements",
        "recreational",
        "forests",
        "others",
    )

    valid_features = []

    for feature in features:
        if not isinstance(feature, dict):
            continue

        geometry = feature.get("geometry")
        properties = feature.get("properties")

        if not geometry or not isinstance(properties, dict):
            continue

        for field_name in numeric_fields:
            try:
                properties[field_name] = int(
                    properties.get(field_name) or 0
                )
            except (TypeError, ValueError):
                properties[field_name] = 0

        valid_features.append(feature)

    result = {
        "type": "FeatureCollection",
        "features": valid_features,
        "source": "GeoServer WFS",
    }

    django_response = JsonResponse(
        result,
        json_dumps_params={"ensure_ascii": False},
    )

    # برای تشخیص اینکه داده واقعاً از WFS آمده است.
    django_response["X-District-Source"] = "GeoServer-WFS"

    return django_response


def statistics_geojson(request):
    """Aggregate point data into a lightweight geographic grid."""
    try:
        cell_size = float(request.GET.get("cell_size", "0.03"))
    except ValueError:
        cell_size = 0.03
    cell_size = min(max(cell_size, 0.005), 0.2)

    bins = defaultdict(list)
    for place in _visible_places(request).only("latitude", "longitude"):
        lat = float(place.latitude)
        lon = float(place.longitude)
        key = (math.floor(lat / cell_size), math.floor(lon / cell_size))
        bins[key].append((lon, lat))

    features = []
    for (row, col), coords in bins.items():
        lon = sum(item[0] for item in coords) / len(coords)
        lat = sum(item[1] for item in coords) / len(coords)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "grid_row": row,
                    "grid_col": col,
                    "total": len(coords),
                    "cell_size": cell_size,
                },
            }
        )

    return JsonResponse(
        {"type": "FeatureCollection", "features": features},
        json_dumps_params={"ensure_ascii": False},
    )


def district_boundaries_wfs(request):
    """
    دریافت مرز مناطق تهران از GeoServer با WFS
    و تحویل آن به سایت به‌صورت GeoJSON.
    """

    wfs_url = getattr(
        settings,
        "GEOSERVER_DISTRICT_BOUNDARY_WFS_URL",
        "",
    ).strip()

    wfs_layer = getattr(
        settings,
        "GEOSERVER_DISTRICT_BOUNDARY_WFS_LAYER",
        "",
    ).strip()

    if not wfs_url or not wfs_layer:
        return JsonResponse(
            {"error": "تنظیمات WFS مرز مناطق تعریف نشده است."},
            status=503,
            json_dumps_params={"ensure_ascii": False},
        )

    query_string = urllib.parse.urlencode(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": wfs_layer,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": "50",
        }
    )

    separator = "&" if "?" in wfs_url else "?"
    request_url = f"{wfs_url}{separator}{query_string}"

    geoserver_request = urllib.request.Request(
        request_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Sepehran-WebGIS/1.0",
        },
    )

    try:
        with urllib.request.urlopen(
            geoserver_request,
            timeout=15,
        ) as response:
            raw_data = response.read().decode("utf-8")

        payload = json.loads(raw_data)

    except urllib.error.HTTPError as exc:
        return JsonResponse(
            {
                "error": "GeoServer درخواست WFS را نپذیرفت.",
                "status": exc.code,
            },
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    except urllib.error.URLError as exc:
        return JsonResponse(
            {
                "error": "ارتباط با GeoServer برقرار نشد.",
                "details": str(exc.reason),
            },
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    except (TimeoutError, json.JSONDecodeError):
        return JsonResponse(
            {"error": "پاسخ WFS معتبر نیست یا زمان درخواست تمام شد."},
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    if payload.get("type") != "FeatureCollection":
        return JsonResponse(
            {"error": "خروجی GeoServer از نوع FeatureCollection نیست."},
            status=502,
            json_dumps_params={"ensure_ascii": False},
        )

    response = JsonResponse(
        payload,
        json_dumps_params={"ensure_ascii": False},
    )

    response["X-GIS-Source"] = "GeoServer-WFS"

    return response