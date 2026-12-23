from django.urls import path
from invoice_pdf.views import save_settings
from .views import settings_page

app_name = "user_settings"
urlpatterns = [
    path("", settings_page, name="settings"),
    path("invoice-pdf/", save_settings, name="invoice_pdf"),
]
