from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4, uuid5

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.http import Http404, HttpResponseForbidden, HttpResponseNotFound, JsonResponse
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_noop
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods


@dataclass(frozen=True)
class EntryType:
    url_name: str
    feature: str
    permission: str
    table: str
    id_column: str


VOUCHERS = {
    "receipt": EntryType("receipts:receipt", "receipts", "receipt", "receipts", "receipt_id"),
    "payment": EntryType("payments:payment", "payments", "payment", "payments", "payment_id"),
    "contra": EntryType("contra:contra", "contra", "contra_entry", "contra_entries", "contra_id"),
}
DOCUMENTS = {
    "sale": EntryType("sale:sales", "sales", "sale", "salesinvoices", "sales_invoice_id"),
    "purchase": EntryType("purchase:purchasing", "purchases", "purchase", "purchaseinvoices", "purchase_invoice_id"),
}
ENTRIES = VOUCHERS | DOCUMENTS
NAMES = {"receipt": "Receipt", "payment": "Payment", "contra": "Contra",
         "sale": "Sales invoice", "purchase": "Purchase bill"}
DOCUMENT_STATUSES = {
    "open": gettext_noop("Open"),
    "partial": gettext_noop("Partially settled"),
    "settled": gettext_noop("Settled"),
    "returned": gettext_noop("Returned"),
    "unverified": gettext_noop("Unverified"),
}


def can_view(request, kind):
    record = ENTRIES[kind]
    return (request.tenant_company.feature_enabled(record.feature)
            and request.user.has_perm(f"auth.view_{record.permission}"))


def source_url(kind, record_id):
    return f"{reverse(ENTRIES[kind].url_name)}?allocation_entry={record_id}"


def has_workspace(request):
    if not getattr(request, "tenant_is_active", False):
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('invoice_allocation_settings')")
        if not cursor.fetchone()[0]:
            return False
        cursor.execute("SELECT invoice_allocations_enabled() OR EXISTS (SELECT 1 FROM invoice_allocation_history)")
        return cursor.fetchone()[0]


def allocation_report_kinds(request):
    if (not getattr(request, "tenant_is_active", False)
            or not request.user.has_perm("auth.view_accounts_reports_page")):
        return []
    kinds = [kind for kind in DOCUMENTS if can_view(request, kind)]
    return kinds if kinds and has_workspace(request) else []


def _entity(cursor, kind, entry_id):
    view = "invoice_allocation_vouchers" if kind in VOUCHERS else "invoice_allocation_documents"
    cursor.execute(f"SELECT * FROM {view} WHERE kind=%s AND id=%s", [kind, entry_id])
    row = cursor.fetchone()
    return dict(zip((column.name for column in cursor.description), row)) if row else None


def _history(cursor, kind, entry_id):
    voucher = kind in VOUCHERS
    anchor = "voucher" if voucher else "document"
    other = "document" if voucher else "voucher"
    cursor.execute(
        f"""SELECT id, {other}_kind, {other}_id, old_amount, new_amount,
                   effective_date, actor_id, reason
            FROM invoice_allocation_history WHERE {anchor}_kind=%s AND {anchor}_id=%s
            ORDER BY id DESC LIMIT 100""",
        [kind, entry_id],
    )
    return cursor.fetchall()


def _applied(cursor, kind, entry_id):
    anchor = "voucher" if kind in VOUCHERS else "document"
    cursor.execute(
        f"SELECT COALESCE(sum(amount),0) FROM invoice_allocations WHERE {anchor}_kind=%s AND {anchor}_id=%s",
        [kind, entry_id],
    )
    return cursor.fetchone()[0]


def _options(cursor, kind, entry_id, record, document_query):
    cursor.execute(
        """
        SELECT d.id, d.posted_on, d.total_amount, d.returned_amount, d.net_amount,
               COALESCE(sum(a.amount),0),
               COALESCE(max(a.amount) FILTER (WHERE a.voucher_kind=%s AND a.voucher_id=%s),0)
        FROM invoice_allocation_documents d
        LEFT JOIN invoice_allocations a ON a.document_kind=d.kind AND a.document_id=d.id
        WHERE d.kind=%s AND d.party_id=%s AND d.verified AND (%s='' OR d.id::text=%s)
        GROUP BY d.id, d.posted_on, d.total_amount, d.returned_amount, d.net_amount
        HAVING d.net_amount > COALESCE(sum(a.amount),0)
            OR count(a.id) FILTER (WHERE a.voucher_kind=%s AND a.voucher_id=%s) > 0
        ORDER BY (count(a.id) FILTER (WHERE a.voucher_kind=%s AND a.voucher_id=%s) > 0) DESC, d.posted_on, d.id
        LIMIT 100
        """,
        [kind, entry_id, record["document_kind"], record["party_id"], document_query, document_query,
         kind, entry_id, kind, entry_id],
    )
    return [{"id": doc, "posted_on": posted, "total": total, "returned": returned,
             "applied": applied, "due": net - applied, "mine": mine, "limit": net - applied + mine,
             "url": reverse("invoice_allocations:entry", args=(record["document_kind"], doc))}
            for doc, posted, total, returned, net, applied, mine in cursor.fetchall()]


