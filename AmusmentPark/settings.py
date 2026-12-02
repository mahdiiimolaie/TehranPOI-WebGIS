"""
Django settings for Sepehran WebGIS.
This project is based on the previous AmusementPark project, with standard GIS
features added around PostgreSQL/PostGIS + GeoServer without requiring GeoDjango/GDAL.
"""

from pathlib import Path
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

CSRF_TRUSTED_ORIGINS = [
    "https://localhost",
    "https://127.0.0.1"
]


SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "users",
    "places.apps.PlacesConfig",
    "webgis.apps.WebgisConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "AmusmentPark.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.media",
                "AmusmentPark.context_processors.session_user",
            ],
        },
    },
]

WSGI_APPLICATION = "AmusmentPark.wsgi.application"
ASGI_APPLICATION = "AmusmentPark.asgi.application"

# PostgreSQL/PostGIS database. The model stores latitude/longitude fields, and
# a PostGIS geometry column is created by migration for GeoServer publishing.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "sepehran_db"),
        "USER": os.environ.get("POSTGRES_USER", "postgres"),
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STATICFILES_DIRS = []
if (BASE_DIR / "static").exists():
    STATICFILES_DIRS.append(BASE_DIR / "static")

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# GeoServer endpoints. Interactive place geometry is requested from WFS through
# a Django proxy; Django then enriches the features with permissions and ratings.
GEOSERVER_WMS_URL = os.environ.get("GEOSERVER_WMS_URL", "")
GEOSERVER_LAYER = os.environ.get("GEOSERVER_LAYER", "")

# WFS source for interactive place points. Publish the PostGIS table
# places_place from the existing sepehran_postgis store with this layer name.
GEOSERVER_PLACE_WFS_URL = os.environ.get(
    "GEOSERVER_PLACE_WFS_URL",
    "http://127.0.0.1:8080/geoserver/sepehran/ows",
)
GEOSERVER_PLACE_WFS_LAYER = os.environ.get(
    "GEOSERVER_PLACE_WFS_LAYER",
    "sepehran:places_place",
)
# Keep the UI usable before the layer is published. Set to False in production
# when you want a missing GeoServer layer to be treated as a hard error.
GEOSERVER_PLACE_WFS_FALLBACK = os.environ.get(
    "GEOSERVER_PLACE_WFS_FALLBACK",
    "True",
) == "False"

# Recommended tiled choropleth layer for Tehran districts. When configured, the
# admin map loads this layer through GeoWebCache WMS tiles. If left blank, the
# application automatically falls back to client-side GeoJSON choropleth styling.
GEOSERVER_DISTRICT_WMS_URL = os.environ.get(
    "GEOSERVER_DISTRICT_WMS_URL",
    "http://127.0.0.1:8080/geoserver/sepehran/wms",
)

GEOSERVER_DISTRICT_LAYER = os.environ.get(
    "GEOSERVER_DISTRICT_LAYER",
    "sepehran:tehran_district_density",
)


# GeoServer WFS source for Tehran district polygons and statistics.
GEOSERVER_DISTRICT_WFS_URL = os.environ.get(
    "GEOSERVER_DISTRICT_WFS_URL",
    "http://127.0.0.1:8080/geoserver/sepehran/ows",
)

GEOSERVER_DISTRICT_WFS_LAYER = os.environ.get(
    "GEOSERVER_DISTRICT_WFS_LAYER",
    "sepehran:tehran_district_density",
)

# WFS layer for Tehran district boundaries
GEOSERVER_DISTRICT_BOUNDARY_WFS_URL = os.environ.get(
    "GEOSERVER_DISTRICT_BOUNDARY_WFS_URL",
    "http://127.0.0.1:8080/geoserver/sepehran/ows",
)

GEOSERVER_DISTRICT_BOUNDARY_WFS_LAYER = os.environ.get(
    "GEOSERVER_DISTRICT_BOUNDARY_WFS_LAYER",
    "sepehran:tehran_districts",
)

GEOSERVER_REQUEST_TIMEOUT = int(
    os.environ.get("GEOSERVER_REQUEST_TIMEOUT", "15")
)

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True