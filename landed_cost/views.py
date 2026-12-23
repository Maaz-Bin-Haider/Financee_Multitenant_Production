"""Attach a paid expense to the stock it was spent on.

Thin wrappers: the rules, the sharing arithmetic and every refusal live in the
tenant SQL from ``tenancy/sql/add_landed_cost.sql``. A link never posts.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.http import HttpResponseNotFound, JsonResponse
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from auto_serials.state import auto_serials_enabled
from auto_serial_items.reports import auto_serial_items_enabled, not_typed
from financee.db_errors import allocation_database_message
from tenancy.models import Membership

MAX_ID = 9223372036854775807
# Reasons the database writes by itself, shown in the reader's language.
SYSTEM_REASONS = {text: text for text in (
    gettext_noop("Attached"),
    gettext_noop("Shipping entered on the bill"),
    gettext_noop("Shipping changed on the bill"),
    gettext_noop("Shipping removed from the bill"),
    gettext_noop('"Paid from" changed on the bill'),
    gettext_noop("Purchase bill deleted"),
)}
MAX_TARGETS = 1000


@dataclass(frozen=True)
class Voucher:
    url_name: str
    feature: str
    permission: str
    name: str


VOUCHERS = {
    "payment": Voucher("payments:payment", "payments", "payment", gettext_noop("Payment")),
    "contra": Voucher("contra:contra", "contra", "contra_entry", gettext_noop("Contra entry")),
}
OFF_MESSAGE = gettext_noop("Attaching expenses to stock is switched off for this company.")
# A company with automatic serials attaches to a bill or an opening stock load; it never sees a serial.
BILLS_ONLY = gettext_noop("With automatic serials, an expense is attached to a purchase bill or an opening stock load.")
# Text the attach screen's script shows; translated with the page.
LABELS = {
    "bill": gettext_noop("Purchase bill"),
    "opening": gettext_noop("Opening stock"),
    "pieces": gettext_noop("Pieces"),
    "choose": gettext_noop("Choose"),
    "already": gettext_noop("Already attached. Change it under Attached now."),
    "no_bills": gettext_noop("No purchase bill matches."),
    "no_serials_on_bill": gettext_noop("This bill has no serials."),
    "not_found": gettext_noop("Not found"),
    "in_stock": gettext_noop("In stock"),
    "sold": gettext_noop("Sold"),
    "returned": gettext_noop("Returned to vendor"),
    "amount_for": gettext_noop("Amount for serial"),
    "enter_amount": gettext_noop("Enter an amount greater than zero, with at most two decimals."),
    "over": gettext_noop("That is more than what is left on this voucher."),
    "no_serials": gettext_noop("Scan or paste at least one serial."),
    "fix_serials": gettext_noop("Remove or correct the serials that were not found, then check again."),
    "reason_needed": gettext_noop("Enter a reason for the change."),
    "no_changes": gettext_noop("Nothing was changed."),
    "failed": gettext_noop("Unable to save. Refresh and try again."),
    "lookup_failed": gettext_noop("Unable to load. Try again."),
}


def can_view(request, kind):
    """Linked expenses show purchase cost, so they need the voucher and the purchase side."""
    voucher = VOUCHERS[kind]
    company = getattr(request, "tenant_company", None)
    return bool(
        company and getattr(request, "tenant_is_active", False)
        and company.feature_enabled(voucher.feature) and company.feature_enabled("purchases")
        and request.user.has_perm(f"auth.view_{voucher.permission}")
        and request.user.has_perm("auth.view_purchase")
    )


def can_attach(request, kind):
    return (can_view(request, kind)
            and request.user.has_perm(f"auth.update_{VOUCHERS[kind].permission}")
            and not request.user.groups.filter(name="view_only_users").exists())


def workspace_state(request):
    """(there is something to show, attaching is switched on) for the request's company."""
    cached = getattr(request, "_landed_cost_state", None)
    if cached is None:
        cached = (False, False)
        if getattr(request, "tenant_is_active", False):
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('landed_cost_settings') IS NOT NULL")
                if cursor.fetchone()[0]:
                    cursor.execute("SELECT landed_cost_attach_enabled(), EXISTS (SELECT 1 FROM landed_cost_links)")
                    enabled, linked = cursor.fetchone()
                    cached = (enabled or linked, enabled)
        request._landed_cost_state = cached
    return cached


def source_url(kind, entry_id):
    return f"{reverse(VOUCHERS[kind].url_name)}?landed_cost_entry={entry_id}"


def bill_url(bill_id):
    return f"{reverse('purchase:purchasing')}?landed_cost_bill={bill_id}"


def attach_offer_url(request, kind, entry_id):
    """Where to go after saving a new expense voucher: back to it, offering to attach it.

    None whenever there is nothing to offer, so the caller keeps its usual redirect.
    """
    try:
        if not can_attach(request, kind) or not workspace_state(request)[1]:
            return None
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM landed_cost_vouchers WHERE kind = %s AND id = %s AND remaining > 0 AND NOT from_bill",
                [kind, entry_id])
            if not cursor.fetchone():
                return None
        return f"{source_url(kind, int(entry_id))}&landed_cost_offer=1"
    except Exception:  # the voucher is already saved; an offer must never turn that into an error
        return None


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else value


