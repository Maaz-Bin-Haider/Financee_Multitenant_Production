"""Switches for the optional modules that are kept in a company's own records.

Invoice allocation, landed cost (linked expenses and shipping on purchase
bills) and stock locations are each off until someone switches them on for a
company. Their settings, and the history of who changed them and why, live in
the company schema, and each module has one SQL function that owns its rules.

This module only reads those settings and hands changes to those functions,
for the company page of the admin panel. ``manage.py invoice_allocations``,
``landed_cost`` and ``stock_locations`` call the same functions from a
terminal. No accounting or stock rule is repeated here: a refusal is the
database's own sentence. The two checks made before the database is asked are
the ones those commands make: only an active company is switched on, and a
starting location is named only while stock locations are being switched on.
"""

from contextlib import contextmanager
import json

from django.db import DatabaseError, connection, transaction

from .models import PROVISIONING_READY
from .utils import search_path_for

INVOICE_ALLOCATIONS = "invoice_allocations"
LANDED_COST = "landed_cost"
STOCK_LOCATIONS = "stock_locations"

DEFAULT_REASON = "Changed on the company page of the admin panel"
UNAVAILABLE = "This module's records could not be reached for the company. Nothing was changed."
PAID_FROM_CHOICES = (
    ("", "Not set"),
    ("cash", "Cash"),
    ("vendor", "The vendor on the bill"),
    ("party", "One named account"),
)

# What each module is read with, and the setting keys it answers for.
_READERS = (
    (INVOICE_ALLOCATIONS, "SELECT jsonb_build_object('invoice_allocations', invoice_allocations_enabled())"),
    (LANDED_COST, """
        SELECT jsonb_build_object(
            'landed_cost_attach', s->'attach_enabled',
            'landed_cost_bill_shipping', s->'bill_shipping_enabled',
            'shipping_account', s->'shipping_party',
            'paid_from', s->'paid_from_kind',
            'paid_from_party', s->'paid_from_party')
        FROM landed_cost_settings_json() s"""),
    (STOCK_LOCATIONS, """
        SELECT jsonb_build_object('stock_locations', s->'enabled', 'starting_location', s->'starting_location')
        FROM stock_location_settings_json() s"""),
)
MODULE_KEYS = {
    INVOICE_ALLOCATIONS: ("invoice_allocations",),
    LANDED_COST: ("landed_cost_attach", "landed_cost_bill_shipping", "shipping_account", "paid_from",
                  "paid_from_party"),
    STOCK_LOCATIONS: ("stock_locations", "starting_location"),
}


# setting -> its module and the words used when an inactive company is switched on
_SWITCHES = {
    "invoice_allocations": (INVOICE_ALLOCATIONS, "invoice allocation"),
    "landed_cost_attach": (LANDED_COST, "linked expenses"),
    "landed_cost_bill_shipping": (LANDED_COST, "shipping on purchase bills"),
    "stock_locations": (STOCK_LOCATIONS, "stock locations"),
}


class ModuleRefusal(Exception):
    """A change that was refused. ``module`` and, when known, ``setting`` say where."""

    def __init__(self, module, message, setting=None):
        super().__init__(message)
        self.module = module
        self.message = message
        self.setting = setting


class _DryRun(Exception):
    """Ends a trial run: everything it did is rolled back."""


@contextmanager
def _company_schema(company):
    """Run statements in one company's schema and leave the connection as it was.

    The block is its own transaction, or a savepoint inside the caller's. A
    failure rolls it back, which also undoes the changed search path; a
    success puts the caller's search path back before the block ends.
    """
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('search_path')")
        previous = cursor.fetchone()[0]
        cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
        yield cursor
        cursor.execute("SELECT set_config('search_path', %s, true)", [previous])


def has_records(company):
    """Whether the company has a ready schema for its modules to live in."""
    return bool(company is not None and company.pk and company.schema_name
                and company.provisioning_state == PROVISIONING_READY)


def read_state(company):
    """The modules' stored settings for one company.

    Returns ``None`` for a company without ready records. Otherwise a dict
    with every key of ``MODULE_KEYS``; the keys of a module whose settings
    cannot be read are ``None``, and ``available`` names the modules that can.
    """
    if not has_records(company):
        return None
    state = {key: None for keys in MODULE_KEYS.values() for key in keys}
    state["available"] = set()
    for module, statement in _READERS:
        try:
            with _company_schema(company) as cursor:
                cursor.execute(statement)
                values = cursor.fetchone()[0]
        except DatabaseError:
            continue
        if isinstance(values, str):
            values = json.loads(values)
        state.update(values)
        state["available"].add(module)
    return state


