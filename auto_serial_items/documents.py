"""The stock documents of a company that keeps some items by quantity.

Such a company uses the serial screens and the serial views as they are. A line
of an item kept by serial number carries its typed serials, as always. A line of
an item kept by quantity carries a quantity; here, on the way in, it is checked
and given its serial numbers by the tenant SQL (add_auto_serial_items.sql), so
that the view saves the whole document through the functions it has always
called. On the way out a line by quantity goes back as item, quantity and price,
and a generated serial number never leaves.

Every function here does nothing for a company without the option.
"""

import json
import logging
from decimal import Decimal
from functools import wraps
from uuid import UUID

from django.db import connection
from django.http import JsonResponse
from django.utils.translation import gettext

from .state import (GENERATED_SERIAL, as_json, auto_serial_items_enabled, database_refusal, is_generated,
                    quantity_items, quantity_names)

logger = logging.getLogger(__name__)


# ── The door ─────────────────────────────────────────────────────────

def _release():
    """Give the company's lock back; a connection that cannot do it is closed, which gives it back too."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT auto_serial_items_release()")
    except Exception:
        logger.exception("Could not release the lock of a save with lines by quantity; closing the connection")
        connection.close()


def shown(request, response):
    """The response as it may leave: a generated serial number that slipped into it is taken out and logged."""
    if response is None or getattr(response, "streaming", False):
        return response
    kind = response.get("Content-Type", "")
    if not kind.startswith(("application/json", "text/")):
        return response
    try:
        text = response.content.decode(response.charset or "utf-8")
    except (AttributeError, UnicodeDecodeError):
        return response
    if not GENERATED_SERIAL.search(text):
        return response
    logger.error("A generated serial number was taken out of the answer of %s", request.path)
    response.content = GENERATED_SERIAL.sub("", text).encode(response.charset or "utf-8")
    return response


def kept_by_quantity(view):
    """For a view that saves or shows a stock document. A company that keeps some items by quantity
    saves one document at a time, from the moment its lines by quantity are given serial numbers until
    it is written, and no generated serial number leaves in the answer. Any other company is passed
    straight through."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not auto_serial_items_enabled(request):
            return view(request, *args, **kwargs)
        held = False
        if request.method == "POST":
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT auto_serial_items_hold()")
                held = True
            except Exception as exc:
                logger.warning("A save waited too long for the company's lock: %s", exc)
                message = gettext("Someone else was saving the same records at that moment, so nothing was saved. "
                                  "Save again.")
                return JsonResponse({"success": False, "status": "error", "message": message})
        try:
            response = view(request, *args, **kwargs)
        finally:
            if held:
                _release()
        return shown(request, response)
    return wrapped


def not_typed(request, serial):
    """Whether a serial typed on a screen of such a company has the look kept for generated numbers."""
    return is_generated(serial) and auto_serial_items_enabled(request)


def _refusal(exc, fallback):
    message = database_refusal(exc)
    if message is None:
        logger.exception("Could not work out the lines by quantity of a document")
        message = fallback
    return message


