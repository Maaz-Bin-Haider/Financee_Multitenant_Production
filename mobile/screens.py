"""What a page of the website carries in itself for its own script.

The items with their stock, the banks and the ready texts are written into the
page when the website draws it, and have no address of their own. The app asks for
them here. Each is read by the very function that fills the page, and only for
whoever may open that page (spotlight/policy.py, which mirrors its checks). With
them come the names its box for a party offers, all at once: a phone searches them
as each letter is typed, without waiting for the server.
"""
from collections.abc import Callable
from dataclasses import dataclass
import json

from django.db import connection

from auto_serial_items.state import quantity_items
from auto_serials.state import auto_serials_enabled
from invoice_pdf.notes import notes_on, pdf_settings
from sale.walk_in import payment_context
from spotlight.policy import DOCUMENTS, Target


@dataclass(frozen=True)
class Screen:
    target: Target
    carried: Callable


def items_by_quantity(request):
    """[{"item_name", "in_stock"}]: every item of a company with automatic
    serials, the ones kept by quantity of a mixed one, none of any other."""
    if not auto_serials_enabled(request):
        return quantity_items(request)
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_stock_json()")
        stock = cursor.fetchone()[0]
    return (json.loads(stock) if isinstance(stock, str) else stock) or []


def parties(request):
    """The names of /parties/autocomplete-party without a cash account, or None for
    who may not ask it (PROTECTED_PREFIX_PERMS in financee/security.py)."""
    if not request.user.has_perm("auth.view_party"):
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT party_name FROM Parties WHERE COALESCE(is_cash, false) = false ORDER BY party_name")
        return [name for name, in cursor.fetchall()]


def _sale(request):
    # A bank payment names the pieces it sells, so a company without serials never has one.
    banks = [] if auto_serials_enabled(request) else payment_context().get("walk_in_banks", [])
    return {
        "parties": parties(request),
        "items": items_by_quantity(request),
        "banks": [{"key": key, "name": name} for key, name in banks],
        # None where the sale has no notes for its PDF at all.
        "texts": pdf_settings()["texts"] if notes_on(request) else None,
    }


SCREENS = {"sale": Screen(DOCUMENTS["sale"], _sale)}
