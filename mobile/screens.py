"""What a page of the website carries in itself for its own script.

The items with their stock, the banks and the ready texts are written into the
page when the website draws it, and have no address of their own. The app asks for
them here. Each is read by the very function that fills the page, and only for
whoever may open that page (spotlight/policy.py, which mirrors its checks).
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


def _sale(request):
    # A bank payment names the pieces it sells, so a company without serials never has one.
    banks = [] if auto_serials_enabled(request) else payment_context().get("walk_in_banks", [])
    return {
        "items": items_by_quantity(request),
        "banks": [{"key": key, "name": name} for key, name in banks],
        "texts": pdf_settings()["texts"] if notes_on(request) else [],
    }


SCREENS = {"sale": Screen(DOCUMENTS["sale"], _sale)}
