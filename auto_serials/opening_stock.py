"""Opening stock loads of a company with automatic serials: item, quantity and cost per line.

``auto_serial_create_opening_stock`` makes the serial numbers and calls
``create_opening_stock`` unchanged, which answers with its own status. Listing and
deleting a load are unchanged; a load's details lose their serials here.
"""

import json
import logging
from decimal import Decimal, InvalidOperation

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.utils.translation import gettext

from .purchase import MAX_LINES, SERIALS_REFUSED, _quantity
from .state import auto_serials_enabled, database_refusal, safe_message

logger = logging.getLogger(__name__)


def _cost(value):
    """A cost of zero or more, as a Decimal, or None."""
    if isinstance(value, bool):
        return None
    try:
        cost = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return cost if cost.is_finite() and cost >= 0 else None


def _error(message):
    return JsonResponse({"status": "error", "message": message}, status=400)


def opening_stock_create(request, body):
    """Save a new load. The opening stock view sends here every save of a company with automatic
    serials, after its own permission check."""
    if not isinstance(body, dict):
        return _error(gettext("Invalid request data."))
    items = body.get("items")
    if not isinstance(items, list) or not items:
        return _error(gettext("Add at least one item with a quantity."))
    if len(items) > MAX_LINES:
        return _error(gettext("Enter between 1 and 500 lines."))
    lines = []
    for item in items:
        if not isinstance(item, dict):
            return _error(gettext("Each line needs an item and a quantity."))
        if "serials" in item:
            return _error(gettext(SERIALS_REFUSED))
        name = item.get("item_name")
        name = name.strip() if isinstance(name, str) else ""
        qty = _quantity(item.get("qty"))
        cost = _cost(item.get("unit_price"))
        if not name:
            return _error(gettext("Each line needs an item."))
        if qty is None or cost is None:
            return _error(gettext("Enter a whole quantity from 1 to 10,000 and a cost of zero or more "
                                  "for %(item)s.") % {"item": name})
        lines.append({"item_name": name, "qty": qty, "unit_price": float(cost)})

    payload = json.dumps({
        "as_of_date": body.get("as_of_date") or None,
        "vendor_name": body.get("vendor_name") or None,
        "notes": body.get("notes") or None,
        "created_by_id": request.user.id,
        "items": lines,
    })
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT auto_serial_create_opening_stock(%s::jsonb)", [payload])
            data = cursor.fetchone()[0]
    except DatabaseError as exc:
        message = database_refusal(exc)
        if message is None:
            logger.exception("Could not save an opening stock load with automatic serials")
        return _error(message or gettext("Opening-stock data is invalid."))
    if isinstance(data, str):
        data = json.loads(data)
    data = dict(data or {})
    if data.get("status") != "success":
        # The status create_opening_stock answers with, unless it names a serial.
        data["message"] = safe_message(data.get("message")) or gettext("Opening-stock data is invalid.")
        return JsonResponse(data, status=400)
    return JsonResponse(data)


def load_without_serials(request, load):
    """A load's details: for a company with automatic serials, each line's item, quantity, cost and
    how many of its pieces are still in stock; for any other company, exactly as it came."""
    if not auto_serials_enabled(request) or not isinstance(load, dict):
        return load
    shown = dict(load)
    shown["items"] = [{
        "item_name": line.get("item_name"),
        "qty": line.get("qty"),
        "unit_price": line.get("unit_price"),
        "in_stock": sum(1 for piece in line.get("serials") or [] if isinstance(piece, dict) and piece.get("in_stock")),
    } for line in load.get("items") or [] if isinstance(line, dict)]
    return shown
