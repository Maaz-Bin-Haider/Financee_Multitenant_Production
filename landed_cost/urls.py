from django.urls import path

from . import purchase, reports, views

app_name = "landed_cost"

urlpatterns = [
    path("report/", reports.report, name="report"),
    path("lookup/report/", reports.report_data, name="report_data"),
    path("lookup/serial-cost/", reports.serial_cost, name="serial_cost"),
    path("lookup/bill-cost/<int:bill_id>/", reports.bill_cost, name="bill_cost"),
    path("lookup/bill-shipping/<int:bill_id>/", purchase.saved_shipping, name="bill_shipping"),
    path("<str:kind>/<int:entry_id>/", views.entry, name="entry"),
    path("<str:kind>/<int:entry_id>/lookup/bills/", views.find_bills, name="find_bills"),
    path("<str:kind>/<int:entry_id>/lookup/preview/", views.preview, name="preview"),
    path("<str:kind>/<int:entry_id>/lookup/serials/", views.check_serials, name="check_serials"),
]
