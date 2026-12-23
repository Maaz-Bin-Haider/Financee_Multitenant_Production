"""The Invoices & Bills page. Each tab has an address of its own; the Allocations tab keeps the one it
had (``/invoice-allocations/``), so saved links still open it. Nothing here posts or stores anything."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from financee.security import deny_response
from landed_cost.reports import report_available

from .tabs import shown_tabs


@login_required
@never_cache
@require_GET
def first_tab(request):
    tabs = shown_tabs(request)
    return redirect(tabs[0]["url"]) if tabs else deny_response(request)


@login_required
@never_cache
@require_GET
def linked_expenses(request):
    if not report_available(request):
        return deny_response(request)
    return render(request, "invoices/linked_expenses.html")
