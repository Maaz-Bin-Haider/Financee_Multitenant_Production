from django.urls import path

from . import views

app_name = "daily_closing"

urlpatterns = [
    path("", views.page, name="page"),
    path("api/day/", views.day, name="day"),
    path("api/days/", views.days, name="days"),
    path("api/close/", views.close, name="close"),
]
