from django.urls import path

from . import views

app_name = "mobile"

urlpatterns = [
    path("api/start/", views.start, name="start"),
    path("api/settle/", views.settle, name="settle"),
    path("api/screen/<str:name>/", views.screen, name="screen"),
    path("api/pin/", views.set_pin, name="set_pin"),
    path("api/pin/open/", views.open_with_pin, name="open_with_pin"),
    path("api/pin/forget/", views.forget_pin, name="forget_pin"),
    path("api/ahead/", views.read_ahead, name="read_ahead"),
    path("api/<path:path>", views.unknown),
    path("worker", views.worker, name="worker"),
    path("manifest.json", views.manifest, name="manifest"),
    path("", views.shell, name="shell"),
    path("<path:path>", views.shell),
]
