import csv
import json

from django.db.models import Avg, Count, Max, Min, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from users.decorators import admin_required, login_required
from users.models import User
from webgis.models import TehranDistrict
from webgis.services import district_statistics_rows, place_ids_in_district

from .models import Comment, Place, Rating


def _is_admin(request):
    return (request.session.get("role") or "").upper() == "ADMIN"


def _visible_places(request):
    return Place.objects.all() if _is_admin(request) else Place.objects.filter(is_enabled=True)


def _parse_float(value):
    try:
        if value in [None, ""]:
            return None
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _place_to_form_data(place):
    return {
        "title": place.title,
        "category": place.category,
        "status": place.status,
        "phone": place.phone,
        "address": place.address,
        "latitude": place.latitude,
        "longitude": place.longitude,
        "price": place.price,
        "description": place.description,
        "is_enabled": place.is_enabled,
    }


def _rating_summary(place, user_id=None):
    aggregate = place.ratings.aggregate(avg=Avg("score"), count=Count("id"))
    user_score = None
    if user_id:
        user_score = (
            place.ratings.filter(user_id=user_id).values_list("score", flat=True).first()
        )
    rating_avg = round(float(aggregate["avg"]), 1) if aggregate["avg"] is not None else None
    return {
        "rating_avg": rating_avg,
        "rating_percent": (rating_avg / 5 * 100) if rating_avg is not None else 0,
        "rating_count": aggregate["count"] or 0,
        "user_rating": user_score,
    }


def index(request):
    places = (
        Place.objects.filter(is_enabled=True)
        .annotate(rating_avg=Avg("ratings__score"), rating_count=Count("ratings", distinct=True))
        .order_by("-created_time")[:6]
    )
    last_comments = (
        Comment.objects.select_related("place")
        .filter(is_enabled=True, place__is_enabled=True)
        .order_by("-created_at")[:6]
    )
    context = {
        "places": places,
        "last_comments": last_comments,
        "total_places": Place.objects.filter(is_enabled=True).count(),
        "total_parks": Place.objects.filter(is_enabled=True, category="PARK").count(),
        "total_amusements": Place.objects.filter(is_enabled=True, category="AMUSEMENT").count(),
        "total_active": Place.objects.filter(is_enabled=True, status="ACTIVE").count(),
    }
    return render(request, "places/index.html", context)


def place_list(request):
    qs = _visible_places(request)
    q = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    rating = (request.GET.get("rating") or "").strip()
    
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(address__icontains=q)
            | Q(description__icontains=q)
        )
    if category:
        qs = qs.filter(category=category)

    qs = qs.annotate(
        rating_avg=Avg("ratings__score"),
        rating_count=Count("ratings", distinct=True),
    )
    if rating:
        qs = qs.filter(
            rating_avg__gte=float(rating)
        )
        
    context = {
        "places": qs.order_by("title"),
        "categories": Place.CATEGORY_CHOICES,
        "filters": {"q": q, "category": category, "rating": rating},
    }
    return render(request, "places/list.html", context)


def place_detail(request, pk):
    place = get_object_or_404(_visible_places(request), pk=pk)
    comments = place.comments.filter(is_enabled=True).order_by("-created_at")

    if request.method == "POST":
        if not request.session.get("user_id"):
            return redirect("login")

        name = request.session.get("username", "کاربر")
        text = request.POST.get("text", "").strip()
        errors = []
        if not text:
            errors.append("متن نظر الزامی است.")

        if not errors:
            Comment.objects.create(
                place=place,
                name=name,
                text=text,
                # Legacy field; independent star ratings are stored in Rating.
                rating=5,
                is_enabled=False,
            )
            return redirect("places:detail", pk=place.id)

        context = {"place": place, "comments": comments, "errors": errors}
        context.update(_rating_summary(place, request.session.get("user_id")))
        return render(request, "places/detail.html", context)

    context = {"place": place, "comments": comments}
    context.update(_rating_summary(place, request.session.get("user_id")))
    return render(request, "places/detail.html", context)


@login_required
@require_POST
def rate_place(request, pk):
    place = get_object_or_404(Place.objects.filter(is_enabled=True), pk=pk)
    user = get_object_or_404(User, pk=request.session.get("user_id"), is_active=True)

    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else request.POST
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = request.POST

    try:
        score = int(payload.get("score", 0))
    except (TypeError, ValueError):
        score = 0

    if not 1 <= score <= 5:
        return JsonResponse({"ok": False, "error": "امتیاز باید بین ۱ تا ۵ باشد."}, status=400)

    Rating.objects.update_or_create(
        place=place,
        user=user,
        defaults={"score": score},
    )
    summary = _rating_summary(place, user.id)
    return JsonResponse({"ok": True, **summary}, json_dumps_params={"ensure_ascii": False})


