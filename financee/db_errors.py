"""Turn database errors into messages that are safe to show a user.

The tenant stored procedures refuse a save with RAISE EXCEPTION and a sentence of their own. Most are
written for the person at the screen and are shown as they are, in the person's language; the ones written
for a programmer are put in plain words here. A name, code, serial, amount or date the tables themselves
refuse gets a sentence too. Any other database error -- a lost connection, a programming error -- gives no
reason, so that the caller answers with its own sentence and no internal detail reaches the browser.
"""

import logging
import re

from django.utils.translation import gettext, gettext_noop

from tenancy.party_errors import PARTY_ACCOUNT_ERRORS

logger = logging.getLogger(__name__)

BAD_ACCOUNT = gettext_noop("A required accounting account is missing or incorrectly configured. Contact your administrator.")
NO_AMOUNT = gettext_noop("Enter an amount greater than zero.")
NO_PARTY = gettext_noop('Party "%(party)s" was not found.')
NO_ENTRY = gettext_noop("This entry no longer exists. Open it again.")

# What a function says to a programmer, and what the person at the screen is told instead.
# None: it says nothing to a person, so the caller's own sentence is used.
PLAIN = tuple((re.compile(pattern, re.DOTALL), text) for pattern, text in (
    (r'Item "(?P<item>.*)" not found in Items table.*', gettext_noop('Item "%(item)s" was not found.')),
    (r'Serial (?P<serial>.+) not found or already sold',
     gettext_noop('Serial "%(serial)s" is not in stock: it was already sold, or never bought.')),
    (r"Serial (?P<serial>.+) (?:is not currently in stock|not found in PurchaseUnits)",
     gettext_noop('Serial "%(serial)s" is not in stock.')),
    (r"Serial (?P<serial>.+) (?:is not in stock or not found for this vendor|"
     r"not found for this vendor(?: or not currently in stock)?)",
     gettext_noop('Serial "%(serial)s" is not in stock, or was not bought from this vendor.')),
    (r"Serial (?P<serial>.+) not found in SoldUnits.*",
     gettext_noop('Serial "%(serial)s" is not sold at the moment, so it cannot be returned.')),
    (r"Serial (?P<serial>.+) does not belong to vendor \d+ \(return \d+\)",
     gettext_noop('Serial "%(serial)s" was not bought from this vendor.')),
    (r'(?:From |To )?(?:[Pp]arty|Customer|Vendor) "?(?P<party>.+?)"? not found(?: in Parties table)?\.?', NO_PARTY),
    (r"(?:Payment|Receipt|Contra) ID \d+ not found|(?:Purchase Return|Sale return|Return) \d+ not found", NO_ENTRY),
    (r"No A[PR] account found for (?:customer|vendor|party) \d+",
     gettext_noop("This party has no account for this kind of entry. Check its type under Parties.")),
    (r"(?:Cash|Owner's Capital|Retained Earnings) account not found.*|Equity account .* not found.*", BAD_ACCOUNT),
    (r"Invalid amount.*|amount must be greater than 0", NO_AMOUNT),
    (r"month must be between 1 and 12", gettext_noop("Choose a month from 1 to 12.")),
    (r"direction must be withdrawal or injection", gettext_noop("Choose a withdrawal or an injection.")),
    (r"get_cash_party_id: .*|Unknown kind of return: .*|activity_events is append-only: .*", None),
))

# What the tables themselves refuse, by the error's code.
REFUSED = {
    "22001": gettext_noop("One of the texts is too long. Shorten it and save again."),
    "22003": gettext_noop("One of the numbers is too large."),
    "22007": gettext_noop("Enter a valid date."),
    "22008": gettext_noop("Enter a valid date."),
    "22P02": gettext_noop("One of the values is not valid. Check the numbers and the dates."),
    "40001": gettext_noop("Someone else was saving the same records at that moment, so nothing was saved. Save again."),
    "40P01": gettext_noop("Someone else was saving the same records at that moment, so nothing was saved. Save again."),
    "55P03": gettext_noop("Someone else was saving the same records at that moment, so nothing was saved. Save again."),
}
TWICE = {
    "items_item_name_key": gettext_noop("An item with this name already exists."),
    "items_item_code_key": gettext_noop("Another item already has this code."),
    "unique_party_name": gettext_noop("A party with this name already exists."),
    "period_unique": gettext_noop("This month is already closed."),
    "purchaseunits_serial_number_key": gettext_noop('Serial "%(value)s" is already in the system.'),
    "ux_purchaseunits_serial_number": gettext_noop('Serial "%(value)s" is already in the system.'),
}
CURATED = re.compile(r"P0001|ALC01|WIP\d\d")


def database_error(exc):
    """The database's own code and diagnostics; Django puts them in ``__cause__``."""
    for candidate in (getattr(exc, "__cause__", None), exc):
        code = getattr(candidate, "pgcode", None) or getattr(candidate, "sqlstate", None)
        if code:
            return code, getattr(candidate, "diag", None)
    return None, None


def _sentence(code, sentence):
    """A function's sentence for the person at the screen, in their language, or None when it has none."""
    from auto_serials.state import worded
    from user_settings.localization import localize_message

    sentence = (sentence or "").strip()
    for pattern, text in PLAIN if code == "P0001" else ():
        found = pattern.fullmatch(sentence)
        if found:
            return gettext(text) % found.groupdict() if text else None
    said = worded(sentence)
    return localize_message(said) if said == sentence else said


def database_reason(exc):
    """Why the database refused a save, in plain words, or None when it only failed."""
    code, diag = database_error(exc)
    if not code:
        return None
    if code in PARTY_ACCOUNT_ERRORS:
        return gettext(PARTY_ACCOUNT_ERRORS[code])
    if CURATED.fullmatch(code):
        return _sentence(code, getattr(diag, "message_primary", None)) or None
    if code == "23505":
        text = TWICE.get(getattr(diag, "constraint_name", None))
        value = re.search(r"=\((.*)\)", getattr(diag, "message_detail", None) or "", re.DOTALL)
        return gettext(text) % {"value": value.group(1) if value else ""} if text else None
    return gettext(REFUSED[code]) if code in REFUSED else None


def user_db_error(exc, fallback="Something went wrong. Please try again."):
    """The database's reason for a refusal, or the caller's own sentence."""
    return database_reason(exc) or fallback


def allocation_database_message(exc):
    """Expose only curated allocation errors in existing document workflows."""
    code, diag = database_error(exc)
    return gettext(diag.message_primary) if code == "ALC01" else None


def refused_save(exc):
    """Why a save was refused. A failure without a reason is written to the log and gets a plain sentence."""
    reason = database_reason(exc)
    if not reason:
        logger.error("A save failed without a reason for the user", exc_info=exc)
    return reason or gettext("This could not be saved. Nothing was changed. Please try again.")
