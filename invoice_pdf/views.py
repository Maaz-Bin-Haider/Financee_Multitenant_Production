"""What a sale invoice PDF prints besides the sale: read by the sale screen, changed on the Settings page.

Company names come from the admin; the rest is kept by tenancy/sql/add_invoice_pdf.sql.
"""
import json

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.utils.translation import gettext, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from financee.db_errors import refused_save
from financee.save_once import save_once

from .notes import _loaded, documents_on, notes_on

# The refusals raised in tenancy/sql/add_invoice_pdf.sql, named here for the catalogues.
REFUSALS = (
    gettext_noop("Someone else changed these settings in the meantime. Open the page again and repeat your change."),
    gettext_noop("The address can have at most 200 characters on 3 lines."),
    gettext_noop("The phone line can have at most 80 characters."),
    gettext_noop("Enter a valid email address, or leave it empty."),
    gettext_noop("At most 12 ready texts can be kept."),
    gettext_noop("Each ready text needs a title and its wording."),
    gettext_noop("The title of a ready text can have at most 40 characters."),
    gettext_noop("A ready text can have at most 1000 characters."),
    gettext_noop("Two ready texts have the same title."),
    gettext_noop("The notes on the PDF can have at most 1000 characters."),
    gettext_noop("A ready text you ticked was deleted in Settings. Untick it and save again."),
)


def can_manage(request):
    """Whether this user may change the company's invoice details and ready texts."""
    return (documents_on(request) and request.user.has_perm("auth.manage_invoice_pdf")
            and not request.user.groups.filter(name="view_only_users").exists())


def _refused(message, status):
    return JsonResponse({"success": False, "message": message}, status=status)


@login_required
@never_cache
@require_GET
def details(request):
    """The company's name and lines, and the customer's phone and address, for the PDF of the open sale.
    Under /sale/, so only for users who may see sale invoices."""
    if not documents_on(request):
        return _refused(gettext("Access denied."), 403)
    with connection.cursor() as cursor:
        cursor.execute("SELECT invoice_pdf_details_json(%s)", [request.GET.get("party", "").replace("\x00", "")])
        found = _loaded(cursor.fetchone()[0])
    found["company"]["name"] = request.tenant_company.name
    return JsonResponse({"success": True, **found})


@login_required
@require_POST
@save_once
def save_settings(request):
    """Save the company's lines and its ready texts, all together."""
    if not can_manage(request):
        return _refused(gettext("You do not have permission to change the invoice PDF."), 403)
    try:
        data = json.loads(request.body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return _refused(gettext("Invalid JSON"), 400)
    if not notes_on(request):
        data.pop("texts", None)  # they are not on the page, and stay as they are
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT save_invoice_pdf_settings(%s::jsonb, %s)",
                           [json.dumps(data).replace("\\u0000", ""), request.user.id])
            saved = _loaded(cursor.fetchone()[0])
    except Exception as exc:
        return _refused(refused_save(exc), 400)
    return JsonResponse({"success": True, "message": gettext("Invoice PDF settings saved."), "settings": saved})
