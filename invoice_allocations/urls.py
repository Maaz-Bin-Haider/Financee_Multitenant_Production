from django.urls import path

from . import returning, views

app_name = "invoice_allocations"
urlpatterns = [
    path("", views.outstanding, name="outstanding"),
    path("return-preview/<str:kind>/", returning.release_preview, name="release_preview"),
    path("<str:kind>/<int:entry_id>/", views.entry, name="entry"),
]
