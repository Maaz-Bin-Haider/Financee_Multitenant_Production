"""The Sales Invoices and Purchase Bills tabs: a list by date and party, and one document in full.

Read-only thin wrappers over tenancy/sql/add_invoice_lists.sql. A user sees here what the entry screen of the
same document shows them already; what needs more is asked for one by one: how it was settled (a company that
uses Invoice Allocations), linked expenses (a company that uses them) and cost and profit (the Sale-wise Profit
report). Editing and deleting stay on the entry screens.
"""

from datetime import date
import json

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop, pgettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from attachments.utils import attachments_feature_enabled, build_metadata
from financee.security import deny_response
from invoice_allocations.views import DOCUMENTS, DOCUMENT_STATUSES, NAMES, can_view, source_url
from invoice_pdf.notes import documents_on, sale_notes
from landed_cost.purchase import LABELS as SHIPPING_LABELS, shipping_enabled
from landed_cost.reports import bill_cost_shown, linked_costs_visible

from .tabs import shows_list

# More rows than this are not sent; the totals still count every one.
MOST_ROWS = 2000
MAX_ID = 9223372036854775807
STATUSES = {**DOCUMENT_STATUSES, "cash": gettext_noop("Paid")}
OPEN = gettext_noop("Not settled")  # "Open" alone reads as an order in the other languages
TITLES = {"sale": gettext_noop("Sales Invoices"), "purchase": gettext_noop("Purchase Bills")}


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else value


def _asked(sql, values):
    with connection.cursor() as cursor:
        cursor.execute(sql, values)
        return _loaded(cursor.fetchone()[0])


def _refused(message, status):
    return JsonResponse({"success": False, "message": message}, status=status)


def _settled(request):
    """Paid, due and status are shown only while the company allocates: otherwise nothing is ever 'paid'."""
    return _asked("SELECT to_jsonb(invoice_allocations_enabled())", [])


def _linked(request, kind):
    return kind == "purchase" and linked_costs_visible(request)


def _sees_profit(request, kind):
    return (kind == "sale" and request.tenant_company.feature_enabled("sales_reports.sale_wise")
            and request.user.has_perm("auth.can_view_sale_wise_profit"))


def _may_edit(request, kind):
    return (request.user.has_perm(f"auth.update_{DOCUMENTS[kind].permission}")
            and not request.user.groups.filter(name="view_only_users").exists())


@login_required
@never_cache
@require_GET
def page(request, kind):
    if not shows_list(kind)(request):
        return deny_response(request)
    today = date.today()
    return render(request, "invoices/list.html", {
        "kind": kind, "title": _(TITLES[kind]),
        "page_data": {
            "kind": kind, "company": request.tenant_company.name,
            "from": today.replace(day=1).isoformat(), "to": today.isoformat(),
            "list_url": reverse(f"invoices:{kind}_list"),
            "document_url": reverse(f"invoices:{kind}_document", args=(0,)),
            "edit_url": reverse(DOCUMENTS[kind].url_name) if _may_edit(request, kind) else None,
            "document_pdf": documents_on(request),
            "statuses": {**{key: _(label) for key, label in STATUSES.items()}, "open": _(OPEN)},
        },
    })


def _day(text):
    return date.fromisoformat(text) if text else None


@login_required
@never_cache
@require_GET
def rows(request, kind):
    if not shows_list(kind)(request):
        return _refused(_("Access denied."), 403)
    try:
        start, end = _day(request.GET.get("from")), _day(request.GET.get("to"))
    except ValueError:
        return _refused(_("Choose a start date that is not after the end date."), 400)
    if start and end and start > end:
        return _refused(_("Choose a start date that is not after the end date."), 400)
    settled, linked = _settled(request), _linked(request, kind)
    query = request.GET.get("q", "").replace("\x00", "").strip()[:100]
    found = _asked("SELECT invoice_list_json(%s, %s, %s, %s, %s, %s, %s)",
                   [kind, start, end, query, settled, linked, MOST_ROWS])
    return JsonResponse({"success": True, "settled": settled, "linked": linked, **found})


def _payments(request, payments):
    """The vouchers applied to a document, each opening its screen, for the vouchers this user may open."""
    return [{**payment, "name": _(NAMES[payment["kind"]]), "url": source_url(payment["kind"], payment["id"])}
            for payment in payments if can_view(request, payment["kind"])]


def _printed_shipping(number):
    """Shipping entered on a bill, as the purchase screen prints it under the total, or None."""
    saved = _asked("SELECT landed_cost_bill_shipping_json(%s)->'saved'", [number])
    if not saved or not saved["total"]:
        return None
    payer = saved["paid_from"]
    bank = saved["voucher"]["kind"] in ("payment", "contra")
    account = pgettext("paid from", "Cash") if payer["kind"] == "cash" else payer["party"]
    return {"label": _(SHIPPING_LABELS["printed_taken" if bank else "printed_owed"]) % {"account": account},
            "total": saved["total"], "note": _(SHIPPING_LABELS["printed_note"])}


@login_required
@never_cache
@require_GET
def document(request, kind, number):
    if not shows_list(kind)(request):
        return _refused(_("Access denied."), 403)
    linked = _linked(request, kind)
    found = _asked("SELECT invoice_list_document_json(%s, %s, %s, %s, %s)",
                   [kind, number, _settled(request), linked, _sees_profit(request, kind)]) if number <= MAX_ID else None
    if not found:
        return _refused(_("That document was not found. It may have been deleted."), 404)
    if found["payments"] is not None:
        found["payments"] = _payments(request, found["payments"])
    if linked:
        found["linked"] = (bill_cost_shown(request, number) or {}).get("expenses", [])
    if attachments_feature_enabled(request):
        found["files"] = build_metadata(request, kind, number)
    if documents_on(request):
        if kind == "sale":
            found["pdf_notes"] = sale_notes(request, number)
        elif shipping_enabled(request):
            found["shipping"] = _printed_shipping(number)
    return JsonResponse({"success": True, "document": found})
