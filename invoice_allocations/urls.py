from django.urls import path

from . import views

app_name = "invoice_allocations"
urlpatterns = [
    path("", views.outstanding, name="outstanding"),
    path("<str:kind>/<int:entry_id>/", views.entry, name="entry"),
]