def _voucher(cursor, kind, entry_id):
    cursor.execute("SELECT landed_cost_voucher_json(%s, %s)", [kind, entry_id])
    return _loaded(cursor.fetchone()[0])


def _status(voucher):
    if voucher["from_bill"]:
        return "bill"
    attached, amount = Decimal(str(voucher["attached"])), Decimal(str(voucher["amount"] or 0))
    return "unattached" if attached == 0 else "attached" if attached >= amount else "partial"


def _refused(message, status):
    return JsonResponse({"ok": False, "message": message}, status=status)


def _not_found():
    # Returned, not raised: the tenant middleware reports any raised exception as a server error.
    return HttpResponseNotFound(_("There is nothing attached to stock to show here."))


def _gate(request, kind, entry_id, *, attach):
    """The voucher's workspace for this request: (visible, attaching switched on)."""
    if kind not in VOUCHERS or not 0 < entry_id <= MAX_ID:
        return False, False
    if not can_view(request, kind) or (attach and not can_attach(request, kind)):
        return False, False
    return workspace_state(request)


def _save(request, kind, entry_id):
    try:
        body = json.loads(request.body)
        request_key = UUID(str(body["request_key"]))
        links = body["links"]
        reason = str(body.get("reason") or "").strip()
        if not isinstance(links, list) or not 0 < len(links) <= MAX_TARGETS or len(reason) > 500:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        return _refused(_("Enter a bill or serial and an amount with at most two decimals."), 400)
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            # With automatic serials, the database refuses a serial target first.
            cursor.execute("SELECT auto_serial_save_landed_cost_links(%s, %s, %s::jsonb, %s, %s, %s)"
                           if auto_serials_enabled(request) else
                           # With some items kept by quantity, a serial target is a typed serial.
                           "SELECT auto_serial_items_save_landed_cost_links(%s, %s, %s::jsonb, %s, %s, %s)"
                           if auto_serial_items_enabled(request) else
                           "SELECT save_landed_cost_links(%s, %s, %s::jsonb, %s, %s, %s)",
                           [kind, entry_id, json.dumps(links), request.user.pk, reason, str(request_key)])
            voucher = _loaded(cursor.fetchone()[0])
    except DatabaseError as exc:
        curated = allocation_database_message(exc)
        return _refused(curated or _("Unable to save. Refresh and try again."), 409 if curated else 400)
    saved = _("Saved. Nothing was posted to the books.")
    result = {"ok": True, "message": saved, "status": _status(voucher), "voucher": voucher}
    if not voucher["links"] and not workspace_state(request)[1]:
        # Switched off, a voucher without links has no page of its own any more.
        messages.success(request, saved)
        result["next"] = source_url(kind, entry_id)
    return JsonResponse(result)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def entry(request, kind, entry_id):
    availability = request.method == "GET" and request.GET.get("availability") == "1"
    visible, enabled = _gate(request, kind, entry_id, attach=request.method == "POST")
    if request.method == "POST":
        if kind not in VOUCHERS or not can_attach(request, kind):
            return _refused(_("You do not have permission to attach this expense to stock."), 403)
        if not visible:
            return _refused(_(OFF_MESSAGE), 403)
        # Switched off, the database still lets a link be removed, and nothing else.
        return _save(request, kind, entry_id)
    if not visible:
        return JsonResponse({"available": False}) if availability else _not_found()
    with connection.cursor() as cursor:
        voucher = _voucher(cursor, kind, entry_id)
        shown = bool(voucher["links"]) or (enabled and voucher["eligible"])
        if availability:
            if not shown:
                return JsonResponse({"available": False})
            return JsonResponse({
                "available": True, "status": _status(voucher),
                "editable": bool(enabled and voucher["eligible"] and not voucher["from_bill"]
                                 and can_attach(request, kind)),
                # A voucher that is a bill's shipping says which bill.
                **({"bill_id": voucher["shipping_bill_id"]} if voucher.get("shipping_bill_id") else {}),
            })
        if not shown:
            return _not_found()
        cursor.execute(
            """SELECT changed_at, target_kind, target_reference, share_method, old_amount, new_amount,
                      actor_id, reason, source
               FROM landed_cost_link_history WHERE voucher_kind = %s AND voucher_id = %s
               ORDER BY id DESC LIMIT 100""", [kind, entry_id])
        history = [dict(zip(("at", "target_kind", "target", "share_method", "old", "new", "actor", "reason",
                             "source"), row)) for row in cursor.fetchall()]
    # Names of the company's own members only; anyone else stays a number.
    names = dict(Membership.objects.filter(
        company=request.tenant_company, user_id__in={row["actor"] for row in history if row["actor"]},
    ).values_list("user_id", "user__username"))
    for row in history:
        row["actor_name"] = names.get(row["actor"]) or (f"#{row['actor']}" if row["actor"] else "")
        # A reason the database wrote by itself is shown in the reader's language; a typed one as typed.
        row["reason_shown"] = _(SYSTEM_REASONS[row["reason"]]) if row["reason"] in SYSTEM_REASONS else row["reason"]
    can_edit = bool(enabled and can_attach(request, kind) and not voucher["from_bill"])
    can_remove = bool(not enabled and can_attach(request, kind)
                      and any(link["source"] == "manual" for link in voucher["links"]))
    left = Decimal(str(voucher.get("remaining") or 0)) > 0
    return TemplateResponse(request, "landed_cost/entry.html", {
        "kind": kind, "entry_id": entry_id, "entry_name": _(VOUCHERS[kind].name),
        "auto_serials": auto_serials_enabled(request),
        # Some items kept by quantity: a bill's expense is shared over pieces, not all of them serials.
        "auto_serial_items": auto_serial_items_enabled(request),
        "voucher": voucher, "history": history, "enabled": enabled,
        "can_edit": can_edit, "can_remove": can_remove, "can_add": can_edit and voucher["eligible"] and left,
        "fully_attached": can_edit and voucher["eligible"] and not left,
        "source_url": source_url(kind, entry_id),
        "bill_url": bill_url(voucher["shipping_bill_id"]) if voucher.get("shipping_bill_id") else None,
        "page_data": {
            "kind": kind, "id": entry_id, "voucher": voucher, "request_key": str(uuid4()),
            "labels": {key: _(text) for key, text in LABELS.items()},
            "save_url": reverse("landed_cost:entry", args=(kind, entry_id)),
            "bills_url": reverse("landed_cost:find_bills", args=(kind, entry_id)),
            "preview_url": reverse("landed_cost:preview", args=(kind, entry_id)),
            "serials_url": reverse("landed_cost:check_serials", args=(kind, entry_id)),
        },
    })


