"""Whether the request's company has automatic serials switched on, and the safe wording of a refusal.

A company with the option enters item, quantity and price. The database makes a serial
number for every piece (tenancy/sql/add_auto_serials.sql) and the company never sees one:
no response sent to it may carry a generated number.
"""

import logging
import re

from django.db import connection
from django.utils.translation import get_language, gettext, gettext_noop

from financee.db_errors import database_error, database_reason

logger = logging.getLogger(__name__)

# A serial number the database made: AS- and ten digits.
GENERATED_SERIAL = re.compile(r"AS-\d{10}")


def auto_serials_enabled(request):
    """Whether the request's company has the option on; read once per request."""
    cached = getattr(request, "_auto_serials_enabled", None)
    if cached is None:
        cached = False
        if getattr(request, "tenant_is_active", False):
            with connection.cursor() as cursor:
                # A company schema the patch has not reached yet counts as off.
                cursor.execute("SELECT to_regprocedure('auto_serial_enabled()') IS NOT NULL")
                if cursor.fetchone()[0]:
                    cursor.execute("SELECT auto_serial_enabled()")
                    cached = bool(cursor.fetchone()[0])
        request._auto_serials_enabled = cached
    return cached


# The stock reports that list serial numbers: hidden while the option is on, whatever their switch says.
HIDDEN_FEATURES = (
    "stock_reports.stock_report",
    "stock_reports.serial_ledger",
    "stock_reports.serial_ledger_sold_flag",
    "stock_reports.serial_ledger_purchase_only",
    "stock_reports.serial_ledger_sale_only",
    "stock_reports.item_detail",
)


def hidden_features(request):
    """The switches the request's company has hidden by the option: none for any other company."""
    return HIDDEN_FEATURES if auto_serials_enabled(request) else ()


def feature_hidden(request, key):
    """Whether this switch is hidden by the option; reads nothing for any other switch."""
    return key in HIDDEN_FEATURES and auto_serials_enabled(request)


def safe_message(message):
    """The message, or None when it names a generated serial (which is logged instead)."""
    if message and GENERATED_SERIAL.search(message):
        logger.warning("A message naming a generated serial was not shown: %s", message)
        return None
    return message


