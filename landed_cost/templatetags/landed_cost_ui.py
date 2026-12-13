from decimal import Decimal, InvalidOperation

from django import template
from django.template.loader import render_to_string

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
