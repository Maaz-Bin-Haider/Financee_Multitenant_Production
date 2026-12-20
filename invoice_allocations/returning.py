"""Read-only preview of links a return would release."""

import json

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from auto_serial_items.documents import kept_by_quantity
from auto_serial_items.returns import preview_serials

from .views import has_workspace


@login_required
@never_cache
@require_POST
@kept_by_quantity
def release_preview(request, kind):
    feature_and_permission = {
        "sale": ("sale_returns", "sale_return"),
        "purchase": ("purchase_returns", "purchase_return"),
        "draft": ("draft_invoices", "draft_return"),
    }.get(kind)
    if feature_and_permission is None:
        raise Http404
    try:
        data = json.loads(request.body)
        serials = data["serials"]
        raw_id = data.get("return_id")
        return_id = int(raw_id) if raw_id else None
        if (not isinstance(serials, list) or len(serials) > 1000
                or any(not isinstance(value, str) or len(value) > 100 for value in serials)
                or (return_id is not None and not 0 < return_id <= 9223372036854775807)):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Invalid return selection."}, status=400)

    feature, permission = feature_and_permission
    verb = "update" if return_id else "create"
    if (not request.tenant_company.feature_enabled(feature)
            or not request.user.has_perms((f"auth.view_{permission}", f"auth.{verb}_{permission}"))
            or request.user.groups.filter(name="view_only_users").exists()):
        return JsonResponse({"error": "You do not have permission to preview this return."}, status=403)
    if not has_workspace(request):
        return JsonResponse({"releases": []})
    # A company that keeps some items by quantity: the pieces its lines by quantity mean count too.
    serials, refusal = preview_serials(request, kind, data, serials, return_id)
    if refusal:
        return JsonResponse({"error": refusal}, status=400)

    with connection.cursor() as cursor:
        if kind == "draft" and return_id:
            cursor.execute("SELECT sales_return_id FROM draftreturns WHERE draft_return_id=%s", [return_id])
            row = cursor.fetchone()
            return_id = row[0] if row else None
        releases = _preview(cursor, "purchase" if kind == "purchase" else "sale", return_id, serials)
    return JsonResponse({"releases": releases})


def _preview(cursor, kind, return_id, serials):
    serials = sorted(set(serials))
    if kind == "purchase":
        candidates = """
            SELECT pi.purchase_invoice_id AS document_id, pi.unit_price AS amount
            FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id)
            WHERE u.serial_number=ANY(%s)
        """
        params = [serials]
    else:
        candidates = """
            SELECT COALESCE(previous.document_id, sold.document_id) AS document_id,
                   COALESCE(previous.amount, sold.amount) AS amount
            FROM unnest(%s::text[]) AS requested(serial)
            LEFT JOIN LATERAL (
                SELECT p.document_id, p.amount
                FROM salesreturnitems ri
                JOIN invoice_allocation_return_sources p ON p.document_kind='sale' AND p.return_line_id=ri.return_item_id
                WHERE ri.sales_return_id=%s AND ri.serial_number=requested.serial
            ) previous ON true
            LEFT JOIN LATERAL (
                SELECT si.sales_invoice_id AS document_id, su.sold_price AS amount
                FROM purchaseunits u JOIN soldunits su USING (unit_id) JOIN salesitems si USING (sales_item_id)
                WHERE u.serial_number=requested.serial AND su.status='Sold'
                ORDER BY su.sold_unit_id DESC LIMIT 1
            ) sold ON previous.document_id IS NULL
        """
        params = [serials, return_id]
    cursor.execute(
        f"""
        WITH incoming AS ({candidates}),
        replaced AS (
            SELECT document_id, amount FROM invoice_allocation_return_sources
            WHERE document_kind=%s AND return_id=%s
        ),
        impact AS (
            SELECT document_id, sum(amount) AS delta
            FROM (SELECT * FROM incoming UNION ALL SELECT document_id, -amount FROM replaced) adjustments
            WHERE document_id IS NOT NULL GROUP BY document_id
        )
        SELECT d.id, GREATEST(d.total_amount-d.returned_amount-i.delta,0),
               a.voucher_kind, a.voucher_id, a.amount
        FROM impact i JOIN invoice_allocation_documents d ON d.id=i.document_id AND d.kind=%s
        JOIN invoice_allocations a ON a.document_kind=d.kind AND a.document_id=d.id
        ORDER BY d.id, a.id DESC
        """,
        [*params, kind, return_id, kind],
    )
    by_document = {}
    for document, due, voucher_kind, voucher, amount in cursor.fetchall():
        _, links = by_document.setdefault(document, (due, []))
        links.append((voucher_kind, voucher, amount))
    releases = []
    for document, (due, links) in by_document.items():
        excess = sum(amount for _, _, amount in links) - due
        for voucher_kind, voucher, amount in links:
            if excess <= 0:
                break
            released = min(amount, excess)
            releases.append({"document": document, "voucher_kind": voucher_kind, "voucher": voucher,
                             "amount": format(released, ".2f")})
            excess -= released
    return releases
