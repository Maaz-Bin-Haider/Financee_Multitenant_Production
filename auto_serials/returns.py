"""Returns of a company with automatic serials: lines of invoice (or bill), item and quantity.

Thin, like the return views it stands in for. Which pieces a return brings back (from
the chosen sale invoice, the pieces it took last; to a vendor, the chosen bill's pieces
still in stock), what is still returnable, how a saved return reads as lines, and every
refusal about quantities live in the tenant SQL (``auto_serial_*_return*``, which call
``create_sale_return``, ``update_sale_return``, ``create_purchase_return`` and
``update_purchase_return`` unchanged). This module checks the request as the return
views do and never sends a serial number to the browser. Both return screens post every
action of such a company here.
"""

import json
import logging
from datetime import date, datetime

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils.translation import gettext

from attachments.utils import delete_document_attachments, save_document_attachments, validate_request_attachments
from financee.entry_dates import too_early

from .purchase import MAX_LINES, SERIALS_REFUSED, _quantity, _refused, _view_only
from .state import auto_serials_enabled, database_refusal

logger = logging.getLogger(__name__)

# What differs between a customer return and a return to a vendor. The texts are the
# return views' own, so a refusal reads the same as it does for any other company.
KINDS = {
    "sale": {
        "document": "invoice_id",
        "returnable": "auto_serial_sale_returnable_json",
        "lines": "auto_serial_sale_return_lines_json",
        "create": "auto_serial_create_sale_return",
        "update": "auto_serial_update_sale_return",
        "delete": "delete_sale_return",
        "table": "salesreturns",
        "key": "sales_return_id",
        "party_column": "customer_id",
        "attachments": "sale_return",
        "right": "sale_return",
    },
    "purchase": {
        "document": "bill_id",
        "returnable": "auto_serial_bill_returnable_json",
        "lines": "auto_serial_purchase_return_lines_json",
        "create": "auto_serial_create_purchase_return",
        "update": "auto_serial_update_purchase_return",
        "delete": "delete_purchase_return",
        "table": "purchasereturns",
        "key": "purchase_return_id",
        "party_column": "vendor_id",
        "attachments": "purchase_return",
        "right": "purchase_return",
    },
}


