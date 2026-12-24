"""What the admin panel's own pages show: the side menu, Home, the search and the list of changes.

Nothing here decides anything. Whether a company is blocked is ``Company.subscription_state()``, and
every change is made by the model admins (``financee/admin_site.py``, ``tenancy/admin.py``).
"""

from django import forms
from django.contrib.admin.models import ADDITION, DELETION, LogEntry
from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.text import Truncator

# Side menu: icon, words, address name, and the start of the addresses it stands for (below /admin/).
MENU = (
    ("home", "Home", "index", ()),
    ("store", "Companies", "tenancy_company_changelist", ("tenancy/company/",)),
    ("receive", "Payments", "tenancy_subscriptionpayment_changelist", ("tenancy/subscriptionpayment/",)),
    ("users", "People", "auth_user_changelist", ("auth/user/", "tenancy/membership/")),
    ("insights", "Activity", "panel_changes", ("changes/", "user-activity/")),
)
SETUP_MENU = (
    ("message", "Email settings", "tenancy_billingsettings_changelist", ("tenancy/billingsettings/",)),
    ("file", "Sent emails", "tenancy_subscriptionemaillog_changelist", ("tenancy/subscriptionemaillog/",)),
    ("coins", "Currencies", "tenancy_currency_changelist", ("tenancy/currency/",)),
    ("lock", "Permission groups", "auth_group_changelist", ("auth/group/",)),
)


def side_menu(request, waiting):
    """The menu with the entry of the current page marked, and how many companies are waiting."""
    here = request.path.removeprefix(reverse("admin:index"))

    def entries(menu):
        return [{"icon": icon, "label": label, "url": reverse(f"admin:{name}"),
                 "on": here.startswith(starts) if starts else not here,
                 "count": waiting if name == "tenancy_company_changelist" else 0}
                for icon, label, name, starts in menu]
    return entries(MENU), entries(SETUP_MENU)


def _day(date):
    return f"{date.day} {date:%B %Y}"


def days(number):
    return "1 day" if number == 1 else f"{number} days"


def months(number):
    return "1 month" if number == 1 else f"{number} months"


def subscription_words(company, today=None):
    """(state, the words of its badge, one plain sentence) for a company's subscription."""
    from tenancy import models as m

    today = today or timezone.localdate()
    if not company.is_active:
        return "off", "Switched off", "Nobody can work in it until it is made active again."
    state = company.subscription_state(today)
    if state == m.SUBSCRIPTION_SUSPENDED:
        return state, "Suspended", "You suspended it. Nobody there can work until you lift it or record a payment."
    if state == m.SUBSCRIPTION_UNRESTRICTED:
        return state, "No end date", "It has no paid-until date, so it is never blocked by itself."
    paid, last = company.paid_until, company.grace_until
    if state == m.SUBSCRIPTION_BLOCKED:
        return state, "Blocked, unpaid", f"Paid until {_day(paid)}. Its last day was {_day(last)}."
    if state == m.SUBSCRIPTION_GRACE:
        return state, "In grace days", f"Paid until {_day(paid)}. It can work up to {_day(last)}."
    if state == m.SUBSCRIPTION_EXPIRING:
        left = (paid - today).days
        words = "Ends today" if not left else f"Ends in {days(left)}"
        grace = f", then {days(company.grace_days)} of grace" if company.grace_days else ""
        return state, words, f"Paid until {_day(paid)}{grace}."
    return state, "Active", f"Paid until {_day(paid)}."


PILLS = {"active": "good", "expiring": "warn", "grace": "warn", "blocked": "bad", "suspended": "bad",
         "off": "plain", "unrestricted": "plain"}


def initials(text):
    words = [word for word in text.replace("-", " ").replace("_", " ").split() if word[:1].isalnum()]
    return ("".join(word[0] for word in words[:2]) if len(words) > 1 else text.strip()[:2]).upper()


def needs_attention(companies, people):
    """The companies that need the owner, most pressing first."""
    order = {"blocked": 0, "suspended": 1, "grace": 2, "expiring": 3}
    waiting, others = [], []
    for company in companies:
        state, words, sentence = subscription_words(company)
        empty = not people.get(company.pk)
        if state in order:
            waiting.append((order[state], company.paid_until or timezone.localdate(), company.name, {
                "company": company, "initials": initials(company.name), "words": words, "pill": PILLS[state],
                "text": sentence + (" It has no people yet." if empty else ""),
                "todo": "lift" if state == "suspended" else "pay"}))
        elif company.is_active and company.provisioning_state == "failed":
            others.append({"company": company, "initials": initials(company.name), "words": "Not ready", "pill": "bad",
                           "text": "Its records could not be set up. Open it to see why.", "todo": "open"})
        elif company.is_active and empty:
            others.append({"company": company, "initials": initials(company.name), "words": "", "pill": "",
                           "text": "It has no people yet. Nobody can work in it until you add someone.",
                           "todo": "person"})
    return [row for *_, row in sorted(waiting, key=lambda entry: entry[:3])] + others


