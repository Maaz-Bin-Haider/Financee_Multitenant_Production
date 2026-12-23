"""Where linked expenses are shown: beside the Serial Ledger, on a purchase
bill, and in the Linked Expenses report on the Invoices & Bills page.

Read-only thin wrappers. Every figure comes from the tenant SQL in
``tenancy/sql/add_landed_cost.sql``; nothing here posts or stores anything.
A final cost appears only to someone who may already see the purchase cost
on the screen it sits beside.
"""

from datetime import date
import json

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auto_serial_items.documents import bill_cost_by_kind
from auto_serial_items.reports import not_typed, untyped_filter
from auto_serial_items.state import auto_serial_items_enabled
from auto_serials.state import auto_serials_enabled, feature_hidden
from .views import (
    MAX_ID, VOUCHERS, _loaded, _not_found, _refused, bill_url, can_attach, can_view, source_url, workspace_state)

# The Serial Ledger variants that show purchase cost today:
# the report's own address -> (its permission, its company switch, whether it shows sale figures).
SERIAL_REPORTS = {
    "serial-ledger": ("view_serial_ledger", "stock_reports.serial_ledger", True),
    "serial-ledger-sold-flag": ("view_last_purchasing", "stock_reports.serial_ledger_sold_flag", False),
    "serial-ledger-purchase-only": (
        "view_serial_ledger_purchase_only", "stock_reports.serial_ledger_purchase_only", False),
}
STATUSES = ("unattached", "partial", "attached")
NO_ACCESS = gettext_noop("You do not have permission to see linked expenses here.")
# Text the report scripts show; translated with the page.
REPORT_LABELS = {
    "cost_title": gettext_noop("Cost of this piece"),
    "purchase_cost": gettext_noop("Purchase cost"),
    "final_cost": gettext_noop("Final cost"),
    "linked_expenses": gettext_noop("Linked expenses"),
    "sold_for": gettext_noop("Sold for"),
    "margin": gettext_noop("Margin on purchase cost"),
    "margin_after": gettext_noop("Margin after linked expenses"),
    "share_of_bill": gettext_noop("share of the bill"),
    "this_serial": gettext_noop("this serial"),
    "bill_shipping": gettext_noop("Shipping on the bill"),
    "bill": gettext_noop("Purchase bill"),
    "opening": gettext_noop("Opening stock"),
    "serial": gettext_noop("Serial"),
    "item": gettext_noop("Item"),
    "detail": gettext_noop("Detail"),
    "amount": gettext_noop("Amount"),
    "expense": gettext_noop("Expense"),
    "voucher": gettext_noop("Voucher"),
    "date": gettext_noop("Date"),
    "attached_to": gettext_noop("Attached to"),
    "status": gettext_noop("Status"),
    "no_expenses": gettext_noop("No expense is attached to this piece."),
    "no_bill_expenses": gettext_noop("No expense is attached to this bill."),
    "management": gettext_noop(
        "Final cost is a management figure. The Inventory account and cost of goods sold stay at purchase cost."),
    "in_stock": gettext_noop("In stock"),
    "sold": gettext_noop("Sold"),
    "returned": gettext_noop("Returned to vendor"),
    "total": gettext_noop("Total"),
    "lookup_failed": gettext_noop("Unable to load. Try again."),
    "bill_title": gettext_noop("Expenses on this bill"),
    "serial_costs": gettext_noop("Final cost of each serial"),
    "equal": gettext_noop("Equally per piece"),
    "value": gettext_noop("By purchase value"),
}
# What a company with automatic serials sees instead of a serial's cost: each bill line's.
AUTO_LABELS = {
    "each_line": gettext_noop("Each line"),
    "expense_per_piece": gettext_noop("Expense per piece"),
    "shared": gettext_noop("Shared"),
    "total_expenses": gettext_noop("Total expenses"),
    "auto_note": gettext_noop("Final cost is for your information. The books keep the purchase cost."),
    "quantity": gettext_noop("Quantity"),
    "purchase_price": gettext_noop("Purchase price"),
    "final_cost_per_piece": gettext_noop("Final cost per piece"),
}
LIST_LABELS = {
    "title": gettext_noop("Linked Expenses"),
    "all": gettext_noop("All"),
    "reference": gettext_noop("Reference"),
    "expense_party": gettext_noop("Expense account"),
    "paid_from": gettext_noop("Paid from"),
    "expense_amount": gettext_noop("Expense amount"),
    "attached": gettext_noop("Attached to stock"),
    "remaining": gettext_noop("Not attached"),
    "source": gettext_noop("Source"),
    "manual": gettext_noop("Attached by hand"),
    "in_hand": gettext_noop("On stock in hand"),
    "on_sold": gettext_noop("On sold stock"),
    "on_returned": gettext_noop("On stock returned to vendor"),
    "status_unattached": gettext_noop("Not attached"),
    "status_partial": gettext_noop("Partly attached"),
    "status_attached": gettext_noop("Attached"),
    "more": gettext_noop("more"),
    "not_expense": gettext_noop("No longer an expense account"),
    "vouchers": gettext_noop("Vouchers"),
    "bad_dates": gettext_noop("Choose a start date that is not after the end date."),
}
# The same report for a company with automatic serials: seven columns, each voucher and bill opening
# its own screen, the bill's items under a row, and a way to attach what is left.
AUTO_LIST_LABELS = {
    "payment": gettext_noop("Payment"),
    "contra": gettext_noop("Contra entry"),
    "where_now": gettext_noop("Where it is now"),
    "attach_rest": gettext_noop("Attach the rest"),
    "attach_now": gettext_noop("Attach to stock"),
    "open": gettext_noop("Open"),
    "items": gettext_noop("Items"),
    "pieces": gettext_noop("Pieces"),
}


