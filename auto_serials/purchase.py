"""Purchase bills of a company with automatic serials: item, quantity and price per line.

Thin, like the purchase view it stands in for. The pieces a bill keeps, adds or
removes, the serial numbers made for them and every refusal about quantities live
in the tenant SQL (``auto_serial_create_purchase`` and ``auto_serial_update_purchase``,
which call ``create_purchase`` and ``update_purchase_invoice`` unchanged). This module
checks the request as the purchase view does, calls them in the same transaction as
the bill's description, and never sends a serial number to the browser. Deleting a
bill is unchanged: it works by bill number.
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils.translation import gettext

from attachments.utils import save_document_attachments
from financee.entry_dates import too_early

from .state import auto_serials_enabled, database_refusal

logger = logging.getLogger(__name__)

CASH_PARTY = "Cash Purchase"
# Most lines one bill may hold; the database checks the same.
MAX_LINES = 500
SERIALS_REFUSED = "This company enters quantities; serial numbers are made by the system."


def _refused(message):
    return JsonResponse({"success": False, "message": message})


def _price(value):
    """A price above zero, as a Decimal, or None."""
    if isinstance(value, bool):
        return None
    try:
        price = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return price if price.is_finite() and price > 0 else None


def _quantity(value):
    """A whole quantity above zero, or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, float) and value.is_integer():
        return int(value) if value > 0 else None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        return int(value.strip()) or None
    return None


def bill_lines(cursor, items):
    """The request's lines as the database takes them, with each item's own name; or a refusal."""
    if not isinstance(items, list) or not items:
        return None, gettext("Atlest one item is required to make a Purchase")
    if len(items) > MAX_LINES:
        return None, gettext("Enter between 1 and 500 lines.")
    lines = []
    for item in items:
        if not isinstance(item, dict):
            return None, gettext("Each line needs an item and a quantity.")
        if "serials" in item:
            return None, gettext(SERIALS_REFUSED)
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
        price = _price(item.get("unit_price"))
        if price is None:
            return None, gettext("Invalid Price")
        lines.append({"item_name": row[0], "qty": qty, "unit_price": float(price)})
    return lines, None


def _line_key(lines):
    return sorted(((line.get("item_name") or "").strip().upper(), int(line.get("qty") or 0),
                   Decimal(str(line.get("unit_price") or 0)).quantize(Decimal("0.0001")))
                  for line in lines or [])


def _unchanged(cursor, purchase_id, party_name, purchase_date, description, lines):
    """Whether the request leaves the bill as it is, so that only its attachments are saved."""
    cursor.execute("SELECT get_current_purchase(%s)", [purchase_id])
    current = cursor.fetchone()[0]
    if isinstance(current, str):
        current = json.loads(current)
    if not current:
        return False
    return ((current.get("Party") or "").strip().upper() == party_name.upper()
            and str(current.get("invoice_date") or "") == purchase_date
            and (current.get("description") or "").strip() == description
            and _line_key(current.get("items")) == _line_key(lines))


def _view_only(request):
    return request.user.groups.filter(name="view_only_users").exists()


