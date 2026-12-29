"""What a person may do, as the admin panel shows it.

The permissions themselves are Django's and do not change here: the page sends the same
``user_permissions`` list a plain Django form would. This module only says where each permission is
shown and what it is called, and holds the ready-made sets that tick several at once.

Every permission in the database is on the page. One that is not named below is listed under "Other
permissions" with the name it has, so a new one can never be missing, and saving the page can never
take away a permission that was not shown.

Labels say what the permission really opens, which is not always what its stored name says:
``view_sale_wise_profit_report`` opens the Income Statement and the Company Position. The stored name
stays in the tooltip and is found by the search. Keep a label true when a view's check changes.
"""

from dataclasses import dataclass, field

from django import forms
from django.contrib.auth.models import Permission, User
from django.db.models import Q
from django.template.loader import render_to_string

PHONE = "use_mobile_app"

# Daily work: name, the company switch it belongs to, and the permission to see, add, change and delete.
ACTIONS = ("See", "Add", "Change", "Delete")
DOCUMENTS = (
    ("Sales", "sales", ("view_sale", "create_sale", "update_sale", "delete_sale")),
    ("Sale returns", "sale_returns",
     ("view_sale_return", "create_sale_return", "update_sale_return", "delete_sale_return")),
    ("Purchases", "purchases", ("view_purchase", "create_purchase", "update_purchase", "delete_purchase")),
    ("Purchase returns", "purchase_returns",
     ("view_purchase_return", "create_purchase_return", "update_purchase_return", "delete_purchase_return")),
    ("Receipts", "receipts", ("view_receipt", "create_receipt", "update_receipt", "delete_receipt")),
    ("Payments", "payments", ("view_payment", "create_payment", "update_payment", "delete_payment")),
    ("Contra entries", "contra",
     ("view_contra_entry", "create_contra_entry", "update_contra_entry", "delete_contra_entry")),
    ("Items", "items", ("view_item", "create_item", "update_item", None)),
    ("Parties", "parties", ("view_party", "create_party", "update_party", None)),
    ("Opening stock", "opening_stock", ("view_opening_stock", "create_opening_stock", None, "delete_opening_stock")),
    ("Draft invoices", "draft_invoices.drafts",
     ("view_draft_invoice", "create_draft_invoice", "update_draft_invoice", "delete_draft_invoice")),
    ("Draft returns", "draft_invoices.returns",
     ("view_draft_return", "create_draft_return", "update_draft_return", "delete_draft_return")),
)