def _active_company(request):
    company = getattr(request, "tenant_company", None)
    return company if company and getattr(request, "tenant_is_active", False) else None


def linked_costs_visible(request):
    """Reports show linked expenses only for a company that uses them or holds links."""
    return workspace_state(request)[0]


def can_see_serial_cost(request, report):
    """The breakdown under a Serial Ledger needs exactly what that ledger needs."""
    company = _active_company(request)
    if not company or report not in SERIAL_REPORTS:
        return False
    permission, feature, _sale = SERIAL_REPORTS[report]
    return bool(company.feature_enabled(feature) and not feature_hidden(request, feature)
                and request.user.has_perm("auth.view_stock_reports_page")
                and request.user.has_perm(f"auth.{permission}"))


def can_see_bill_cost(request):
    company = _active_company(request)
    return bool(company and company.feature_enabled("purchases") and request.user.has_perm("auth.view_purchase"))


def can_see_opening_stock(request):
    """Who may open an opening stock load: the Opening Stock screen's switch and permission."""
    company = _active_company(request)
    return bool(company and company.feature_enabled("opening_stock")
                and request.user.has_perm("auth.view_opening_stock"))


def report_kinds(request):
    """The voucher types whose expenses this user may list.

    The report is for users with a voucher screen, as before. They can all see purchase bills, so they
    also see the shipping charged to a party on a bill, which has no screen of its own.
    """
    kinds = [kind for kind in VOUCHERS if can_view(request, kind)]
    return kinds + ["charge"] if kinds else []


def report_available(request):
    """Who sees Linked Expenses, a tab of Invoices & Bills (``invoices/tabs.py``). It was one of the stock
    reports and still needs that right and switch, and a voucher screen to list from."""
    company = _active_company(request)
    return bool(company and company.feature_enabled("stock_reports")
                and request.user.has_perm("auth.view_stock_reports_page")
                and linked_costs_visible(request) and report_kinds(request))


def report_page_data(request):
    """What its page needs to show Linked Expenses: its filters and its labels."""
    today = date.today()
    with connection.cursor() as cursor:
        cursor.execute("SELECT party_name FROM parties WHERE party_type = 'Expense' ORDER BY party_name")
        parties = [row[0] for row in cursor.fetchall()]
    report = {"data_url": reverse("landed_cost:report_data"), "parties": parties, "statuses": list(STATUSES),
              "start": today.replace(day=1).isoformat(), "end": today.isoformat()}
    labels = {key: _(text) for key, text in LIST_LABELS.items()}
    if auto_serials_enabled(request):
        # No serial filter: the company never sees a serial. The flag also draws its seven columns.
        report["no_serials"] = True
        labels.update({key: _(text) for key, text in AUTO_LIST_LABELS.items()})
    return {
        "report": report,
        "labels": labels,
    }


def _with_links(request, expenses, bill_id=None):
    """Name each expense's voucher screen, for the vouchers this user may open.

    A shipping charge has no screen of its own: it opens the bill it was entered on.
    """
    openable = {kind for kind in VOUCHERS if can_view(request, kind)}
    bills = can_see_bill_cost(request)
    for expense in expenses:
        kind = expense.get("voucher_kind") or expense.get("kind")
        number = expense.get("voucher_id") or expense.get("id")
        if kind == "charge":
            shown = expense.get("shown") or [{}]
            bill = bill_id or shown[0].get("bill_id")
            expense["url"] = bill_url(bill) if bills and bill else None
        else:
            expense["url"] = source_url(kind, number) if kind in openable else None
    return expenses


@login_required
@never_cache
@require_GET
def serial_cost(request):
    report = request.GET.get("report", "")
    if not linked_costs_visible(request) or not can_see_serial_cost(request, report):
        return _refused(_(NO_ACCESS), 403)
    serial = request.GET.get("serial", "").strip()
    if not serial or len(serial) > 100:
        return _refused(_("Serial is required"), 400)
    with connection.cursor() as cursor:
        # A generated number is a serial nobody has.
        cursor.execute("SELECT landed_cost_serial_json(%s, %s)",
                       [None if not_typed(request, serial) else serial, SERIAL_REPORTS[report][2]])
        cost = _loaded(cursor.fetchone()[0])
    if cost:
        _with_links(request, cost["expenses"], cost["bill_id"])
        cost["bill_url"] = bill_url(cost["bill_id"]) if can_see_bill_cost(request) else None
    return JsonResponse({"ok": True, "cost": cost})


