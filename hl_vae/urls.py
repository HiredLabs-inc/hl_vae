"""
URL configuration for hl_vae project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
from django.views.generic import RedirectView
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from works import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls", namespace="accounts")),
    # One way in: allauth's own signup is closed; send it to ours (DES-012).
    path(
        "accounts/signup/",
        RedirectView.as_view(pattern_name="accounts:signup", query_string=True),
    ),
    path("accounts/", include("allauth.urls")),
    path("", views.home_view, name="home"),
    path("about/", views.about_view, name="about"),
    path("works/", views.works_view, name="works"),
    path("works/<int:pk>/file/", views.work_file_view, name="work_file"),
    path("submit_a_work/", views.submit_a_work_view, name="submit_a_work"),
    path(
        "submit_a_work/<int:pk>/submitted/",
        views.submit_a_work_done_view,
        name="submit_a_work_done",
    ),
    path("reviewer/", views.reviewer_view, name="reviewer"),
    path("in_review/<int:pk>/", views.in_review, name="in_review"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
