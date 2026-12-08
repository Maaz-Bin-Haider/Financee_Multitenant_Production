"""HTTP input and read helpers for the tenant's walk-in payments."""
import json
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import connection
from django.utils.translation import gettext


def payment_context():
    with connection.cursor() as cursor:
        cursor.execute("SELECT walk_in_payments_enabled()")
        enabled = cursor.fetchone()[0]
        if not enabled:
            return {}
        cursor.execute("SELECT bank_key, bank_name FROM walk_in_payment_banks()")
        return {"walk_in_payments_enabled": True, "walk_in_banks": cursor.fetchall()}


def amounts(payload):
    if not isinstance(payload, dict):
        raise ValidationError(gettext("Enter valid cash and bank amounts."))
    try:
        values = [Decimal(str(payload.get(key))) for key in ("cash", "bank")]
        if any(not value.is_finite() for value in values):
            raise InvalidOperation
    except InvalidOperation as exc:
        raise ValidationError(gettext("Enter valid cash and bank amounts.")) from exc
    return values


def optional_text(value):
    return value.strip() or None if isinstance(value, str) else None


def sale_parameters(data, sale_date, user_id):
    payment = data["walk_in_payment"]
    cash, bank = amounts(payment)
    try:
        request_key = str(UUID(str(payment.get("request_key"))))
    except ValueError as exc:
        raise ValidationError(gettext("The checkout could not be identified. Open a new sale and try again.")) from exc
    return [request_key, sale_date, json.dumps(data["items"]), user_id,
            optional_text(data.get("description")), cash, bank, payment.get("bank_key"),
            optional_text(payment.get("reference")), payment.get("confirmed") is True]


def post_sale(cursor, params):
    cursor.execute(
        "SELECT create_walk_in_bank_sale(%s::uuid,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s)", params,
    )
    return cursor.fetchone()[0]


def sale_payments(sale_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT method, amount, bank_name, bank_reference FROM walk_in_sale_payment_balances(%s)",
            [sale_id],
        )
        return [
            {"method": method, "amount": amount, "bank_name": bank, "reference": reference}
            for method, amount, bank, reference in cursor.fetchall()
        ]


def refund_payments(return_id):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT r.sales_invoice_id, r.method, r.amount, b.party_name, r.bank_reference
            FROM walk_in_sale_refunds r
            JOIN walk_in_sale_payments p USING (sales_invoice_id, method)
            LEFT JOIN parties b ON b.party_id=p.bank_party_id
            WHERE r.sales_return_id=%s ORDER BY r.method DESC
            """, [return_id],
        )
        return [
            {"sale_id": sale_id, "method": method, "amount": amount, "bank_name": bank, "reference": reference}
            for sale_id, method, amount, bank, reference in cursor.fetchall()
        ]


def database_code(exc):
    error = exc.__cause__ or exc
    return getattr(error, "pgcode", None) or getattr(error, "sqlstate", None)


def database_message(exc):
    from financee.db_errors import allocation_database_message

    code = database_code(exc)
    if code and code.startswith("WIP"):
        error = exc.__cause__ or exc
        return gettext(error.diag.message_primary)
    return allocation_database_message(exc)