def people_in(companies=None):
    """How many people each company has."""
    from tenancy.models import Membership

    members = Membership.objects.all() if companies is None else Membership.objects.filter(company__in=companies)
    return dict(members.values_list("company").annotate(Count("pk")).order_by())


def waiting_count():
    """How many companies are blocked, in grace days or about to end: the number in the side menu."""
    from tenancy.models import Company

    return sum(subscription_words(company)[0] in ("blocked", "grace", "expiring")
               for company in Company.objects.filter(is_active=True))


def home():
    """Everything on Home."""
    from tenancy.models import BLOCKED_STATES, Company, SubscriptionPayment

    today = timezone.localdate()
    companies = list(Company.objects.filter(is_active=True))
    people = people_in(companies)
    states = [company.subscription_state(today) for company in companies]
    month = SubscriptionPayment.objects.filter(
        date_received__year=today.year, date_received__month=today.month).aggregate(total=Sum("amount"), n=Count("pk"))
    blocked = sum(state in BLOCKED_STATES for state in states)
    return {
        "today": today, "companies": len(companies), "working": len(companies) - blocked, "blocked": blocked,
        "ending": sum(state in ("grace", "expiring") for state in states),
        "received": month["total"] or 0, "payments": month["n"],
        "attention": needs_attention(companies, people), "changes": changes(limit=6),
    }


_ICONS = {"company": "store", "user": "user", "subscriptionpayment": "receive", "group": "lock",
          "billingsettings": "message", "currency": "coins", "membership": "users"}
_KINDS = {"company": "Company", "user": "Person", "subscriptionpayment": "Payment", "group": "Permission group",
          "billingsettings": "Email settings", "currency": "Currency", "membership": "Membership"}


def _said(entry):
    """What was done, in words. ``change_message`` is either a sentence or Django's own list."""
    kind = _KINDS.get(entry.content_type.model if entry.content_type else "", "Record")
    if entry.action_flag == ADDITION:
        return f"{kind} added."
    if entry.action_flag == DELETION:
        return f"{kind} deleted."
    return entry.get_change_message() or "Saved without a change."


def _where(entry):
    if entry.action_flag == DELETION or not entry.content_type or not entry.object_id:
        return ""
    try:
        return reverse(f"admin:{entry.content_type.app_label}_{entry.content_type.model}_change", args=[entry.object_id])
    except NoReverseMatch:
        return ""


def change_rows(entries, short=0):
    return [{"icon": _ICONS.get(entry.content_type.model if entry.content_type else "", "info"),
             "name": entry.object_repr, "url": _where(entry), "when": entry.action_time, "by": entry.user.get_username(),
             "text": Truncator(_said(entry)).chars(short) if short else _said(entry)} for entry in entries]


def changes(limit=None, **about):
    """The newest changes made in this panel, or those of one record."""
    entries = LogEntry.objects.select_related("content_type", "user").filter(**about).order_by("-action_time", "-pk")
    return change_rows(entries[:limit], short=110) if limit else entries


def find(words, limit=8):
    """Companies and people whose name holds these words, for the search box."""
    from tenancy.models import Company

    words = words.strip()
    if not words:
        return []
    companies = Company.objects.filter(name__icontains=words).order_by("name")[:limit]
    found = [{"kind": "Company", "name": company.name, "about": subscription_words(company)[1],
              "url": reverse("admin:tenancy_company_change", args=[company.pk])} for company in companies]
    people = User.objects.filter(
        Q(username__icontains=words) | Q(first_name__icontains=words) | Q(last_name__icontains=words)
        | Q(email__icontains=words)).select_related("membership__company").order_by("username")[:limit]
    for person in people:
        found.append({"kind": "Person", "name": person.get_username(), "about": works_in(person),
                      "url": reverse("admin:auth_user_change", args=[person.pk])})
    return found[:limit]


def works_in(person):
    membership = getattr(person, "membership", None)
    if membership:
        return membership.company.name
    return "Administrator" if person.is_superuser else "No company"


def changed_words(form, names):
    """One sentence for the switches turned on, one for those turned off, one for the other fields."""
    on, off, other = [], [], []
    for name in names:
        field = form.fields[name]
        label = str(field.label or name.replace("_", " ").capitalize())
        if isinstance(field, forms.BooleanField):
            (on if form.cleaned_data.get(name) else off).append(label)
        else:
            other.append(label)
    return [f"{words}: {', '.join(labels)}." for words, labels in
            (("Switched on", on), ("Switched off", off), ("Changed", other)) if labels]


class PlainLabels:
    """A form whose labels end without a colon, and whose fields are named by ``WORDS``: {field: (label, help)}."""

    WORDS = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{"label_suffix": "", **kwargs})
        for name, (label, about) in self.WORDS.items():
            if name in self.fields:
                self.fields[name].label = label
                self.fields[name].help_text = about
