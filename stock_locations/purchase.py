"""The location a purchase bill or an opening stock load is bought into.

Thin: which location a bill has, when it can still be changed and every refusal
live in the tenant SQL (``set_stock_location_bill``). This module hands the
request's choice to it inside the caller's own transaction and words the
result. While the company has stock locations switched off it does nothing.
"""

import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.http import JsonResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from financee.db_errors import allocation_database_message

from .views import MAX_ID, OFF_MESSAGE, _loaded, locations_enabled, refused, view_only

SET = "SELECT set_stock_location_bill(%s, %s, %s)"
# Text the Location box's script shows; translated with the page.
LABELS = {
    "location": gettext_noop("Location"),
    "inactive": gettext_noop("%(name)s (inactive)"),
    "locked": gettext_noop("Serial %(serial)s of this bill has been shipped, so its location can no longer be "
                           "changed here. Move the stock with a transfer."),
    "load_failed": gettext_noop("The location of this bill could not be loaded. Saving will leave it as it is."),
    "save": gettext_noop("Save"),
    "saved": gettext_noop("The location was saved."),
    "failed": gettext_noop("Unable to save. Refresh and try again."),
}
# Who may see a bill's location: whoever may open the screen the bill is on.
SCREENS = {
    "purchase": ("purchases", "auth.view_purchase"),
    "opening": ("opening_stock", "auth.view_opening_stock"),
}


def _location_id(value):
    """The location a request names: None for none, or a whole number."""
    if value is None or value == "":
        return None
    if type(value) is int and 0 < value <= MAX_ID:
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit() and 0 < int(value) <= MAX_ID:
        return int(value)
    raise ValidationError(_("Choose a location from the list."))


class BillLocation:
    """One request's location for its bill. A request that names none leaves the bill as it is."""

    def __init__(self, request, location_id):
        self.request = request
        self.location_id = location_id

    def save(self, cursor, bill_id):
        """Inside the caller's transaction. On an existing bill this runs before the bill is rewritten.

        Returns the sentence to add to the success message when an existing bill moved, or nothing.
        """
        cursor.execute("SELECT stock_location_bill_json(%s)", [bill_id])
        before = _loaded(cursor.fetchone()[0])
        try:
            cursor.execute(SET, [bill_id, self.location_id, self.request.user.pk])
        except DatabaseError as exc:
            curated = allocation_database_message(exc)
            if curated is None:
                raise
            raise ValidationError(curated) from exc
        after = _loaded(cursor.fetchone()[0])
        if before and before["recorded"] and before["location_id"] != after["location_id"]:
            return _("The location of this bill is now %(location)s.") % {"location": after["location"]}
        return ""

    def save_alone(self, bill_id):
        """When the bill itself did not change: only its location is saved, in its own transaction."""
        if self.location_id is None:
            return ""
        with transaction.atomic(), connection.cursor() as cursor:
            return self.save(cursor, bill_id)


def bill_location(request, data):
    """The location step for a purchase or opening stock request, or None while the option is off.

    Switched off, a request that still names a location (a page left open from before) is refused:
    a choice is never dropped silently.
    """
    chosen = _location_id(data.get("location_id") if isinstance(data, dict) else None)
    if locations_enabled(request):
        return BillLocation(request, chosen)
    if chosen is not None and data.get("action") != "delete":
        raise ValidationError(_(OFF_MESSAGE))
    return None


def _may_see(request, screen):
    feature, permission = SCREENS[screen]
    company = getattr(request, "tenant_company", None)
    return bool(company and getattr(request, "tenant_is_active", False)
                and company.feature_enabled(feature) and request.user.has_perm(permission))


def page_data(request, screen):
    """What a bill screen needs to offer the Location box, or None when there is nothing to offer."""
    if not (_may_see(request, screen) and locations_enabled(request)):
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT location_id, location_name, is_default FROM stock_locations "
                       "WHERE is_active ORDER BY upper(location_name)")
        rows = cursor.fetchall()
    return {
        "screen": screen,
        "locations": [{"id": row[0], "name": row[1]} for row in rows],
        "default_id": next((row[0] for row in rows if row[2]), None),
        "lookup_url": reverse("stock_locations:bill", args=(screen, 0)),
        "change_url": (reverse("stock_locations:opening_location", args=(0,))
                       if screen == "opening" and request.user.has_perm("auth.create_opening_stock")
                       and not view_only(request) else None),
        "labels": {key: _(text) for key, text in LABELS.items()},
    }


@login_required
@never_cache
@require_GET
def bill(request, screen, bill_id):
    """A saved bill's location, and the serial that fixes it if one of its serials has been shipped."""
    if screen not in SCREENS or not _may_see(request, screen) or not locations_enabled(request):
        return refused(_("The location of this bill is not available."), 403)
    if not 0 < bill_id <= MAX_ID:
        return refused(_("That purchase bill was not found."), 404)
    with connection.cursor() as cursor:
        cursor.execute("SELECT stock_location_bill_json(b.purchase_invoice_id) FROM purchaseinvoices b "
                       "WHERE b.purchase_invoice_id = %s AND COALESCE(b.is_opening, false) = %s",
                       [bill_id, screen == "opening"])
        row = cursor.fetchone()
    if row is None:
        return refused(_("That purchase bill was not found."), 404)
    return JsonResponse({"ok": True, "bill": _loaded(row[0])})


@login_required
@never_cache
@require_POST
def opening_location(request, bill_id):
    """Correct the location of an opening stock load, which has no edit screen of its own."""
    if not (_may_see(request, "opening") and request.user.has_perm("auth.create_opening_stock")) or view_only(request):
        return refused(_("You do not have permission to change the location of opening stock."), 403)
    if not locations_enabled(request):
        return refused(_(OFF_MESSAGE), 403)
    try:
        chosen = _location_id(json.loads(request.body).get("location_id"))
        if chosen is None or not 0 < bill_id <= MAX_ID:
            raise ValueError
    except (ValueError, TypeError, AttributeError, ValidationError):
        return refused(_("Choose a location from the list."), 400)
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM purchaseinvoices WHERE purchase_invoice_id = %s AND is_opening", [bill_id])
            if cursor.fetchone() is None:
                return refused(_("Opening stock entry not found."), 404)
            cursor.execute(SET, [bill_id, chosen, request.user.pk])
            return JsonResponse({"ok": True, "bill": _loaded(cursor.fetchone()[0])})
    except DatabaseError as exc:
        curated = allocation_database_message(exc)
        return refused(curated or _("Unable to save. Refresh and try again."), 409 if curated else 400)
