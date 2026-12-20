"""Whether the request's company keeps some items by quantity, and which.

Such a company enters an item kept by serial number with its typed serials, as
every serial company does, and an item kept by quantity by item, quantity and
price. The database makes a serial number for every piece of the second kind
(tenancy/sql/add_auto_serial_items.sql) and the company never sees one: no
response sent to it may carry a generated number.
"""

import json
import logging
import re

from django.db import connection
from django.utils.translation import get_language, gettext, gettext_noop

from auto_serials.state import WORDED as AUTOMATIC_WORDED
from financee.db_errors import database_error, database_reason

logger = logging.getLogger(__name__)

# A serial number the database made: AS- and ten digits. A typed serial is refused when it has this
# look in any case, so the look alone tells a generated piece from a typed one.
GENERATED_SERIAL = re.compile(r"AS-\d{10}", re.IGNORECASE)


def auto_serial_items_enabled(request):
    """Whether the request's company has the option on; read once per request."""
    cached = getattr(request, "_auto_serial_items_enabled", None)
    if cached is None:
        cached = False
        if getattr(request, "tenant_is_active", False):
            with connection.cursor() as cursor:
                # A company schema the patch has not reached yet counts as off.
                cursor.execute("SELECT to_regprocedure('auto_serial_items_enabled()') IS NOT NULL")
                if cursor.fetchone()[0]:
                    cursor.execute("SELECT auto_serial_items_enabled()")
                    cached = bool(cursor.fetchone()[0])
        request._auto_serial_items_enabled = cached
    return cached


def as_json(value):
    """A jsonb value as the driver hands it over: already parsed, or text."""
    return json.loads(value) if isinstance(value, str) else value


def quantity_items(request):
    """The company's items kept by quantity, each with its pieces in stock: [{item_name, in_stock}].
    Empty for any other company. Read again on every call, so it follows what the request saved."""
    if not auto_serial_items_enabled(request):
        return []
    with connection.cursor() as cursor:
        cursor.execute("SELECT auto_serial_items_list_json()")
        return as_json(cursor.fetchone()[0]) or []


def quantity_names(request):
    """The names of the company's items kept by quantity, in capitals."""
    return {str(item["item_name"]).upper() for item in quantity_items(request)}


def is_generated(serial):
    """Whether this text is a generated serial number, however it is spaced or cased."""
    return isinstance(serial, str) and bool(GENERATED_SERIAL.fullmatch(serial.strip()))


def safe_message(message):
    """The message, or None when it names a generated serial (which is logged instead)."""
    if message and GENERATED_SERIAL.search(message):
        logger.warning("A message naming a generated serial was not shown: %s", message)
        return None
    return message


# The refusals tenancy/sql/add_auto_serial_items.sql words with values, each with the same words and
# named values for the catalogues. English keeps the database's own sentence. The refusals it shares
# with automatic serials for every item are worded there.
WORDED = tuple((re.compile(pattern), text) for pattern, text in (
    (r'"(?P<item>.+)" is kept by quantity: enter how many, not serial numbers\.',
     gettext_noop('"%(item)s" is kept by quantity: enter how many, not serial numbers.')),
    (r'"(?P<item>.+)" is kept by serial number: enter its serial numbers\.',
     gettext_noop('"%(item)s" is kept by serial number: enter its serial numbers.')),
    (r'"(?P<item>.+)" is kept by serial number: enter the serial numbers that come back\.',
     gettext_noop('"%(item)s" is kept by serial number: enter the serial numbers that come back.')),
    (r'"(?P<item>.+)" is kept by serial number: enter the serial numbers that go back\.',
     gettext_noop('"%(item)s" is kept by serial number: enter the serial numbers that go back.')),
    (r'"(?P<item>.+)" has already been bought, so how its stock is kept can no longer be changed\.',
     gettext_noop('"%(item)s" has already been bought, so how its stock is kept can no longer be changed.')),
    (r'Enter a price above zero for "(?P<item>.+)"\.', gettext_noop('Enter a price above zero for "%(item)s".')),
)) + AUTOMATIC_WORDED
# Whole sentences of the patch, without values.
PLAIN = (
    gettext_noop("A serial number cannot be AS- and ten digits: those numbers are kept for the system."),
    gettext_noop("Items kept by quantity are switched off for this company."),
    gettext_noop("Automatic serials for every item and items kept by quantity are both switched on. "
                 "Switch one of them off."),
    gettext_noop("Choose an item and how its stock is kept."),
    gettext_noop("Enter between 1 and 500 lines."),
    gettext_noop("One document can hold at most 20,000 pieces."),
)


def worded(message):
    """A database refusal in the user's language, where the catalogues have it."""
    if not message or (get_language() or "en").startswith("en"):
        return message
    if message in PLAIN:
        return gettext(message)
    for pattern, text in WORDED:
        found = pattern.fullmatch(message)
        if found:
            return gettext(text) % found.groupdict()
    return message


def database_refusal(exc):
    """The database's own refusal, translated and without a generated serial, or None for any other error."""
    raised = getattr(database_error(exc)[1], "message_primary", None) or ""
    if GENERATED_SERIAL.search(raised):
        logger.warning("A refusal naming a generated serial was not shown: %s", raised)
        return None
    return safe_message(worded(database_reason(exc)))
