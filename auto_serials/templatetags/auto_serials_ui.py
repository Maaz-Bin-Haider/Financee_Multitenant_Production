import json

from django import template
from django.db import connection
from django.template.loader import render_to_string
from django.utils.translation import gettext as _, gettext_noop

from auto_serials.state import auto_serials_enabled

register = template.Library()

SCREENS = ("purchase", "opening", "sale", "sale_return", "purchase_return")
# The return screens choose an invoice or a bill, an item and a quantity, with their own script.
RETURN_SCREENS = ("sale_return", "purchase_return")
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
    "serial_twice": gettext_noop('The serial "%(serial)s" is typed more than once on this sale.'),
    "paste_left_out": gettext_noop("Only the first %(count)s pasted serials fit this line's boxes; the rest "
                                   "were left out."),
    "in_stock": gettext_noop("%(count)s in stock"),
    "more_in_stock": gettext_noop("%(count)s more in stock"),
    "over_stock": gettext_noop("Only %(count)s available"),
}
RETURN_LABELS = {
    "section": gettext_noop("Items to Return"),
    "add_line": gettext_noop("Add Line"),
    "quantity": gettext_noop("Quantity"),
    "price": gettext_noop("Price"),
    "total_qty": gettext_noop("Total Quantity"),
    "returnable": gettext_noop("%(count)s can be returned"),
    "over_returnable": gettext_noop("Only %(count)s can be returned"),
    "line_problem": gettext_noop("Enter a whole quantity from 1 to 10,000 for %(item)s."),
    "pdf_item": gettext_noop("Item"),
    "pdf_qty": gettext_noop("Qty"),
    "pdf_amount": gettext_noop("Amount"),
    "pdf_total": gettext_noop("Total Quantity:"),
}
SALE_RETURN_LABELS = {
    "hint": gettext_noop("Choose a sale invoice and item, then type how many come back."),
    "document_item": gettext_noop("Invoice and item"),
    "search": gettext_noop("Search invoice or item…"),
    "option": gettext_noop("Invoice #%(number)s · %(date)s"),
    "chosen": gettext_noop("Invoice #%(number)s · %(item)s"),
    "choose_line": gettext_noop("Choose a sale invoice and item for every line."),
    "no_lines": gettext_noop("Add at least one line with an invoice, an item and a quantity."),
    "nothing": gettext_noop("Nothing left to return for this customer."),
    "pdf_document": gettext_noop("Invoice"),
}
PURCHASE_RETURN_LABELS = {
    "hint": gettext_noop("Choose a bill and item, then type how many go back."),
    "document_item": gettext_noop("Bill and item"),
    "search": gettext_noop("Search bill or item…"),
    "option": gettext_noop("Bill #%(number)s · %(date)s"),
    "chosen": gettext_noop("Bill #%(number)s · %(item)s"),
    "choose_line": gettext_noop("Choose a bill and item for every line."),
    "no_lines": gettext_noop("Add at least one line with a bill, an item and a quantity."),
    "nothing": gettext_noop("Nothing in stock to return to this vendor."),
    "pdf_document": gettext_noop("Bill"),
}


def _stock():
    """Every item and how many pieces of it are in stock, 0 for none, for the sale screen's item list."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_stock_json()")
        stock = cursor.fetchone()[0]
    return json.loads(stock) if isinstance(stock, str) else stock


@register.simple_tag(takes_context=True)
def auto_serials_lines(context, screen):
    """Item lines with a typed quantity on a purchase bill, an opening stock load or a sale invoice,
    and lines of invoice (or bill), item and quantity on the two return screens; nothing at all for
    a company without automatic serials."""
    request = context.get("request")
    if request is None or screen not in SCREENS or not auto_serials_enabled(request):
        return ""
    if screen in RETURN_SCREENS:
        labels = dict(RETURN_LABELS, **(SALE_RETURN_LABELS if screen == "sale_return" else PURCHASE_RETURN_LABELS))
        page_data = {"screen": screen, "labels": {key: _(text) for key, text in labels.items()}}
        return render_to_string("auto_serials/lines.html", {"page_data": page_data, "returns": True},
                                request=request)
    page_data = {"screen": screen, "labels": {key: _(text) for key, text in LABELS.items()}}
    if screen == "sale":
        page_data["stock"] = _stock()
    return render_to_string("auto_serials/lines.html", {"page_data": page_data}, request=request)


# The reports pages: names of the columns the company's reports add, Sale-wise Profit by line, and
# the Income Statement with the cost of the goods sold in place of purchases.
REPORT_PAGES = ("stock", "sales", "monthly")
REPORT_LABELS = {
    "bill_id": gettext_noop("Bill"),
    "bill_date": gettext_noop("Bill date"),
    "pieces": gettext_noop("Pieces"),
    "purchase_value": gettext_noop("Purchase value"),
    "final_cost_per_piece": gettext_noop("Final cost per piece"),
    "document_id": gettext_noop("Document"),
    "serial_note": gettext_noop("Serial"),
    "invoice_id": gettext_noop("Invoice"),
    "quantity": gettext_noop("Quantity"),
    "sale_wise_sub": gettext_noop("Per-line profit (returned pieces excluded)"),
    "summary_sub": gettext_noop("Net totals for the selected period (returned pieces excluded)"),
}
MONTHLY_LABELS = {
    "cogs": gettext_noop("Cost of Goods Sold"),
    "cogs_gross": gettext_noop("Cost of Pieces Sold"),
    "cogs_returns": gettext_noop("Less: Cost of Pieces Returned"),
    "total_cogs": gettext_noop("Total Cost of Goods Sold"),
    "profit_formula": gettext_noop("(Sales − Cost of Goods Sold − Expenses)"),
}


@register.filter
def auto_serials_on(request):
    """In a template: whether the request's company has automatic serials, so a page can word its text
    without serials; False for any other company."""
    return bool(request) and auto_serials_enabled(request)


@register.simple_tag(takes_context=True)
def auto_serials_reports(context, page):
    """On the stock, sales and monthly reports pages: what the company's reports by item and line, and
    its Income Statement, need to show; on the stock and sales pages nothing at all for a company
    without automatic serials. The Income Statement is by cost of goods sold for every company."""
    request = context.get("request")
    if request is None or page not in REPORT_PAGES or (page != "monthly" and not auto_serials_enabled(request)):
        return ""
    labels = MONTHLY_LABELS if page == "monthly" else REPORT_LABELS
    page_data = {"page": page, "labels": {key: _(text) for key, text in labels.items()}}
    return render_to_string("auto_serials/reports.html", {"page_data": page_data}, request=request)
