"""Operate the default-off automatic serials option per company.

A company with the option buys and sells by item, quantity and price: the
system gives every piece a serial number of its own, sells the oldest pieces
first and never shows the numbers. The option is switched only while the
company has no purchase, opening stock, sale, return or draft, and never while
an option that works on particular serials is on.
"""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from tenancy.company_modules import (DRAFTS_FEATURE, DRAFTS_WITH_AUTO_SERIALS, auto_serial_items_on,
                                     quantity_items_refusal)
from tenancy.models import Company, PROVISIONING_READY
from tenancy.utils import search_path_for


class Command(BaseCommand):
    help = "Inspect or switch the automatic serials option for selected companies."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("status", "enable", "disable"))
        parser.add_argument("--company-id", action="append", type=int, required=True)
        parser.add_argument("--actor")
        parser.add_argument("--reason")

    def handle(self, *args, **options):
        action = options["action"]
        ids = sorted(set(options["company_id"]))
        companies = Company.objects.filter(pk__in=ids, provisioning_state=PROVISIONING_READY).in_bulk()
        unavailable = set(ids) - companies.keys()
        if unavailable:
            raise CommandError(f"Companies without a ready schema: {sorted(unavailable)}")
        if action != "status" and not all((options[key] or "").strip() for key in ("actor", "reason")):
            raise CommandError("--actor and --reason are required for changes.")
        if action == "enable":
            if any(not company.is_active for company in companies.values()):
                raise CommandError("Only active companies can enable automatic serials.")
            with_drafts = [company.name for company in companies.values() if company.feature_enabled(DRAFTS_FEATURE)]
            if with_drafts:
                raise CommandError(f"{', '.join(sorted(with_drafts))}: {DRAFTS_WITH_AUTO_SERIALS}")

        results = []
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                # The whole requested set rolls back if any selected company refuses the change.
                for company_id in ids:
                    company = companies[company_id]
                    cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
                    if action == "enable" and auto_serial_items_on(cursor):
                        raise CommandError(f"{company.name}: {quantity_items_refusal('Automatic serials')}")
                    if action != "status":
                        cursor.execute("SELECT set_auto_serial_settings(%s::jsonb, %s, %s)",
                                       [json.dumps({"enabled": action == "enable"}),
                                        options["actor"], options["reason"]])
                    cursor.execute("SELECT auto_serial_status_json()")
                    state = cursor.fetchone()[0]
                    if isinstance(state, str):
                        state = json.loads(state)
                    results.append({"company_id": company_id, "company": company.name, **state})
        except DatabaseError as exc:
            cause = exc.__cause__
            code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
            message = cause.diag.message_primary if code == "ALC01" else "Automatic serial storage is unavailable."
            raise CommandError(message) from exc
        self.stdout.write(json.dumps(results, default=str))
