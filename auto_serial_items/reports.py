"""The reports of a company that keeps some items by quantity.

Each report reads from a reader of tenancy/sql/add_auto_serial_items.sql that holds both kinds: a piece
of an item kept by serial number is a row with its serial, as in any serial company, and the pieces of
an item kept by quantity are one row for each document line, with how many they are. The figures and
totals are the report's own. A report asked for by one serial answers a generated number as a serial
nobody has.
"""

from .documents import not_typed
from .state import auto_serial_items_enabled

__all__ = ["auto_serial_items_enabled", "not_typed", "stock_worth_sql", "item_history_sql", "untyped_filter"]

# A serial filter no serial matches: control characters, which no screen can type into a serial.
NO_SERIAL = "\x1f" * 3


def stock_worth_sql(linked):
    """Stock Worth with both kinds; with linked expenses and final cost for a company that uses them."""
    if linked:
        return ("SELECT item_name, quantity, serial_number, serial_comment, bill_id, bill_date, pieces, purchase_price,"
                " final_cost_per_piece, purchase_value, linked_expenses, final_cost"
                " FROM auto_serial_items_stock_worth()")
    return ("SELECT item_name, quantity, serial_number, serial_comment, bill_id, bill_date, pieces, purchase_price,"
            " purchase_value FROM auto_serial_items_stock_worth()")


def item_history_sql(linked):
    """Item History with both kinds; a purchase row names its linked expenses for a company that uses them."""
    if linked:
        return "SELECT * FROM auto_serial_items_item_history(%s, %s, %s)"
    return ("SELECT item_name, transaction_date, transaction_type, document_id, counterparty, serial_number,"
            " serial_comment, quantity, price FROM auto_serial_items_item_history(%s, %s, %s)")


def untyped_filter(request, serial):
    """A report's serial filter as the report may use it: a generated number finds nothing."""
    return NO_SERIAL if not_typed(request, serial) else serial
