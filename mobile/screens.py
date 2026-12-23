"""What a page of the website carries in itself for its own script.

The items with their stock, the banks and the ready texts are written into the
page when the website draws it, and have no address of their own. The app asks for
them here. Each is read by the very function that fills the page, and only for
whoever may open that page (spotlight/policy.py, which mirrors its checks). With
them come the names its box for a party offers, all at once: a phone searches them
as each letter is typed, without waiting for the server.
"""
from collections.abc import Callable
from dataclasses import dataclass
import json

from django.db import connection

from activity.access import enabled as sees_team_activity
from activity.views import page_data as activity_data
from auto_serial_items.state import quantity_items
from auto_serials.state import auto_serials_enabled
from invoice_allocations.views import has_workspace
from invoice_pdf.notes import notes_on, pdf_settings
from invoice_pdf.views import can_manage as manages_invoice_pdf
from landed_cost.purchase import page_data as shipping_data
from landed_cost.reports import (
    can_see_bill_cost, can_see_serial_cost, linked_costs_visible, report_available, report_page_data)
from landed_cost.views import can_view as attaches, workspace_state
from sale.walk_in import payment_context
from spotlight.policy import DOCUMENTS, PAGES, Target
from stock_locations.purchase import page_data as location_data
from stock_locations.reports import (
    SERIAL_REPORTS, STOCK_REPORTS, can_see_report, reports_page_data, sale_page_data, transfers_report_available)
from stock_locations.transfers import page_data as transfer_data
from stock_locations.views import _locations, can_manage, can_open, location_state, locations_enabled


@dataclass(frozen=True)
class Screen:
    target: Target  # or anything else that says who may open it
    carried: Callable


class LocationsPage:
    """It has no Target: its switch is in the company's own schema. What was recorded stays to be read after the
    company has switched them off."""
    @staticmethod
    def allowed(request):
        return can_open(request) and location_state(request)[0]


class LinkedExpensesTab:
    """Nor has this one: it stands where the company links expenses, or did."""
    allowed = staticmethod(report_available)


class TransfersReport:
    """Nor this: it is one of the stock reports of a company that keeps its stock by location."""
    @staticmethod
    def allowed(request):
        return locations_enabled(request) and transfers_report_available(request)


class InvoicePdfSettings:
    """Nor this: it is a card on the Settings page, for whoever may change it."""
    allowed = staticmethod(manages_invoice_pdf)


class TeamActivityPage:
    """Its Target leaves out one check its own reads make: that the person is still a member."""
    allowed = staticmethod(sees_team_activity)


def items_by_quantity(request):
    """[{"item_name", "in_stock"}]: every item of a company with automatic
    serials, the ones kept by quantity of a mixed one, none of any other."""
    if not auto_serials_enabled(request):
        return quantity_items(request)
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_stock_json()")
        stock = cursor.fetchone()[0]
    return (json.loads(stock) if isinstance(stock, str) else stock) or []


def parties(request, only="WHERE COALESCE(is_cash, false) = false"):
    """The names of /parties/autocomplete-party, or None for who may not ask it
    (PROTECTED_PREFIX_PERMS in financee/security.py). No cash account, unless [only] lets it in."""
    if not request.user.has_perm("auth.view_party"):
        return None
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT party_name FROM Parties {only} ORDER BY party_name")
        return [name for name, in cursor.fetchall()]


def item_names(request):
    """The names of /items/autocomplete-item/, or None for who may not ask it."""
    if not request.user.has_perm("auth.view_item"):
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT item_name FROM Items ORDER BY item_name")
        return [name for name, in cursor.fetchall()]


def without_labels(data):
    """The page's data for its script, without the words: the app has its own."""
    return data and {name: value for name, value in data.items() if name != "labels" and not name.endswith("_url")}


def _sale(request):
    # A bank payment names the pieces it sells, so a company without serials never has one.
    banks = [] if auto_serials_enabled(request) else payment_context().get("walk_in_banks", [])
    return {
        "parties": parties(request),
        "items": items_by_quantity(request),
        "banks": [{"key": key, "name": name} for key, name in banks],
        # None where the sale has no notes for its PDF at all.
        "texts": pdf_settings()["texts"] if notes_on(request) else None,
        "allocates": has_workspace(request),
        "places": _places(request, "sale"),
    }


def _places(request, screen):
    """Whether this screen says at which location the entered pieces are."""
    return sale_page_data(request, screen) is not None


