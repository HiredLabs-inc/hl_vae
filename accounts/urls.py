from django.urls import include, path

from . import views

app_name = 'accounts'
urlpatterns = [
    path("", include("django.contrib.auth.urls")),
    path("signup/", views.signup, name='signup'),
    path("profile/view/", views.profile_view, name='profile_view'),
]
