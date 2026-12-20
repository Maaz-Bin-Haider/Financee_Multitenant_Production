"""Shipping entered on a purchase bill, for the purchase screen.

Thin: what a bill's shipping is, the voucher it posts and every refusal live in
the tenant SQL (``save_landed_cost_bill_shipping`` and
``release_landed_cost_bill_shipping``). This module hands the request's lines
and "Paid from" choice to them inside the purchase view's own transaction,
checks the user's rights over the kind of voucher that was touched before that
transaction commits, and words the result.
"""

from decimal import Decimal, InvalidOperation
import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.http import JsonResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop, pgettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auto_serial_items.documents import shipping_by_kind
from financee.db_errors import allocation_database_message

from .views import VOUCHERS, can_view, source_url

MAX_ID = 9223372036854775807
SAVE = "SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)"
RELEASE = "SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s)"
# Shipping paid from Cash is a payment and from a bank account a contra entry: (company switch, permission, refusal).
RIGHTS = {
    "payment": ("payments", "auth.create_payment", gettext_noop(
        "Shipping paid from Cash is a payment, and you do not have permission to create payments.")),
    "contra": ("contra", "auth.create_contra_entry", gettext_noop(
        "Shipping paid from a bank account is a contra entry, and you do not have permission to create contra entries.")),
}
# Text the purchase screen's script shows; translated with the page.
LABELS = {
    "per_piece": gettext_noop("Shipping per piece"),
    "line_total": gettext_noop("Shipping"),
    "vendor": gettext_noop("The vendor on this bill"),
    "other": gettext_noop("Another party…"),
    "banks": gettext_noop("Bank accounts"),
    "posts_to": gettext_noop("Posts to %(account)s."),
    "taken": gettext_noop("Shipping %(amount)s will be taken from %(account)s."),
    "owed": gettext_noop("Shipping %(amount)s will be added to what you owe %(account)s."),
    "was_taken": gettext_noop("Shipping %(amount)s was taken from %(account)s."),
    "was_owed": gettext_noop("Shipping %(amount)s was added to what you owe %(account)s."),
    "choose": gettext_noop("Choose who pays the shipping."),
    "choose_vendor": gettext_noop("Choose the vendor first, or another account for \"Paid from\"."),
    "confirm_title": gettext_noop("Confirm shipping"),
    "confirm_remove": gettext_noop("The shipping on this bill will be removed, and its voucher with it."),
    "confirm_yes": gettext_noop("Yes, save"),
    "invalid": gettext_noop("Enter shipping per piece as zero or more, with at most two decimals."),
    "voucher": gettext_noop("Posted as %(reference)s"),
    "loading": gettext_noop("The shipping on this bill is still loading. Try again in a moment."),
    "load_failed": gettext_noop("The shipping on this bill could not be loaded. Reload the page before saving."),
    "delete_note": gettext_noop("Its shipping voucher %(reference)s will be deleted with it."),
    "printed_taken": gettext_noop("Shipping, paid from %(account)s:"),
    "printed_owed": gettext_noop("Shipping, owed to %(account)s:"),
    "printed_note": gettext_noop("Shipping is not part of the invoice amount."),
}


def shipping_enabled(request):
    """Whether this request's company has shipping on purchase bills switched on."""
    cached = getattr(request, "_landed_cost_bill_shipping", None)
    if cached is None:
        cached = False
        if getattr(request, "tenant_is_active", False):
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('landed_cost_settings') IS NOT NULL")
                if cursor.fetchone()[0]:
                    cursor.execute("SELECT landed_cost_bill_shipping_enabled()")
                    cached = bool(cursor.fetchone()[0])
        request._landed_cost_bill_shipping = cached
    return cached


def shipping_saved(request, data):
    """Whether the bill this request names has shipping entered on it."""
    if not getattr(request, "tenant_is_active", False):
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('landed_cost_bill_shipping') IS NOT NULL")
        if not cursor.fetchone()[0]:
            return False
        cursor.execute("SELECT EXISTS (SELECT 1 FROM landed_cost_bill_shipping WHERE purchase_invoice_id = %s)",
                       [data.get("purchase_id")])
        return cursor.fetchone()[0]


def voucher_rights(request):
    """Which kinds of voucher this user may post shipping as. A charge to a party needs no more than the bill does."""
    company = getattr(request, "tenant_company", None)
    return {kind: bool(company and company.feature_enabled(feature) and request.user.has_perm(permission))
            for kind, (feature, permission, _message) in RIGHTS.items()}


def money(value):
    return f"{Decimal(str(value)):,.2f}"


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else value


