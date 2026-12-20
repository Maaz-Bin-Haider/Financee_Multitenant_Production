from django.utils.translation import gettext
import json

from django.core.exceptions import ValidationError
from django.shortcuts import render, redirect
from django.db import DatabaseError, connection, transaction
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from financee.db_errors import database_reason
from financee.entry_dates import date_refusal
from financee.save_once import save_once
from stock_locations.purchase import bill_location
from auto_serials.opening_stock import load_without_serials, opening_stock_create
from auto_serials.state import auto_serials_enabled
from auto_serial_items.documents import kept_by_quantity, load_by_kind, not_typed, opening_load

VIEW_PERM      = "auth.view_opening_stock"
CREATE_PERM    = "auth.create_opening_stock"
DELETE_PERM    = "auth.delete_opening_stock"
RECLASS_PERM   = "auth.reclassify_opening_balance"


def _view_only(request):
    """Someone in the view-only group looks, whatever else they may do."""
    return request.user.groups.filter(name="view_only_users").exists()


def _as_dict(row):
    data = row[0] if row and row[0] is not None else {}
    if isinstance(data, str):
        data = json.loads(data)
    return data


@login_required
def opening_stock_page(request):
    """Render the Opening Stock onboarding section."""
    may_change = not _view_only(request)
    if not request.user.has_perm(VIEW_PERM):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    return render(
        request,
        "opening_stock_templates/opening_stock_template.html",
        {
            "can_create":  may_change and request.user.has_perm(CREATE_PERM),
            "can_delete":  may_change and request.user.has_perm(DELETE_PERM),
            "can_reclass": may_change and request.user.has_perm(RECLASS_PERM),
            "base_currency": getattr(
                getattr(request, "tenant_company", None), "base_currency", None
            ),
        },
    )


@login_required
@save_once
@kept_by_quantity
def create_opening_stock(request):
    """Create one opening-stock load (Debit Inventory / Credit Opening Balance)."""
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": gettext("POST required")}, status=405)
    if _view_only(request) or not request.user.has_perm(CREATE_PERM):
        return JsonResponse({"status": "error", "message": gettext("You do not have permission to add opening stock.")}, status=403)

    try:
        body = json.loads(request.body or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"status": "error", "message": gettext("Invalid request data.")}, status=400)
    as_of = body.get("as_of_date") if isinstance(body, dict) else None
    refusal = date_refusal(as_of, future=gettext("Date cannot be in the future.")) if as_of else None
    if refusal:
        return JsonResponse({"status": "error", "message": refusal}, status=400)
    if auto_serials_enabled(request):
        # Item, quantity and cost only: the database makes the serial numbers.
        return opening_stock_create(request, body)

    items = body.get("items") or []
    if not items:
        return JsonResponse(
            {"status": "error", "message": gettext("Add at least one item with serials.")},
            status=400,
        )

    payload_data = {
        "as_of_date":    body.get("as_of_date") or None,
        "vendor_name":   body.get("vendor_name") or None,
        "notes":         body.get("notes") or None,
        "created_by_id": request.user.id,
        "items":         items,
    }
    # A company that keeps some items by quantity: those lines get a serial number for every piece.
    payload_data, refusal = opening_load(request, payload_data)
    if refusal is not None:
        return refusal
    payload = json.dumps(payload_data)
    try:
        # None unless this company tracks stock locations.
        location = bill_location(request, body)
        with connection.cursor() as cursor:
            if location:
                # The load and its location are saved together or not at all.
                with transaction.atomic():
                    cursor.execute("SELECT create_opening_stock(%s::jsonb);", [payload])
                    data = _as_dict(cursor.fetchone())
                    if data.get("status") == "success":
                        location.save(cursor, data["opening_stock_id"])
            else:
                cursor.execute("SELECT create_opening_stock(%s::jsonb);", [payload])
                data = _as_dict(cursor.fetchone())
    except ValidationError as exc:
        return JsonResponse({"status": "error", "message": exc.messages[0]}, status=400)
    except (DatabaseError, TypeError, ValueError) as exc:
        return JsonResponse(
            {"status": "error", "message": database_reason(exc) or gettext("Opening-stock data is invalid.")},
            status=400,
        )

    status = 200 if data.get("status") == "success" else 400
    return JsonResponse(data, status=status)


@login_required
@kept_by_quantity
def list_opening_stock(request):
    """Return all opening-stock loads."""
    if not request.user.has_perm(VIEW_PERM):
        return JsonResponse([], safe=False, status=403)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT get_opening_stock_loads_json();")
            row = cursor.fetchone()
        data = row[0] if row and row[0] is not None else []
        if isinstance(data, str):
            data = json.loads(data)
    except Exception as exc:  # pragma: no cover
        return JsonResponse({"error": str(exc)}, status=500)
    return JsonResponse(data, safe=False)