def _active_links(cursor, kind, entry_id):
    voucher = kind in VOUCHERS
    anchor = "voucher" if voucher else "document"
    other = "document" if voucher else "voucher"
    cursor.execute(
        f"SELECT {other}_kind, {other}_id, amount FROM invoice_allocations"
        f" WHERE {anchor}_kind=%s AND {anchor}_id=%s ORDER BY id",
        [kind, entry_id],
    )
    return cursor.fetchall()


def _money(value):
    try:
        amount = Decimal(value or "0")
    except InvalidOperation as exc:
        raise ValueError from exc
    if not amount.is_finite() or not Decimal(0) <= amount <= Decimal("999999999999.99"):
        raise ValueError
    if amount != amount.quantize(Decimal(".01")):
        raise ValueError
    return amount.quantize(Decimal(".01"))


def _save(request, kind, entry_id, record):
    changes = []
    try:
        unique_ids = set(request.POST.getlist("document_id"))
        if len(unique_ids) > 100:
            raise ValueError
        request_key = UUID(request.POST["request_key"])
        for text_id in unique_ids:
            document = int(text_id)
            if not 0 < document <= 9223372036854775807:
                raise ValueError
            initial = _money(request.POST[f"initial_{text_id}"])
            amount = _money(request.POST[f"amount_{text_id}"])
            if initial != amount:
                changes.append((document, initial, amount))
    except (KeyError, ValueError):
        messages.error(request, _("Enter valid allocation amounts with up to two decimal places."))
        return
    reason = request.POST.get("reason", "").strip()
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            # Read the switch before locking the voucher, the same order as SQL.
            cursor.execute("SELECT enabled FROM invoice_allocation_settings WHERE singleton AND enabled FOR SHARE")
            # Switched off, a saved allocation can still be removed, and nothing else.
            if not cursor.fetchone() and any(amount for document, initial, amount in changes):
                messages.error(request, _("Invoice allocation is disabled for this company."))
                return
            config = VOUCHERS[kind]
            cursor.execute(f"SELECT 1 FROM {config.table} WHERE {config.id_column}=%s FOR UPDATE", [entry_id])
            current = _entity(cursor, kind, entry_id)
            if current is None or current["document_kind"] != record["document_kind"]:
                messages.error(request, _("The voucher has changed. Review its current details."))
                return
            doc_kind = current["document_kind"]
            cursor.execute(
                """SELECT document_id, amount FROM invoice_allocations
                   WHERE voucher_kind=%s AND voucher_id=%s AND document_kind=%s""",
                [kind, entry_id, doc_kind],
            )
            existing = dict(cursor.fetchall())
            if any(existing.get(document, 0) != initial for document, initial, _ in changes):
                messages.error(request, _("An allocation has changed. Review the updated amounts and try again."))
                return
            # Fix the target lock order before applying decreases and increases.
            if changes:
                document_type = DOCUMENTS[doc_kind]
                cursor.execute(
                    f"SELECT {document_type.id_column} FROM {document_type.table}"
                    f" WHERE {document_type.id_column}=ANY(%s) ORDER BY {document_type.id_column} FOR UPDATE",
                    [[document for document, _, _ in changes]],
                )
            for document, initial, amount in sorted(changes, key=lambda change: (change[2] > change[1], change[0])):
                cursor.execute("SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)", [
                    kind, entry_id, doc_kind, document, amount, request.user.pk, reason,
                    str(uuid5(request_key, str(document))),
                ])
        if changes:
            messages.success(request, _("Allocations saved."))
    except DatabaseError as exc:
        cause = exc.__cause__
        code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
        message = cause.diag.message_primary if code == "ALC01" else _("Unable to save the allocation. Refresh and try again.")
        messages.error(request, message)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def entry(request, kind, entry_id):
    if kind not in ENTRIES or not 0 < entry_id <= 9223372036854775807:
        raise Http404
    availability = request.method == "GET" and request.GET.get("availability") == "1"
    if not can_view(request, kind):
        if availability:
            return JsonResponse({"available": False})
        raise Http404
    if not has_workspace(request):
        if request.method == "POST":
            messages.error(request, _("Invoice allocation is disabled for this company."))
            return redirect(source_url(kind, entry_id))
        if availability:
            return JsonResponse({"available": False})
        raise Http404
    with connection.cursor() as cursor:
        cursor.execute("SELECT invoice_allocations_enabled()")
        enabled = cursor.fetchone()[0]
        record = _entity(cursor, kind, entry_id)
        history = _history(cursor, kind, entry_id)
        applied = _applied(cursor, kind, entry_id) if availability and record else None

    voucher = kind in VOUCHERS
    target_kind = record["document_kind"] if voucher and record else None
    allowed = enabled and record is not None and (not voucher or can_view(request, target_kind))
    may_edit = bool(
        target_kind and can_view(request, target_kind)
        and request.user.has_perm(f"auth.update_{VOUCHERS[kind].permission}")
        and not request.user.groups.filter(name="view_only_users").exists()
    )
    can_edit = enabled and may_edit
    can_remove = may_edit and not enabled
    if availability:
        available = bool(allowed or history)
        response = {"available": available, "editable": can_edit}
        if available and applied is not None:
            total = record["amount"] if voucher else record["net_amount"]
            if voucher or (record["verified"] and total > 0):
                response["status"] = ("unallocated" if applied == 0 else
                                      "allocated" if applied >= total else "partial")
        return JsonResponse(response)
    if request.method == "POST":
        if not may_edit:
            return HttpResponseForbidden(_("You do not have permission to change these allocations."))
        _save(request, kind, entry_id, record)
        return redirect("invoice_allocations:entry", kind=kind, entry_id=entry_id)
    if not allowed and not history:
        raise Http404
    document_query = request.GET.get("document", "").strip()[:19]
    with connection.cursor() as cursor:
        options = _options(cursor, kind, entry_id, record, document_query if can_edit else "") if may_edit else []
        if can_remove:
            options = [row for row in options if row["mine"]]
        applied = _applied(cursor, kind, entry_id)
        active = _active_links(cursor, kind, entry_id)
    if record:
        record["applied"] = applied
        record["available"] = record["amount" if voucher else "net_amount"] - applied
    return TemplateResponse(request, "invoice_allocations/entry.html", {
        "record": record, "options": options, "document_query": document_query, "enabled": enabled,
        "can_edit": can_edit, "can_remove": can_remove and bool(options), "voucher": voucher,
        "entry_name": _(NAMES[kind]), "entry_id": entry_id, "source_url": source_url(kind, entry_id),
        "request_key": uuid4(),
        "applied_elsewhere": applied - sum(row["mine"] for row in options),
        "active": [{"kind": other, "name": _(NAMES[other]), "id": other_id, "amount": amount,
                    "url": reverse("invoice_allocations:entry", args=(other, other_id))}
                   for other, other_id, amount in active if can_view(request, other)],
        "history": [{"kind": other, "name": _(NAMES[other]), "id": other_id, "old": old, "new": new,
                     "date": effective, "actor": actor, "reason": reason}
                    for event_id, other, other_id, old, new, effective, actor, reason in history if can_view(request, other)],
    })