# Everything else: title, a word of help, and (permission, label, note, company switch).
ACCOUNTS, STOCK = OPENERS = "view_accounts_reports_page", "view_stock_reports_page"  # nothing opens without them
SECTIONS = (
    ("Phone", "", (
        (PHONE, "Can use the phone app", "The company needs its own phone app switch as well.", ""),
    )),
    ("Daily closing", "The cash and the sales of a day. Profit, balances and stock worth show only to people who may "
                      "open those reports.", (
        ("view_daily_closing", "See the daily closing", "", "daily_closing"),
        ("close_daily_cash", "Count the cash and close the day", "Needs See the daily closing as well.",
         "daily_closing"),
    )),
    ("Accounts reports", "Each report also needs the first tick.", (
        (ACCOUNTS, "Open Accounts Reports", "Also shows the cash balance on the Dashboard.", "accounts_reports"),
        ("view_detailed_ledger", "Party ledgers", "", "accounts_reports.detailed_ledger"),
        ("view_cash_ledger", "Cash ledger", "", "accounts_reports.cash_ledger"),
        ("view_receivable", "Accounts receivable", "Bank accounts need receivable and payable together.",
         "accounts_reports.accounts_receivable"),
        ("view_payable", "Accounts payable", "", "accounts_reports.accounts_payable"),
        ("view_trial_balance", "Trial balance and expenses", "", "accounts_reports.trial_balance"),
    )),
    ("Profit and sales reports", "", (
        ("view_sale_wise_profit_report", "Income statement and company position", "", "monthly_reports"),
        ("can_view_sale_wise_profit", "Profit on each sale", "Also shows cost and profit in the invoice lists.",
         "sales_reports.sale_wise"),
        ("can_view_sales_summary", "Sales summary", "", "sales_reports.summary"),
        ("can_view_sales_by_product", "Sales by product", "", "sales_reports.sales_by_product"),
        ("can_view_sales_by_customer", "Sales by customer", "", "sales_reports.sales_by_customer"),
        ("can_view_product_profitability", "Profit by product", "", "sales_reports.product_profitability"),
        ("can_view_customer_profitability", "Profit by customer", "", "sales_reports.customer_profitability"),
        ("can_view_sales_trend", "Sales trend", "", "sales_reports.trend"),
        ("can_view_invoice_register", "Invoice register", "", "sales_reports.invoice_register"),
    )),
    ("Stock reports", "Each report also needs the first tick.", (
        (STOCK, "Open Stock Reports", "", "stock_reports"),
        ("view_stock_summary", "Stock report", "", "stock_reports.stock_summary"),
        ("view_serial_wise_stock", "Stock by serial number", "", "stock_reports.stock_report"),
        ("view_stock_worth_report", "Stock worth", "Shows what the stock cost.", "stock_reports.stock_worth"),
        ("view_item_history", "Item history", "", "stock_reports.item_history"),
        ("view_item_detail", "Item detail", "", "stock_reports.item_detail"),
        ("view_serial_ledger", "Serial ledger", "", "stock_reports.serial_ledger"),
        ("view_serial_ledger_purchase_only", "Serial ledger, purchases only", "",
         "stock_reports.serial_ledger_purchase_only"),
        ("view_serial_ledger_sale_only", "Serial ledger, sales only", "", "stock_reports.serial_ledger_sale_only"),
        ("view_last_purchasing", "Last purchase price of items", "Also opens the serial ledger with the sold flag.",
         "stock_reports.item_last_purchase"),
        ("view_last_sale", "Last sale price of items", "", "stock_reports.item_last_sale"),
    )),
    ("Dashboard", "What the person sees on the first page.", (
        ("view_dash_sales_profit", "Sales and profit", "", "dashboard.sales_overview"),
        ("view_dash_stock_overview", "Stock overview", "", "dashboard.stock_overview"),
        ("view_dash_recent_transactions", "Recent entries", "", "dashboard.recent_transactions"),
        ("view_dash_receivables_aging", "Money to collect", "", "dashboard.receivables_aging"),
        ("view_dash_expense_tracking", "Expenses", "", "dashboard.expenses"),
        ("view_dash_top_parties", "Top customers and vendors", "", "dashboard.top_parties"),
        ("view_dash_smart_alerts", "Alerts", "", "dashboard.smart_alerts"),
        ("view_dash_draft_reservations", "Stock held on drafts", "", "draft_invoices.dashboard_card"),
        ("view_company_valuation", "Balances of parties, banks and expenses", "Needs Open Accounts Reports as well.",
         "dashboard.balances"),
    )),
    ("Drafts and stock locations", "", (
        ("confirm_draft_invoice", "Set final prices and confirm a draft", "", "draft_invoices.confirm"),
        ("view_pending_drafts_report", "Pending drafts report", "", "draft_invoices.pending_report"),
        ("view_stock_transfer", "See stock transfers", "", ""),
        ("create_stock_transfer", "Ship stock between locations", "", ""),
        ("receive_stock_transfer", "Receive shipped stock", "", ""),
        ("manage_stock_locations", "Add and change locations", "", ""),
    )),
    ("Only for managers", "Give these to people you trust with the books.", (
        ("can_close_period", "Close a month", "", "month_close"),
        ("can_manage_owner_equity", "Owner equity", "", "owner_equity"),
        ("can_set_or_update_opening", "Opening cash", "", "opening_cash"),
        ("reclassify_opening_balance", "Move the opening balance to capital", "", "opening_stock"),
        ("manage_invoice_pdf", "Invoice PDF details and ready texts", "", "pdf_export"),
        ("send_reports", "Report emails", "Needs Profit on each sale as well.", "report_email"),
        ("view_team_activity", "Team activity", "", "team_activity"),
    )),
)

