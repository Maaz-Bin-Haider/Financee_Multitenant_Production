from django.urls import path

from . import purchase, views

app_name = "stock_locations"

urlpatterns = [
    path("", views.page, name="page"),
    path("lookup/locations/", views.locations, name="locations"),
    path("lookup/bill/<str:screen>/<int:bill_id>/", purchase.bill, name="bill"),
    path("locations/save/", views.save_location, name="save_location"),
    path("opening-stock/<int:bill_id>/location/", purchase.opening_location, name="opening_location"),
]
