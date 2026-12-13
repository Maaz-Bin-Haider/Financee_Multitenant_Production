"""What the "selling below cost" warning compares against.

A company that attaches expenses to stock is warned against the final cost of
a piece that carries linked expenses: its purchase cost plus those expenses.
Only the warning changes. Nothing here reaches a posting, and a sale's cost of
goods sold stays at purchase cost.
"""

from decimal import Decimal

from django.db import connection

from .reports import linked_costs_visible


def final_cost_for_warning(request, cursor, serial, purchase_price):
    """The final cost of a piece that carries linked expenses, else None.

    None keeps the caller's existing comparison with the purchase price, so a
    company that does not use linked expenses is warned exactly as before.
    """
    if purchase_price is None or not linked_costs_visible(request):
        return None
    cursor.execute("SELECT landed_cost_final_cost(%s)", [serial])
    row = cursor.fetchone()
    final_cost = row[0] if row else None
    return final_cost if final_cost is not None and final_cost > purchase_price else None


def add_final_costs(request, draft):
    """Give each reserved serial of a draft its final cost, where it carries linked expenses."""
    if not isinstance(draft, dict) or not linked_costs_visible(request):
        return draft
    details = [detail for item in draft.get("items") or [] for detail in item.get("reserved_details") or []]
    serials = [detail["serial"] for detail in details if detail.get("serial")]
    if not serials:
        return draft
    with connection.cursor() as cursor:
        cursor.execute("SELECT s, landed_cost_final_cost(s) FROM unnest(%s::text[]) AS s", [serials])
        final_costs = dict(cursor.fetchall())
    for detail in details:
        final_cost = final_costs.get(detail.get("serial"))
        if (final_cost is not None and detail.get("unit_cost") is not None
                and final_cost > Decimal(str(detail["unit_cost"]))):
            detail["final_cost"] = float(final_cost)
    return draft
