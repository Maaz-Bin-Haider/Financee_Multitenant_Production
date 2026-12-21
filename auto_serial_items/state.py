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
GENERATED_BYTES = re.compile(rb"AS-\d{10}", re.IGNORECASE)
# Where an answer had a generated serial number taken out, since the process started. The tests read
# it: it stays empty while every reader does its work.
TAKEN_OUT = []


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


# Draft Invoices hold particular serials for a customer, and a piece kept by quantity has none the
# company can name: the draft screens, report and dashboard card are not offered while the option is
# on, whatever the company's own switches say. (The admin page and the command refuse the pair too.)
DRAFTS = "draft_invoices"
HIDDEN_FEATURES = tuple(f"{DRAFTS}.{name}" for name in ("drafts", "confirm", "returns", "pending_report",
                                                        "dashboard_card"))


def hidden_features(request):
    """The switches the request's company has hidden by the option: none for any other company, and
    nothing is read for a company without Draft Invoices."""
    company = getattr(request, "tenant_company", None)
    if company is None or not company.feature_enabled(DRAFTS):
        return ()
    return HIDDEN_FEATURES if auto_serial_items_enabled(request) else ()


def feature_hidden(request, key):
    """Whether this switch is hidden by the option; reads nothing for any other switch."""
    return (key == DRAFTS or key in HIDDEN_FEATURES) and auto_serial_items_enabled(request)


def option_on():
    """Whether the company the connection is on has the option on, where there is no request to ask:
    the report email's worker. A company schema the patch has not reached yet counts as off."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regprocedure('auto_serial_items_enabled()') IS NOT NULL")
        if not cursor.fetchone()[0]:
            return False
        cursor.execute("SELECT auto_serial_items_enabled()")
        return bool(cursor.fetchone()[0])


def at_the_door(request, response):
    """The last check before an answer leaves, for every request: a company that keeps some items by
    quantity is never sent a generated serial number. One that slipped past a reader is taken out,
    logged and recorded. Any other company's answer is returned as it is, and is not even asked about
    unless it holds text with that look."""
    if response is None or getattr(response, "streaming", False):
        return response
    if not response.get("Content-Type", "").startswith(("application/json", "text/")):
        return response
    try:
        content = response.content
        if not GENERATED_BYTES.search(content) or not auto_serial_items_enabled(request):
            return response
    except Exception:
        logger.exception("Could not check an answer for a generated serial number: %s", request.path)
        return response
    logger.error("A generated serial number was taken out of the answer of %s", request.path)
    TAKEN_OUT.append(request.path)
    response.content = GENERATED_BYTES.sub(b"", content)
    if response.has_header("Content-Length"):
        response["Content-Length"] = str(len(response.content))
    return response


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
    gettext_noop("An expense is attached to one piece only for an item kept by serial number."),
    gettext_noop("Stock locations and items kept by quantity are both switched on. Switch one of them off."),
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
