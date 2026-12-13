"""Where stock is, shown beside the stock reports and on the sale screens.

Read-only thin wrappers: every figure comes from the tenant SQL in
``tenancy/sql/add_stock_locations.sql``, and the existing report functions are
not touched. An answer is given only while the company has stock locations
switched on, and only to someone who may already open the report or screen it
sits on.
"""

import json
from datetime import date

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from draft.feature import draft_sales_enabled

from .transfers import MAX_SERIALS, _body, _serials
from .views import MAX_ID, _loaded, locations_enabled, refused, view_only

# The stock reports that gain location columns: the report's own address -> (its permission, its company switch).
STOCK_REPORTS = {
    "stock-report": ("view_serial_wise_stock", "stock_reports.stock_report"),
    "stock-summary": ("view_stock_summary", "stock_reports.stock_summary"),
    "item-detail": ("view_item_detail", "stock_reports.item_detail"),
}
# The Serial Ledger and its variants, which gain the piece's moves under the ledger.
SERIAL_REPORTS = {
    "serial-ledger": ("view_serial_ledger", "stock_reports.serial_ledger"),
    "serial-ledger-sold-flag": ("view_last_purchasing", "stock_reports.serial_ledger_sold_flag"),
    "serial-ledger-purchase-only": ("view_serial_ledger_purchase_only", "stock_reports.serial_ledger_purchase_only"),
    "serial-ledger-sale-only": ("view_serial_ledger_sale_only", "stock_reports.serial_ledger_sale_only"),
}
# The screens that sell stock: the screen -> (its company switch, its permission, whether it is a draft screen).
SALE_SCREENS = {
    "sale": ("sales", "view_sale", False),
    "draft": ("draft_invoices.drafts", "view_draft_invoice", True),
    "convert": ("draft_invoices.confirm", "confirm_draft_invoice", True),
}
STATES = ("in_shipping", "received", "cancelled", "returned", "removed")
REPORT_LIMIT = 5000
NO_ACCESS = gettext_noop("You do not have permission to see stock locations.")
BAD_DATES = gettext_noop("Choose a start date that is not after the end date.")
# Text the reports script shows; translated with the page.
REPORT_LABELS = {
    "location": gettext_noop("Location"),
    "in_shipping": gettext_noop("In shipping"),
    "in_shipping_to": gettext_noop("In shipping to %(location)s"),
    "locations_failed": gettext_noop("The locations could not be loaded, so this report is shown without them."),
    "history_title": gettext_noop("Location of this piece"),
    "bought_into": gettext_noop("Bought into"),
    "now_at": gettext_noop("Now at"),
    "last_at": gettext_noop("Last location"),
    "not_shipped": gettext_noop("This piece has not been shipped."),
    "transfer": gettext_noop("Transfer"),
    "ship_date": gettext_noop("Ship date"),
    "from": gettext_noop("From location"),
    "to": gettext_noop("To location"),
    "status": gettext_noop("Status"),
    "received_on": gettext_noop("Received on"),
    "received": gettext_noop("Received"),
    "cancelled": gettext_noop("Cancelled"),
    "removed": gettext_noop("Removed from its bill"),
    "returned": gettext_noop("Returned to vendor"),
    "sold": gettext_noop("Sold"),
}
LIST_LABELS = {
    "title": gettext_noop("Stock Transfers"),
    "all": gettext_noop("All"),
    "item": gettext_noop("Item"),
    "serial": gettext_noop("Serial"),
    "days": gettext_noop("Days in shipping"),
    "pieces": gettext_noop("Pieces"),
    "transfers": gettext_noop("Transfers"),
    "dropped": gettext_noop("No longer in stock"),
    "bad_dates": BAD_DATES,
    "more_rows": gettext_noop("The first %(shown)s of %(total)s pieces are shown. Narrow the dates or the filters "
                              "to see the rest."),
    "lookup_failed": gettext_noop("Unable to load. Try again."),
}
# Text the panel on a sale screen shows.
SALE_LABELS = {
    "title": gettext_noop("Where this stock is"),
    "in_shipping": gettext_noop("In shipping"),
    "in_shipping_on": gettext_noop("In shipping to %(location)s on transfer %(transfer)s"),
    "still_sold": gettext_noop("A piece in shipping can still be sold. It stays on its transfer until it is received."),
    "warn_one": gettext_noop("Serial %(serial)s is in shipping to %(location)s on transfer %(transfer)s. "
                             "It can still be sold."),
    "warn_many": gettext_noop("Serials in shipping: %(count)s. They can still be sold."),
}


def _company(request):
    company = getattr(request, "tenant_company", None)
    return company if company and getattr(request, "tenant_is_active", False) else None


def can_see_report(request, report, reports):
    """Locations beside a stock report need exactly what that report needs."""
    company = _company(request)
    if not company or report not in reports:
        return False
    permission, feature = reports[report]
    return bool(company.feature_enabled(feature)
                and request.user.has_perm("auth.view_stock_reports_page")
                and request.user.has_perm(f"auth.{permission}"))


def transfers_report_available(request):
    """Stock Transfers is one of the stock reports: it needs that page, and the right to see transfers."""
    company = _company(request)
    return bool(company and company.feature_enabled("stock_reports")
                and request.user.has_perm("auth.view_stock_reports_page")
                and request.user.has_perm("auth.view_stock_transfer"))


