from django.urls import path

from . import views

app_name = "invoices"

urlpatterns = [
    path("", views.first_tab, name="page"),
    path("linked-expenses/", views.linked_expenses, name="linked_expenses"),
]
