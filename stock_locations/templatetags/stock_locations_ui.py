from django import template
from django.template.loader import render_to_string

from stock_locations.purchase import page_data as bill_page_data
from stock_locations.reports import reports_page_data, sale_page_data
from stock_locations.views import can_open, location_state

register = template.Library()


@register.simple_tag(takes_context=True)
def stock_location_menu(context):
    """Whether the main menu shows Stock Locations: the company has location records and the user may open them."""
    request = context.get("request")
    return bool(request is not None and can_open(request) and location_state(request)[0])


@register.simple_tag(takes_context=True)
def stock_location_bill_box(context, screen):
    """The Location box on a purchase bill or an opening stock load; nothing at all for a company
    that does not track stock locations."""
    request = context.get("request")
    data = bill_page_data(request, screen) if request is not None else None
    if data is None:
        return ""
    return render_to_string("stock_locations/bill_box.html", {"page_data": data}, request=request)


@register.simple_tag(takes_context=True)
def stock_location_reports(context):
    """On the stock reports page: the Stock Transfers report in the side panel and what the location
    columns and a serial's moves need. Nothing at all for a company that does not track stock locations."""
    request = context.get("request")
    data = reports_page_data(request) if request is not None else None
    if data is None:
        return ""
    return render_to_string("stock_locations/reports_include.html",
                            {"listed": "report" in data, "page_data": data}, request=request)


@register.simple_tag(takes_context=True)
def stock_location_sale_panel(context, screen):
    """Under the item lines of a sale screen: where the entered serials are. Nothing at all for a
    company that does not track stock locations."""
    request = context.get("request")
    data = sale_page_data(request, screen) if request is not None else None
    if data is None:
        return ""
    return render_to_string("stock_locations/sale_panel.html", {"page_data": data}, request=request)