@login_required
@kept_by_quantity
def opening_stock_details(request):
    """Return one opening-stock load with its items + serials."""
    if not request.user.has_perm(VIEW_PERM):
        return JsonResponse({"error": gettext("Access denied.")}, status=403)
    try:
        load_id = int(request.GET.get("id"))
    except (TypeError, ValueError):
        return JsonResponse({"error": gettext("Invalid id.")}, status=400)
    with connection.cursor() as cursor:
        cursor.execute("SELECT get_opening_stock_load_details(%s);", [load_id])
        data = _as_dict(cursor.fetchone())
    if not data:
        return JsonResponse({"error": gettext("Opening stock entry not found.")}, status=404)
    # A company with automatic serials gets each line's quantities, not its serials.
    return JsonResponse(load_by_kind(request, load_without_serials(request, data)), safe=False)


@login_required
@kept_by_quantity
def delete_opening_stock(request):
    """Delete an opening-stock load (blocked if any unit was already sold)."""
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": gettext("POST required")}, status=405)
    if _view_only(request) or not request.user.has_perm(DELETE_PERM):
        return JsonResponse({"status": "error", "message": gettext("You do not have permission to delete opening stock.")}, status=403)
    try:
        load_id = int(json.loads(request.body or "{}").get("id"))
    except (TypeError, ValueError):
        return JsonResponse({"status": "error", "message": gettext("Invalid id.")}, status=400)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT delete_opening_stock(%s);", [load_id])
            data = _as_dict(cursor.fetchone())
    except DatabaseError as exc:
        # A refusal the database words itself (an expense is attached to this load) is shown as it is.
        return JsonResponse(
            {
                "status": "error",
                "message": database_reason(exc) or (
                    gettext("Opening stock cannot be reversed after its quantity "
                    "has been consumed.")
                ),
            },
            status=400,
        )
    status = 200 if data.get("status") == "success" else 400
    return JsonResponse(data, status=status)


@login_required
def check_serials(request):
    """Live serial validation for the entry form (mirrors purchase check).

    Returns {success, results:{serial:{status:'ok'|'in_stock'|'ever_existed'}}}.
    """
    if not request.user.has_perm(VIEW_PERM):
        return JsonResponse({"success": False, "message": gettext("Permission denied.")})
    if request.method != "POST":
        return JsonResponse({"success": False, "message": gettext("POST required.")})
    if auto_serials_enabled(request):
        return JsonResponse({"success": False, "message": gettext("This company does not enter serial numbers.")})
    try:
        payload = json.loads(request.body or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"success": False, "message": gettext("Invalid JSON.")})
    serials = payload.get("serials", [])
    if not isinstance(serials, list):
        return JsonResponse({"success": False, "message": gettext("'serials' must be a list.")})
    cleaned = [str(s).strip() for s in serials if str(s).strip()]
    results = {}
    # AS- and ten digits is kept for the pieces of items kept by quantity: the screen marks it itself.
    cleaned = [s for s in cleaned if not not_typed(request, s)]
    if cleaned:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT serial_number, in_stock FROM purchaseunits WHERE serial_number = ANY(%s)",
                [cleaned],
            )
            found = {r[0]: r[1] for r in cursor.fetchall()}
        for s in cleaned:
            if s in found:
                results[s] = {"status": "in_stock" if found[s] else "ever_existed", "label": ""}
            else:
                results[s] = {"status": "ok", "label": ""}
    return JsonResponse({"success": True, "results": results})


@login_required
def opening_balance_status(request):
    """Return the Opening Balance Equity status (balance + needs_reclass)."""
    if not request.user.has_perm(VIEW_PERM):
        return JsonResponse({"error": gettext("Access denied.")}, status=403)
    with connection.cursor() as cursor:
        cursor.execute("SELECT get_opening_balance_status_json();")
        data = _as_dict(cursor.fetchone())
    return JsonResponse(data, safe=False)


@login_required
def reclassify_opening_balance(request):
    """Sweep the Opening Balance Equity into Owner's Capital (one journal entry)."""
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": gettext("POST required")}, status=405)
    if _view_only(request) or not request.user.has_perm(RECLASS_PERM):
        return JsonResponse({"status": "error", "message": gettext("You do not have permission to reclassify.")}, status=403)
    payload = json.dumps({"created_by_id": request.user.id})
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT reclassify_opening_balance_to_capital(%s::jsonb);",
            [payload],
        )
        data = _as_dict(cursor.fetchone())
    status = 200 if data.get("status") in ("success", "noop") else 400
    return JsonResponse(data, status=status)
