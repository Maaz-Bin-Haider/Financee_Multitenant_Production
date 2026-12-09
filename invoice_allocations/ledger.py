import json
from decimal import Decimal

from django.db import connection
from django.urls import reverse

from .views import VOUCHERS, allocation_report_kinds, can_view


LEDGER_RECORDS = {
    "Sale Invoice": ("sale", "sales_invoice_id"),
    "Purchase Invoice": ("purchase", "purchase_invoice_id"),
    "Receipt": ("receipt", "receipt_id"),
    "Payment": ("payment", "payment_id"),
    "Contra Entry": ("contra", "contra_id"),
}


def _record_key(detail, visible_kinds):
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except json.JSONDecodeError:
            return None
    record = LEDGER_RECORDS.get(detail.get("type")) if isinstance(detail, dict) else None
    if record and record[0] in visible_kinds and detail.get(record[1]):
        return record[0], detail[record[1]]


def add_ledger_allocations(request, rows, party_name):
    """Attach the current allocation state without changing posted ledger figures."""
    document_kinds = allocation_report_kinds(request) if rows else []
    if not document_kinds:
        return
    visible_kinds = set(document_kinds) | {kind for kind in VOUCHERS if can_view(request, kind)}
    row_keys = [_record_key(row["invoice_details"], visible_kinds) for row in rows]
    keys = {key for key in row_keys if key is not None}
    if not keys:
        return
    kinds, ids = zip(*keys)

    # The party check matters for Contra, whose journal appears on both ledgers.
    with connection.cursor() as cursor:
        cursor.execute("""
            WITH wanted AS (SELECT * FROM unnest(%s::text[], %s::bigint[]) AS w(kind, id)),
            records AS (
                SELECT d.kind, d.id, d.party_id, d.net_amount AS total, d.returned_amount AS returned, d.verified
                FROM wanted w JOIN invoice_allocation_documents d USING (kind, id)
                WHERE d.party_name = %s
                UNION ALL
                SELECT v.kind, v.id, v.party_id, v.amount, 0, true
                FROM wanted w JOIN invoice_allocation_vouchers v USING (kind, id)
                WHERE v.party_name = %s AND v.document_kind = ANY(%s::text[])
            )
            SELECT r.kind, r.id, r.total, r.returned, r.verified,
                   link.kind, link.id, link.amount, link.posted_on
            FROM records r
            LEFT JOIN LATERAL (
                SELECT a.voucher_kind AS kind, a.voucher_id AS id, a.amount, v.posted_on
                FROM invoice_allocations a
                LEFT JOIN invoice_allocation_vouchers v
                  ON v.kind = a.voucher_kind AND v.id = a.voucher_id AND v.party_id = r.party_id
                WHERE r.kind IN ('sale', 'purchase') AND a.document_kind = r.kind AND a.document_id = r.id
                UNION ALL
                SELECT a.document_kind, a.document_id, a.amount, d.posted_on
                FROM invoice_allocations a
                LEFT JOIN invoice_allocation_documents d
                  ON d.kind = a.document_kind AND d.id = a.document_id AND d.party_id = r.party_id
                WHERE r.kind IN ('receipt', 'payment', 'contra') AND a.voucher_kind = r.kind AND a.voucher_id = r.id
            ) link ON true
            ORDER BY link.posted_on, link.kind, link.id
        """, [list(kinds), list(ids), party_name, party_name, document_kinds])
        records = cursor.fetchall()

    allocations = {}
    for kind, record_id, total, returned, verified, linked_kind, linked_id, amount, date in records:
        allocation = allocations.setdefault((kind, record_id), {
            "total": total, "returned": returned, "verified": verified, "applied": Decimal(0),
            "links": [], "restricted_links": False, "voucher": kind in VOUCHERS,
        })
        if linked_id is not None:
            allocation["applied"] += amount
            if linked_kind in visible_kinds and date is not None:
                allocation["links"].append({
                    "kind": linked_kind, "id": str(linked_id), "amount": amount, "date": date,
                    "url": reverse("invoice_allocations:entry", args=(linked_kind, linked_id)),
                })
            else:
                allocation["restricted_links"] = True

    for allocation in allocations.values():
        total = allocation.pop("total")
        applied = allocation["applied"]
        if not allocation.pop("verified"):
            allocation.update(status="unverified", applied=None, remainder=None)
        else:
            allocation["remainder"] = max(total - applied, Decimal(0))
            if not total and allocation["returned"]:
                status = "returned"
            elif applied >= total:
                status = "settled"
            else:
                status = "partial" if applied else "open"
            allocation["status"] = status

    for row, key in zip(rows, row_keys):
        if key in allocations:
            row["allocation"] = allocations[key]
