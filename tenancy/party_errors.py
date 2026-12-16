from django.utils.translation import gettext, gettext_noop


PARTY_ACCOUNT_ERRORS = {
    "PPA01": gettext_noop("A required accounting account is missing or incorrectly configured. Contact your administrator."),
    "PPA02": gettext_noop("This party has posted transactions and cannot switch between trading and expense. Create a separate party for the new purpose."),
    "PPA03": gettext_noop("Choose a valid opening balance direction for this party type."),
    "PPA04": gettext_noop("This expense account is already in use or needs review. Contact your administrator."),
    "PPA05": gettext_noop("This supplier has no valid Accounts Payable account. Contact your administrator."),
    "PPA06": gettext_noop("The selected party could not be found."),
    "PPA07": gettext_noop("This party has sales, receipts or other entries as a customer, so it cannot become only a vendor. Choose the type Both: it can then be used as both, and its old entries keep working."),
    "PPA08": gettext_noop("This party has purchases, payments or other entries as a vendor, so it cannot become only a customer. Choose the type Both: it can then be used as both, and its old entries keep working."),
    "PPA09": gettext_noop("This is a built-in party for cash sales and cash purchases, so its name and its type cannot be changed."),
}


def party_account_error(exc):
    database_error = exc.__cause__ or exc
    code = getattr(database_error, "pgcode", None) or getattr(database_error, "sqlstate", None)
    message = PARTY_ACCOUNT_ERRORS.get(code)
    return gettext(message) if message else None
