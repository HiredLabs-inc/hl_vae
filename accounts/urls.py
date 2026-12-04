"""VAE's own account pages (DES-012). Login, logout, password reset and login
by code are allauth's, included at /accounts/ in hl_vae/urls.py."""

from django.urls import path

from . import signup, views

app_name = "accounts"
urlpatterns = [
    path("sign-up/", signup.signup_view, name="signup"),
    path("sign-up/sent/", signup.signup_sent_view, name="signup_sent"),
    path(
        "sign-up/change-email/",
        signup.signup_change_email_view,
        name="signup_change_email",
    ),
    path(
        "sign-up/complete/<str:token>/",
        signup.signup_complete_view,
        name="signup_complete",
    ),
    path("profile/view/", views.profile_view, name="profile_view"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path(
        "profile/banner/dismiss/",
        views.dismiss_profile_banner,
        name="dismiss_profile_banner",
    ),
]