@login_required
@require_GET
def outstanding(request):
    kinds = allocation_report_kinds(request)
    kind = request.GET.get("kind", kinds[0] if kinds else "")
    status_filter = request.GET.get("status", "outstanding")
    if kind not in kinds or (status_filter not in DOCUMENT_STATUSES and status_filter not in ("outstanding", "all")):
        return HttpResponseNotFound(_("Report not found."))
    query = request.GET.get("q", "").strip()[:100]
    page = request.GET.get("page", "1")
    page = max(1, min(int(page), 10000)) if page.isascii() and page.isdigit() and len(page) <= 5 else 1
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT d.id, d.party_name, d.posted_on, d.total_amount, d.returned_amount, d.verified,
                   a.applied, GREATEST(d.net_amount-a.applied,0), s.status
            FROM invoice_allocation_documents d
            CROSS JOIN LATERAL (
                SELECT COALESCE(sum(amount),0) AS applied FROM invoice_allocations
                WHERE document_kind=d.kind AND document_id=d.id
            ) a
            CROSS JOIN LATERAL (
                SELECT CASE WHEN NOT d.verified THEN 'unverified'
                            WHEN d.net_amount=0 AND d.returned_amount>0 THEN 'returned'
                            WHEN a.applied>=d.net_amount THEN 'settled'
                            WHEN a.applied>0 THEN 'partial' ELSE 'open' END AS status
            ) s
            WHERE d.kind=%s AND (%s='' OR strpos(lower(d.party_name), lower(%s))>0 OR d.id::text=%s)
              AND (%s='all' OR s.status=%s OR (%s='outstanding' AND s.status IN ('open', 'partial')))
            ORDER BY d.posted_on DESC, d.id DESC LIMIT 51 OFFSET %s
        """, [kind, query, query, query, status_filter, status_filter, status_filter, (page - 1) * 50])
        rows = cursor.fetchall()
    return TemplateResponse(request, "invoice_allocations/outstanding.html", {
        "kind": kind, "kinds": kinds, "query": query, "status_filter": status_filter,
        "status_options": [("outstanding", _("Outstanding")),
                           *((key, _(label)) for key, label in DOCUMENT_STATUSES.items()),
                           ("all", _("All statuses"))],
        "page": page, "next_page": page + 1 if len(rows) > 50 else None,
        "previous_page": page - 1 if page > 1 else None,
        "rows": [{"id": doc, "party": party, "date": posted, "total": total, "returned": returned,
                  "verified": verified, "applied": applied, "due": due,
                  "status_key": status, "status": _(DOCUMENT_STATUSES[status]),
                  "url": reverse("invoice_allocations:entry", args=(kind, doc))}
                 for doc, party, posted, total, returned, verified, applied, due, status in rows[:50]],
    })
