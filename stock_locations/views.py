"""Stock locations: where each serial is, and the company's list of locations.

Thin wrappers: the tracking rule and every refusal live in the tenant SQL from
``tenancy/sql/add_stock_locations.sql``. A location never posts and never
changes stock.
"""

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.http import HttpResponseNotFound, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from financee.db_errors import allocation_database_message

MAX_ID = 9223372036854775807
OFF_MESSAGE = gettext_noop("Stock locations are switched off for this company.")
# Refusals the database words itself and that carry no name or number; listed so the catalogues hold them.
DATABASE_MESSAGES = (
    OFF_MESSAGE,
    gettext_noop("Enter a location name."),
    gettext_noop("A location name can have at most 60 characters."),
    gettext_noop("That location was not found. Refresh and try again."),
    gettext_noop("The starting location cannot be deactivated."),
    gettext_noop("Choose another default for new bills before deactivating this location."),
    gettext_noop("Only an active location can be the default for new bills."),
    gettext_noop("That purchase bill was not found."),
)
# Text the locations screen's script shows; translated with the page.
LABELS = {
    "starting": gettext_noop("Starting location"),
    "default": gettext_noop("Default for new bills"),
    "active": gettext_noop("Active"),
    "inactive": gettext_noop("Inactive"),
    "rename": gettext_noop("Rename"),
    "save": gettext_noop("Save"),
    "cancel": gettext_noop("Cancel"),
    "make_default": gettext_noop("Make default"),
    "deactivate": gettext_noop("Deactivate"),
    "activate": gettext_noop("Activate"),
    "deactivate_title": gettext_noop("Deactivate this location?"),
    "deactivate_text": gettext_noop("%(name)s will no longer be offered for new bills or transfers. Its history stays."),
    "added": gettext_noop("Location added."),
    "saved": gettext_noop("Saved."),
    "name_needed": gettext_noop("Enter a location name."),
    "none": gettext_noop("No locations yet."),
    "failed": gettext_noop("Unable to save. Refresh and try again."),
}


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else value


def location_state(request):
    """(the company has location records, the option is switched on) for the request's company."""
    cached = getattr(request, "_stock_location_state", None)
    if cached is None:
        cached = (False, False)
        if getattr(request, "tenant_is_active", False):
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('stock_location_settings') IS NOT NULL")
                if cursor.fetchone()[0]:
                    cursor.execute("SELECT enabled FROM stock_location_settings")
                    row = cursor.fetchone()
                    cached = (row is not None, bool(row and row[0]))
        request._stock_location_state = cached
    return cached


def locations_enabled(request):
    return location_state(request)[1]


def view_only(request):
    return request.user.groups.filter(name="view_only_users").exists()


def can_open(request):
    """The stock locations screen: for anyone who may see transfers or manage the list of locations."""
    return bool(getattr(request, "tenant_is_active", False)
                and (request.user.has_perm("auth.view_stock_transfer")
                     or request.user.has_perm("auth.manage_stock_locations")))


def can_manage(request):
    return bool(getattr(request, "tenant_is_active", False)
                and request.user.has_perm("auth.manage_stock_locations") and not view_only(request))


def refused(message, status):
    return JsonResponse({"ok": False, "message": message}, status=status)


def _locations(cursor):
    cursor.execute("SELECT stock_locations_json()")
    return _loaded(cursor.fetchone()[0])


@login_required
@never_cache
@require_GET
def page(request):
    """The company's locations with the stock at each. Read only while the option is switched off."""
    recorded, enabled = location_state(request)
    if not recorded:
        # Returned, not raised: the tenant middleware reports any raised exception as a server error.
        return HttpResponseNotFound(_("This company does not track stock locations."))
    if not can_open(request):
        messages.error(request, _("Access Denied!"))
        return redirect("home:home")
    with connection.cursor() as cursor:
        locations = _locations(cursor)
    manage = enabled and can_manage(request)
    from .transfers import page_data as transfers_data  # that module builds on this one
    transfers = transfers_data(request, enabled)
    return render(request, "stock_locations/page.html", {
        "enabled": enabled, "can_manage": manage, "transfers": transfers,
        "page_data": {
            "locations": locations, "can_manage": manage, "transfers": transfers,
            "locations_url": reverse("stock_locations:locations"),
            "save_url": reverse("stock_locations:save_location"),
            "labels": {key: _(text) for key, text in LABELS.items()},
        },
    })


@login_required
@never_cache
@require_GET
def locations(request):
    if not location_state(request)[0] or not can_open(request):
        return refused(_("You do not have permission to see stock locations."), 403)
    with connection.cursor() as cursor:
        return JsonResponse({"ok": True, "locations": _locations(cursor)})


@login_required
@never_cache
@require_POST
def save_location(request):
    """Add a location, or rename, activate, deactivate or make default an existing one."""
    if not can_manage(request):
        return refused(_("You do not have permission to manage stock locations."), 403)
    if not locations_enabled(request):
        return refused(_(OFF_MESSAGE), 403)
    try:
        body = json.loads(request.body)
        change = {key: body[key] for key in ("id", "name", "active", "default") if key in body}
        if not change or ("id" in change and (type(change["id"]) is not int or not 0 < change["id"] <= MAX_ID)) \
                or ("name" in change and (not isinstance(change["name"], str) or len(change["name"]) > 200)) \
                or any(type(change[key]) is not bool for key in ("active", "default") if key in change):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return refused(_("Enter a location name."), 400)
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT save_stock_location(%s::jsonb, %s)", [json.dumps(change), request.user.pk])
            return JsonResponse({"ok": True, "locations": _loaded(cursor.fetchone()[0])})
    except DatabaseError as exc:
        curated = allocation_database_message(exc)
        return refused(curated or _("Unable to save. Refresh and try again."), 409 if curated else 400)
