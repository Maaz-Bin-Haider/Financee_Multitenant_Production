"""The tabs of the Invoices & Bills page, and who sees each.

The page has no right and no switch of its own. A tab shows for exactly the
user and company that could open the same thing where it was before: Sales
Invoices and Purchase Bills by the right to see that screen, Allocations by ``allocation_report_kinds``, Linked Expenses by
``report_available``. A user with no tab has no entry in the side panel.
"""

from dataclasses import dataclass

from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop

from invoice_allocations.views import allocation_report_kinds, can_view
from landed_cost.reports import report_available


@dataclass(frozen=True)
class Tab:
    key: str
    label: str
    icon: str
    url_name: str
    allowed: object


def shows_list(kind):
    """Whether a user may see the list of one kind: exactly who may open its entry screen."""
    return lambda request: getattr(request, "tenant_is_active", False) and can_view(request, kind)


TABS = (
    Tab("sale", gettext_noop("Sales Invoices"), "fa-file-invoice", "invoices:sales", shows_list("sale")),
    Tab("purchase", gettext_noop("Purchase Bills"), "fa-bag-shopping", "invoices:purchases", shows_list("purchase")),
    Tab("allocations", gettext_noop("Allocations"), "fa-link", "invoice_allocations:outstanding",
        allocation_report_kinds),
    Tab("linked_expenses", gettext_noop("Linked Expenses"), "fa-boxes-stacked", "invoices:linked_expenses",
        report_available),
)


def shown_tabs(request):
    """This user's tabs, in the order of the page. Worked out once for a request."""
    found = getattr(request, "_invoices_tabs", None)
    if found is None:
        found = [{"key": tab.key, "label": _(tab.label), "icon": tab.icon, "url": reverse(tab.url_name)}
                 for tab in TABS if tab.allowed(request)]
        request._invoices_tabs = found
    return found
