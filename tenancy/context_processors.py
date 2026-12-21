"""
tenancy.context_processors
==========================
Expose the subscription warning banner and the per-company feature flags to
every tenant template.

``TenantSchemaMiddleware`` stamps ``request.subscription_state`` for
authenticated tenant users whose company is not blocked. Only the
``expiring`` (renewal due soon) and ``grace`` (expired, blocked soon)
states surface a banner; blocked states never reach a normal template
because the middleware short-circuits them to the suspension page.
"""
from datetime import date, timedelta

from .features import features_map
from .models import SUBSCRIPTION_EXPIRING, SUBSCRIPTION_GRACE


def company_features(request):
    """
    ``features`` — nested {group: {enabled, subs: {sub: bool}}} used both for
    template conditions and (via the ``json_script`` filter in base.html) as
    ``window.FinanceeFeatures``, which JS-built toolbars read to hide
    CSV/Excel export buttons. It must be passed to ``json_script`` as the raw
    dict — pre-serializing it with ``json.dumps`` double-encodes it into a
    string and the JS feature checks silently fail open. Off-tenant requests
    get an all-enabled map so shared pages render unchanged.

    ``new_look`` — whether the company has the new Dashboard and side panel
    (``tenancy.features.CLASSIC_LOOK``). base.html draws one side panel or the
    other from it; off-tenant requests get the earlier one.

    ``company_currency`` — the code of the currency the company keeps its books
    in. The screens print it beside an amount, and base.html hands it to the
    scripts and PDFs as ``window.FINANCEE_CURRENCY``.
    """
    company = getattr(request, "tenant_company", None)
    # Imported here: auto_serials loads after tenancy.
    from auto_serials.state import hidden_features
    from auto_serial_items.state import hidden_features as quantity_hidden_features

    return {
        "features": features_map(company, hidden_features(request) + quantity_hidden_features(request)),
        "new_look": bool(company is not None and company.new_look),
        "company_currency": getattr(company, "base_currency_id", None) or "PKR",
    }


def subscription_notice(request):
    state = getattr(request, "subscription_state", None)
    if state not in (SUBSCRIPTION_EXPIRING, SUBSCRIPTION_GRACE):
        return {}

    company = getattr(request, "tenant_company", None)
    if company is None or company.paid_until is None:
        return {}

    today = date.today()
    if state == SUBSCRIPTION_GRACE:
        # Access stops the day AFTER grace_until.
        blocked_on = company.grace_until + timedelta(days=1)
        days_left = (company.grace_until - today).days + 1
    else:
        blocked_on = None
        days_left = (company.paid_until - today).days

    return {
        "subscription_notice": {
            "state": state,
            "paid_until": company.paid_until,
            "blocked_on": blocked_on,
            "days_left": max(days_left, 0),
        }
    }
