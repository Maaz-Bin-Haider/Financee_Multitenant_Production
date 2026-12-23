"""Reporting views of the existing party balances."""

from decimal import Decimal

from django.db import connection


# Keep the dashboard's established exclusions in the payable report on both screens.
PAYABLE_EXCLUSIONS = ["ABDUL MAJID BHAI", "ABDUL REHMAN BHAI", "FAISAL BHAI", "WAHEED BHAI"]
TRADE_REPORTS = {
    "receivable": ("get_accounts_receivable_json_excluding", []),
    "payable": ("get_accounts_payable_json_excluding", PAYABLE_EXCLUSIONS),
}


def trade_balances(report, *, include_category=False):
    function, exclusions = TRADE_REPORTS[report]
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COALESCE(jsonb_agg(
                CASE WHEN %s THEN
                    r.entry || jsonb_build_object('secondary_account_type', c.secondary_account_type)
                ELSE r.entry END ORDER BY r.position
            ), '[]'::jsonb)
            FROM jsonb_array_elements({function}(%s::text[]))
                 WITH ORDINALITY AS r(entry, position)
            LEFT JOIN parties p ON p.party_name = r.entry->>'name'
            LEFT JOIN party_reporting_classifications c ON c.party_id = p.party_id
            WHERE c.secondary_account_type IS DISTINCT FROM 'bank'
            """,
            [include_category, exclusions],
        )
        return cursor.fetchone()[0]


def bank_balances():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT p.party_name,
                   GREATEST(COALESCE(b.balance, 0), 0) AS debit_balance,
                   GREATEST(-COALESCE(b.balance, 0), 0) AS credit_balance
            FROM party_reporting_classifications c
            JOIN parties p ON p.party_id = c.party_id
            LEFT JOIN vw_trial_balance b ON b.code IS NULL AND b.name = p.party_name
            WHERE c.secondary_account_type = 'bank'
            ORDER BY p.party_name
            """
        )
        accounts = [
            {"account": name, "debit_balance": debit, "credit_balance": credit}
            for name, debit, credit in cursor.fetchall()
        ]
    return {
        "accounts": accounts,
        "debit_total": sum((row["debit_balance"] for row in accounts), Decimal(0)),
        "credit_total": sum((row["credit_balance"] for row in accounts), Decimal(0)),
    }


def expense_balances(start=None, end=None):
    """Every expense party: its current balance, or what was spent in the period and the balance at its end."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT expense_balances_json(%s, %s)", [start, end])
        return cursor.fetchone()[0]