class BillShipping:
    """One purchase request's shipping: its lines carry the rates, ``shipping.paid_from`` who pays."""

    def __init__(self, request, data):
        sent = data.get("shipping")
        self.request = request
        # A page loaded before shipping was switched on does not send it, and must not clear it.
        self.sent = isinstance(sent, dict)
        self.paid_from = sent.get("paid_from") if self.sent else None

    def _call(self, cursor, sql, params):
        try:
            cursor.execute(sql, params)
        except DatabaseError as exc:
            curated = allocation_database_message(exc)
            if curated is None:
                raise
            raise ValidationError(curated) from exc
        result = _loaded(cursor.fetchone()[0])
        rights = voucher_rights(self.request)
        for kind in result["touched"]:
            if not rights.get(kind, True):
                # Raised inside the caller's transaction, so what was just posted is rolled back.
                raise ValidationError(_(RIGHTS[kind][2]))
        return result

    def _has_shipping(self, cursor, bill_id):
        cursor.execute("SELECT EXISTS (SELECT 1 FROM landed_cost_bill_shipping WHERE purchase_invoice_id = %s)",
                       [bill_id])
        return cursor.fetchone()[0]

    def release(self, cursor, bill_id, items_json):
        """Before the bill is rewritten (with its new lines) or deleted (with None)."""
        if items_json is not None and not self.sent:
            if self._has_shipping(cursor, bill_id):
                raise ValidationError(_("This bill has shipping entered on it. Reload the page, then save again."))
            return
        self._call(cursor, RELEASE, [bill_id, items_json, self.request.user.pk])

    def save(self, cursor, bill_id, items_json):
        """After the bill is written. Returns the sentence to add to the success message, or nothing."""
        if not self.sent:
            return ""
        paid_from = self.paid_from if isinstance(self.paid_from, dict) else None
        result = self._call(cursor, SAVE, [bill_id, items_json, None if paid_from is None else json.dumps(paid_from),
                                           self.request.user.pk])
        return _note(result)

    def save_alone(self, bill_id, items):
        """When the bill itself did not change: only its shipping is saved, in its own transaction."""
        if not self.sent:
            return ""
        with transaction.atomic(), connection.cursor() as cursor:
            return self.save(cursor, bill_id, json.dumps(items))


def _note(result):
    if not result["changed"]:
        return ""
    saved = result["saved"]
    if saved is None:
        return _("The shipping on this bill was removed.")
    values = {"amount": money(saved["total"]), "reference": saved["voucher"]["reference_no"],
              "account": saved["paid_from"]["party"]}
    if saved["voucher"]["kind"] == "payment":
        return _("Shipping %(amount)s was taken from Cash (%(reference)s).") % values
    if saved["voucher"]["kind"] == "contra":
        return _("Shipping %(amount)s was taken from %(account)s (%(reference)s).") % values
    return _("Shipping %(amount)s was added to what you owe %(account)s (%(reference)s).") % values


def with_shipping(message, note):
    """The purchase screen's own success message, followed by what happened to the shipping, if anything did."""
    if not note:
        return message
    message = message.rstrip()
    return f"{message}{'' if message.endswith(('.', '!', '۔', '।')) else '.'} {note}"


def _asks_for_shipping(data):
    """Whether any line of the request carries a shipping amount other than nothing or zero."""
    for item in data.get("items") or []:
        rate = str((item.get("shipping") if isinstance(item, dict) else "") or "").strip()
        try:
            if rate and Decimal(rate) != 0:
                return True
        except InvalidOperation:
            return True
    return False


def bill_shipping(request, data):
    """The shipping step for a purchase request, or None while the company has it switched off.

    Switched off, a request that still carries a shipping amount (a page left open from before) is
    refused: an amount is never dropped silently. A bill that has shipping can still be deleted.
    """
    if shipping_enabled(request) or (data.get("action") == "delete" and shipping_saved(request, data)):
        return BillShipping(request, data)
    if data.get("action") != "delete" and _asks_for_shipping(data):
        raise ValidationError(_("Shipping on purchase bills is switched off for this company."))
    return None


def page_data(request):
    """What the purchase screen needs to offer shipping, or None when there is nothing to offer."""
    company = getattr(request, "tenant_company", None)
    if not (company and company.feature_enabled("purchases") and request.user.has_perm("auth.view_purchase")
            and shipping_enabled(request)):
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT landed_cost_bill_shipping_json(NULL)")
        options = _loaded(cursor.fetchone()[0])
    rights = voucher_rights(request)
    return {
        "shipping_party": options["shipping_party"],
        "default": options["default"],
        "banks": options["banks"] if rights["contra"] else [],
        "can": {"cash": rights["payment"], "bank": rights["contra"]},
        "saved_url": reverse("landed_cost:bill_shipping", args=(0,)),
        "party_search_url": reverse("parties:autocomplete_party"),
        # "Cash" has its own context, so other screens that show the word are not touched.
        "labels": {**{key: _(text) for key, text in LABELS.items()}, "cash": pgettext("paid from", "Cash")},
    }


@login_required
@never_cache
@require_GET
def saved_shipping(request, bill_id):
    """A saved bill's rate per serial, who pays and the voucher, for the purchase screen."""
    company = getattr(request, "tenant_company", None)
    if not (company and company.feature_enabled("purchases") and request.user.has_perm("auth.view_purchase")
            and shipping_enabled(request)):
        return JsonResponse({"ok": False, "message": _("Shipping on purchase bills is not available.")}, status=403)
    if not 0 < bill_id <= MAX_ID:
        return JsonResponse({"ok": False, "message": _("That purchase bill was not found.")}, status=404)
    with connection.cursor() as cursor:
        cursor.execute("SELECT landed_cost_bill_shipping_json(%s)->'saved'", [bill_id])
        saved = _loaded(cursor.fetchone()[0])
    if saved:
        kind, number = saved["voucher"]["kind"], saved["voucher"]["id"]
        # A payment or contra entry opens on its own screen; a charge to a party has no screen of its own.
        saved["voucher"]["url"] = source_url(kind, number) if kind in VOUCHERS and can_view(request, kind) else None
        # A company that keeps some items by quantity reads those lines' rates by line, not by serial.
        saved = shipping_by_kind(request, bill_id, saved)
    return JsonResponse({"ok": True, "saved": saved})
