"""Customer returns and returns to a vendor of a company that keeps some items by quantity.

Such a company uses the serial return screens and views as they are. A piece of an item
kept by serial number comes back by its typed serial, as always. Pieces of an item kept
by quantity come back as a line of sale invoice (or purchase bill), item and quantity;
here, on the way in, the tenant SQL (add_auto_serial_items.sql) works out which pieces
such a line means, and the view saves the whole return through the functions it has
always called. On the way out those pieces go back as lines, and a generated serial
number never leaves.

Every function here does nothing for a company without the option.
"""

import json
import logging

from django.db import connection
from django.http import JsonResponse
from django.utils.translation import gettext

from .documents import _refusal
from .state import as_json, auto_serial_items_enabled, is_generated, quantity_names

logger = logging.getLogger(__name__)

MAX_LINES = 500
MAX_QTY = 10000

# What differs between a customer return and a return to a vendor.
KINDS = {
    "sale": {
        "saved_party": "SELECT p.party_name FROM salesreturns r JOIN parties p ON p.party_id = r.customer_id "
                       "WHERE r.sales_return_id = %s",
        "document": "invoice_id",
        "returnable": "auto_serial_items_sale_returnable_json",
        "lines": "auto_serial_items_sale_return_lines_json",
        "serials": "auto_serial_items_sale_return_serials",
        "key": "sales_return_id",
    },
    "purchase": {
        "saved_party": "SELECT p.party_name FROM purchasereturns r JOIN parties p ON p.party_id = r.vendor_id "
                       "WHERE r.purchase_return_id = %s",
        "document": "bill_id",
        "returnable": "auto_serial_items_bill_returnable_json",
        "lines": "auto_serial_items_purchase_return_lines_json",
        "serials": "auto_serial_items_purchase_return_serials",
        "key": "purchase_return_id",
    },
}


def _refused(message):
    return JsonResponse({"success": False, "message": message})


def _number(value, highest):
    """A whole number from 1 to ``highest``, typed as a number or as digits; or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, int) and 1 <= value <= highest:
        return value
    return None


def _party(cursor, typed):
    """The party's name as stored, for a name typed in any case; or None."""
    typed = typed.strip() if isinstance(typed, str) else ""
    if not typed:
        return None
    cursor.execute("SELECT party_name FROM parties WHERE UPPER(party_name) = UPPER(%s) "
                   "ORDER BY party_name = %s DESC, party_id LIMIT 1", [typed, typed])
    row = cursor.fetchone()
    return row[0] if row else None


def _read_lines(cursor, lines, kind):
    """The request's lines by quantity as the database takes them, each with its item's own name;
    or the refusal to show."""
    if lines is None or lines == []:
        return [], None
    document = KINDS[kind]["document"]
    if not isinstance(lines, list) or len(lines) > MAX_LINES:
        return None, gettext("Enter between 1 and 500 lines.")
    read = []
    for line in lines:
        if not isinstance(line, dict):
            return None, gettext("Each line needs an item and a quantity.")
        number = _number(line.get(document), 9223372036854775807)
        if number is None:
            return None, (gettext("Choose the sale invoice of each line.") if kind == "sale"
                          else gettext("Choose the purchase bill of each line."))
        typed = line.get("item_name").strip() if isinstance(line.get("item_name"), str) else ""
        row = None
        if typed:
            cursor.execute("SELECT item_name FROM items WHERE item_id = item_id_for_name(%s)", [typed])
            row = cursor.fetchone()
        if not row:
            return None, gettext("Item with '%(value0)s' Not exists!") % {"value0": typed.upper()}
        qty = _number(line.get("qty"), MAX_QTY)
        if qty is None:
            return None, gettext("Enter a whole quantity from 1 to 10,000 for %(item)s.") % {"item": row[0]}
        read.append({document: number, "item_name": row[0], "qty": qty})
    return read, None


def _returnable(request, data, kind):
    """What the chosen customer can still return of items kept by quantity, by invoice and item, or
    what can still go back to the chosen vendor, by bill and item; the pieces on the return being
    changed count as returnable."""
    return_id = _number(data.get("return_id"), 9223372036854775807)
    with connection.cursor() as cursor:
        party = _party(cursor, data.get("party_name"))
        if not party:
            return JsonResponse({"success": True, "party_name": "", "lines": []})
        cursor.execute(f"SELECT {KINDS[kind]['returnable']}(%s, %s)", [party, return_id])
        lines = as_json(cursor.fetchone()[0]) or []
    for line in lines:
        if line.get("unit_price") is not None:
            line["unit_price"] = float(line["unit_price"])
    return JsonResponse({"success": True, "party_name": party, "lines": lines})