# The refusals the database words with values (tenancy/sql/add_auto_serials.sql), each with the same
# words and named values for the catalogues. English keeps the database's own sentence.
WORDED = tuple((re.compile(pattern), text) for pattern, text in (
    (r'"(?P<item>.+)" has more serials than pieces\.', gettext_noop('"%(item)s" has more serials than pieces.')),
    (r'(?P<locked>\d+) of "(?P<item>.+)" on this bill are already sold, returned or held on a draft, '
     r'so its quantity cannot go below (?P=locked)\.',
     gettext_noop('%(locked)s of "%(item)s" on this bill are already sold, returned or held on a draft, '
                  'so its quantity cannot go below %(locked)s.')),
    (r"(?P<count>\d+) of this return's pieces (?:has|have) been sold again, so the return cannot be changed "
     r"or deleted\. Undo sale invoice #(?P<number>\d+) first\.",
     gettext_noop("%(count)s of this return's pieces have been sold again, so the return cannot be changed "
                  "or deleted. Undo sale invoice #%(number)s first.")),
    (r"(?P<count>\d+) of this return's pieces (?:has|have) been sold again, so the return cannot be changed "
     r"or deleted\. Undo sale return #(?P<number>\d+) first\.",
     gettext_noop("%(count)s of this return's pieces have been sold again, so the return cannot be changed "
                  "or deleted. Undo sale return #%(number)s first.")),
    (r"(?P<count>\d+) of this return's pieces (?:has|have) gone back to the vendor, so the return cannot be "
     r"changed or deleted\. Undo purchase return #(?P<number>\d+) first\.",
     gettext_noop("%(count)s of this return's pieces have gone back to the vendor, so the return cannot be "
                  "changed or deleted. Undo purchase return #%(number)s first.")),
    (r"The vendor of purchase bill #(?P<bill>\d+) cannot be changed: part of it went back on purchase return "
     r"#(?P<number>\d+)\. Undo that return first\.",
     gettext_noop("The vendor of purchase bill #%(bill)s cannot be changed: part of it went back on purchase return "
                  "#%(number)s. Undo that return first.")),
    (r'A line cannot carry "(?P<field>.+)"\.', gettext_noop('A line cannot carry "%(field)s".')),
    (r'Bill #(?P<bill>\d+) has only (?P<available>\d+) of "(?P<item>.+)" in stock to return\.',
     gettext_noop('Bill #%(bill)s has only %(available)s of "%(item)s" in stock to return.')),
    (r"Bill #(?P<bill>\d+) is not a purchase from this vendor\.",
     gettext_noop("Bill #%(bill)s is not a purchase from this vendor.")),
    (r'Customer "(?P<party>.+)" was not found\.', gettext_noop('Customer "%(party)s" was not found.')),
    (r'Enter a price of zero or more for "(?P<item>.+)"\.', gettext_noop('Enter a price of zero or more for "%(item)s".')),
    (r'Enter a whole quantity from 1 to 10,000 for "(?P<item>.+)"\.',
     gettext_noop('Enter a whole quantity from 1 to 10,000 for "%(item)s".')),
    (r"Invoice #(?P<invoice>\d+) came from a draft and is returned on its own screen\.",
     gettext_noop("Invoice #%(invoice)s came from a draft and is returned on its own screen.")),
    (r'Invoice #(?P<invoice>\d+) has only (?P<available>\d+) of "(?P<item>.+)" left to return\.',
     gettext_noop('Invoice #%(invoice)s has only %(available)s of "%(item)s" left to return.')),
    (r"Invoice #(?P<invoice>\d+) is not a sale to this customer\.",
     gettext_noop("Invoice #%(invoice)s is not a sale to this customer.")),
    (r'Item "(?P<item>.+)" was not found\.', gettext_noop('Item "%(item)s" was not found.')),
    (r'Only (?P<available>\d+) of "(?P<item>.+)" (?:is|are) in stock; this sale needs (?P<needed>\d+)\.',
     gettext_noop('Only %(available)s of "%(item)s" in stock; this sale needs %(needed)s.')),
    (r"Purchase bill #(?P<bill>\d+) was not found\.", gettext_noop("Purchase bill #%(bill)s was not found.")),
    (r"Purchase return #(?P<number>\d+) is not a return to this vendor\.",
     gettext_noop("Purchase return #%(number)s is not a return to this vendor.")),
    (r"Purchase return #(?P<number>\d+) was not found\.", gettext_noop("Purchase return #%(number)s was not found.")),
    (r"Sale invoice #(?P<invoice>\d+) cannot be changed or deleted: a piece on it has been through a customer return\.",
     gettext_noop("Sale invoice #%(invoice)s cannot be changed or deleted: a piece on it has been through a "
                  "customer return.")),
    (r"Sale invoice #(?P<invoice>\d+) was not found\.", gettext_noop("Sale invoice #%(invoice)s was not found.")),
    (r"Sale return #(?P<number>\d+) is not a return of this customer\.",
     gettext_noop("Sale return #%(number)s is not a return of this customer.")),
    (r"Sale return #(?P<number>\d+) was not found\.", gettext_noop("Sale return #%(number)s was not found.")),
    # The date of a return (set_return_date), shared with every other company's return screens.
    (r"The return cannot be dated before the purchase\. Purchase bill #(?P<bill>\d+) is dated (?P<date>\S+)\.",
     gettext_noop("The return cannot be dated before the purchase. Purchase bill #%(bill)s is dated %(date)s.")),
    (r"The return cannot be dated before the sale\. Sale invoice #(?P<invoice>\d+) is dated (?P<date>\S+)\.",
     gettext_noop("The return cannot be dated before the sale. Sale invoice #%(invoice)s is dated %(date)s.")),
    (r'The serial "(?P<serial>.+)" is typed more than once on this sale\.',
     gettext_noop('The serial "%(serial)s" is typed more than once on this sale.')),
    (r'Vendor "(?P<party>.+)" was not found\.', gettext_noop('Vendor "%(party)s" was not found.')),
))


def worded(message):
    """A database refusal in the user's language, where the catalogues have it."""
    if not message or (get_language() or "en").startswith("en"):
        return message
    for pattern, text in WORDED:
        found = pattern.fullmatch(message)
        if found:
            return gettext(text) % found.groupdict()
    return message


# A refusal the serial engine words around one serial, said about a piece: the serial is generated and hidden.
ABOUT_A_PIECE = tuple((re.compile(pattern), text) for pattern, text in (
    (r'Purchase date cannot be after serial ".+" was sold on (?P<date>\S+)\.',
     gettext_noop("The bill cannot be dated after %(date)s: a piece on it was sold on that day.")),
    (r'Purchase date cannot be after serial ".+" went back to the vendor on (?P<date>\S+)\.',
     gettext_noop("The bill cannot be dated after %(date)s: a piece on it went back to the vendor on that day.")),
    (r'Sale date cannot be before serial ".+" was acquired on (?P<date>\S+)\.',
     gettext_noop("The sale cannot be dated before %(date)s: a piece on it was bought on that day.")),
))


def database_refusal(exc):
    """The database's own refusal, translated and without a generated serial, or None for any other error."""
    raised = getattr(database_error(exc)[1], "message_primary", None) or ""
    if GENERATED_SERIAL.search(raised):
        for pattern, text in ABOUT_A_PIECE:
            found = pattern.fullmatch(raised)
            if found:
                return gettext(text) % found.groupdict()
    return safe_message(database_reason(exc))
