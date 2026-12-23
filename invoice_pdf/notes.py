"""The note and the ready texts that print on the PDF of one sale invoice.

Every rule is in tenancy/sql/add_invoice_pdf.sql. A sale screen sends them with the sale as
``pdf_notes: {"note": "...", "text_ids": [..]}``, and they are saved in the transaction that saves the sale.
A sale sent without the key keeps what its invoice has.
"""
import json

from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection
from django.utils.translation import gettext

from financee.db_errors import database_reason


def documents_on(request):
    """Whether the company has PDFs of its documents."""
    company = getattr(request, "tenant_company", None)
    return bool(company is not None and getattr(request, "tenant_is_active", False)
                and company.feature_enabled("pdf_export.documents"))


def notes_on(request):
    """Whether notes and ready texts print on the company's sale invoices."""
    return documents_on(request) and request.tenant_company.feature_enabled("pdf_export.invoice_notes")


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else value


def _sent(request, data):
    """What the screen sent as JSON, or None when this save says nothing about the notes."""
    if not notes_on(request) or data.get("pdf_notes") is None:
        return None
    notes = data["pdf_notes"]
    note, texts = (notes.get("note", ""), notes.get("text_ids", [])) if isinstance(notes, dict) else (None, None)
    if not isinstance(note, str) or not isinstance(texts, list) or not all(type(text) is int for text in texts):
        raise ValidationError(gettext("Choose the ready texts from the list."))
    return json.dumps({"note": note.replace("\x00", ""), "text_ids": texts})


def sale_notes_differ(request, data, sale_id):
    """Whether this save changes what prints on the invoice."""
    sent = _sent(request, data)
    if sent is None:
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT invoice_pdf_sale_differs(%s, %s::jsonb)", [sale_id, sent])
        return cursor.fetchone()[0]


def save_sale_notes(request, data, sale_id):
    """Save the invoice's note and texts. Call it inside the transaction that saves the sale: a refusal
    is raised as a ValidationError and saves nothing."""
    sent = _sent(request, data)
    if sent is not None:
        _run("SELECT save_invoice_pdf_sale(%s, %s::jsonb)", [sale_id, sent])


def save_new_sale_texts(request, sale_id):
    """The texts that come ticked on every new sale, for an invoice made without the sale screen."""
    if notes_on(request):
        _run("SELECT save_invoice_pdf_new_sale(%s)", [sale_id])


def sale_notes(request, sale_id):
    """What prints on a saved invoice, for the screen that opens it; None while the company has none."""
    if not notes_on(request):
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT invoice_pdf_sale_json(%s)", [sale_id])
        return _loaded(cursor.fetchone()[0])


def pdf_settings():
    """The company's lines and its ready texts, with the version a change of them must name."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT invoice_pdf_settings_json()")
        return _loaded(cursor.fetchone()[0])


def _run(statement, values):
    try:
        with connection.cursor() as cursor:
            cursor.execute(statement, values)
    except DatabaseError as exc:
        reason = database_reason(exc)
        if reason:
            raise ValidationError(reason) from exc
        raise
