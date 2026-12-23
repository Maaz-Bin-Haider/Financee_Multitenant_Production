from decimal import Decimal, InvalidOperation

from django import template
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _

from landed_cost.purchase import page_data as bill_shipping_page_data
from auto_serials.state import auto_serials_enabled
from landed_cost.reports import (
    AUTO_LABELS, REPORT_LABELS, SERIAL_REPORTS, can_see_bill_cost, can_see_serial_cost, linked_costs_visible, report_available,
    report_page_data)
from landed_cost.views import VOUCHERS, can_view, workspace_state

register = template.Library()


def _decimal(value):
    try:
        return Decimal(str(value if value is not None else 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


@register.filter
def landed_cost_money(value):
    """1,234.56 in every language, the same way the page's script writes amounts."""
    return f"{_decimal(value):,.2f}"


@register.filter
def landed_cost_plain(value):
    """1234.56 for a number field, which accepts no grouping and only a dot."""
    return f"{_decimal(value):.2f}"


@register.simple_tag(takes_context=True)
def landed_cost_shortcut(context, kind, input_id, navigate):
    """The Attach to stock button for a voucher screen; nothing at all when there is nothing to show."""
    request = context.get("request")
    if request is None or kind not in VOUCHERS or not can_view(request, kind) or not workspace_state(request)[0]:
        return ""
    return render_to_string("landed_cost/shortcut.html",
                            {"kind": kind, "input_id": input_id, "navigate": navigate}, request=request)


def _labels(request):
    labels = {key: _(text) for key, text in REPORT_LABELS.items()}
    if auto_serials_enabled(request):
        labels.update({key: _(text) for key, text in AUTO_LABELS.items()})
    return labels


@register.simple_tag(takes_context=True)
def landed_cost_reports(context):
    """On the stock reports page: what the breakdown under a Serial Ledger needs. Nothing at all for a
    company that does not use linked expenses.

    The Linked Expenses report was one of these reports; a saved link to it opens it where it is now.
    """
    request = context.get("request")
    if request is None or not linked_costs_visible(request):
        return ""
    if request.GET.get("report") == "linked-expenses" and report_available(request):
        return format_html('<script>location.replace("{}");</script>', reverse("invoices:linked_expenses"))
    if not any(can_see_serial_cost(request, name) for name in SERIAL_REPORTS):
        return ""
    page_data = {"serial_url": reverse("landed_cost:serial_cost"), "labels": _labels(request)}
    return render_to_string("landed_cost/reports_include.html", {"page_data": page_data}, request=request)


@register.simple_tag(takes_context=True)
def landed_cost_linked_expenses(context):
    """On the Linked Expenses tab of Invoices & Bills: the report's filters, labels and script."""
    request = context.get("request")
    if request is None or not report_available(request):
        return ""
    report = report_page_data(request)
    page_data = {"serial_url": None, "labels": {**_labels(request), **report["labels"]}, "report": report["report"]}
    return render_to_string("landed_cost/reports_include.html", {"page_data": page_data}, request=request)


@register.simple_tag(takes_context=True)
def landed_cost_bill_panel(context, input_id, navigate):
    """Under a purchase bill: its expenses and each serial's final cost, read only."""
    request = context.get("request")
    if request is None or not linked_costs_visible(request) or not can_see_bill_cost(request):
        return ""
    return render_to_string("landed_cost/bill_panel.html", {
        "input_id": input_id, "navigate": navigate, "page_data": {"labels": _labels(request)},
    }, request=request)


@register.simple_tag(takes_context=True)
def landed_cost_bill_shipping(context):
    """On the purchase screen: the shipping fields, only for a company that enters shipping on its bills."""
    request = context.get("request")
    data = bill_shipping_page_data(request) if request is not None else None
    if data is None:
        return ""
    return render_to_string("landed_cost/bill_shipping.html", {"page_data": data}, request=request)