def can_see_sale(request, screen):
    """Locations on a sale screen need exactly what that screen's own serial lookup needs."""
    company = _company(request)
    if not company or screen not in SALE_SCREENS:
        return False
    feature, permission, draft = SALE_SCREENS[screen]
    if draft and (not draft_sales_enabled() or view_only(request)):
        return False
    return bool(company.feature_enabled(feature) and request.user.has_perm(f"auth.{permission}"))


def _transfer_url(request):
    """Where a transfer number leads, for someone who may open the transfers screen."""
    if not request.user.has_perm("auth.view_stock_transfer"):
        return None
    return reverse("stock_locations:page") + "?transfer="


def reports_page_data(request):
    """What the stock reports page needs, or None when it shows nothing about locations."""
    if not locations_enabled(request):
        return None
    stock = [name for name in STOCK_REPORTS if can_see_report(request, name, STOCK_REPORTS)]
    serial = [name for name in SERIAL_REPORTS if can_see_report(request, name, SERIAL_REPORTS)]
    listed = transfers_report_available(request)
    if not stock and not serial and not listed:
        return None
    data = {
        "stock_url": reverse("stock_locations:report_stock") if stock else None, "stock_reports": stock,
        "serial_url": reverse("stock_locations:report_serial") if serial else None, "serial_reports": serial,
        "transfer_url": _transfer_url(request),
        "labels": {key: _(text) for key, text in REPORT_LABELS.items()},
    }
    if listed:
        today = date.today()
        with connection.cursor() as cursor:
            cursor.execute("SELECT location_id, location_name FROM stock_locations ORDER BY upper(location_name)")
            locations = [{"id": row[0], "name": row[1]} for row in cursor.fetchall()]
        data["report"] = {"data_url": reverse("stock_locations:report_transfers"), "locations": locations,
                          "states": list(STATES), "start": today.replace(day=1).isoformat(),
                          "end": today.isoformat()}
        data["labels"].update({key: _(text) for key, text in LIST_LABELS.items()})
    return data


def sale_page_data(request, screen):
    """What a sale screen's panel needs, or None when the screen shows nothing about locations."""
    if not locations_enabled(request) or not can_see_sale(request, screen):
        return None
    return {"screen": screen, "limit": MAX_SERIALS,
            "lookup_url": reverse("stock_locations:sale_serials", args=[screen]),
            "labels": {key: _(text) for key, text in SALE_LABELS.items()}}


def _json(cursor, statement, values=()):
    cursor.execute(statement, values)
    return _loaded(cursor.fetchone()[0])


@login_required
@never_cache
@require_GET
def stock(request):
    """Where the pieces of a serial list are, or each item's quantity per location."""
    report = request.GET.get("report", "")
    if not locations_enabled(request) or not can_see_report(request, report, STOCK_REPORTS):
        return refused(_(NO_ACCESS), 403)
    item = None
    if report == "item-detail":
        item = request.GET.get("item", "").strip()
        if not item or len(item) > 200:
            return refused(_("Item name is required"), 400)
    with connection.cursor() as cursor:
        if report == "stock-summary":
            found = _json(cursor, "SELECT stock_location_summary_json()")
        else:
            # The Item Detail report looks its item up by the name in capitals.
            found = _json(cursor, "SELECT stock_location_stock_json(%s)", [item.upper() if item else None])
    return JsonResponse({"ok": True, **found})


@login_required
@never_cache
@require_GET
def serial(request):
    """One piece's location and moves, under its Serial Ledger."""
    report = request.GET.get("report", "")
    if not locations_enabled(request) or not can_see_report(request, report, SERIAL_REPORTS):
        return refused(_(NO_ACCESS), 403)
    wanted = request.GET.get("serial", "").strip()
    if not wanted or len(wanted) > 100:
        return refused(_("Serial is required"), 400)
    with connection.cursor() as cursor:
        history = _json(cursor, "SELECT stock_location_serial_json(%s)", [wanted])
    return JsonResponse({"ok": True, "history": history})


def _day(value):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


@login_required
@never_cache
@require_GET
def transfer_report(request):
    """The Stock Transfers report: one row per shipped piece."""
    if not locations_enabled(request) or not transfers_report_available(request):
        return refused(_(NO_ACCESS), 403)
    start, end = _day(request.GET.get("from")), _day(request.GET.get("to"))
    if not start or not end or start > end:
        return refused(_(BAD_DATES), 400)
    state = request.GET.get("state", "").strip()
    if state and state not in STATES:
        return refused(_("Choose a status from the list."), 400)
    location = request.GET.get("location", "").strip()
    if location and not (location.isascii() and location.isdigit() and 0 < int(location) <= MAX_ID):
        return refused(_("Choose a location from the list."), 400)
    with connection.cursor() as cursor:
        found = _json(cursor, "SELECT stock_location_transfer_report_json(%s, %s, %s, %s, %s, %s)",
                      [start, end, int(location) if location else None, state,
                       request.GET.get("serial", "").strip()[:100], REPORT_LIMIT])
    return JsonResponse({"ok": True, "from": start.isoformat(), "to": end.isoformat(), **found})


@login_required
@never_cache
@require_POST
def sale_serials(request, screen):
    """Where the serials entered on a sale screen are. It answers a question and stops nothing."""
    if not locations_enabled(request) or not can_see_sale(request, screen):
        return refused(_(NO_ACCESS), 403)
    try:
        serials = _serials(_body(request).get("serials"))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return refused(_("Scan or paste between 1 and 1000 serials."), 400)
    with connection.cursor() as cursor:
        found = _json(cursor, "SELECT stock_location_serials_json(%s::text[])", [serials])
    return JsonResponse({"ok": True, "serials": found})