UNDER_DAILY_WORK = ("Dashboard", "Drafts and stock locations", "Only for managers")  # the page's first column

# Kept for the books of older releases or for Django itself: no page of a company asks for them.
UNUSED = {
    "view_full_party_balance": "View full party balance",
}


def shown_rights(prefix=""):
    """The permissions the page counts ("38 of 94"), as a filter on something that leads to them."""
    user = Q(**{f"{prefix}content_type__app_label": "auth", f"{prefix}content_type__model": "user"})
    return user & ~Q(**{f"{prefix}codename__endswith": "_user"}) & ~Q(**{f"{prefix}codename__in": list(UNUSED)})


def _documents(names, *actions):
    wanted = [ACTIONS.index(action) for action in actions]
    return {codes[at] for name, _, codes in DOCUMENTS if name in names for at in wanted if codes[at]}


def plain_name(permission):
    """The words the page uses for a permission ("Sales: see"), or the system's own for one without."""
    if (permission.content_type.app_label, permission.content_type.model) != ("auth", "user"):
        return permission.name
    for name, _, codes in DOCUMENTS:
        if permission.codename in codes:
            return f"{name}: {ACTIONS[codes.index(permission.codename)].lower()}"
    names = {row[0]: row[1] for _, _, rows in SECTIONS for row in rows}
    return names.get(permission.codename, permission.name)


def _section(title):
    return {row[0] for name, _, rows in SECTIONS if name == title for row in rows}


EVERY_DOCUMENT = tuple(name for name, _, _ in DOCUMENTS)

# The ready-made sets. A set never touches the phone app, which is its own decision.
PRESETS = (
    ("everything", "Everything", "All work, all reports and the manager tasks.", None),  # whatever there is
    ("sales", "Salesperson",
     "Makes and corrects sales, takes returns and money in, adds customers. Sees no purchases and no profit "
     "reports, and deletes nothing.",
     _documents(("Sales", "Draft invoices"), "See", "Add", "Change")
     | _documents(("Sale returns", "Receipts", "Parties"), "See", "Add")
     | _documents(("Items",), "See")
     | {STOCK, "view_stock_summary", "view_last_sale", "view_dash_stock_overview"}),
    ("accounts", "Accountant",
     "Enters and corrects receipts, payments and contra entries, looks at every document and reads all reports. "
     "Deletes nothing and has no manager tasks.",
     _documents(("Receipts", "Payments", "Contra entries", "Parties"), "See", "Add", "Change")
     | _documents(EVERY_DOCUMENT, "See")
     | _section("Accounts reports") | _section("Profit and sales reports") | _section("Stock reports")
     | _section("Dashboard") | {"view_pending_drafts_report", "view_daily_closing"}),
    ("look", "Only look",
     "Sees every document and every report. Adds, changes and deletes nothing.",
     _documents(EVERY_DOCUMENT, "See")
     | _section("Accounts reports") | _section("Profit and sales reports") | _section("Stock reports")
     | _section("Dashboard") | {"view_pending_drafts_report", "view_stock_transfer", "view_daily_closing"}),
    ("nothing", "Nothing", "Takes every tick away, except the phone app.", set()),
)


@dataclass
class Tick:
    """One permission as the page draws it."""

    pk: int
    code: str
    name: str
    on: bool
    label: str = ""
    note: str = ""
    off: bool = False  # the company does not have this feature
    groups: list = field(default_factory=list)  # groups that give it anyway

    @property
    def words(self):
        return f"{self.label} {self.name} {self.code}".lower()


