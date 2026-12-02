from django.urls import path

from .views import admin_signup_view, login_view, logout_view, profile_view, signup_view

urlpatterns = [
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("signup/", signup_view, name="signup"),
    path("profile/", profile_view, name="profile"),
    path("manage/signup-admin/", admin_signup_view, name="admin_signup"),
]