def _statements(changes, actor, reason):
    """One call per module that has a change, in a fixed order."""
    if "invoice_allocations" in changes:
        yield (INVOICE_ALLOCATIONS, "SELECT set_invoice_allocations_enabled(%s, %s, %s)",
               [bool(changes["invoice_allocations"]), actor, reason])

    landed = {}
    if "landed_cost_attach" in changes:
        landed["attach_enabled"] = bool(changes["landed_cost_attach"])
    if "landed_cost_bill_shipping" in changes:
        landed["bill_shipping_enabled"] = bool(changes["landed_cost_bill_shipping"])
    if "shipping_account" in changes:
        landed["shipping_party"] = changes["shipping_account"] or ""
    if "paid_from" in changes or "paid_from_party" in changes:
        # The function reads the two together: a name belongs to "One named account" only.
        landed["paid_from_kind"] = changes.get("paid_from") or ""
        landed["paid_from_party"] = changes.get("paid_from_party") or ""
    if landed:
        yield LANDED_COST, "SELECT set_landed_cost_settings(%s::jsonb, %s, %s)", [json.dumps(landed), actor, reason]

    locations = {}
    if "stock_locations" in changes:
        locations["enabled"] = bool(changes["stock_locations"])
    if changes.get("starting_location"):
        locations["starting_location"] = changes["starting_location"]
    if locations:
        yield (STOCK_LOCATIONS, "SELECT set_stock_location_settings(%s::jsonb, %s, %s)",
               [json.dumps(locations), actor, reason])


def _check_before_asking(changes, active):
    """The same two checks the management commands make before they call the database."""
    for setting, (module, words) in _SWITCHES.items():
        if changes.get(setting) and not active:
            raise ModuleRefusal(module, f"Only an active company can have {words} switched on.", setting)
    if changes.get("starting_location") and not changes.get("stock_locations"):
        raise ModuleRefusal(
            STOCK_LOCATIONS,
            "A starting location is named when stock locations are switched on. "
            "Tick Stock locations as well, or clear the name: it cannot be changed once it is saved.",
            "starting_location",
        )


def apply_changes(company, changes, actor, reason, dry_run=False, active=None):
    """Hand changed settings to each module's own function, all or nothing.

    ``changes`` holds only the settings that differ from what is stored,
    under the keys of ``MODULE_KEYS``. A refusal raises ``ModuleRefusal``
    with the module's own words and leaves every module as it was. With
    ``dry_run`` the functions run and everything is rolled back, which is how
    the form asks whether a change would be accepted. ``active`` is the
    company's Active tick when it is being saved in the same form.
    """
    if not changes:
        return
    if not has_records(company):
        raise ModuleRefusal(None, "This company's records are not ready yet.")
    _check_before_asking(changes, company.is_active if active is None else active)
    module = None
    try:
        with _company_schema(company) as cursor:
            for module, statement, params in _statements(changes, actor, reason):
                cursor.execute(statement, params)
            if dry_run:
                raise _DryRun
    except _DryRun:
        return
    except DatabaseError as exc:
        cause = exc.__cause__
        code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
        message = cause.diag.message_primary if code == "ALC01" else UNAVAILABLE
        raise ModuleRefusal(module, message) from exc


def by_module(changes):
    """The changes of each module on their own; the modules do not depend on one another."""
    parts = {}
    for module, keys in MODULE_KEYS.items():
        part = {key: changes[key] for key in keys if key in changes}
        if part:
            parts[module] = part
    return parts


def describe(changes):
    """One plain sentence per switch that changed, for the admin's message."""
    names = (
        ("invoice_allocations", "Invoice allocation"),
        ("landed_cost_attach", "Linked expenses"),
        ("landed_cost_bill_shipping", "Shipping on purchase bills"),
        ("stock_locations", "Stock locations"),
    )
    lines = [f"{label} switched {'on' if changes[key] else 'off'}." for key, label in names if key in changes]
    if {"shipping_account", "paid_from", "paid_from_party"} & changes.keys():
        lines.append("Shipping defaults saved.")
    if changes.get("starting_location"):
        lines.append(f"Starting location set to {changes['starting_location']}.")
    return lines
