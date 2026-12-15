from django.urls import path
from financee.entry_groups import entry_group_view
from .views import make_payment,get_payment,get_old_payments,get_payments_date_wise,get_party_balance

app_name = "payments"

urlpatterns = [
    path('payment/',make_payment,name="payment"),
    path("payment/get/", get_payment, name="get_payment"),
    path("payment/group/", entry_group_view("payment"), name="get_payment_group"),
    path('get-old-payments/',get_old_payments,name="get_old_payments"),
    path('get-payments-date-wise/',get_payments_date_wise,name="get_payments_date_wise"),
    path('party-balance/', get_party_balance, name="get_party_balance"),
]