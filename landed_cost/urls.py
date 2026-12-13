from django.urls import path

from . import views

app_name = "landed_cost"
urlpatterns = [
    path("<str:kind>/<int:entry_id>/", views.entry, name="entry"),
    path("<str:kind>/<int:entry_id>/lookup/bills/", views.find_bills, name="find_bills"),
    path("<str:kind>/<int:entry_id>/lookup/preview/", views.preview, name="preview"),
    path("<str:kind>/<int:entry_id>/lookup/serials/", views.check_serials, name="check_serials"),
]