def fill_return(request, data, return_id, kind, return_date=None):
    """After the view's own checks: the return's serials become its typed serials and then the
    pieces its lines by quantity mean, so the view saves them as it always has. A saved customer
    return whose pieces by quantity were sold again keeps them and its date. Returns a refusal to
    send, or None."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict):
        return None
    return_id = return_id or None  # a new return's screen sends an empty number
    lines = data.get("lines") if isinstance(data.get("lines"), list) else []
    if not lines and not return_id:
        return None
    try:
        with connection.cursor() as cursor:
            if return_id:
                # A saved return keeps its party; the view says so in its own words.
                cursor.execute(KINDS[kind]["saved_party"], [return_id])
                saved = cursor.fetchone()
                if saved and saved[0].strip().upper() != str(data.get("party_name") or "").strip().upper():
                    return None
            cursor.execute(f"SELECT {KINDS[kind]['serials']}(%s, %s::jsonb, %s::jsonb, %s)",
                           [data.get("party_name"), json.dumps(data.get("serials")), json.dumps(lines), return_id])
            filled = as_json(cursor.fetchone()[0])
            if kind == "sale" and return_id:
                cursor.execute("SELECT auto_serial_items_sale_return_guard(%s, %s::jsonb, %s)",
                               [return_id, json.dumps(filled), return_date])
    except Exception as exc:
        return _refused(_refusal(exc, gettext("Invalid request data!")))
    data["serials"] = filled
    return None


def check_return(request, data, action, return_id, kind):
    """Before the view checks a return: its lines by quantity are read and checked, and the two
    requests that are only this company's are answered. Returns what to send, or None for the view
    to go on."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict):
        return None
    if action == "returnable":
        return _returnable(request, data, kind)
    if action == "delete":
        if kind != "sale" or not return_id:
            return None
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT auto_serial_items_sale_return_guard(%s)", [return_id])
        except Exception as exc:
            return _refused(_refusal(exc, gettext("Failed to delete the return, try again!")))
        return None
    if action not in ("submit", "refund_preview"):
        return None
    if action == "refund_preview" and (not request.user.has_perm("auth.create_sale_return")
                                       or request.user.groups.filter(name="view_only_users").exists()):
        return None  # the view refuses it in its own words
    try:
        with connection.cursor() as cursor:
            if isinstance(data.get("serials"), list):
                # A typed serial with the look kept for generated numbers is refused before any
                # check of the view could repeat it.
                cursor.execute("SELECT auto_serial_items_check_typed(%s::jsonb)", [json.dumps(data["serials"])])
            lines, refusal = _read_lines(cursor, data.get("lines"), kind)
    except Exception as exc:
        return _refused(_refusal(exc, gettext("Invalid request data!")))
    if refusal:
        return _refused(refusal)
    data["lines"] = lines
    if lines and data.get("serials") is None:
        data["serials"] = []
    if action == "refund_preview":
        # The refund of a bank payment is worked out over every piece that comes back.
        return fill_return(request, data, None, kind)
    return None


def return_by_kind(request, saved, kind):
    """A saved return as its screen reopens it: the pieces of items kept by quantity as lines of
    invoice (or bill), item and quantity, the typed serials as they were; every other company's
    return exactly as it came."""
    if not auto_serial_items_enabled(request):
        return saved
    saved = as_json(saved)
    if not isinstance(saved, dict) or not saved.get(KINDS[kind]["key"]):
        return saved
    names = quantity_names(request)
    typed = []
    for piece in saved.get("items") or []:
        if str(piece.get("item_name") or "").upper() in names:
            continue
        if is_generated(piece.get("serial_number")):
            # Never expected: a piece with a generated number under an item kept by serial number.
            logger.error("A generated serial number under the item %s was not shown", piece.get("item_name"))
            continue
        typed.append(piece)
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {KINDS[kind]['lines']}(%s)", [saved[KINDS[kind]["key"]]])
        lines = as_json(cursor.fetchone()[0]) or []
    for line in lines:
        for key in ("unit_price", "amount"):
            if line.get(key) is not None:
                line[key] = float(line[key])
    return dict(saved, items=typed, lines=lines)


def preview_serials(request, kind, data, serials, return_id):
    """For the list of payments a return would release: the typed serials and the pieces its lines
    by quantity mean. Returns ``(serials, refusal)``; the serials as they came for a company
    without the option, and for a return without such lines."""
    if kind not in KINDS or not auto_serial_items_enabled(request) or not isinstance(data, dict):
        return serials, None
    return_id = return_id or None
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT auto_serial_items_check_typed(%s::jsonb)", [json.dumps(serials)])
            lines, refusal = _read_lines(cursor, data.get("lines"), kind)
            if refusal:
                return serials, refusal
            if not lines:
                return serials, None
            cursor.execute(f"SELECT {KINDS[kind]['serials']}(%s, %s::jsonb, %s::jsonb, %s)",
                           [_party(cursor, data.get("party_name")) or "", json.dumps(serials), json.dumps(lines),
                            return_id])
            return as_json(cursor.fetchone()[0]), None
    except Exception as exc:
        return serials, _refusal(exc, gettext("Invalid request data!"))
