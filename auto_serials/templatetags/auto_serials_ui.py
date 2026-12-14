import json

from django import template
from django.db import connection
from django.template.loader import render_to_string
from django.utils.translation import gettext as _, gettext_noop

from auto_serials.state import auto_serials_enabled

register = template.Library()

SCREENS = ("purchase", "opening", "sale")
# Text the item lines' script shows; translated with the page.
LABELS = {
    "hint": gettext_noop("Choose an item, then type its quantity and price."),
    "intro": gettext_noop("Load the stock you already hold at go-live, costed and with no vendor payable."),
    "quantity": gettext_noop("Quantity"),
    "choose_item": gettext_noop("Choose an item for every line."),
    "line_problem": gettext_noop("Enter a whole quantity from 1 to 10,000 and a price above zero for %(item)s."),
    "line_problem_opening": gettext_noop("Enter a whole quantity from 1 to 10,000 and a cost of zero or more "
                                         "for %(item)s."),
    "no_items": gettext_noop("Add at least one item with a quantity and a price above zero."),
    "no_items_opening": gettext_noop("Add at least one item with a quantity."),
    "no_export": gettext_noop("Add items with a quantity and a price first."),
    "stock": gettext_noop("%(in_stock)s in stock, %(sold)s sold"),
    # The sale screen.
    "hint_sale": gettext_noop("Choose an item, then type its quantity and price. A serial number is optional."),
    "item_header": gettext_noop("Item Name"),
    "search_item": gettext_noop("Search item name…"),
    "note": gettext_noop("Serial (optional)"),
    "note_problem": gettext_noop("A serial note can have at most 200 characters."),
    "in_stock": gettext_noop("%(count)s in stock"),
    "more_in_stock": gettext_noop("%(count)s more in stock"),
    "over_stock": gettext_noop("Only %(count)s available"),
}


def _stock():
    """The items in stock and how many pieces of each, for the sale screen's item list."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_stock_json()")
        stock = cursor.fetchone()[0]
    return json.loads(stock) if isinstance(stock, str) else stock


@register.simple_tag(takes_context=True)
def auto_serials_lines(context, screen):
    """Item lines with a typed quantity on a purchase bill, an opening stock load or a sale invoice;
    nothing at all for a company without automatic serials."""
    request = context.get("request")
    if request is None or screen not in SCREENS or not auto_serials_enabled(request):
        return ""
    page_data = {"screen": screen, "labels": {key: _(text) for key, text in LABELS.items()}}
    if screen == "sale":
        page_data["stock"] = _stock()
    return render_to_string("auto_serials/lines.html", {"page_data": page_data}, request=request)
