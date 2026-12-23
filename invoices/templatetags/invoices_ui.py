from django import template

from invoices.tabs import shown_tabs

register = template.Library()


@register.simple_tag(takes_context=True)
def invoices_menu(context):
    """Whether the side panel lists Invoices & Bills: only for a user with one of its tabs."""
    request = context.get("request")
    return bool(request is not None and shown_tabs(request))


@register.inclusion_tag("invoices/header.html", takes_context=True)
def invoices_header(context, current):
    """The page's name and its tabs, above each of them."""
    return {"tabs": shown_tabs(context["request"]), "current": current}
