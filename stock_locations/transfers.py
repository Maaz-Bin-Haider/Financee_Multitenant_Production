"""Stock transfers: ship stock from one location, receive it at another.

Thin wrappers: what may be shipped, received, undone or cancelled is decided by
the tenant SQL from ``tenancy/sql/add_stock_locations.sql``. A transfer never
posts and never changes stock; it only says where a serial is.
"""

from datetime import date
import json
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.http import JsonResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from financee.db_errors import allocation_database_message

from .views import MAX_ID, OFF_MESSAGE, _loaded, _locations, location_state, locations_enabled, refused, view_only

MAX_SERIALS = 1000
LIST_LIMIT = 200
STATUSES = ("in_shipping", "received", "cancelled")
SHIP_DENIED = gettext_noop("You do not have permission to ship stock between locations.")
RECEIVE_DENIED = gettext_noop("You do not have permission to receive shipped stock.")
FAILED = gettext_noop("Unable to save. Refresh and try again.")
# Refusals the database words itself and that carry no name or number; listed so the catalogues hold them.
DATABASE_MESSAGES = (
    gettext_noop("Enter a ship date and between 1 and 1000 serials, and a note of at most 500 characters."),
    gettext_noop("Choose two different active locations."),
    gettext_noop("That transfer was not found. Refresh and try again."),
    gettext_noop("Serials can be added only while every piece of the transfer is still in shipping. "
                 "Create a new transfer for more stock."),
    gettext_noop("Enter a ship date, and a note of at most 500 characters."),
    gettext_noop("The ship date cannot change after a piece has been received."),
    gettext_noop("The receive date cannot be before the ship date."),
    gettext_noop("Nothing on this transfer is waiting to be received."),
    gettext_noop("Choose the serials and enter a reason of at most 500 characters."),
    gettext_noop("Enter a reason of at most 500 characters."),
    gettext_noop("Nothing on this transfer is in shipping."),
    gettext_noop("This request was already used for a different change. Refresh and try again."),
    gettext_noop("Scan or paste between 1 and 1000 serials."),
)
# Text the transfers script shows; translated with the page.
LABELS = {
    "in_shipping": gettext_noop("In shipping"),
    "received": gettext_noop("Received"),
    "cancelled": gettext_noop("Cancelled"),
    "removed": gettext_noop("Removed from its bill"),
    "returned": gettext_noop("Returned to vendor"),
    "sold": gettext_noop("Sold"),
    "dropped": gettext_noop("No longer in stock"),
    "all": gettext_noop("All"),
    "open": gettext_noop("Open"),
    "close": gettext_noop("Close"),
    "none": gettext_noop("No transfers here."),
    "newest": gettext_noop("The newest %(count)s transfers are shown."),
    "pieces": gettext_noop("Pieces: %(count)s"),
    "transfer": gettext_noop("Transfer"),
    "from": gettext_noop("From location"),
    "to": gettext_noop("To location"),
    "ship_date": gettext_noop("Ship date"),
    "shipped_by": gettext_noop("Shipped by"),
    "note": gettext_noop("Transfer note"),
    "serial": gettext_noop("Serial"),
    "status": gettext_noop("Status"),
    "received_on": gettext_noop("Received on"),
    "received_line": gettext_noop("%(date)s by %(user)s"),
    "tick_all": gettext_noop("Tick every serial"),
    "tick": gettext_noop("Tick serial %(serial)s"),
    "receive_ticked": gettext_noop("Receive ticked (%(count)s)"),
    "receive_all": gettext_noop("Receive all in shipping (%(count)s)"),
    "reason": gettext_noop("Reason"),
    "reason_needed": gettext_noop("Enter a reason."),
    "cancel_ticked": gettext_noop("Cancel ticked (%(count)s)"),
    "cancel_all": gettext_noop("Cancel all not received (%(count)s)"),
    "cancel_title": gettext_noop("Cancel these pieces?"),
    "cancel_text": gettext_noop("Pieces taken off this transfer: %(count)s. They count at %(location)s again. "
                                "Received pieces are not touched."),
    "cancel_confirm": gettext_noop("Cancel pieces"),
    "keep": gettext_noop("Keep"),
    "undo_ticked": gettext_noop("Undo receipt (%(count)s)"),
    "undo_title": gettext_noop("Undo this receipt?"),
    "undo_text": gettext_noop("Pieces put back in shipping on this transfer: %(count)s."),
    "undo_confirm": gettext_noop("Undo receipt"),
    "add_serials": gettext_noop("Add serials"),
    "add_hint": gettext_noop("More serials can join until the first piece is received."),
    "serials_hint": gettext_noop("Scan or paste serials, one per line."),
    "add": gettext_noop("Add to transfer"),
    "save_changes": gettext_noop("Save changes"),
    "date_fixed": gettext_noop("The ship date is fixed once a piece has been received."),
    "slip": gettext_noop("Transfer slip (PDF)"),
    "slip_title": gettext_noop("STOCK TRANSFER SLIP"),
    "slip_item": gettext_noop("ITEM"),
    "slip_quantity": gettext_noop("QTY"),
    "slip_serials": gettext_noop("SERIALS"),
    "slip_total": gettext_noop("Total pieces: %(count)s"),
    "slip_sender": gettext_noop("Sent by (name and signature)"),
    "slip_receiver": gettext_noop("Received by (name and signature)"),
    "ship": gettext_noop("Ship (%(count)s)"),
    "ready": gettext_noop("Ready to ship: %(count)s"),
    "problems": gettext_noop("Cannot be shipped: %(count)s"),
    "checking": gettext_noop("Checking…"),
    "missing": gettext_noop("%(serial)s was not found."),
    "not_in_stock": gettext_noop("%(serial)s is not in stock."),
    "already_shipping": gettext_noop("%(serial)s is already in shipping on transfer %(transfer)s."),
    "elsewhere": gettext_noop("%(serial)s is at %(location)s, not at the location this transfer ships from."),
    "two_needed": gettext_noop("Add a second location before shipping stock."),
    "shipped": gettext_noop("Transfer %(transfer)s saved."),
    "saved": gettext_noop("Saved."),
    "received_done": gettext_noop("Receipt saved."),
    "failed": FAILED,
    "load_failed": gettext_noop("The transfers could not be loaded. Refresh and try again."),
}


