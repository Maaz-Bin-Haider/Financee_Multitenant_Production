from django.urls import path

from . import lists, views

app_name = "invoices"

urlpatterns = [
    path("", views.first_tab, name="page"),
    path("sales/", lists.page, {"kind": "sale"}, name="sale_page"),
    path("sales/list/", lists.rows, {"kind": "sale"}, name="sale_list"),
    path("sales/<int:number>/", lists.document, {"kind": "sale"}, name="sale_document"),
    path("purchases/", lists.page, {"kind": "purchase"}, name="purchase_page"),
    path("purchases/list/", lists.rows, {"kind": "purchase"}, name="purchase_list"),
    path("purchases/<int:number>/", lists.document, {"kind": "purchase"}, name="purchase_document"),
    path("linked-expenses/", views.linked_expenses, name="linked_expenses"),
]
