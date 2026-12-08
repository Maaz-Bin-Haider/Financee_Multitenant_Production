from django import template

from invoice_allocations.views import can_view, has_workspace

register = template.Library()


@register.simple_tag(takes_context=True)
def has_allocation_workspace(context):
    return has_workspace(context["request"])


@register.simple_tag(takes_context=True)
def can_open_allocation_workspace(context, kind=None):
    request = context["request"]
    if not getattr(request, "tenant_is_active", False):
        return False
    if kind:
        return can_view(request, kind) and has_workspace(request)
    return (request.user.has_perm("auth.view_accounts_reports_page")
            and (can_view(request, "sale") or can_view(request, "purchase"))
            and has_workspace(request))