def _allowed(request, permission):
    return bool(getattr(request, "tenant_is_active", False) and request.user.has_perm("auth." + permission))


def can_see(request):
    return _allowed(request, "view_stock_transfer")


def can_ship(request):
    """Ship, change a transfer before its first receipt, cancel pieces in shipping."""
    return can_see(request) and _allowed(request, "create_stock_transfer") and not view_only(request)


def can_receive(request):
    """Receive pieces and undo a receipt."""
    return can_see(request) and _allowed(request, "receive_stock_transfer") and not view_only(request)


def page_data(request, enabled):
    """What the transfers script needs, or None for a user who may not see transfers."""
    if not can_see(request):
        return None
    return {
        "can_ship": enabled and can_ship(request),
        "can_receive": enabled and can_receive(request),
        "company": getattr(getattr(request, "tenant_company", None), "name", ""),
        "limit": LIST_LIMIT,
        "list_url": reverse("stock_locations:transfers"),
        "detail_url": reverse("stock_locations:transfer", args=[0]),
        "check_url": reverse("stock_locations:check_serials"),
        "create_url": reverse("stock_locations:create_transfer"),
        "step_url": reverse("stock_locations:transfer_step", args=[0, "step"]),
        "labels": {key: _(text) for key, text in LABELS.items()},
    }


def _body(request):
    body = json.loads(request.body)
    if not isinstance(body, dict):
        raise ValueError
    return body


def _serials(value):
    if not isinstance(value, list) or not 0 < len(value) <= MAX_SERIALS:
        raise ValueError
    serials = [serial.strip() if isinstance(serial, str) else "" for serial in value]
    if not all(0 < len(serial) <= 100 for serial in serials):
        raise ValueError
    return serials


def _some_serials(value):
    """The named serials, or None for every piece the step can act on."""
    return None if value is None else _serials(value)