def _lines(sql, params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return as_json(cursor.fetchone()[0])


# ── Purchase bills ───────────────────────────────────────────────────

def check_lines(request, data, priced=True):
    """Before the view checks a bill or a sale: each line by quantity is checked and marked, with the
    item's own name and no serials. Returns a refusal to send, or None."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    try:
        data["items"] = _lines("SELECT auto_serial_items_checked_lines(%s::jsonb, %s)",
                               [json.dumps(data["items"]), priced])
    except Exception as exc:
        return JsonResponse({"success": False, "message": _refusal(exc, gettext("Invalid request data!"))})
    return None


def fill_bill(request, data, purchase_id=None):
    """After the view's own checks: each line by quantity of the bill gets its serial numbers, new ones
    for new pieces and the bill's own for the pieces it keeps. Returns a refusal to send, or None."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    try:
        data["items"] = _lines("SELECT auto_serial_items_bill_lines(%s::jsonb, %s)",
                               [json.dumps(data["items"]), purchase_id])
    except Exception as exc:
        fallback = (gettext("Failed to Update Purchase, try again!") if purchase_id
                    else gettext("Failed to make Purchase, try again!"))
        return JsonResponse({"success": False, "message": _refusal(exc, fallback)})
    return None


def _line_by_kind(line, names):
    """One line of a saved document as its screen shows it."""
    if not isinstance(line, dict):
        return line
    if str(line.get("item_name") or "").upper() in names:
        return {"item_name": line.get("item_name"), "qty": line.get("qty"), "unit_price": line.get("unit_price"),
                "serials": [], "by_quantity": True}
    serials = line.get("serials")
    if isinstance(serials, list) and any(is_generated(s.get("serial") if isinstance(s, dict) else s) for s in serials):
        # Never expected: a piece with a generated number under an item kept by serial number.
        logger.error("A generated serial number under the item %s was not shown", line.get("item_name"))
        line = dict(line, serials=[s for s in serials
                                   if not is_generated(s.get("serial") if isinstance(s, dict) else s)])
    return line


def bill_by_kind(request, bill):
    """A saved bill as the purchase screen reopens it: a line of an item kept by quantity as item,
    quantity and price, marked ``by_quantity``; every other line, and every other company's bill,
    exactly as it came."""
    if not auto_serial_items_enabled(request):
        return bill
    bill = as_json(bill)
    if not isinstance(bill, dict) or not isinstance(bill.get("items"), list):
        return bill
    names = quantity_names(request)
    return dict(bill, items=[_line_by_kind(line, names) for line in bill["items"]])


def _held_pieces(result):
    """The serials a bill or a load cannot let go, split into typed ones and a count of generated ones."""
    typed, counted = {}, set()
    for key in ("sold_serials", "returned_serials", "reserved_serials"):
        serials = result.get(key) or []
        typed[key] = [serial for serial in serials if not is_generated(serial)]
        counted.update(serial for serial in serials if is_generated(serial))
    return typed, len(counted)


def bill_delete_refusal(request, result):
    """Why a bill cannot be deleted, when pieces of items kept by quantity are in the way.

    ``validate_purchase_delete`` lists the serials that are sold, returned or held. Here the generated
    ones leave those lists, and are counted instead. Returns ``(line, whole)``: the line that counts
    them, to stand with the typed serials the view lists, and the whole refusal when no typed serial
    is in the way. Both None when no generated piece is in the way, and for any other company."""
    if not auto_serial_items_enabled(request) or not isinstance(result, dict):
        return None, None
    typed, count = _held_pieces(result)
    if not count:
        return None, None
    result.update(typed)
    if not any(typed.values()):
        return None, gettext("This bill cannot be deleted: %(count)s of its pieces are already sold, returned or held "
                             "on a draft.") % {"count": count}
    # Worded so that it reads the same for one piece and for many.
    return gettext("Pieces kept by quantity already sold, returned or held on a draft: %(count)s.") % {"count": count}, None


def shipping_by_kind(request, bill_id, saved):
    """A saved bill's shipping as the purchase screen reads it back. The rates come by serial number;
    here the generated numbers leave them, and each line by quantity gets its rate by line instead
    (``line_rates``, in the order of the bill's lines: its item and the rate of its first piece that
    has one). As it came for any other company."""
    if not auto_serial_items_enabled(request) or not isinstance(saved, dict):
        return saved
    rates = saved.get("rates") if isinstance(saved.get("rates"), dict) else {}
    names = quantity_names(request)
    with connection.cursor() as cursor:
        cursor.execute("SELECT get_current_purchase(%s)", [bill_id])
        row = cursor.fetchone()
    bill = as_json(row[0]) if row and row[0] else {}
    line_rates = []
    for line in bill.get("items") or []:
        if not isinstance(line, dict) or str(line.get("item_name") or "").upper() not in names:
            line_rates.append(None)
            continue
        pieces = [s.get("serial") if isinstance(s, dict) else s for s in line.get("serials") or []]
        rate = next((rates[piece] for piece in pieces if piece in rates), "")
        line_rates.append({"item_name": line.get("item_name"), "rate": rate})
    return dict(saved, rates={serial: rate for serial, rate in rates.items() if not is_generated(serial)},
                line_rates=line_rates)


def bill_cost_by_kind(request, cost):
    """A bill's linked expenses as its panel shows them (``auto_serial_items_bill_cost_json``): the row
    of a line by quantity gets, where a serial and its state would stand, how many pieces it is and how
    many of them are in stock, sold or returned. As it came for any other company."""
    if not auto_serial_items_enabled(request) or not isinstance(cost, dict):
        return cost
    rows = []
    for row in cost.get("serials") or []:
        if isinstance(row, dict) and row.get("by_quantity"):
            state = [text % {"count": row.get(key)} for key, text in (
                ("in_stock", gettext("%(count)s in stock")), ("sold", gettext("%(count)s sold")),
                ("returned", gettext("%(count)s returned"))) if row.get(key)]
            row = dict(row, serial=gettext("Each of %(count)s") % {"count": row.get("qty")}, state=", ".join(state))
        rows.append(row)
    return dict(cost, serials=rows)


# ── Opening stock ────────────────────────────────────────────────────

def opening_load(request, load):
    """An opening stock load as ``create_opening_stock`` takes it: each line by quantity gets a new
    serial number for every piece. Returns ``(load, refusal)``; the load as it came for any other
    company."""
    if not auto_serial_items_enabled(request):
        return load, None
    try:
        return _lines("SELECT auto_serial_items_opening_data(%s::jsonb)", [json.dumps(load)]), None
    except Exception as exc:
        message = _refusal(exc, gettext("Opening-stock data is invalid."))
        return None, JsonResponse({"status": "error", "message": message}, status=400)


def load_by_kind(request, load):
    """A saved opening stock load as its screen shows it: a line of an item kept by quantity as item,
    quantity and cost, with how many of its pieces are still in stock; every other line as it came."""
    if not auto_serial_items_enabled(request) or not isinstance(load, dict) or not isinstance(load.get("items"), list):
        return load
    names = quantity_names(request)
    items = []
    for line in load["items"]:
        if not isinstance(line, dict) or str(line.get("item_name") or "").upper() not in names:
            items.append(_line_by_kind(line, names))
            continue
        serials = [s for s in line.get("serials") or [] if isinstance(s, dict)]
        shown_line = {key: value for key, value in line.items() if key != "serials"}
        shown_line.update(serials=[], by_quantity=True, qty=line.get("qty", len(serials)),
                          in_stock=sum(1 for s in serials if s.get("in_stock")))
        items.append(shown_line)
    return dict(load, items=items)


# ── Sale invoices ────────────────────────────────────────────────────

def _checkout_invoice(cursor, data):
    """The invoice a cash sale's bank payment already made with this checkout's key, or None."""
    payment = data.get("walk_in_payment")
    key = payment.get("request_key") if isinstance(payment, dict) else None
    if not isinstance(key, str) or not key.strip():
        return None
    try:
        key = str(UUID(key.strip()))
    except ValueError:
        return None
    cursor.execute("SELECT to_regclass('walk_in_sale_settlements') IS NOT NULL")
    if not cursor.fetchone()[0]:
        return None
    cursor.execute("SELECT sales_invoice_id FROM walk_in_sale_settlements WHERE request_key = %s::uuid", [key])
    row = cursor.fetchone()
    return row[0] if row else None


def check_sale(request, data):
    """Before the sale view checks a sale: each line by quantity is checked and marked, with the item's
    own name and no serials. A cash sale's bank payment that was already saved with this checkout's key
    gets the pieces that sale took, so that sending it again answers with the same invoice. Returns a
    refusal to send, or None."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    try:
        with connection.cursor() as cursor:
            saved = _checkout_invoice(cursor, data)
            if saved:
                cursor.execute("SELECT auto_serial_items_sale_lines(%s::jsonb, %s)", [json.dumps(data["items"]), saved])
            else:
                cursor.execute("SELECT auto_serial_items_checked_lines(%s::jsonb)", [json.dumps(data["items"])])
            data["items"] = as_json(cursor.fetchone()[0])
    except Exception as exc:
        return JsonResponse({"success": False, "message": _refusal(exc, gettext("Invalid request data!"))})
    return None


def _below_cost(request, cursor, items, sale_id):
    """The question to ask before a line by quantity is sold at or below the cost of the pieces it
    would take, or None. The sale view asks it of each typed serial; here a line is compared in total
    with its pieces, against their final cost where linked expenses are shown and raise it."""
    from landed_cost.reports import linked_costs_visible

    cursor.execute("SELECT auto_serial_items_sale_preview_json(%s::jsonb, %s)", [json.dumps(items), sale_id])
    preview = as_json(cursor.fetchone()[0]) or []
    final_shown = linked_costs_visible(request)
    for line in preview:
        qty = int(line.get("qty") or 0)
        if int(line.get("pieces") or 0) < qty:
            continue  # Not enough in stock: the save refuses it in quantities.
        selling = Decimal(str(line.get("unit_price") or 0)) * qty
        cost = Decimal(str(line.get("cost") or 0))
        final_cost = Decimal(str(line.get("final_cost") or 0))
        values = {"item": line.get("item_name")}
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


def fill_sale(request, data, sale_id=None, payment=None):
    """After the sale view's own checks: the question before selling a line by quantity below cost,
    unless it was answered, and then the pieces each such line takes, the oldest in stock first and,
    on a changed invoice, the ones it already holds. ``payment`` is what ``walk_in.sale_parameters``
    made for a cash sale paid by bank; its lines are replaced by the ones with their pieces. Returns
    a refusal or a question to send, or None."""
    if not auto_serial_items_enabled(request) or not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    try:
        with connection.cursor() as cursor:
            if not data.get("force"):
                question = _below_cost(request, cursor, data["items"], sale_id)
                if question:
                    return JsonResponse({"success": False, "confirm": True, "message": question})
            cursor.execute("SELECT auto_serial_items_sale_lines(%s::jsonb, %s)", [json.dumps(data["items"]), sale_id])
            data["items"] = as_json(cursor.fetchone()[0])
    except Exception as exc:
        fallback = gettext("Failed to Update Sale, try again!") if sale_id else gettext("Failed to make Sale, try again!")
        return JsonResponse({"success": False, "message": _refusal(exc, fallback)})
    if payment is not None:
        payment[2] = json.dumps(data["items"])  # the lines, in the place sale_parameters gives them
    return None


def sale_by_kind(request, invoice):
    """A saved invoice as the sale screen reopens it: a line of an item kept by quantity as item,
    quantity and price, marked ``by_quantity``, with what is in stock of the item now; every other
    line, and every other company's invoice, exactly as it came."""
    if not auto_serial_items_enabled(request):
        return invoice
    invoice = as_json(invoice)
    if not isinstance(invoice, dict) or not isinstance(invoice.get("items"), list):
        return invoice
    names = quantity_names(request)
    stock = {entry["item_name"]: entry["in_stock"] for entry in quantity_items(request)}
    lines = []
    for line in invoice["items"]:
        line = _line_by_kind(line, names)
        if isinstance(line, dict) and line.get("by_quantity"):
            line["in_stock"] = stock.get(line.get("item_name"), 0)
        lines.append(line)
    return dict(invoice, items=lines)


def sale_delete_refusal(request, result, sale_id):
    """Why an invoice cannot be deleted, when returned pieces of items kept by quantity are in the way.

    ``validate_sales_delete`` lists the serials customers returned. Here the generated ones leave the
    list and are counted instead. Returns ``(line, whole)`` as ``bill_delete_refusal`` does."""
    if not auto_serial_items_enabled(request) or not isinstance(result, dict):
        return None, None
    serials = result.get("returned_serials") or []
    typed = [serial for serial in serials if not is_generated(serial)]
    count = len(serials) - len(typed)
    if not count:
        return None, None
    result["returned_serials"] = typed
    if not typed:
        return None, gettext("Sale invoice #%(invoice)s cannot be changed or deleted: a piece on it has been through "
                             "a customer return.") % {"invoice": sale_id}
    return gettext("Pieces kept by quantity already returned by the customer: %(count)s.") % {"count": count}, None


def serial_not_found(request, serial):
    """The sale screen's answer for a typed serial with the look kept for generated numbers: it is
    never looked up, and the answer says why without repeating it (``shown`` stands for it in a list
    of pasted serials). None for every other serial and every other company."""
    if not not_typed(request, serial):
        return None
    return {"success": False, "shown": "AS-…",
            "message": gettext("A serial number cannot be AS- and ten digits: those numbers are kept for the system.")}