def rights_page(selected, person=None):
    """Everything the permission picker draws, for these ticked permission ids."""
    selected = {str(value) for value in selected or ()}
    company = getattr(getattr(person, "membership", None), "company", None) if person and person.pk else None
    from_groups = {}
    if person and person.pk:
        for group, pk in person.groups.values_list("name", "permissions"):
            from_groups.setdefault(pk, []).append(group)

    business, technical = {}, []
    for permission in Permission.objects.select_related("content_type").order_by("content_type__app_label", "name"):
        tick = Tick(permission.pk, permission.codename, permission.name, str(permission.pk) in selected,
                    label=permission.name, groups=from_groups.get(permission.pk, []))
        kind = permission.content_type
        if (kind.app_label, kind.model) == ("auth", "user") and not permission.codename.endswith("_user"):
            business[permission.codename] = tick
        else:
            technical.append(tick)

    def take(code, label, note="", switch=""):
        tick = business.pop(code, None)
        if tick is not None:
            tick.label, tick.note = label, note
            tick.off = bool(switch and company and not company.feature_enabled(switch))
        return tick

    documents = []
    for name, switch, codes in DOCUMENTS:
        cells = [(action, take(code, f"{name}: {action.lower()}", "", switch) if code else None)
                 for action, code in zip(ACTIONS, codes)]
        ticks = [tick for _, tick in cells if tick]
        if ticks:
            documents.append({"name": name, "cells": cells, "off": any(tick.off for tick in ticks)})
    sections = []
    for title, about, rows in SECTIONS:
        ticks = [tick for tick in (take(*row) for row in rows) if tick]
        if ticks:
            sections.append({"title": title, "about": about, "ticks": ticks, "opens": rows[0][0] in OPENERS})
    unused = [tick for tick in (take(code, label) for code, label in UNUSED.items()) if tick]
    if business:  # added to the system since this page was written
        sections.append({"title": "Other permissions", "about": "", "ticks": sorted(business.values(),
                                                                                    key=lambda tick: tick.name)})
    beside = [section for section in sections if section["title"] in UNDER_DAILY_WORK]
    named = [tick for row in documents for _, tick in row["cells"] if tick]
    named += [tick for section in sections for tick in section["ticks"]]
    ids = {tick.code: tick.pk for tick in named}
    return {
        "documents": documents, "actions": ACTIONS, "technical": unused + technical,
        "columns": (beside, [section for section in sections if section not in beside]),
        "phone": ids.get(PHONE), "total": len(named), "on": sum(tick.on for tick in named), "company": company,
        "technical_on": sum(tick.on for tick in unused + technical),
        "presets": [{"key": key, "label": label, "about": about,
                     "ids": sorted(pk for code, pk in ids.items() if code != PHONE and (codes is None or code in codes))}
                    for key, label, about, codes in PRESETS],
    }


def others(person):
    """Who a person's ticks can be copied from: everybody with some, their own company first."""
    ours = getattr(getattr(person, "membership", None), "company_id", None) if person and person.pk else None
    people = User.objects.filter(is_superuser=False, user_permissions__isnull=False).exclude(
        pk=person.pk if person else None).distinct().values_list("pk", "username", "membership__company",
                                                                "membership__company__name")
    return [{"pk": pk, "name": f"{name} ({company or 'no company'})"} for pk, name, of, company in
            sorted(people, key=lambda row: (row[2] != ours or ours is None, (row[3] or "~").lower(), row[1].lower()))]


def ready_set(key):
    """The permission ids of a ready-made set."""
    return next((preset["ids"] for preset in rights_page(())["presets"] if preset["key"] == key), [])


class RightsPicker(forms.CheckboxSelectMultiple):
    """The permissions as groups of ticks. It sends the same list as Django's own two boxes."""

    person = None  # set by the person's form: whose company and groups to mention

    def render(self, name, value, attrs=None, renderer=None):
        return render_to_string("admin/panel/rights.html", {
            "name": name, "people": others(self.person), **rights_page(value, self.person)})

    def id_for_label(self, id_, index=None):
        return ""
