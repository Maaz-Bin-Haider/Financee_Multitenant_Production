"""Operate the explicit, default-off invoice allocation switch per company."""

import json
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from tenancy.company_modules import auto_serials_on, piece_option_refusal
from tenancy.models import Company, PROVISIONING_READY
from tenancy.utils import search_path_for


class Command(BaseCommand):
    help = "Inspect or change allocation settings for selected companies, or review one historical document."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("status", "enable", "disable", "review"))
        parser.add_argument("--company-id", action="append", type=int, required=True)
        parser.add_argument("--actor")
        parser.add_argument("--reason")
        parser.add_argument("--document-kind", choices=("sale", "purchase"))
        parser.add_argument("--document-id", type=int)
        parser.add_argument("--historical-returns", default="0",
                            help="Verified returns for this document from before source tracking, with references in --reason.")

    def handle(self, *args, **options):
        action = options["action"]
        ids = sorted(set(options["company_id"]))
        companies = Company.objects.filter(pk__in=ids, provisioning_state=PROVISIONING_READY).in_bulk()
        unavailable = set(ids) - companies.keys()
        if unavailable:
            raise CommandError(f"Companies without a ready schema: {sorted(unavailable)}")
        if action == "enable" and any(not company.is_active for company in companies.values()):
            raise CommandError("Only active companies can enable invoice allocation.")
        if action != "status" and not all((options[key] or "").strip() for key in ("actor", "reason")):
            raise CommandError("--actor and --reason are required for changes.")
        if action == "review" and (len(ids) != 1 or not options["document_kind"] or not options["document_id"]):
            raise CommandError("Review one document at a time using --document-kind and --document-id.")
        try:
            historical_returns = Decimal(options["historical_returns"])
        except InvalidOperation as exc:
            raise CommandError("Enter a valid historical return total.") from exc
        if not historical_returns.is_finite() or historical_returns < 0 or (action != "review" and historical_returns):
            raise CommandError("A nonnegative historical return total can be recorded only during review.")

        results = []
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                # Validate selections before making changes. The whole requested
                # set rolls back if any selected tenant cannot be updated.
                for company_id in ids:
                    company = companies[company_id]
                    cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
                    if action == "enable" and auto_serials_on(cursor):
                        raise CommandError(f"{company.name}: {piece_option_refusal('Invoice allocation')}")
                    if action in ("enable", "disable"):
                        cursor.execute(
                            "SELECT set_invoice_allocations_enabled(%s, %s, %s)",
                            [action == "enable", options["actor"], options["reason"]],
                        )
                    elif action == "review":
                        cursor.execute(
                            "SELECT review_invoice_allocation_document(%s, %s, %s, %s, %s)",
                            [options["document_kind"], options["document_id"], options["actor"], options["reason"],
                             historical_returns],
                        )
                    cursor.execute(
                        """
                        SELECT invoice_allocations_enabled(), sale_cutover_id, purchase_cutover_id,
                               (SELECT count(*) FROM invoice_allocations)
                        FROM invoice_allocation_settings WHERE singleton
                        """
                    )
                    enabled, sales, purchases, links = cursor.fetchone()
                    results.append({
                        "company_id": company_id, "company": company.name, "enabled": enabled,
                        "sale_cutover_id": sales, "purchase_cutover_id": purchases, "active_allocations": links,
                    })
        except DatabaseError as exc:
            cause = exc.__cause__
            code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
            message = cause.diag.message_primary if code == "ALC01" else "Invoice allocation storage is unavailable."
            raise CommandError(message) from exc
        self.stdout.write(json.dumps(results))