def _save_place_from_request(request, place=None):
    place = place or Place()

    title = request.POST.get("title", "").strip()
    category = request.POST.get("category", "PARK").strip()
    description = request.POST.get("description", "").strip()
    address = request.POST.get("address", "").strip()
    price = request.POST.get("price", "0").strip() or "0"
    phone = request.POST.get("phone", "").strip()
    latitude = _parse_float(request.POST.get("latitude"))
    longitude = _parse_float(request.POST.get("longitude"))
    status = request.POST.get("status", "ACTIVE").strip()
    is_enabled = request.POST.get("is_enabled") == "on"
    image = request.FILES.get("image")

    errors = []
    if not title:
        errors.append("نام مکان الزامی است.")
    if category not in dict(Place.CATEGORY_CHOICES):
        errors.append("دسته‌بندی نامعتبر است.")
    if status not in dict(Place.STATUS_CHOICES):
        errors.append("وضعیت نامعتبر است.")
    if latitude is None or longitude is None:
        errors.append("مختصات طول و عرض جغرافیایی باید وارد شود.")
    elif not (35.0 <= latitude <= 36.2 and 50.5 <= longitude <= 52.2):
        errors.append("مختصات واردشده خارج از محدوده تقریبی تهران است.")

    try:
        price_int = int(price)
        if price_int < 0:
            raise ValueError
    except ValueError:
        errors.append("هزینه/بلیت باید عدد نامنفی باشد.")
        price_int = 0

    if errors:
        return place, errors

    place.title = title
    place.category = category
    place.description = description
    place.address = address
    place.price = price_int
    place.phone = phone
    place.latitude = latitude
    place.longitude = longitude
    place.status = status
    place.is_enabled = is_enabled
    if image:
        place.image = image
    place.save()
    return place, []


@admin_required
def add_place(request):
    initial = {
        "latitude": request.GET.get("lat", ""),
        "longitude": request.GET.get("lng", ""),
        "is_enabled": True,
    }

    if request.method == "POST":
        place, errors = _save_place_from_request(request)
        if not errors:
            return redirect("places:detail", pk=place.id)
        return render(
            request,
            "places/form.html",
            {
                "errors": errors,
                "form": request.POST,
                "categories": Place.CATEGORY_CHOICES,
                "statuses": Place.STATUS_CHOICES,
                "mode": "create",
            },
        )

    return render(
        request,
        "places/form.html",
        {
            "form": initial,
            "categories": Place.CATEGORY_CHOICES,
            "statuses": Place.STATUS_CHOICES,
            "mode": "create",
        },
    )


@admin_required
def place_edit(request, pk):
    place = get_object_or_404(Place, pk=pk)
    comments = place.comments.all().order_by("-created_at")

    if request.method == "POST":
        place, errors = _save_place_from_request(request, place)
        if not errors:
            return redirect("places:edit", pk=place.id)
        return render(
            request,
            "places/form.html",
            {
                "place": place,
                "comments": comments,
                "errors": errors,
                "form": request.POST,
                "categories": Place.CATEGORY_CHOICES,
                "statuses": Place.STATUS_CHOICES,
                "mode": "edit",
            },
        )

    return render(
        request,
        "places/form.html",
        {
            "place": place,
            "comments": comments,
            "form": _place_to_form_data(place),
            "categories": Place.CATEGORY_CHOICES,
            "statuses": Place.STATUS_CHOICES,
            "mode": "edit",
        },
    )


@admin_required
def place_delete(request, pk):
    place = get_object_or_404(Place, pk=pk)
    if request.method == "POST":
        place.delete()
        return redirect("places:places")
    return render(request, "places/confirm_delete.html", {"place": place})


@admin_required
def comment_toggle(request, pk):
    comment = get_object_or_404(Comment, pk=pk)
    comment.is_enabled = not comment.is_enabled
    comment.save(update_fields=["is_enabled"])
    next_url = request.GET.get("next") or reverse("places:edit", args=[comment.place.id])
    return redirect(next_url)


@admin_required
def comment_delete(request, pk):
    comment = get_object_or_404(Comment, pk=pk)
    next_url = request.GET.get("next") or reverse("places:edit", args=[comment.place.id])
    comment.delete()
    return redirect(next_url)


@admin_required
def comments_manage(request):
    comments = Comment.objects.select_related("place").all().order_by("is_enabled", "-created_at")
    return render(request, "places/comments_manage.html", {"comments": comments})


