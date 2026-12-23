"""Which pages of the website a person may open, by the names the app knows them by.

The rules are not written here a second time. Search everything already holds
the right, the company's switch and the kind of stock of nearly every page
(spotlight/policy.py), and the rest ask the app that owns the page.
"""
from django.urls import reverse

from invoice_pdf.views import can_manage as manages_invoice_pdf
from invoices.tabs import TABS
from spotlight.policy import PAGES, Target
from stock_locations.reports import transfers_report_available
from stock_locations.views import can_open, location_state, locations_enabled

# Pages of the website the app does not have. The plan names them for the owner.
LEFT_OUT = ("email",)
# These are the app's own Home and "All", always there.
OWN = ("home", "settings")

BANKS = Target("Bank Accounts", "/accountsReports/bank-accounts/",
               ("view_accounts_reports_page", "view_receivable", "view_payable"), report="bank-accounts")


def _address(target):
    return target.path + (f"?report={target.report}" if target.report else "")


def pages_of(request):
    """{name: the website's address} of what this person may open, and nothing else."""
    found = {key: _address(target) for key, target in PAGES.items()
             if key not in LEFT_OUT + OWN and target.allowed(request)}
    if BANKS.allowed(request):
        found["banks"] = _address(BANKS)
    for tab in TABS:
        if tab.allowed(request):
            found[f"list_{tab.key}"] = reverse(tab.url_name)
    if can_open(request) and location_state(request)[0]:
        found["stock_locations"] = reverse("stock_locations:page")
    if locations_enabled(request) and transfers_report_available(request):
        found["stock_transfers"] = reverse("stock_locations:report_transfers")
    if manages_invoice_pdf(request):
        found["invoice_pdf"] = reverse("user_settings:settings")
    return found
