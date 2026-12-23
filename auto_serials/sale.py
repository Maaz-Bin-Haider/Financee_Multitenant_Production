"""Sale invoices of a company with automatic serials: item, quantity, price and optional serials.

Thin, like the sale view it stands in for. Which pieces a sale takes (the item's
oldest first), keeps or gives back, and every refusal about quantities, live in the
tenant SQL (``auto_serial_create_sale`` and ``auto_serial_update_sale``, which call
``create_sale`` and ``update_sale_invoice`` unchanged). The serial a user may type in
each of a line's boxes, one box for each piece, is kept beside the line as a note and
never matched to stock. This module checks the
request as the sale view does, warns before selling below the cost of the pieces the
sale would take, and never sends a serial number to the browser.
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils.translation import gettext

from attachments.utils import save_document_attachments
from financee.entry_dates import too_early
from invoice_pdf.notes import sale_notes_differ, save_sale_notes
from landed_cost.reports import linked_costs_visible

from .purchase import MAX_LINES, SERIALS_REFUSED, _price, _quantity, _refused, _view_only
from .state import auto_serials_enabled, database_refusal

logger = logging.getLogger(__name__)

CASH_PARTY = "Cash Sale"
# Longest serial a box may carry; the database checks the same.
NOTE_LENGTH = 200


def line_notes(value, qty):
    """The serials typed in a line's boxes, one for each piece in box order, trimmed, with no empty
    boxes at the end; or None when the request does not hold a list of at most ``qty`` texts."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > qty or not all(isinstance(note, str) for note in value):
        return None
    notes = [note.strip() for note in value]
    while notes and not notes[-1]:
        notes.pop()
    return notes


def sale_lines(cursor, items):
    """The request's lines as the database takes them, with each item's own name and the line's
    price as a Decimal for the below-cost warning; or a refusal."""
    if not isinstance(items, list) or not items:
        return None, None, gettext("Atlest one item is required to make a Sale")
    if len(items) > MAX_LINES:
        return None, None, gettext("Enter between 1 and 500 lines.")
    lines, prices = [], []
    for item in items:
        if not isinstance(item, dict):
            return None, None, gettext("Each line needs an item and a quantity.")
        if "serials" in item:
            return None, None, gettext(SERIALS_REFUSED)
        typed = item.get("item_name")
        typed = typed.strip() if isinstance(typed, str) else ""
        cursor.execute("SELECT item_name FROM items WHERE item_id = item_id_for_name(%s)",
                       [typed])
        row = cursor.fetchone() if typed else None
        if not row:
            return None, None, gettext("Item with '%(value0)s' Not exists!") % {"value0": typed.upper()}
        qty = _quantity(item.get("qty"))
        if qty is None:
            return None, None, gettext("Invalid Quantity")
        price = _price(item.get("unit_price"))
        if price is None:
            return None, None, gettext("Invalid Price")
        notes = line_notes(item.get("notes"), qty)
        if notes is None:
            return None, None, gettext("Invalid request data!")
        if any(len(note) > NOTE_LENGTH for note in notes):
            return None, None, gettext("A serial note can have at most 200 characters.")
        line = {"item_name": row[0], "qty": qty, "unit_price": float(price)}
        if notes:
            line["notes"] = notes
        lines.append(line)
        prices.append(price)
    return lines, prices, None


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def below_cost_warning(request, cursor, lines, prices, sale_id):
    """The question to ask before saving a line sold at or below the cost of the pieces it takes, or None.

    The sale view asks it of each serial against its purchase price, or against its final cost when
    linked expenses are shown and raise it. Here each line is compared, in total, with the pieces the
    sale would take, worked out by the database as the save would take them."""
    cursor.execute("SELECT auto_serial_sale_preview_json(%s::jsonb, %s)", [json.dumps(lines), sale_id])
    preview = _json(cursor.fetchone()[0]) or []
    final_shown = linked_costs_visible(request)
    for line, price, taken in zip(lines, prices, preview):
        if int(taken.get("pieces") or 0) < line["qty"]:
            continue  # Not enough in stock: the save refuses it in quantities.
        selling = price * line["qty"]
        cost = Decimal(str(taken.get("cost") or 0))
        final_cost = Decimal(str(taken.get("final_cost") or 0))
        values = {"item": line["item_name"]}
        if final_shown and final_cost > cost:
            if selling == final_cost:
                return gettext('The selling price of "%(item)s" is equal to the final cost of the pieces this sale '
                               'takes (purchase cost plus linked expenses). Do you want to continue?') % values
            if selling < final_cost:
                return gettext('The selling price of "%(item)s" is less than the final cost of the pieces this sale '
                               'takes (purchase cost plus linked expenses). Do you want to continue?') % values
        elif selling == cost:
            return gettext('The selling price of "%(item)s" is equal to the buying price of the pieces this sale '
                           'takes. Do you want to continue?') % values
        elif selling < cost:
            return gettext('The selling price of "%(item)s" is less than the buying price of the pieces this sale '
                           'takes. Do you want to continue?') % values
    return None