def purchase_submit(request, data, purchase_id):
    """Save a new bill or a changed one. The purchase view sends here every save of a company
    with automatic serials, after it has checked the attachments."""
    is_cash = (data.get("purchase_type") or "credit").lower() == "cash"
    party_name = (data.get("party_name") or "").strip() if isinstance(data.get("party_name"), str) else ""
    description = (data.get("description") or "").strip() if isinstance(data.get("description"), str) else ""
    if not is_cash and not party_name:
        return _refused(gettext("Party name is required."))
    if not data.get("purchase_date"):
        return _refused(gettext("Date name is required."))
    try:
        purchase_date = datetime.strptime(str(data.get("purchase_date")), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return _refused(gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format."))
    if purchase_date > date.today():
        return _refused(gettext("Purchase date cannot be in the future."))
    if too_early(purchase_date):
        return _refused(too_early(purchase_date))
    purchase_date = purchase_date.strftime("%Y-%m-%d")

    if _view_only(request):
        return _refused(gettext("You do not have permission to Update Purchase") if purchase_id
                        else gettext("You do not have permission to Purchase"))
    if not request.user.has_perm("auth.update_purchase" if purchase_id else "auth.create_purchase"):
        return _refused(gettext("You do not have permission to Update Purchase") if purchase_id
                        else gettext("You do not have permission to Create Purchase"))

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
                                            "Choose Purchase Type = Cash Purchase instead."))
            lines, refusal = bill_lines(cursor, data.get("items"))
            if refusal:
                return _refused(refusal)
            lines_json = json.dumps(lines)

            if not purchase_id:
                if is_cash:
                    cursor.execute("SELECT get_cash_party_id('purchase')")
                    party_id = cursor.fetchone()[0]
                else:
                    party_id = party[0]
                with transaction.atomic():
                    cursor.execute("SELECT auto_serial_create_purchase(%s, %s, %s::jsonb, %s)",
                                   [party_id, purchase_date, lines_json, request.user.id])
                    invoice_id = cursor.fetchone()[0]
                    cursor.execute("UPDATE purchaseinvoices SET description=%s WHERE purchase_invoice_id=%s",
                                   [description or None, invoice_id])
                    save_document_attachments(request, "purchase", invoice_id)
                return JsonResponse({"success": True, "message": gettext("Purchase Successfull")})

            # A cash bill keeps the cash party, which the bill names. update_purchase_invoice matches
            # the vendor's name exactly, so it gets the name as stored, whatever case was typed.
            bill_party = CASH_PARTY if is_cash else party[2]
            if request.FILES and _unchanged(cursor, purchase_id, bill_party, purchase_date, description, lines):
                # The bill itself is unchanged, so its lines and journal are not rewritten.
                save_document_attachments(request, "purchase", purchase_id)
                return JsonResponse({"success": True,
                                     "message": gettext("Purchase attachments saved successfully.")})
            with transaction.atomic():
                cursor.execute("SELECT auto_serial_update_purchase(%s, %s::jsonb, %s, %s, %s)",
                               [purchase_id, lines_json, bill_party, purchase_date, request.user.id])
                cursor.execute("UPDATE purchaseinvoices SET description=%s WHERE purchase_invoice_id=%s",
                               [description or None, purchase_id])
                save_document_attachments(request, "purchase", purchase_id)
            return JsonResponse({"success": True, "message": gettext("Update Successfull")})
    except ValidationError as exc:
        return _refused(exc.messages[0])
    except Exception as exc:
        message = database_refusal(exc)
        if message is None:
            logger.exception("Could not save a purchase bill with automatic serials")
            message = (gettext("Failed to Update Purchase, try again!") if purchase_id
                       else gettext("Failed to make Purchase, try again!"))
        return _refused(message)


def delete_refusal(result):
    """Why a bill cannot be deleted, counted in pieces: validate_purchase_delete lists the serials."""
    held = set()
    for key in ("sold_serials", "returned_serials", "reserved_serials"):
        held.update(result.get(key) or [])
    return gettext("This bill cannot be deleted: %(count)s of its pieces are already sold, returned or held "
                   "on a draft.") % {"count": len(held)}


def bill_without_serials(request, bill):
    """A bill as the purchase screen reopens it: for a company with automatic serials, each line's
    item, quantity and price only; for any other company, exactly as it came."""
    if not auto_serials_enabled(request):
        return bill
    if isinstance(bill, str):
        bill = json.loads(bill)
    if not isinstance(bill, dict):
        return bill
    shown = dict(bill)
    shown["items"] = [{"item_name": line.get("item_name"), "qty": line.get("qty"), "unit_price": line.get("unit_price")}
                      for line in bill.get("items") or [] if isinstance(line, dict)]
    return shown
