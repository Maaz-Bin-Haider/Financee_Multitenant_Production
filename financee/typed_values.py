"""What was typed into the boxes of a form or written in an address, checked before it reaches the database."""

from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext

CENT = Decimal("0.01")


def typed_amount(text, name, most):
    """``(amount, refusal)`` of an amount of at least zero with no more than two decimals. An empty box is zero."""
    text = str(text if text is not None else "").strip()
    try:
        amount = Decimal(text or "0")
        if not amount.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        return None, gettext("%(field)s must be a number.") % {"field": name}
    if amount < 0:
        return None, gettext("%(field)s cannot be below zero.") % {"field": name}
    if amount > most:
        return None, gettext("%(field)s is too large. The most is %(most)s.") % {"field": name, "most": f"{most:,}"}
    if amount != amount.quantize(CENT):
        return None, gettext("%(field)s can have two decimals at most.") % {"field": name}
    return amount.quantize(CENT), None


def too_long(boxes):
    """The refusal of the first box holding more than its column takes: ``(name, text, most)`` for each."""
    for name, text, most in boxes:
        if len(text or "") > most:
            return gettext("%(field)s is too long. It can have %(most)s characters at most.") % {
                "field": name, "most": most}
    return None


def entry_number(text):
    """The number of a saved entry from an address; ValueError when no entry can have it."""
    number = int(text)
    if not 0 <= number < 2 ** 63:
        raise ValueError(text)
    return number


class BadLink(ValueError):
    """An address with a value no screen writes. The tenant middleware answers it with this message."""


def link_number(request, name, default, most=100000):
    """A whole number from the address, from 0 up."""
    text = request.GET.get(name)
    if text in (None, ""):
        return default
    if not (text.isascii() and text.isdigit() and len(text) <= 9 and int(text) <= most):
        raise BadLink(gettext("This link is not valid. Go back and open the page again."))
    return int(text)


def link_date(request, name):
    """A date from the address as YYYY-MM-DD, or None."""
    text = request.GET.get(name)
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise BadLink(gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format.")) from None
