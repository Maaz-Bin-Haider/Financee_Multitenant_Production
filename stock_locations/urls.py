from django.urls import path

from . import purchase, reports, transfers, views

app_name = "stock_locations"

urlpatterns = [
    path("", views.page, name="page"),
    path("lookup/locations/", views.locations, name="locations"),
    path("lookup/bill/<str:screen>/<int:bill_id>/", purchase.bill, name="bill"),
    path("locations/save/", views.save_location, name="save_location"),
    path("lookup/transfers/", transfers.transfers, name="transfers"),
    path("lookup/transfer/<int:transfer_id>/", transfers.transfer, name="transfer"),
    path("lookup/serials/", transfers.check_serials, name="check_serials"),
    path("transfers/create/", transfers.create_transfer, name="create_transfer"),
    path("transfers/<int:transfer_id>/<str:step>/", transfers.transfer_step, name="transfer_step"),
    path("opening-stock/<int:bill_id>/location/", purchase.opening_location, name="opening_location"),
    path("reports/stock/", reports.stock, name="report_stock"),
    path("reports/serial/", reports.serial, name="report_serial"),
    path("reports/transfers/", reports.transfer_report, name="report_transfers"),
    path("lookup/sale-serials/<str:screen>/", reports.sale_serials, name="sale_serials"),
]