def place_search(request):
    q = (request.GET.get("q") or "").strip()
    if not q or len(q) < 2:
        return JsonResponse({"results": []})

    qs = (
        _visible_places(request)
        .filter(
            Q(title__icontains=q)
            | Q(address__icontains=q)
            | Q(description__icontains=q)
        )
        .annotate(rating_avg=Avg("ratings__score"), rating_count=Count("ratings", distinct=True))
        .order_by("title")[:8]
    )
    results = [
        {
            "id": place.id,
            "title": place.title,
            "address": place.address,
            "category": place.get_category_display(),
            "rating_avg": round(float(place.rating_avg), 1) if place.rating_avg is not None else None,
            "rating_count": place.rating_count,
            "url": reverse("places:detail", args=[place.id]),
        }
        for place in qs
    ]
    return JsonResponse({"results": results}, json_dumps_params={"ensure_ascii": False})


@admin_required
def stats_view(request):
    selected_district = (request.GET.get("district") or "").strip()
    qs = Place.objects.all()
    if selected_district:
        ids = place_ids_in_district(selected_district)
        qs = qs.filter(id__in=ids)

    total_places = qs.count()
    enabled_places = qs.filter(is_enabled=True).count()
    disabled_places = qs.filter(is_enabled=False).count()
    total_comments = Comment.objects.filter(place__in=qs).count()
    total_ratings = Rating.objects.filter(place__in=qs).count()

    category_rows = qs.values("category").annotate(total=Count("id")).order_by("category")
    status_rows = qs.values("status").annotate(total=Count("id")).order_by("status")
    top_commented = qs.annotate(comments_count=Count("comments")).order_by("-comments_count", "title")[:5]
    latest_places = qs.order_by("-id")[:6]
    price_stats = qs.aggregate(
        avg_price=Avg("price"), min_price=Min("price"), max_price=Max("price")
    )

    category_labels = [
        dict(Place.CATEGORY_CHOICES).get(row["category"], row["category"])
        for row in category_rows
    ]
    category_counts = [row["total"] for row in category_rows]
    status_labels = [
        dict(Place.STATUS_CHOICES).get(row["status"], row["status"])
        for row in status_rows
    ]
    status_counts = [row["total"] for row in status_rows]

    districts = TehranDistrict.objects.filter(is_enabled=True).order_by("number")
    district_rows = district_statistics_rows() if districts.exists() else []

    context = {
        "total_places": total_places,
        "enabled_places": enabled_places,
        "disabled_places": disabled_places,
        "total_comments": total_comments,
        "total_ratings": total_ratings,
        "avg_price": int(price_stats["avg_price"] or 0),
        "min_price": int(price_stats["min_price"] or 0),
        "max_price": int(price_stats["max_price"] or 0),
        "top_commented": top_commented,
        "latest_places": latest_places,
        "category_labels": json.dumps(category_labels, ensure_ascii=False),
        "category_counts": json.dumps(category_counts),
        "status_labels": json.dumps(status_labels, ensure_ascii=False),
        "status_counts": json.dumps(status_counts),
        "districts": districts,
        "district_rows": district_rows,
        "district_labels": json.dumps([row["name"] for row in district_rows], ensure_ascii=False),
        "district_counts": json.dumps([row["total"] for row in district_rows]),
        "selected_district": selected_district,
    }
    return render(request, "places/stats.html", context)


@admin_required
def export_places_csv(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="sepehran_places.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    fields = [
        "id",
        "title",
        "category",
        "description",
        "address",
        "price",
        "phone",
        "latitude",
        "longitude",
        "status",
        "is_enabled",
        "created_time",
        "updated_time",
    ]
    writer.writerow(fields)
    for place in Place.objects.all().order_by("title"):
        writer.writerow([getattr(place, field) for field in fields])
    return response


@admin_required
def export_places_geojson(request):
    features = []
    qs = Place.objects.exclude(latitude__isnull=True).exclude(longitude__isnull=True)
    for place in qs:
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [place.longitude, place.latitude],
                },
                "properties": {
                    "id": place.id,
                    "title": place.title,
                    "category": place.category,
                    "description": place.description,
                    "address": place.address,
                    "price": place.price,
                    "phone": place.phone,
                    "status": place.status,
                    "is_enabled": place.is_enabled,
                },
            }
        )

    data = {"type": "FeatureCollection", "features": features}
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False})
    response["Content-Disposition"] = 'attachment; filename="sepehran_places.geojson"'
    return response
