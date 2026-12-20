"""How an item's stock is kept, on the item pages of a company that keeps some items by quantity.

The choice lives in the company's schema and every rule about it in the tenant SQL
(``set_auto_serial_items_kind``): an item is kept by serial number unless it is chosen to be kept by
quantity, and the choice stays once the item has been bought. Every function here does nothing for a
company without the option, so its item pages and their answers are what they always were.
"""

import contextlib
import logging

from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.http import JsonResponse
from django.utils.translation import gettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .state import as_json, auto_serial_items_enabled, database_refusal, quantity_names

logger = logging.getLogger(__name__)

CHOICES = {"serial": False, "quantity": True}


def item_save(request):
    """Around an item's save: for a company whose items carry the choice, the item and its choice are
    saved together or not at all; for any other company, nothing at all."""
    return transaction.atomic() if auto_serial_items_enabled(request) else contextlib.nullcontext()


def save_stock_kept(request, cursor, item_id=None, item_name=None):
    """Save the choice the item form sent, inside ``item_save``. Returns a refusal to show, or None.
    A form without the choice (any other company's, or an item whose choice is locked) changes nothing."""
    chosen = request.POST.get("stock_kept")
    if chosen not in CHOICES or not auto_serial_items_enabled(request):
        return None
    try:
        with transaction.atomic():
            if item_id is None:
                cursor.execute("SELECT item_id_for_name(%s)", [item_name])
                item_id = cursor.fetchone()[0]
            cursor.execute("SELECT set_auto_serial_items_kind(%s, %s, %s)", [item_id, CHOICES[chosen], request.user.id])
    except DatabaseError as exc:
        transaction.set_rollback(True)
        message = database_refusal(exc)
        if message is None:
            logger.exception("Could not save how an item's stock is kept")
            message = gettext("How the item's stock is kept could not be saved. Please try again.")
        return message
    return None


def with_stock_kept(request, items):
    """The list of items with how each one's stock is kept, for a company whose items carry the choice;
    the list as it came for any other company."""
    if not auto_serial_items_enabled(request):
        return items
    by_quantity = quantity_names(request)
    return [dict(item, stock_kept="quantity" if str(item.get("item_name") or "").upper() in by_quantity else "serial")
            for item in items]


@login_required
@never_cache
@require_GET
def stock_kept(request):
    """One item's choice, for the form that edits it: how its stock is kept and whether that can still change."""
    if not auto_serial_items_enabled(request) or not request.user.has_perm("auth.view_item"):
        return JsonResponse({"status": "error", "message": gettext("Not found")}, status=404)
    item_id = request.GET.get("id") or ""
    if not (item_id.isascii() and item_id.isdecimal() and len(item_id) <= 15):
        return JsonResponse({"status": "error", "message": gettext("Not found")}, status=404)
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_items_item_json(%s) WHERE EXISTS (SELECT 1 FROM items WHERE item_id = %s)",
                       [int(item_id), int(item_id)])
        row = cursor.fetchone()
    if not row:
        return JsonResponse({"status": "error", "message": gettext("Not found")}, status=404)
    return JsonResponse(as_json(row[0]))