def _draft(request):
    """A draft is for whoever can be billed on credit (?receivable=1 of the same box)."""
    return {"parties": parties(request, "WHERE party_type IN ('Customer', 'Both') AND COALESCE(is_cash, false) = false"),
            "places": _places(request, "draft")}


def _transfers(request):
    """The locations with the stock at each, and who may manage them, ship between them and receive."""
    enabled = location_state(request)[1]
    with connection.cursor() as cursor:
        locations = _locations(cursor)
    return {"enabled": enabled, "manages": enabled and can_manage(request), "locations": locations,
            "transfers": without_labels(transfer_data(request, enabled))}


def _bought(request, screen):
    """A bill and a load of opening stock: any item by its name, with the ones kept by quantity told apart."""
    return {
        "parties": parties(request),
        "names": item_names(request),
        "items": items_by_quantity(request),
        # None where the company does not keep its stock by location.
        "location": without_labels(location_data(request, screen)),
    }


def _purchase(request):
    # None where the company does not enter shipping on its bills.
    return {**_bought(request, "purchase"), "shipping": without_labels(shipping_data(request)),
            "allocates": has_workspace(request),
            # What the pieces of a bill cost in the end, under the bill.
            "costs": linked_costs_visible(request) and can_see_bill_cost(request)}


def _money(kind):
    """A receipt, a payment or a contra entry. An allocation stands on one document, an attached
    expense on one voucher: the app asks for either only where the company has any."""
    def carried(request):
        return {"parties": parties(request), "allocates": has_workspace(request),
                "attaches": kind != "receipt" and attaches(request, kind) and workspace_state(request)[0]}
    return carried


def _return(request):
    # Whether payments stand on invoices and bills: then a return asks first which of them it would release.
    return {"parties": parties(request), "releases": has_workspace(request)}


def _ledger(request):
    """Of any party, and of the cash accounts too (?include_cash=1 of the same box)."""
    return {"parties": parties(request, only="")}


def _stock_report(name):
    """What stands beside a stock report: the items its box offers, the locations of its pieces, and under a
    Serial Ledger what the piece cost in the end."""
    report = PAGES[name].path.strip("/").split("/")[-1]

    def carried(request):
        located = SERIAL_REPORTS if report in SERIAL_REPORTS else STOCK_REPORTS
        return {**({"names": item_names(request)} if name in ("history", "detail") else {}),
                "places": locations_enabled(request) and can_see_report(request, report, located),
                "costs": linked_costs_visible(request) and can_see_serial_cost(request, report)}
    return carried


SCREENS = {
    "sale": Screen(DOCUMENTS["sale"], _sale),
    "purchase": Screen(DOCUMENTS["purchase"], _purchase),
    "sale_return": Screen(DOCUMENTS["sale_return"], _return),
    "purchase_return": Screen(DOCUMENTS["purchase_return"], _return),
    **{kind: Screen(DOCUMENTS[kind], _money(kind)) for kind in ("receipt", "payment", "contra")},
    "opening_stock": Screen(DOCUMENTS["opening_stock"], lambda request: _bought(request, "opening")),
    "draft": Screen(DOCUMENTS["draft"], _draft),
    "confirm": Screen(PAGES["confirm"], lambda request: {"places": _places(request, "convert")}),
    "draft_return": Screen(DOCUMENTS["draft_return"], _return),
    "transfer": Screen(LocationsPage, _transfers),
    **{name: Screen(PAGES[name], _ledger) for name in ("ledger", "ledger2")},
    **{name: Screen(PAGES[name], _stock_report(name)) for name in (
        "stock", "stock_serial", "history", "detail", "serial", "serial_flag", "serial_purchase", "serial_sale")},
    "stock_transfers": Screen(TransfersReport, lambda request: without_labels(reports_page_data(request)["report"])),
    # The ready texts stay out where the company's invoices print none: they are not on the page either.
    "invoice_pdf": Screen(InvoicePdfSettings, lambda request: {
        "settings": {name: value for name, value in pdf_settings().items() if name != "texts" or notes_on(request)}}),
    "team_activity": Screen(TeamActivityPage, lambda request: {
        name: value for name, value in activity_data(request).items() if name not in ("scope", "urls")}),
    "list_linked_expenses": Screen(LinkedExpensesTab, lambda request: without_labels(report_page_data(request)["report"])),
}