@login_required
@never_cache
@require_GET
def find_bills(request, kind, entry_id):
    if not _gate(request, kind, entry_id, attach=True)[1]:
        return _refused(_(OFF_MESSAGE), 403)
    with connection.cursor() as cursor:
        # With automatic serials, a bill is found by its number, date or vendor only.
        # A generated number finds no bill: it is searched for as a bill number, a date or a vendor only.
        cursor.execute("SELECT auto_serial_find_bills_json(%s)"
                       if auto_serials_enabled(request) or not_typed(request, request.GET.get("q", "")[:100])
                       else "SELECT landed_cost_find_bills_json(%s)", [request.GET.get("q", "")[:100]])
        return JsonResponse({"ok": True, "bills": _loaded(cursor.fetchone()[0])})


@login_required
@never_cache
@require_GET
def preview(request, kind, entry_id):
    if not _gate(request, kind, entry_id, attach=True)[1]:
        return _refused(_(OFF_MESSAGE), 403)
    try:
        bill = int(request.GET["bill"])
        amount = Decimal(request.GET["amount"])
        if not 0 < bill <= MAX_ID or not amount.is_finite() or not 0 < amount <= Decimal("999999999999.99") \
                or amount != amount.quantize(Decimal(".01")):
            raise ValueError
    except (KeyError, ValueError, InvalidOperation):
        return _refused(_("Enter a bill or serial and an amount with at most two decimals."), 400)
    method = "value" if request.GET.get("method") == "value" else "equal"
    with connection.cursor() as cursor:
        # With automatic serials, the shares are added up by bill line.
        cursor.execute("SELECT auto_serial_preview_json(%s, %s, %s)" if auto_serials_enabled(request)
                       # With some items kept by quantity, one row for each of their lines.
                       else "SELECT auto_serial_items_preview_json(%s, %s, %s)" if auto_serial_items_enabled(request)
                       else "SELECT landed_cost_preview_json(%s, %s, %s)", [bill, amount, method])
        result = _loaded(cursor.fetchone()[0])
    if result is None:
        return _refused(_("That purchase bill was not found."), 404)
    return JsonResponse({"ok": True, **result})


@login_required
@never_cache
@require_POST
def check_serials(request, kind, entry_id):
    if not _gate(request, kind, entry_id, attach=True)[1]:
        return _refused(_(OFF_MESSAGE), 403)
    if auto_serials_enabled(request):
        return _refused(_(BILLS_ONLY), 403)
    try:
        serials = json.loads(request.body)["serials"]
        if not isinstance(serials, list) or not 0 < len(serials) <= MAX_TARGETS \
                or not all(isinstance(serial, str) and 0 < len(serial) <= 100 for serial in serials):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return _refused(_("Scan or paste between 1 and 1000 serials."), 400)
    # A generated number is a serial nobody has: it is looked up as an empty one, and comes back not found.
    serials = ["" if not_typed(request, serial) else serial for serial in serials]
    with connection.cursor() as cursor:
        cursor.execute("SELECT landed_cost_serials_json(%s::text[])", [serials])
        return JsonResponse({"ok": True, "serials": _loaded(cursor.fetchone()[0])})
