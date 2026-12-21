"""Operate the default-off stock locations option per company.

The option tracks where each serial is and lets users ship stock between a
company's locations. It is off until an operator switches it on for a company
and names the starting location, where the existing stock is.
"""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from tenancy.company_modules import (auto_serial_items_on, auto_serials_on, piece_option_refusal,
                                     quantity_items_refusal)
from tenancy.models import Company, PROVISIONING_READY
from tenancy.utils import search_path_for


class Command(BaseCommand):
    help = "Inspect or switch the stock locations option for selected companies."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("status", "enable", "disable"))
        parser.add_argument("--company-id", action="append", type=int, required=True)
        parser.add_argument("--starting-location",
                            help="Name of the location where the existing stock is. Needed the first time "
                                 "a company is enabled; it cannot be changed afterwards.")
        parser.add_argument("--actor")
        parser.add_argument("--reason")

    def handle(self, *args, **options):
        action = options["action"]
        ids = sorted(set(options["company_id"]))
        companies = Company.objects.filter(pk__in=ids, provisioning_state=PROVISIONING_READY).in_bulk()
        unavailable = set(ids) - companies.keys()
        if unavailable:
            raise CommandError(f"Companies without a ready schema: {sorted(unavailable)}")

        changes = {}
        if action != "status":
            changes["enabled"] = action == "enable"
        if options["starting_location"] is not None:
            if action != "enable":
                raise CommandError("--starting-location belongs to enable.")
            changes["starting_location"] = options["starting_location"]
        if action != "status" and not all((options[key] or "").strip() for key in ("actor", "reason")):
            raise CommandError("--actor and --reason are required for changes.")
        if action == "enable" and any(not company.is_active for company in companies.values()):
            raise CommandError("Only active companies can enable stock locations.")

        results = []
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                # The whole requested set rolls back if any selected company refuses the change.
                for company_id in ids:
                    company = companies[company_id]
                    cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
                    if changes.get("enabled") and auto_serials_on(cursor):
                        raise CommandError(f"{company.name}: {piece_option_refusal('Stock locations')}")
                    if changes.get("enabled") and auto_serial_items_on(cursor):
                        raise CommandError(f"{company.name}: {quantity_items_refusal('Stock locations')}")
                    if changes:
                        cursor.execute("SELECT set_stock_location_settings(%s::jsonb, %s, %s)",
                                       [json.dumps(changes), options["actor"], options["reason"]])
                    cursor.execute("SELECT stock_location_status_json()")
                    state = cursor.fetchone()[0]
                    if isinstance(state, str):
                        state = json.loads(state)
                    results.append({"company_id": company_id, "company": company.name, **state})
        except DatabaseError as exc:
            cause = exc.__cause__
            code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
            message = cause.diag.message_primary if code == "ALC01" else "Stock location storage is unavailable."
            raise CommandError(message) from exc
        self.stdout.write(json.dumps(results, default=str))