def _day(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError
    return date.fromisoformat(value).isoformat()


def _key(value):
    if not isinstance(value, str):
        raise ValueError
    return str(uuid.UUID(value))


def _text(value):
    """A note or a reason. The database refuses one that is too long, in words."""
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > 2000:
        raise ValueError
    return value


def _location(value):
    if type(value) is not int or not 0 < value <= MAX_ID:
        raise ValueError
    return value


def _named(transfer):
    """The transfer with user names in place of user ids."""
    if transfer:
        ids = {transfer.get("created_by")} | {line.get("received_by") for line in transfer["lines"]}
        names = dict(get_user_model().objects.filter(pk__in=[pk for pk in ids if pk])
                     .values_list("pk", "username"))
        transfer["created_by"] = names.get(transfer.get("created_by"), "")
        for line in transfer["lines"]:
            line["received_by"] = names.get(line.get("received_by"), "")
    return transfer


def _may_read(request):
    """Transfers stay readable while the option is switched off: what is recorded stays."""
    return location_state(request)[0] and can_see(request)


@login_required
@never_cache
@require_GET
def transfers(request):
    """The newest transfers, optionally only those in one state."""
    if not _may_read(request):
        return refused(_("You do not have permission to see stock transfers."), 403)
    status = request.GET.get("status") or None
    if status is not None and status not in STATUSES:
        return refused(_("Choose a transfer status from the list."), 400)
    with connection.cursor() as cursor:
        cursor.execute("SELECT stock_location_transfers_json(%s, %s)", [status, LIST_LIMIT])
        return JsonResponse({"ok": True, "transfers": _loaded(cursor.fetchone()[0])})


@login_required
@never_cache
@require_GET
def transfer(request, transfer_id):
    if not _may_read(request):
        return refused(_("You do not have permission to see stock transfers."), 403)
    found = None
    if 0 < transfer_id <= MAX_ID:
        with connection.cursor() as cursor:
            cursor.execute("SELECT stock_location_transfer_json(%s)", [transfer_id])
            found = _named(_loaded(cursor.fetchone()[0]))
    if not found:
        return refused(_("That transfer was not found. Refresh and try again."), 404)
    return JsonResponse({"ok": True, "transfer": found})


@login_required
@never_cache
@require_POST
def check_serials(request):
    """Where each entered serial is, so the screen can say what can be shipped before anything is saved."""
    if not can_ship(request):
        return refused(_(SHIP_DENIED), 403)
    if not locations_enabled(request):
        return refused(_(OFF_MESSAGE), 403)
    try:
        serials = _serials(_body(request).get("serials"))
    except (ValueError, TypeError, AttributeError):
        return refused(_("Scan or paste between 1 and 1000 serials."), 400)
    with connection.cursor() as cursor:
        cursor.execute("SELECT stock_location_serials_json(%s::text[])", [serials])
        return JsonResponse({"ok": True, "serials": _loaded(cursor.fetchone()[0])})


def _write(request, allowed, denied, statement, values):
    """One transfer step in one transaction; `values` reads the request into the statement's values."""
    if not allowed(request):
        return refused(_(denied), 403)
    if not locations_enabled(request):
        return refused(_(OFF_MESSAGE), 403)
    try:
        arguments = values(_body(request))
    except (ValueError, TypeError, AttributeError):
        return refused(_(FAILED), 400)
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(statement, arguments)
            saved = _named(_loaded(cursor.fetchone()[0]))
            return JsonResponse({"ok": True, "transfer": saved, "locations": _locations(cursor)})
    except DatabaseError as exc:
        curated = allocation_database_message(exc)
        return refused(curated or _(FAILED), 409 if curated else 400)


@login_required
@never_cache
@require_POST
def create_transfer(request):
    """Ship serials from one location to another."""
    actor = request.user.pk
    return _write(
        request, can_ship, SHIP_DENIED,
        "SELECT create_stock_location_transfer(%s, %s, %s::date, %s, %s::text[], %s, %s::uuid)",
        lambda body: [_location(body.get("from_id")), _location(body.get("to_id")), _day(body.get("ship_date")),
                      _text(body.get("note")), _serials(body.get("serials")), actor, _key(body.get("request_key"))])


# step: (who may, the refusal otherwise, the statement, the request's values after the transfer and before the actor)
STEPS = {
    "add": (can_ship, SHIP_DENIED,
            "SELECT add_stock_location_transfer_serials(%s, %s::text[], %s, %s::uuid)",
            lambda body: ([_serials(body.get("serials"))], [_key(body.get("request_key"))])),
    "update": (can_ship, SHIP_DENIED,
               "SELECT update_stock_location_transfer(%s, %s::date, %s, %s)",
               lambda body: ([_day(body.get("ship_date")), _text(body.get("note"))], [])),
    "receive": (can_receive, RECEIVE_DENIED,
                "SELECT receive_stock_location_transfer(%s, %s::text[], %s::date, %s, %s::uuid)",
                lambda body: ([_some_serials(body.get("serials")), _day(body.get("received_on"))],
                              [_key(body.get("request_key"))])),
    "undo": (can_receive, RECEIVE_DENIED,
             "SELECT undo_stock_location_receipt(%s, %s::text[], %s, %s, %s::uuid)",
             lambda body: ([_serials(body.get("serials")), _text(body.get("reason"))],
                           [_key(body.get("request_key"))])),
    "cancel": (can_ship, SHIP_DENIED,
               "SELECT cancel_stock_location_transfer(%s, %s::text[], %s, %s, %s::uuid)",
               lambda body: ([_some_serials(body.get("serials")), _text(body.get("reason"))],
                             [_key(body.get("request_key"))])),
}


@login_required
@never_cache
@require_POST
def transfer_step(request, transfer_id, step):
    """Add serials, change the date or note, receive, undo a receipt, or cancel pieces in shipping."""
    if step not in STEPS or not 0 < transfer_id <= MAX_ID:
        return refused(_("That transfer was not found. Refresh and try again."), 404)
    allowed, denied, statement, read = STEPS[step]
    actor = request.user.pk

    def values(body):
        before, after = read(body)
        return [transfer_id, *before, actor, *after]
    return _write(request, allowed, denied, statement, values)
