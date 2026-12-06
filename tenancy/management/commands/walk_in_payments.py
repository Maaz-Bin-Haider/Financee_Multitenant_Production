"""Inspect or change one tenant's rollout switch for new walk-in bank sales."""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from tenancy.models import Company, PROVISIONING_READY
from tenancy.utils import search_path_for

RECONCILIATION = """
    SELECT walk_in_payments_enabled(),
           (SELECT count(*) FROM walk_in_payment_banks()),
           (SELECT count(*) FROM walk_in_sale_settlements),
           (SELECT count(DISTINCT sales_return_id) FROM walk_in_sale_refunds),
           (SELECT count(*) FROM pg_trigger
            WHERE tgrelid IN ('salesinvoices'::regclass, 'salesreturns'::regclass, 'soldunits'::regclass)
              AND tgname IN ('verify_walk_in_sale_journal', 'verify_walk_in_return_journal',
                             'verify_walk_in_serial_return') AND tgenabled IN ('O', 'A')),
           (SELECT COALESCE(SUM(debit - credit), 0) FROM journallines),
           (SELECT count(*) FROM walk_in_sale_payments p
            JOIN salesinvoices s USING (sales_invoice_id)
            WHERE p.amount IS DISTINCT FROM (
                SELECT SUM(j.debit - j.credit) FROM journallines j
                WHERE j.journal_id = s.journal_id AND j.account_id = p.account_id
                  AND j.party_id IS NOT DISTINCT FROM p.bank_party_id
            )),
           (SELECT count(*) FROM walk_in_sale_refunds r
            JOIN walk_in_sale_payments p USING (sales_invoice_id, method)
            JOIN salesreturns s USING (sales_return_id)
            WHERE r.amount IS DISTINCT FROM (
                SELECT SUM(j.credit - j.debit) FROM journallines j
                WHERE j.journal_id = s.journal_id AND j.account_id = p.account_id
                  AND j.party_id IS NOT DISTINCT FROM p.bank_party_id
            ))
"""


class Command(BaseCommand):
    help = "Read readiness or enable/disable new bank and split cash sales for one company."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("status", "enable", "disable"))
        parser.add_argument("--company-id", type=int, required=True)

    def handle(self, *args, **options):
        action = options["action"]
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                if action == "status":
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                company = Company.objects.get(pk=options["company_id"], provisioning_state=PROVISIONING_READY)
                if action == "enable" and not company.is_active:
                    raise CommandError("Only active companies can enable walk-in bank payments.")
                cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
                state = {"company_id": company.pk, "company": company.name}

                if action == "disable":
                    cursor.execute("UPDATE walk_in_payment_settings SET enabled=false WHERE singleton")
                    state["new_bank_sales_enabled"] = False
                else:
                    cursor.execute(RECONCILIATION)
                    enabled, banks, sales, refunds, guards, trial_diff, bad_sales, bad_refunds = cursor.fetchone()
                    state.update(
                        new_bank_sales_enabled=enabled,
                        eligible_banks=banks,
                        bank_paid_sales=sales,
                        allocated_refunds=refunds,
                        journal_guards_installed=guards == 3,
                        trial_balance_difference=str(trial_diff),
                        unreconciled_sale_payments=bad_sales,
                        unreconciled_refunds=bad_refunds,
                    )
                    if action == "enable":
                        if not banks or guards != 3 or trial_diff or bad_sales or bad_refunds:
                            raise CommandError("Activation checks failed. Review walk_in_payments status before enabling.")
                        cursor.execute(
                            "INSERT INTO walk_in_payment_settings (enabled) VALUES (true) "
                            "ON CONFLICT (singleton) DO UPDATE SET enabled=true"
                        )
                        state["new_bank_sales_enabled"] = True
        except Company.DoesNotExist as exc:
            raise CommandError("Company does not exist or has no ready tenant schema.") from exc
        except DatabaseError as exc:
            raise CommandError("Walk-in payment storage or accounting configuration is unavailable for this company.") from exc

        self.stdout.write(json.dumps(state, sort_keys=True))