def _texts(kind):
    """The messages of one return screen, translated for this request."""
    if kind == "sale":
        return {
            "no_lines": gettext("Add at least one line with an invoice, an item and a quantity."),
            "choose_document": gettext("Choose the sale invoice of each line."),
            "future": gettext("Sale Return date cannot be in the future."),
            "view_only": gettext("You do not have permission to Sale Return"),
            "create_right": gettext("You do not have permission to Create Sale Return"),
            "update_right": gettext("You do not have permission to Update Sale Return"),
            "delete_right": gettext("You do not have permission to Delete Sale Return"),
            "created": gettext("Sale Return Sucessfull"),
            "updated": gettext("Sale-Return Updated Sucessfully"),
            "attachments": gettext("Sale return attachments saved successfully."),
            "party_fixed": gettext("The customer of a saved return cannot be changed."),
        }
    return {
        "no_lines": gettext("Add at least one line with a bill, an item and a quantity."),
        "choose_document": gettext("Choose the purchase bill of each line."),
        "future": gettext("Purchase Return date cannot be in the future."),
        "view_only": gettext("You do not have permission to Purchase Return"),
        "create_right": gettext("You do not have permission to Create Purchase Return"),
        "update_right": gettext("You do not have permission to Update Purchase Return"),
        "delete_right": gettext("You do not have permission to Delete Purchase Return"),
        "created": gettext("Purchase Return Sucessfull"),
        "updated": gettext("Purchase-Return Updated Sucessfully"),
        "attachments": gettext("Purchase return attachments saved successfully."),
        "party_fixed": gettext("The vendor of a saved return cannot be changed."),
    }


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def _document(value):
    """A sale invoice or bill number above zero, or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        return int(value.strip()) or None
    return None


def _party(cursor, typed):
    """(party_id, name as stored) for a party typed in any case, or None."""
    cursor.execute("SELECT party_id, party_name FROM parties WHERE UPPER(party_name) = UPPER(%s) "
                   "ORDER BY party_id LIMIT 1", [typed])
    return cursor.fetchone()


def return_lines(cursor, items, kind):
    """The request's lines as the database takes them, with each item's own name; or a refusal."""
    texts = _texts(kind)
    document = KINDS[kind]["document"]
    if not isinstance(items, list) or not items:
        return None, texts["no_lines"]
    if len(items) > MAX_LINES:
        return None, gettext("Enter between 1 and 500 lines.")
    lines = []
    for item in items:
        if not isinstance(item, dict):
            return None, gettext("Each line needs an item and a quantity.")
        if "serials" in item:
            return None, gettext(SERIALS_REFUSED)
        number = _document(item.get(document))
        if number is None:
            return None, texts["choose_document"]
        typed = item.get("item_name")
        typed = typed.strip() if isinstance(typed, str) else ""
        cursor.execute("SELECT item_name FROM items WHERE item_id = item_id_for_name(%s)",
                       [typed])
        row = cursor.fetchone() if typed else None
        if not row:
            return None, gettext("Item with '%(value0)s' Not exists!") % {"value0": typed.upper()}
        qty = _quantity(item.get("qty"))
        if qty is None:
            return None, gettext("Invalid Quantity")
        lines.append({document: number, "item_name": row[0], "qty": qty})
    return lines, None


def saved_lines(cursor, kind, return_id):
    """A saved return as the lines the company entered."""
    cursor.execute(f"SELECT {KINDS[kind]['lines']}(%s)", [return_id])
    lines = _json(cursor.fetchone()[0]) or []
    for line in lines:
        for key in ("unit_price", "amount"):
            if line.get(key) is not None:
                line[key] = float(line[key])
    return lines


def _line_key(lines, document):
    return sorted((int(line[document]), str(line["item_name"]).upper(), int(line["qty"])) for line in lines)


def _unchanged(cursor, kind, return_id, return_date, description, lines):
    """Whether a reopened return is sent back as it is, so only its attachments are saved. With
    description None, as it is except for its note."""
    k = KINDS[kind]
    cursor.execute(f"SELECT return_date, COALESCE(description, '') FROM {k['table']} WHERE {k['key']} = %s",
                   [return_id])
    current = cursor.fetchone()
    if not current:
        return False
    stored = [line for line in saved_lines(cursor, kind, return_id) if line.get(k["document"]) is not None]
    return (str(current[0]) == return_date and (description is None or current[1].strip() == description)
            and _line_key(stored, k["document"]) == _line_key(lines, k["document"]))


def returnable(request, data, kind):
    """What the chosen customer can still return, by invoice and item, or what can still go back
    to the chosen vendor, by bill and item, counting the pieces on the return being changed."""
    typed = data.get("party_name").strip() if isinstance(data.get("party_name"), str) else ""
    return_id = _document(data.get("return_id")) if data.get("return_id") not in (None, "") else None
    with connection.cursor() as cursor:
        party = _party(cursor, typed) if typed else None
        if not party:
            return JsonResponse({"success": True, "party_name": typed, "lines": []})
        cursor.execute(f"SELECT {KINDS[kind]['returnable']}(%s, %s)", [party[1], return_id])
        lines = _json(cursor.fetchone()[0]) or []
    for line in lines:
        if line.get("unit_price") is not None:
            line["unit_price"] = float(line["unit_price"])
    return JsonResponse({"success": True, "party_name": party[1], "lines": lines})


def return_submit(request, data, return_id, kind):
    """Save a new return or a changed one."""
    k, texts = KINDS[kind], _texts(kind)
    try:
        validate_request_attachments(request)
    except ValidationError as exc:
        return _refused(exc.messages[0] if hasattr(exc, "messages") else str(exc))
    if "serials" in data:
        return _refused(gettext(SERIALS_REFUSED))
    # A walk-in refund names the pieces it pays back for; this company never sees one.
    if kind == "sale" and data.get("walk_in_refund") is not None:
        return _refused(gettext("Bank refunds on a cash sale return are not available with automatic serials."))
    typed = data.get("party_name").strip() if isinstance(data.get("party_name"), str) else ""
    description = data.get("description").strip() if isinstance(data.get("description"), str) else ""
    if not typed:
        return _refused(gettext("Party name is required."))
    try:
        return_date = datetime.strptime(str(data.get("return_date")), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return _refused(gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format."))
    if return_date > date.today():
        return _refused(texts["future"])
    if too_early(return_date):
        return _refused(too_early(return_date))
    return_date = return_date.strftime("%Y-%m-%d")

    if _view_only(request):
        return _refused(texts["update_right"] if return_id else texts["view_only"])
    if not request.user.has_perm(f"auth.{'update' if return_id else 'create'}_{k['right']}"):
        return _refused(texts["update_right"] if return_id else texts["create_right"])

    try:
        with connection.cursor() as cursor:
            party = _party(cursor, typed)
            if not party:
                return _refused(gettext("Party with '%(value0)s' Not exists!") % {"value0": typed})
            lines, refusal = return_lines(cursor, data.get("lines"), kind)
            if refusal:
                return _refused(refusal)
            lines_json = json.dumps(lines)

            if not return_id:
                with transaction.atomic():
                    cursor.execute(f"SELECT {k['create']}(%s, %s::jsonb, %s)", [party[1], lines_json, request.user.id])
                    new_id = cursor.fetchone()[0]
                    cursor.execute("SELECT set_return_date(%s, %s, %s)", [kind, new_id, return_date])
                    cursor.execute(f"UPDATE {k['table']} SET description=%s WHERE {k['key']}=%s",
                                   [description or None, new_id])
                    save_document_attachments(request, k["attachments"], new_id)
                return JsonResponse({"success": True, "message": texts["created"]})

            cursor.execute(f"SELECT {k['party_column']} FROM {k['table']} WHERE {k['key']} = %s", [return_id])
            owner = cursor.fetchone()
            if owner and owner[0] != party[0]:
                return _refused(texts["party_fixed"])
            if request.FILES and _unchanged(cursor, kind, return_id, return_date, description, lines):
                # The return itself is unchanged, so its lines and journal are not rewritten.
                save_document_attachments(request, k["attachments"], return_id)
                return JsonResponse({"success": True, "message": texts["attachments"]})
            note_only = False
            if kind == "sale":
                # A return whose pieces have left stock again keeps its lines and date, but not its note.
                cursor.execute("SELECT EXISTS (SELECT 1 FROM sale_return_blockers(%s))", [return_id])
                note_only = cursor.fetchone()[0] and _unchanged(cursor, kind, return_id, return_date, None, lines)
            with transaction.atomic():
                if not note_only:
                    cursor.execute(f"SELECT {k['update']}(%s, %s::jsonb, %s)",
                                   [return_id, lines_json, request.user.id])
                    cursor.execute("SELECT set_return_date(%s, %s, %s)", [kind, return_id, return_date])
                cursor.execute(f"UPDATE {k['table']} SET description=%s WHERE {k['key']}=%s",
                               [description or None, return_id])
                save_document_attachments(request, k["attachments"], return_id)
            return JsonResponse({"success": True, "message": texts["updated"]})
    except ValidationError as exc:
        return _refused(exc.messages[0] if hasattr(exc, "messages") else str(exc))
    except Exception as exc:
        message = database_refusal(exc)
        if not message:
            logger.exception("Could not save an automatic serials %s return", kind)
        return _refused(message or gettext("Failed to save the return, try again!"))


def return_delete(request, return_id, kind):
    """Delete a return by its number. A customer return whose pieces have been sold again stays:
    undoing it would undo the later sale instead."""
    k, texts = KINDS[kind], _texts(kind)
    if not return_id:
        return _refused(gettext("Navigate to Return Invoice first"))
    if _view_only(request) or not request.user.has_perm(f"auth.delete_{k['right']}"):
        return _refused(texts["delete_right"])
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            if kind == "sale":
                cursor.execute("SELECT auto_serial_assert_sale_return_changeable(%s)", [return_id])
            cursor.execute(f"SELECT {k['delete']}(%s)", [return_id])
            delete_document_attachments(k["attachments"], return_id)
        return JsonResponse({"success": True, "message": gettext("Deleted Successfully")})
    except Exception as exc:
        message = database_refusal(exc)
        if not message:
            logger.exception("Could not delete an automatic serials %s return", kind)
        return _refused(message or gettext("Failed to delete the return, try again!"))


def return_post(request, data, action, return_id, kind):
    """Every post of a return screen for a company with automatic serials."""
    if action == "returnable":
        return returnable(request, data, kind)
    if action == "submit":
        return return_submit(request, data, return_id, kind)
    if action == "delete":
        return return_delete(request, return_id, kind)
    return _refused(gettext("Invalid request data!"))


def return_without_serials(request, saved, kind):
    """A reopened return as lines of invoice (or bill), item and quantity for a company with
    automatic serials; any other company's return as it was."""
    if not auto_serials_enabled(request) or not isinstance(saved, dict):
        return saved
    return_id = saved.get(KINDS[kind]["key"])
    saved.pop("items", None)
    with connection.cursor() as cursor:
        saved["lines"] = saved_lines(cursor, kind, return_id) if return_id else []
    return saved
