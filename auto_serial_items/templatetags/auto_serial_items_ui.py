from django import template
from django.db import connection
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _, gettext_noop

from auto_serial_items.state import as_json, auto_serial_items_enabled, quantity_items

register = template.Library()

SCREENS = ("purchase", "opening", "sale")
# The return screens add lines of invoice (or bill), item and quantity under their serial rows,
# with their own script.
RETURN_SCREENS = ("sale_return", "purchase_return")
# Text the lines' script shows; translated with the page.
LABELS = {
    "quantity": gettext_noop("Quantity"),
    "hint": gettext_noop("Kept by quantity: type how many."),
    "quantity_problem": gettext_noop("Enter a whole quantity from 1 to 10,000 for %(item)s."),
    "price_problem": gettext_noop("%(item)s: enter a price above zero, or remove the line."),
    "cost_problem": gettext_noop("Enter a cost of zero or more for %(item)s."),
    "stock": gettext_noop("%(in_stock)s in stock, %(sold)s sold"),
    "not_allowed": gettext_noop("Not allowed"),
    # The sale screen.
    "add_line": gettext_noop("＋ Add Item by Quantity"),
    "choose_item": gettext_noop("Choose an item for every line."),
    "item_header": gettext_noop("Item Name"),
    "search_item": gettext_noop("Search item name…"),
    "in_stock": gettext_noop("%(count)s in stock"),
    "more_in_stock": gettext_noop("%(count)s more in stock"),
    "over_stock": gettext_noop("Only %(count)s available"),
}
# Text the return lines' script shows.
RETURN_LABELS = {
    "add_line": gettext_noop("Add Line by Quantity"),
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
    "section": gettext_noop("Items by Quantity to Return"),
    "hint": gettext_noop("Choose a sale invoice and item, then type how many come back."),
    "document_item": gettext_noop("Invoice and item"),
    "search": gettext_noop("Search invoice or item…"),
    "option": gettext_noop("Invoice #%(number)s · %(date)s"),
    "chosen": gettext_noop("Invoice #%(number)s · %(item)s"),
    "choose_line": gettext_noop("Choose a sale invoice and item for every line."),
    "nothing": gettext_noop("No item kept by quantity is left to return for this customer."),
    "pdf_document": gettext_noop("Invoice"),
}
PURCHASE_RETURN_LABELS = {
    "section": gettext_noop("Items by Quantity to Return"),
    "hint": gettext_noop("Choose a bill and item, then type how many go back."),
    "document_item": gettext_noop("Bill and item"),
    "search": gettext_noop("Search bill or item…"),
    "option": gettext_noop("Bill #%(number)s · %(date)s"),
    "chosen": gettext_noop("Bill #%(number)s · %(item)s"),
    "choose_line": gettext_noop("Choose a bill and item for every line."),
    "nothing": gettext_noop("No item kept by quantity is in stock to return to this vendor."),
    "pdf_document": gettext_noop("Bill"),
}


@register.simple_tag(takes_context=True)
def auto_serial_items_lines(context, screen):
    """On a purchase bill, an opening stock load, a sale invoice or a return: what the screen needs to
    take a line of an item kept by quantity beside its lines with serials; nothing at all for a
    company that keeps every item by serial number."""
    request = context.get("request")
    if request is None or screen not in SCREENS + RETURN_SCREENS or not auto_serial_items_enabled(request):
        return ""
    if screen in RETURN_SCREENS:
        labels = dict(RETURN_LABELS, **(SALE_RETURN_LABELS if screen == "sale_return" else PURCHASE_RETURN_LABELS))
        page_data = {"screen": screen, "labels": {key: _(text) for key, text in labels.items()}}
        return render_to_string("auto_serial_items/return_lines.html", {"page_data": page_data}, request=request)
    page_data = {"screen": screen, "labels": {key: _(text) for key, text in LABELS.items()},
                 "items": quantity_items(request)}
    return render_to_string("auto_serial_items/lines.html", {"page_data": page_data}, request=request)


@register.filter
def auto_serial_items_on(request):
    """In a template: whether the request's company keeps some items by quantity; False for any other."""
    return bool(request) and auto_serial_items_enabled(request)


# What the items page's own script calls for such a company, written into it in place: where it fills
# the update form with an item, and inside the text of a row of the list, after the item's name.
SCRIPTS = {
    "fill": "\n    if (window.AutoSerialItemChoice) AutoSerialItemChoice.fill(item);",
    "badge": '" + (window.AutoSerialItemChoice ? AutoSerialItemChoice.badge(it) : "") + "',
}


@register.simple_tag(takes_context=True)
def auto_serial_items_script(context, place):
    """Inside the items page's script: the call into the choice script; nothing at all for a company
    that keeps every item by serial number, whose page stays as it was to the byte."""
    request = context.get("request")
    if request is None or place not in SCRIPTS or not auto_serial_items_enabled(request):
        return ""
    return mark_safe(SCRIPTS[place])


CHOICE_PLACES = ("add", "update", "page")


@register.simple_tag(takes_context=True)
def auto_serial_items_choice(context, place, item=None):
    """In an item's form: how its stock is kept, by serial number or by quantity. ``add`` is a new
    item, ``update`` the form the items page fills in, ``page`` a form drawn with its item. Nothing at
    all for a company that keeps every item by serial number."""
    request = context.get("request")
    if request is None or place not in CHOICE_PLACES or not auto_serial_items_enabled(request):
        return ""
    state = {"by_quantity": False, "bought": False}
    item_id = item.get("item_id") if isinstance(item, dict) else None
    if place == "page" and item_id:
        with connection.cursor() as cursor:
            cursor.execute("SELECT auto_serial_items_item_json(%s)", [item_id])
            state = as_json(cursor.fetchone()[0])
    return render_to_string("auto_serial_items/choice.html", {"place": place, "state": state}, request=request)


@register.simple_tag(takes_context=True)
def auto_serial_items_reports(context, page):
    """On the stock, sales and monthly reports pages: what the company's reports with both kinds of
    item, and its Income Statement by cost of goods sold, need to show. They are drawn by the script
    of the reports by item and line (auto_serials/reports.html), with its column names; nothing at
    all for a company that keeps every item by serial number."""
    from auto_serials.templatetags.auto_serials_ui import MONTHLY_LABELS, REPORT_LABELS, REPORT_PAGES
    request = context.get("request")
    if request is None or page not in REPORT_PAGES or not auto_serial_items_enabled(request):
        return ""
    labels = MONTHLY_LABELS if page == "monthly" else REPORT_LABELS
    page_data = {"page": page, "labels": {key: _(text) for key, text in labels.items()}}
    return render_to_string("auto_serials/reports.html", {"page_data": page_data}, request=request)
