from django import template

from invoice_allocations.views import allocation_report_kinds, can_view, has_workspace

register = template.Library()


@register.simple_tag(takes_context=True)
def has_allocation_workspace(context):
    return has_workspace(context["request"])


@register.simple_tag(takes_context=True)
def can_open_allocation_workspace(context, kind=None):
    request = context["request"]
    if kind is None:
        return bool(allocation_report_kinds(request))
    if not getattr(request, "tenant_is_active", False):
        return False
    return can_view(request, kind) and has_workspace(request)
