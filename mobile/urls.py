from django.urls import path

from . import views

app_name = "mobile"

urlpatterns = [
    path("api/start/", views.start, name="start"),
    path("api/settle/", views.settle, name="settle"),
    path("api/screen/<str:name>/", views.screen, name="screen"),
    path("api/<path:path>", views.unknown),
    path("manifest.json", views.manifest, name="manifest"),
    path("", views.shell, name="shell"),
    path("<path:path>", views.shell),
]
