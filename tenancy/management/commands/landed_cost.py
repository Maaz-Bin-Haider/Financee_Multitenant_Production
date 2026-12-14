"""Operate the default-off landed cost options per company.

Two options, each off until an operator switches it on for a company:
``attach`` lets users attach a paid expense to a purchase bill or to serials;
``bill-shipping`` adds shipping per piece to the purchase bill and needs
``attach``, a default shipping account and a default "Paid from" choice.
"""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from tenancy.company_modules import auto_serials_on, piece_option_refusal
from tenancy.models import Company, PROVISIONING_READY
from tenancy.utils import search_path_for

OPTIONS = {"attach": "attach_enabled", "bill-shipping": "bill_shipping_enabled"}


class Command(BaseCommand):
    help = "Inspect or change the landed cost options and defaults for selected companies."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("status", "enable", "disable", "configure"))
        parser.add_argument("--company-id", action="append", type=int, required=True)
        parser.add_argument("--option", choices=tuple(OPTIONS),
                            help="The option to enable or disable.")
        parser.add_argument("--shipping-account",
                            help="Name of the expense account that shipping on a bill posts to.")
        parser.add_argument("--paid-from", choices=("cash", "vendor", "party"),
                            help='Default "Paid from": Cash, the vendor on the bill, or the account named by --paid-from-party.')
        parser.add_argument("--paid-from-party",
                            help='Name of the bank account or party used as the default "Paid from".')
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
        if action in ("enable", "disable"):
            if not options["option"]:
                raise CommandError("Name the option with --option attach or --option bill-shipping.")
            changes[OPTIONS[options["option"]]] = action == "enable"
        elif options["option"]:
            raise CommandError("--option belongs to enable and disable.")
        if options["shipping_account"] is not None:
            changes["shipping_party"] = options["shipping_account"]
        if options["paid_from"] is not None:
            changes["paid_from_kind"] = options["paid_from"]
        if options["paid_from_party"] is not None:
            changes["paid_from_party"] = options["paid_from_party"]
        if action == "status" and changes:
            raise CommandError("status reads only; use configure, enable or disable to change settings.")
        if action == "configure" and not changes:
            raise CommandError("Name a default to set: --shipping-account, --paid-from or --paid-from-party.")
        if action != "status" and not all((options[key] or "").strip() for key in ("actor", "reason")):
            raise CommandError("--actor and --reason are required for changes.")
        if action == "enable" and any(not company.is_active for company in companies.values()):
            raise CommandError("Only active companies can enable a landed cost option.")

        results = []
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                # The whole requested set rolls back if any selected company refuses the change.
                for company_id in ids:
                    company = companies[company_id]
                    cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
                    if changes.get("bill_shipping_enabled") and auto_serials_on(cursor):
                        raise CommandError(f"{company.name}: {piece_option_refusal('Shipping on purchase bills')}")
                    if changes:
                        cursor.execute("SELECT set_landed_cost_settings(%s::jsonb, %s, %s)",
                                       [json.dumps(changes), options["actor"], options["reason"]])
                    cursor.execute("SELECT landed_cost_status_json()")
                    state = cursor.fetchone()[0]
                    if isinstance(state, str):
                        state = json.loads(state)
                    results.append({"company_id": company_id, "company": company.name, **state})
        except DatabaseError as exc:
            cause = exc.__cause__
            code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
            message = cause.diag.message_primary if code == "ALC01" else "Landed cost storage is unavailable."
            raise CommandError(message) from exc
        self.stdout.write(json.dumps(results, default=str))