def shown_lines(cursor, sale_id):
    """A saved invoice's lines in order: item, quantity, price and the serials typed in its boxes,
    in box order with an empty text for an empty box."""
    cursor.execute(
        "SELECT i.item_name, si.quantity, si.unit_price, "
        "COALESCE((SELECT json_agg(json_build_array(n.piece, n.note) ORDER BY n.piece) "
        "FROM auto_serial_sale_notes n WHERE n.sales_item_id = si.sales_item_id), '[]') "
        "FROM salesitems si JOIN items i ON i.item_id = si.item_id "
        "WHERE si.sales_invoice_id = %s ORDER BY si.sales_item_id", [sale_id])
    lines = []
    for name, qty, price, typed in cursor.fetchall():
        notes = [""] * max([piece for piece, _ in _json(typed)] or [0])
        for piece, note in _json(typed):
            notes[piece - 1] = note
        lines.append({"item_name": name, "qty": qty, "unit_price": float(price), "notes": notes})
    return lines


def _line_key(lines):
    return [((line.get("item_name") or "").strip().upper(), int(line.get("qty") or 0),
             Decimal(str(line.get("unit_price") or 0)).quantize(Decimal("0.0001")),
             line_notes(line.get("notes"), int(line.get("qty") or 0)))
            for line in lines or []]


def _unchanged(cursor, sale_id, party_name, sale_date, description, lines):
    """Whether the request leaves the invoice as it is, so that only its attachments are saved. With
    description None, as it is except for its note."""
    cursor.execute("SELECT get_current_sale(%s)", [sale_id])
    current = _json(cursor.fetchone()[0])
    if not current:
        return False
    return ((current.get("Party") or "").strip().upper() == party_name.upper()
            and str(current.get("invoice_date") or "") == sale_date
            and (description is None or (current.get("description") or "").strip() == description)
            and _line_key(shown_lines(cursor, sale_id)) == _line_key(lines))


