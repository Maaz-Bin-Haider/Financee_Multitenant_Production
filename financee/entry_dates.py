"""The dates an entry may carry: from 2000 on, and where an entry cannot be ahead of time, not after today.

A year such as 0001 or 1899 is always a typing mistake, and an entry saved with it disappears from every
report. Reports may still ask for any period.
"""

from datetime import date, datetime

from django.utils.translation import gettext

EARLIEST = date(2000, 1, 1)


def too_early(day):
    """Why an entry cannot carry this date, or None when it is from 2000 on."""
    return gettext("The date cannot be before the year 2000. Check the year.") if day < EARLIEST else None


def date_refusal(text, *, future=None):
    """Why an entry cannot carry the typed date, or None. ``future`` is the refusal of a date after today."""
    try:
        day = datetime.strptime(str(text), "%Y-%m-%d").date()
    except ValueError:
        return gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format.")
    return too_early(day) or (future if future and day > date.today() else None)