def bill_cost_shown(request, bill_id):
    """What one bill's expenses came to, each with its voucher's screen, or None for a bill nobody has."""
    with connection.cursor() as cursor:
        # With automatic serials, each bill line's costs instead of each serial's.
        cursor.execute("SELECT auto_serial_bill_cost_json(%s)" if auto_serials_enabled(request)
                       # With some items kept by quantity, one row for each of their lines.
                       else "SELECT auto_serial_items_bill_cost_json(%s)" if auto_serial_items_enabled(request)
                       else "SELECT landed_cost_bill_cost_json(%s)", [bill_id])
        cost = bill_cost_by_kind(request, _loaded(cursor.fetchone()[0]))
    if cost is not None:
        # No bill is named here: a shipping charge shown under its own bill has nowhere else to open.
        _with_links(request, cost["expenses"])
    return cost


@login_required
@never_cache
@require_GET
def bill_cost(request, bill_id):
    if not linked_costs_visible(request) or not can_see_bill_cost(request):
        return _refused(_(NO_ACCESS), 403)
    if not 0 < bill_id <= MAX_ID:
        return _refused(_("That purchase bill was not found."), 404)
    cost = bill_cost_shown(request, bill_id)
    if cost is None:
        return _refused(_("That purchase bill was not found."), 404)
    return JsonResponse({"ok": True, **cost})


def _day(value):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


@login_required
@never_cache
@require_GET
def report_data(request):
    kinds = report_kinds(request)
    if not report_available(request):
        return _refused(_(NO_ACCESS), 403)
    start, end = _day(request.GET.get("from")), _day(request.GET.get("to"))
    status = request.GET.get("status", "").strip()
    bill = request.GET.get("bill", "").strip()
    if not start or not end or start > end:
        return _refused(_(LIST_LABELS["bad_dates"]), 400)
    if status and status not in STATUSES:
        return _refused(_("Choose a status from the list."), 400)
    if bill and not (bill.isascii() and bill.isdigit() and 0 < int(bill) <= MAX_ID):
        return _refused(_("That purchase bill was not found."), 400)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT landed_cost_report_json(%s, %s, %s, %s, %s, %s, %s::text[])",
            [start, end, request.GET.get("party", "")[:200], status, int(bill) if bill else None,
             "" if auto_serials_enabled(request)
             else untyped_filter(request, request.GET.get("serial", "")[:100]), kinds])
        found = _loaded(cursor.fetchone()[0])
    _with_links(request, found["rows"])
    if auto_serials_enabled(request):
        _auto_rows(request, found["rows"])
    elif can_see_bill_cost(request):
        for row in found["rows"]:
            for target in row["shown"]:
                target["bill_url"] = bill_url(target["bill_id"])
    return JsonResponse({"ok": True, "from": start.isoformat(), "to": end.isoformat(), **found})


def _auto_rows(request, rows):
    """The report's rows for a company with automatic serials, for this user.

    Each bill or opening stock load opens its own screen, and only with that screen's permission:
    its vendor and items come with it, or not at all. A voucher with something left to attach opens
    its attach screen, for a user who may attach while attaching is switched on.
    """
    bills, openings = can_see_bill_cost(request), can_see_opening_stock(request)

    def opened(bill_id, opening):
        if opening:
            return f"{reverse('opening_stock:opening_stock')}?open={bill_id}" if openings else None
        return bill_url(bill_id) if bills else None

    asked = [{"kind": row["kind"], "id": row["id"]} for row in rows if row["kind"] in VOUCHERS and row["targets"]]
    found = {}
    if asked and (bills or openings):
        with connection.cursor() as cursor:
            cursor.execute("SELECT auto_serial_linked_expense_bills_json(%s::jsonb)", [json.dumps(asked)])
            found = _loaded(cursor.fetchone()[0]) or {}
    attaching = workspace_state(request)[1]
    for row in rows:
        for target in row["shown"]:
            target["bill_url"] = opened(target["bill_id"], target["opening"])
        row["bills"] = []
        for bill in found.get(f"{row['kind']}:{row['id']}", []):
            bill["url"] = opened(bill["bill_id"], bill["opening"])
            if bill["url"]:
                row["bills"].append(bill)
        row["attach_url"] = (
            reverse("landed_cost:entry", args=[row["kind"], row["id"]])
            if attaching and row["kind"] in VOUCHERS and row["eligible"] and row["source"] != "bill"
            and float(row["remaining"]) > 0 and can_attach(request, row["kind"]) else None)