def sale_submit(request, data, sale_id):
    """Save a new invoice or a changed one. The sale view sends here every save of a company with
    automatic serials, after it has checked the attachments."""
    sale_type = data.get("sale_type")
    is_cash = isinstance(sale_type, str) and sale_type.lower() == "cash"
    party_name = data.get("party_name").strip() if isinstance(data.get("party_name"), str) else ""
    description = data.get("description").strip() if isinstance(data.get("description"), str) else ""
    if not is_cash and not party_name:
        return _refused(gettext("Party name is required."))
    if not data.get("sale_date"):
        return _refused(gettext("Date name is required."))
    try:
        sale_date = datetime.strptime(str(data.get("sale_date")), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return _refused(gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format."))
    if sale_date > date.today():
        return _refused(gettext("Sale date cannot be in the future."))
    if too_early(sale_date):
        return _refused(too_early(sale_date))
    sale_date = sale_date.strftime("%Y-%m-%d")
    # A walk-in sale's bank payment names the serials it sells; this company never sees one.
    if data.get("walk_in_payment") is not None:
        return _refused(gettext("Bank payments on a cash sale are not available with automatic serials."))

    if _view_only(request):
        return _refused(gettext("You do not have permission to Update Sale") if sale_id
                        else gettext("You do not have permission to Sale"))
    if not request.user.has_perm("auth.update_sale" if sale_id else "auth.create_sale"):
        return _refused(gettext("You do not have permission to Update Sale") if sale_id
                        else gettext("You do not have permission to Create Sale"))

    try:
        with connection.cursor() as cursor:
            if not is_cash:
                cursor.execute("SELECT party_id, COALESCE(is_cash, false), party_name FROM parties "
                               "WHERE UPPER(party_name) = UPPER(%s) ORDER BY party_id LIMIT 1", [party_name])
                party = cursor.fetchone()
                if not party:
                    return _refused(gettext("Party with '%(value0)s' Not exists!") % {"value0": party_name})
                if party[1]:
                    return _refused(gettext("Cash accounts can't be selected here. "
                                            "Choose Sale Type = Cash Sale instead."))
            lines, prices, refusal = sale_lines(cursor, data.get("items"))
            if refusal:
                return _refused(refusal)
            if not data.get("force"):
                question = below_cost_warning(request, cursor, lines, prices, sale_id)
                if question:
                    return JsonResponse({"success": False, "confirm": True, "message": question})
            lines_json = json.dumps(lines)

            if not sale_id:
                if is_cash:
                    cursor.execute("SELECT get_cash_party_id('sale')")
                    party_id = cursor.fetchone()[0]
                else:
                    party_id = party[0]
                with transaction.atomic():
                    cursor.execute("SELECT auto_serial_create_sale(%s, %s, %s::jsonb, %s)",
                                   [party_id, sale_date, lines_json, request.user.id])
                    invoice_id = cursor.fetchone()[0]
                    cursor.execute("UPDATE salesinvoices SET description=%s WHERE sales_invoice_id=%s",
                                   [description or None, invoice_id])
                    save_sale_notes(request, data, invoice_id)
                    save_document_attachments(request, "sale", invoice_id)
                return JsonResponse({"success": True, "message": gettext("Sale Successfull"), "sale_id": invoice_id})

            # update_sale_invoice matches the customer's name exactly, so it gets the name as stored.
            sale_party = CASH_PARTY if is_cash else party[2]
            notes_differ = sale_notes_differ(request, data, sale_id)
            if (request.FILES or notes_differ) and _unchanged(cursor, sale_id, sale_party, sale_date, description, lines):
                # The invoice itself is unchanged, so its lines and journal are not rewritten.
                with transaction.atomic():
                    save_sale_notes(request, data, sale_id)
                    save_document_attachments(request, "sale", sale_id)
                return JsonResponse({"success": True, "message": gettext("Update Successfull") if notes_differ
                                     else gettext("Sale attachments saved successfully.")})
            # An invoice with a returned piece keeps its lines, but not its note.
            cursor.execute("SELECT sale_invoice_has_returns(%s)", [sale_id])
            note_only = cursor.fetchone()[0] and _unchanged(cursor, sale_id, sale_party, sale_date, None, lines)
            with transaction.atomic():
                if not note_only:
                    cursor.execute("SELECT auto_serial_update_sale(%s, %s::jsonb, %s, %s, %s)",
                                   [sale_id, lines_json, sale_party, sale_date, request.user.id])
                cursor.execute("UPDATE salesinvoices SET description=%s WHERE sales_invoice_id=%s",
                               [description or None, sale_id])
                save_sale_notes(request, data, sale_id)
                save_document_attachments(request, "sale", sale_id)
            return JsonResponse({"success": True, "message": gettext("Update Successfull")})
    except ValidationError as exc:
        return _refused(exc.messages[0])
    except Exception as exc:
        message = database_refusal(exc)
        if message is None:
            logger.exception("Could not save a sale invoice with automatic serials")
            message = (gettext("Failed to Update Sale, try again!") if sale_id
                       else gettext("Failed to make Sale, try again!"))
        return _refused(message)


def delete_refusal(sale_id):
    """Why an invoice cannot be deleted, in the words the database uses for a change:
    validate_sales_delete lists the serials customers returned."""
    return gettext("Sale invoice #%(invoice)s cannot be changed or deleted: a piece on it has been through a "
                   "customer return.") % {"invoice": sale_id}


def sale_without_serials(request, invoice):
    """An invoice as the sale screen reopens it: for a company with automatic serials, each line's
    item, quantity, price and typed serials; for any other company, exactly as it came."""
    if not auto_serials_enabled(request):
        return invoice
    invoice = _json(invoice)
    if not isinstance(invoice, dict) or not invoice.get("sales_invoice_id"):
        return invoice
    shown = dict(invoice)
    with connection.cursor() as cursor:
        shown["items"] = shown_lines(cursor, invoice["sales_invoice_id"])
    return shown
