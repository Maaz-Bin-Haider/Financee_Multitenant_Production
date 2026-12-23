from django.urls import path

from . import views

app_name = "mobile"

urlpatterns = [
    path("api/start/", views.start, name="start"),
    path("api/<path:path>", views.unknown),
    path("manifest.json", views.manifest, name="manifest"),
    path("", views.shell, name="shell"),
    path("<path:path>", views.shell),
]
