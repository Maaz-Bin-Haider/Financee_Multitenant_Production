"""Who may use the phone app, and what the app is told about them.

Three locks: the server's MOBILE_APP_ENABLED, which can shut the app for all, the
company's tick (tenancy.features.PHONE_APP) and the person's right. The company
always comes from the signed-in user, as on the website. Nothing the app sends
ever chooses one.
"""
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from auto_serial_items.reports import auto_serial_items_enabled
from auto_serials.state import auto_serials_enabled
from draft.feature import draft_sales_enabled
from tenancy.context_processors import company_features, subscription_notice
from tenancy.models import BLOCKED_STATES, Membership

from . import pin
from .pages import pages_of

PERMISSION = "auth.use_mobile_app"

# What the app sends with each request: the token below, or an empty value while
# nobody is signed in. Its presence says that the request comes from the app.
HEADER = "X-Financee-Go"

OK, OFF, SIGNED_OUT, NO_COMPANY, INACTIVE, BLOCKED, NOT_ALLOWED = (
    "ok", "off", "signed_out", "no_company", "inactive", "blocked", "not_allowed")


def app_enabled():
    """The main switch (financee/settings.py)."""
    return getattr(settings, "MOBILE_APP_ENABLED", False)


def switched_on(request):
    """Whether this person's company has the app and they hold the right to use it."""
    company = getattr(request, "tenant_company", None)
    return bool(company and company.phone_app and request.user.has_perm(PERMISSION))


def state_of(request):
    """Which of the app's first pages this request gets.

    The same order as TenantSchemaMiddleware: a company first, then its
    subscription, which never locks out the operator, then the app's own locks.
    """
    if not app_enabled():
        return OFF
    user = request.user
    if not user.is_authenticated:
        return SIGNED_OUT
    if not getattr(request, "tenant_is_active", False):
        return INACTIVE if Membership.objects.filter(user_id=user.pk).exists() else NO_COMPANY
    if request.tenant_company.subscription_state() in BLOCKED_STATES and not user.is_superuser:
        return BLOCKED
    return OK if switched_on(request) else NOT_ALLOWED


def _token(salt, *parts):
    return salted_hmac(salt, ":".join(str(part) for part in parts)).hexdigest()


def scope(request):
    """The user, the company and this very sign-in, as a code.

    The app sends it back with every request, so that a screen left open by one
    person cannot save under the next. It is only ever used to refuse.
    """
    return _token("mobile.scope", request.user.pk, request.tenant_company.pk, request.session.session_key)


def owner(request):
    """The user and the company as a code that outlives a sign-in: the name under
    which the phone keeps an unfinished entry."""
    return _token("mobile.owner", request.user.pk, request.tenant_company.pk)


def same_scope(request, offered):
    if getattr(request, "tenant_company", None) is None:
        return True  # refused for having no company before anything is read
    return constant_time_compare(offered, scope(request))


def stock_kind(request):
    """How the company keeps its stock: by serial, by quantity, or both."""
    if auto_serials_enabled(request):
        return "quantity"
    return "mixed" if auto_serial_items_enabled(request) else "serial"


def switches(request):
    """{"sales_reports": true, "sales_reports.trend": false, ...}: the company's
    switches as the website's screens read them, hidden reports already off."""
    flat = {}
    for group, spec in company_features(request)["features"].items():
        flat[group] = spec["enabled"]
        flat.update({f"{group}.{sub}": bool(spec["enabled"] and on) for sub, on in spec["subs"].items()})
    # Two parts the server can switch off for every company at once.
    off = [group for group, on in (("draft_invoices", draft_sales_enabled()),
                                   ("team_activity", settings.TEAM_ACTIVITY_ENABLED)) if not on]
    return {key: on and key.partition(".")[0] not in off for key, on in flat.items()}


def rights_of(user):
    """The names of this person's rights in the system (`view_sale`, ...)."""
    model = get_user_model()._meta.model_name
    own = {f"{verb}_{name}" for verb in ("add", "change", "delete", "view")
           for name in (model, "group", "permission")}  # Django's own, for the admin panel
    names = {perm.split(".", 1)[1] for perm in user.get_all_permissions() if perm.startswith("auth.")}
    return sorted(names - own)


def notice_of(request):
    """What the website's yellow bar says about the subscription, or None."""
    request.subscription_state = request.tenant_company.subscription_state()
    notice = subscription_notice(request).get("subscription_notice")
    if not notice:
        return None
    return {key: value.isoformat() if isinstance(value, date) else value for key, value in notice.items()}


def offline_until(request):
    """Until when a phone with a PIN may show what it has fetched without asking again, or None for
    not at all: a few days, and never past the day on which the company's subscription ends."""
    if settings.MOBILE_APP_OFFLINE_DAYS <= 0:
        return None
    until, company = timezone.now() + timedelta(days=settings.MOBILE_APP_OFFLINE_DAYS), request.tenant_company
    if company.paid_until and not request.user.is_superuser:
        shut = datetime.combine(company.grace_until + timedelta(days=1), time())
        until = min(until, timezone.make_aware(shut))
    return until.isoformat(timespec="seconds")


def access_for(request):
    """Everything the app is told once it may open. No balances and no names of customers."""
    company, user = request.tenant_company, request.user
    currency = company.base_currency
    return {
        "name": user.get_username(),
        "company": company.name,
        "currency": {"code": currency.code if currency else "PKR", "decimals": currency.minor_units if currency else 2},
        # The day the server's own checks go by. The phone's may be a day ahead or behind.
        "today": date.today().isoformat(),
        "subscription": notice_of(request),
        "stock": stock_kind(request),
        "features": switches(request),
        # The pages this person may open, by the names the app has for them.
        "pages": pages_of(request),
        "rights": rights_of(user),
        # This group is refused every change, whatever rights it holds.
        "read_only": user.groups.filter(name="view_only_users").exists(),
        "scope": scope(request),
        "owner": owner(request),
        # Whether this phone still opens with its PIN, and how long it may do without the server.
        "pin": pin.remembers(request),
        "offline_until": offline_until(request),
    }
