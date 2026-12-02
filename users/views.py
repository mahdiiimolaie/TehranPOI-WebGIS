import re
from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .decorators import admin_required, login_required
from .models import User


USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_]+$")
PHONE_PATTERN = re.compile(r"^[0-9+\-\s]{8,20}$")


def _parse_birth_date(value, errors):
    value = (value or "").strip()
    if not value:
        return None

    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        errors.append("فرمت تاریخ تولد نامعتبر است.")
        return None

    if parsed > date.today():
        errors.append("تاریخ تولد نمی‌تواند مربوط به آینده باشد.")
        return None

    return parsed


def _validate_user_form(data, admin_mode=False):
    first_name = data.get("first_name", "").strip()
    last_name = data.get("last_name", "").strip()
    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    phone = data.get("phone", "").strip()
    password = data.get("password", "").strip()
    confirm_password = data.get("confirm_password", "").strip()

    errors = []
    if not all([first_name, last_name, username, email, password, confirm_password]):
        errors.append("لطفاً فیلدهای اجباری را کامل کنید.")
    if len(username) < 3 or not USERNAME_PATTERN.fullmatch(username):
        errors.append("نام کاربری باید حداقل ۳ کاراکتر و شامل حروف انگلیسی، عدد یا زیرخط باشد.")
    if User.objects.filter(username=username).exists():
        errors.append("این نام کاربری قبلاً ثبت شده است.")

    try:
        validate_email(email)
    except ValidationError:
        errors.append("ایمیل واردشده معتبر نیست.")

    if User.objects.filter(email__iexact=email).exists():
        errors.append("این ایمیل قبلاً ثبت شده است.")
    if phone and not PHONE_PATTERN.fullmatch(phone):
        errors.append("شماره تماس معتبر نیست.")
    if len(password) < 6:
        errors.append("رمز عبور باید حداقل ۶ کاراکتر باشد.")
    if password != confirm_password:
        errors.append("رمز عبور و تکرار آن مطابقت ندارند.")

    birth_date = _parse_birth_date(data.get("birth_date"), errors)

    cleaned = {
        "first_name": first_name,
        "last_name": last_name,
        "username": username,
        "email": email,
        "phone": phone,
        "password": password,
        "birth_date": birth_date,
        "role": "ADMIN" if admin_mode else "VISITOR",
    }
    return cleaned, errors


def login_view(request):
    if request.method == "GET":
        return render(request, "users/login.html", {"next": request.GET.get("next", "")})

    username = request.POST.get("username", "").strip()
    password = request.POST.get("password", "").strip()
    next_url = request.POST.get("next", "").strip()
    user = User.objects.filter(username=username, is_active=True).first()

    if not user or not user.check_password(password):
        return render(
            request,
            "users/login.html",
            {"error": "نام کاربری یا رمز عبور اشتباه است.", "next": next_url},
        )

    request.session["user_id"] = user.id
    request.session["role"] = user.role
    request.session["username"] = user.username
    request.session.set_expiry(60 * 60 * 2 if user.role == "VISITOR" else 60 * 45)
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect("places:index")


def logout_view(request):
    request.session.flush()
    return redirect("places:index")


def signup_view(request):
    if request.method == "POST":
        cleaned, errors = _validate_user_form(request.POST, admin_mode=False)
        if not errors:
            user = User(
                first_name=cleaned["first_name"],
                last_name=cleaned["last_name"],
                username=cleaned["username"],
                email=cleaned["email"],
                phone=cleaned["phone"],
                birth_date=cleaned["birth_date"],
                role="VISITOR",
            )
            user.set_password(cleaned["password"])
            user.save()
            request.session["user_id"] = user.id
            request.session["role"] = user.role
            request.session["username"] = user.username
            messages.success(request, "ثبت‌نام با موفقیت انجام شد.")
            return redirect("places:index")
        return render(request, "users/signup.html", {"errors": errors, "form_data": request.POST, "mode": "visitor"})
    return render(request, "users/signup.html", {"mode": "visitor"})


@login_required
def profile_view(request):
    """نمایش و ویرایش اطلاعات حساب کاربر واردشده."""
    user = get_object_or_404(User, pk=request.session.get("user_id"), is_active=True)

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        current_password = request.POST.get("current_password", "").strip()
        new_password = request.POST.get("new_password", "").strip()
        confirm_password = request.POST.get("confirm_password", "").strip()

        errors = []
        if not all([first_name, last_name, username, email]):
            errors.append("نام، نام خانوادگی، نام کاربری و ایمیل الزامی هستند.")
        if len(username) < 3 or not USERNAME_PATTERN.fullmatch(username):
            errors.append("نام کاربری باید حداقل ۳ کاراکتر و شامل حروف انگلیسی، عدد یا زیرخط باشد.")
        if User.objects.exclude(pk=user.pk).filter(username=username).exists():
            errors.append("این نام کاربری توسط کاربر دیگری استفاده شده است.")

        try:
            validate_email(email)
        except ValidationError:
            errors.append("ایمیل واردشده معتبر نیست.")

        if User.objects.exclude(pk=user.pk).filter(email__iexact=email).exists():
            errors.append("این ایمیل توسط کاربر دیگری استفاده شده است.")
        if phone and not PHONE_PATTERN.fullmatch(phone):
            errors.append("شماره تماس معتبر نیست.")

        birth_date = _parse_birth_date(request.POST.get("birth_date"), errors)

        password_requested = any([current_password, new_password, confirm_password])
        if password_requested:
            if not all([current_password, new_password, confirm_password]):
                errors.append("برای تغییر رمز، هر سه فیلد بخش رمز عبور را کامل کنید.")
            elif not user.check_password(current_password):
                errors.append("رمز عبور فعلی صحیح نیست.")
            elif len(new_password) < 6:
                errors.append("رمز عبور جدید باید حداقل ۶ کاراکتر باشد.")
            elif new_password != confirm_password:
                errors.append("رمز عبور جدید و تکرار آن مطابقت ندارند.")

        if errors:
            return render(
                request,
                "users/profile.html",
                {
                    "profile_user": user,
                    "errors": errors,
                    "form_data": request.POST,
                },
            )

        user.first_name = first_name
        user.last_name = last_name
        user.username = username
        user.email = email
        user.phone = phone
        user.birth_date = birth_date
        if password_requested:
            user.set_password(new_password)
        user.save()

        request.session["username"] = user.username
        request.session["role"] = user.role
        request.session.modified = True
        messages.success(request, "اطلاعات حساب کاربری با موفقیت به‌روزرسانی شد.")
        return redirect("profile")

    return render(request, "users/profile.html", {"profile_user": user})


@admin_required
def admin_signup_view(request):
    if request.method == "POST":
        cleaned, errors = _validate_user_form(request.POST, admin_mode=True)
        if not errors:
            user = User(
                first_name=cleaned["first_name"],
                last_name=cleaned["last_name"],
                username=cleaned["username"],
                email=cleaned["email"],
                phone=cleaned["phone"],
                birth_date=cleaned["birth_date"],
                role="ADMIN",
            )
            user.set_password(cleaned["password"])
            user.save()
            messages.success(request, "مدیر جدید با موفقیت ثبت شد.")
            return redirect("places:stats")
        return render(request, "users/signup.html", {"errors": errors, "form_data": request.POST, "mode": "admin"})
    return render(request, "users/signup.html", {"mode": "admin"})
