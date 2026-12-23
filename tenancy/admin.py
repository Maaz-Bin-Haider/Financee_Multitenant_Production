"""
tenancy.admin
=============
Register Company, Membership, and SubscriptionPayment on the **custom**
Financee admin site (``financee.admin_site.financee_admin_site``) so the whole
multi-tenant setup — including monthly subscription control — is driven from
the existing admin panel (business rule #18).

* Creating a Company here triggers schema provisioning (via the post_save
  signal) — no shell command required.
* ``schema_name`` and ``created_at`` are read-only: the schema name is
  machine-generated and must never be edited, or the registry would point at
  the wrong physical schema.
* Membership uses the OneToOne on ``user`` to enforce one-company-per-user; the
  admin surfaces a clear error if you try to add a second membership for a user.

Subscription workflow (payments arrive outside the system, e.g. bank transfer):

* Each company carries ``paid_until`` + ``grace_days``; when the grace window
  passes, every user of that company is blocked automatically by the tenant
  middleware. ``is_suspended`` is the manual kill switch.
* Recording a **Subscription payment** (inline on the company, or from its own
  changelist) extends ``paid_until`` by the months covered and lifts a manual
  suspension — so "client paid" is a single admin action.
* Payments are an immutable audit log: editing or deleting one never shrinks
  ``paid_until``.
"""
from django import forms
from django.contrib import admin, messages
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils.html import format_html

from financee.admin_site import financee_admin_site

from . import company_modules
from .features import (
    FEATURE_CATEGORIES,
    FEATURE_GROUPS,
    all_feature_keys,
    default_disabled_features,
    feature_on_by_default,
    switched_off_count,
    with_look,
    with_phone_app,
)
from .models import (
    SUBSCRIPTION_ACTIVE,
    SUBSCRIPTION_BLOCKED,
    SUBSCRIPTION_EXPIRING,
    SUBSCRIPTION_GRACE,
    SUBSCRIPTION_SUSPENDED,
    SUBSCRIPTION_UNRESTRICTED,
    BillingSettings,
    Company,
    Currency,
    Membership,
    SubscriptionEmailLog,
    SubscriptionPayment,
)
from .subscription_emails import send_manual_suspension_email, send_test_email


# state -> (label template, pill CSS class). Muted palette per admin UI notes.
SUBSCRIPTION_BADGES = {
    SUBSCRIPTION_UNRESTRICTED: ("Not enforced", "pill-user"),
    SUBSCRIPTION_ACTIVE: ("Active", "pill-active"),
    SUBSCRIPTION_EXPIRING: ("Expires {date}", "pill-warn"),
    SUBSCRIPTION_GRACE: ("Grace until {date}", "pill-grace"),
    SUBSCRIPTION_BLOCKED: ("Blocked — unpaid", "pill-inactive"),
    SUBSCRIPTION_SUSPENDED: ("Suspended", "pill-inactive"),
}


def subscription_badge_html(company):
    state = company.subscription_state()
    label, css = SUBSCRIPTION_BADGES[state]
    if "{date}" in label:
        date_value = company.paid_until if state == SUBSCRIPTION_EXPIRING else company.grace_until
        label = label.format(date=date_value.strftime("%d %b %Y"))
    return format_html('<span class="fin-pill {}">{}</span>', css, label)


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]
    verbose_name = "Member"
    verbose_name_plural = "Members"


class SubscriptionPaymentInline(admin.TabularInline):
    model = SubscriptionPayment
    extra = 0
    fields = ("date_received", "amount", "months_covered", "note", "paid_until_after", "created_by")
    readonly_fields = ("paid_until_after", "created_by")
    ordering = ("-date_received", "-id")
    verbose_name = "Subscription payment"
    verbose_name_plural = "Subscription payments (adding one extends Paid until and lifts a suspension)"

    def has_change_permission(self, request, obj=None):
        # Payments are an audit log; corrections go through Paid until directly.
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def _feature_field_name(key):
    """Form-field name for a feature key ('sales_reports.trend' -> 'feat__sales_reports__trend')."""
    return "feat__" + key.replace(".", "__")


def _feature_help_text(group, sub=None):
    """Says how a switch starts for a new company."""
    if sub is None:
        state = "On" if feature_on_by_default(group) else "Off"
        if FEATURE_GROUPS[group]["subs"]:
            return (
                f"Main switch — switching it off hides everything indented below. "
                f"{state} by default for new companies."
            )
        return f"{state} by default for new companies."
    key = f"{group}.{sub}"
    if not feature_on_by_default(key):
        return "Off by default."
    if not feature_on_by_default(group):
        return "Comes on with the main switch."
    return "On by default."


def _feature_form_fields():
    """One BooleanField per feature key, declared at class-creation time.

    The admin's ``modelform_factory`` validates fieldset entries against the
    form's *declared* fields, so these cannot be added in ``__init__``. The
    initial values are the new-company defaults; the change view replaces
    them with the company's stored switches. The data attributes let
    ``static/js/admin_company_features.js`` indent each sub-feature under its
    main switch.
    """
    fields = {}
    for group, spec in FEATURE_GROUPS.items():
        marker = "data-feature-master" if spec["subs"] else "data-feature-single"
        fields[_feature_field_name(group)] = forms.BooleanField(
            required=False,
            initial=feature_on_by_default(group),
            label=spec["label"],
            help_text=_feature_help_text(group),
            widget=forms.CheckboxInput(attrs={marker: group}),
        )
        for sub, sub_label in spec["subs"].items():
            key = f"{group}.{sub}"
            fields[_feature_field_name(key)] = forms.BooleanField(
                required=False,
                initial=feature_on_by_default(key),
                label=sub_label,
                help_text=_feature_help_text(group, sub),
                widget=forms.CheckboxInput(attrs={"data-feature-parent": group}),
            )
    return fields


LOOK_FIELD = "look__new"
LOOK_FIELDSET = "Dashboard and side panel"


def _look_form_fields():
    """The one tick for the company's look (``tenancy.features.CLASSIC_LOOK``).

    Not a feature switch: it hides nothing. It is kept in ``disabled_features``
    the other way round, so an existing company needs no change to keep the
    earlier look. On the add form it starts ticked: a new company has the new
    look.
    """
    return {
        LOOK_FIELD: forms.BooleanField(
            required=False,
            initial=True,
            label="New Dashboard and side panel",
            help_text=(
                "Ticked = this company has the new Dashboard (Overview and Insights) and "
                "the new side panel. A new company starts with it. A company that was "
                "here before keeps the earlier Dashboard and side panel until this is "
                "ticked, and goes back to them when it is unticked. Only the look "
                "changes: every figure, screen, permission and record stays as it is."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-single": "look_new"}),
        ),
    }


PHONE_APP_FIELD = "phone__app"
PHONE_APP_FIELDSET = "Phone app"


def _phone_app_form_fields():
    """The one tick for the phone app (``tenancy.features.PHONE_APP``).

    It starts unticked, for a new company as well. A company with the tick still
    needs the server's own switch and, person by person, the right to use the app.
    """
    return {
        PHONE_APP_FIELD: forms.BooleanField(
            required=False,
            initial=False,
            label="Phone app (Financee Go)",
            help_text=(
                "Ticked = people of this company may use the phone app at /mobile/, if "
                "they also have the permission “Can use the phone app”. Unticked = "
                "nobody of this company can. The website is the same either way. Off by "
                "default."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-single": "phone_app"}),
        ),
    }


MODULES_FIELDSET = ("Features — Invoice allocation, linked expenses, stock locations, automatic serials, "
                    "items by quantity")

# form field -> the setting it shows (a key of company_modules.MODULE_KEYS)
MODULE_FIELDS = {
    "module__invoice_allocations": "invoice_allocations",
    "module__landed_cost_attach": "landed_cost_attach",
    "module__landed_cost_bill_shipping": "landed_cost_bill_shipping",
    "module__landed_cost_shipping_account": "shipping_account",
    "module__landed_cost_paid_from": "paid_from",
    "module__landed_cost_paid_from_party": "paid_from_party",
    "module__stock_locations": "stock_locations",
    "module__stock_locations_starting": "starting_location",
    "module__auto_serials": "auto_serials",
    "module__auto_serial_items": "auto_serial_items",
}
MODULE_OF_SETTING = {
    key: module for module, keys in company_modules.MODULE_KEYS.items() for key in keys
}
FIELD_OF_SETTING = {key: name for name, key in MODULE_FIELDS.items()}
# Sent by the rendered company page only. Without it the module switches of a
# submission are left alone, so a partial post can never switch a module off.
MODULES_MARKER = "module__shown"


def _module_form_fields():
    """The optional modules that are kept in the company's own records.

    These are not part of ``disabled_features``: each module stores its own
    setting and its history in the company schema (``tenancy.company_modules``).
    The data attributes reuse the nesting of ``admin_company_features.js``.
    """
    landed, locations = "module_landed_cost", "module_stock_locations"
    return {
        "module__invoice_allocations": forms.BooleanField(
            required=False,
            label="Invoice allocation",
            help_text=(
                "Off by default. The first time it is switched on, that moment becomes "
                "its starting point: later invoices and bills can be allocated straight "
                "away, earlier ones only after a review."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-single": "module_invoice_allocations"}),
        ),
        "module__landed_cost_attach": forms.BooleanField(
            required=False,
            label="Linked expenses",
            help_text=(
                "Main switch — lets users attach a paid expense to a purchase bill or "
                "to serials. Off by default."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-master": landed}),
        ),
        "module__landed_cost_bill_shipping": forms.BooleanField(
            required=False,
            label="Shipping on purchase bills",
            help_text=(
                "Adds shipping per piece to the purchase bill. Needs Linked expenses, "
                "a default shipping account and a default “Paid from”."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-parent": landed}),
        ),
        "module__landed_cost_shipping_account": forms.CharField(
            required=False,
            max_length=200,
            label="Default shipping account",
            help_text="Name of an expense account of this company. Shipping entered on a bill posts to it.",
            widget=forms.TextInput(attrs={"data-feature-parent": landed}),
        ),
        "module__landed_cost_paid_from": forms.ChoiceField(
            required=False,
            choices=company_modules.PAID_FROM_CHOICES,
            label="Default “Paid from”",
            help_text="Who pays the shipping unless the user chooses otherwise on the bill.",
            widget=forms.Select(attrs={"data-feature-parent": landed}),
        ),
        "module__landed_cost_paid_from_party": forms.CharField(
            required=False,
            max_length=200,
            label="Named account",
            help_text="Name of the bank account or party, when “One named account” is chosen.",
            widget=forms.TextInput(attrs={"data-feature-parent": landed}),
        ),
        "module__stock_locations": forms.BooleanField(
            required=False,
            label="Stock locations",
            help_text=(
                "Main switch — records where each serial is and ships stock between this "
                "company's locations. Tracking only: it never posts. Off by default."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-master": locations}),
        ),
        "module__stock_locations_starting": forms.CharField(
            required=False,
            max_length=60,
            label="Starting location",
            help_text=(
                "Needed the first time: the location where this company's existing stock "
                "is, for example Main warehouse. It cannot be changed afterwards."
            ),
            widget=forms.TextInput(attrs={"data-feature-parent": locations}),
        ),
        "module__auto_serials": forms.BooleanField(
            required=False,
            label="Automatic serials",
            help_text=(
                "For a company that buys and sells by quantity: the system numbers each piece "
                "and sells the oldest first, and no serial is shown. Switched only while the "
                "company has no purchase, opening stock, sale, return or draft. Off by default."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-single": "module_auto_serials"}),
        ),
        "module__auto_serial_items": forms.BooleanField(
            required=False,
            label="Serial items and quantity items",
            help_text=(
                "For a company that keeps some items by serial number and others by quantity: "
                "each item says how its stock is kept, By serial number or By quantity. For an "
                "item kept by quantity the system numbers each piece and sells the oldest first, "
                "and those numbers are never shown. Switched only while the company has no "
                "purchase, opening stock, sale, return or draft. Not together with Automatic "
                "serials, Stock locations or Draft Invoices. Off by default."
            ),
            widget=forms.CheckboxInput(attrs={"data-feature-single": "module_auto_serial_items"}),
        ),
        "module__reason": forms.CharField(
            required=False,
            max_length=200,
            label="Reason for the change",
            help_text=(
                "Optional. Saved with your user name in the company's own history of "
                "these switches."
            ),
            widget=forms.TextInput(attrs={"data-feature-single": "module_reason"}),
        ),
        MODULES_MARKER: forms.BooleanField(required=False, initial=True, widget=forms.HiddenInput),
    }


class _CompanyAdminFormBase(forms.ModelForm):
    """
    Renders ``Company.disabled_features`` as on/off switches — one main switch
    per feature plus one per sub-feature — instead of raw JSON. Ticked = the
    company has it. A new company starts with the default plan
    (``tenancy.features.default_disabled_features``).

    The ``module__`` fields are different: they show settings kept in the
    company's own records. The form only works out what changed and asks the
    modules whether they would accept it; ``CompanyAdmin.save_model`` applies it.
    """

    class Meta:
        model = Company
        exclude = (
            "disabled_features",
            "provisioning_state",
            "provisioning_error_code",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "base_currency" in self.fields:
            currencies = Currency.objects.filter(is_active=True)
            if self.instance.pk and self.instance.base_currency_id:
                currencies = Currency.objects.filter(
                    Q(is_active=True) | Q(pk=self.instance.base_currency_id)
                )
            self.fields["base_currency"].queryset = currencies.order_by("code")
        if self.instance.pk:
            disabled = set(self.instance.disabled_features or [])
            for key in all_feature_keys():
                self.fields[_feature_field_name(key)].initial = key not in disabled
            self.fields[LOOK_FIELD].initial = self.instance.new_look
            self.fields[PHONE_APP_FIELD].initial = self.instance.phone_app
        self._load_modules()

    def _load_modules(self):
        """Show the stored module settings; lock what cannot be changed here."""
        state = company_modules.read_state(self.instance) if self.instance.pk else None
        if self.is_bound and self.add_prefix(MODULES_MARKER) not in self.data:
            state = None  # not the rendered company page: leave the modules as they are
        self.module_state = state
        for name, key in MODULE_FIELDS.items():
            field = self.fields[name]
            if state is None or MODULE_OF_SETTING[key] not in state["available"]:
                field.disabled = True
                continue
            value = state[key]
            field.initial = bool(value) if isinstance(field, forms.BooleanField) else (value or "")
        if state is None:
            self.fields["module__reason"].disabled = True
            self.fields[MODULES_MARKER].disabled = True
        elif state["starting_location"]:
            starting = self.fields["module__stock_locations_starting"]
            starting.disabled = True
            starting.help_text = "Set when stock locations were first switched on. It cannot be changed."

    def module_changes(self):
        """The module settings this submission changes, keyed for ``company_modules``."""
        state = self.module_state
        if not state:
            return {}
        values = self.cleaned_data
        changed = {MODULE_FIELDS[name] for name in self.changed_data if name in MODULE_FIELDS}
        changes = {key: values[name] for name, key in MODULE_FIELDS.items()
                   if key in changed and name in values}
        if {"paid_from", "paid_from_party"} & changes.keys():
            # Sent as a pair. A name counts only for one named account.
            kind = values.get("module__landed_cost_paid_from", "")
            name = values.get("module__landed_cost_paid_from_party", "")
            changes["paid_from"] = kind
            changes["paid_from_party"] = name if kind in ("", "party") else ""

        def same(key):  # as stored already, whatever the capitals or outer spaces
            return str(changes[key] or "").strip().casefold() == str(state[key] or "").strip().casefold()

        if "paid_from" in changes and same("paid_from") and same("paid_from_party"):
            del changes["paid_from"], changes["paid_from_party"]
        for key in ("shipping_account", "starting_location"):
            if key in changes and same(key):
                del changes[key]
        return changes

    def _drafts_ticked(self):
        """Whether Draft Invoices will be on once this form is saved."""
        return all(self.cleaned_data.get(_feature_field_name(key), False)
                   for key in ("draft_invoices", company_modules.DRAFTS_FEATURE))

    def _module_refusal(self, changes):
        """What the modules answer to these changes; everything is rolled back."""
        try:
            company_modules.apply_changes(
                self.instance, changes, "admin check", "admin check", dry_run=True,
                active=self.cleaned_data.get("is_active", self.instance.is_active),
                drafts=self._drafts_ticked(),
            )
        except company_modules.ModuleRefusal as refusal:
            return refusal
        return None

    def _refused_field(self, refusal, changes):
        """The field a refusal is shown under."""
        if refusal.setting:
            return FIELD_OF_SETTING[refusal.setting]
        if refusal.module == company_modules.INVOICE_ALLOCATIONS:
            return "module__invoice_allocations"
        if refusal.module == company_modules.AUTO_SERIALS:
            return "module__auto_serials"
        if refusal.module == company_modules.AUTO_SERIAL_ITEMS:
            return "module__auto_serial_items"
        if refusal.module == company_modules.STOCK_LOCATIONS:
            first_time = not self.module_state["starting_location"]
            return "module__stock_locations_starting" if first_time else "module__stock_locations"
        if refusal.module != company_modules.LANDED_COST:
            return None
        # Landed cost checks each default, then the switches together. Asking about
        # one default alone tells which of them the sentence is about.
        named = changes.get("paid_from") == "party"
        for keys, name in (
            (("shipping_account",), "module__landed_cost_shipping_account"),
            (("paid_from", "paid_from_party"),
             "module__landed_cost_paid_from_party" if named else "module__landed_cost_paid_from"),
        ):
            part = {key: changes[key] for key in keys if key in changes}
            alone = self._module_refusal(part) if part else None
            if alone is not None and alone.message == refusal.message:
                return name
        if changes.get("landed_cost_bill_shipping") or "landed_cost_attach" not in changes:
            return "module__landed_cost_bill_shipping"
        return "module__landed_cost_attach"

    def clean(self):
        cleaned = super().clean()
        # Ask each module itself, then roll the trial back: the rules stay in SQL.
        changes = self.module_changes()
        parts = company_modules.by_module(changes)
        refused = False
        for part in parts.values():
            refusal = self._module_refusal(part)
            if refusal is not None:
                refused = True
                self.add_error(self._refused_field(refusal, part), refusal.message)
        if len(parts) > 1 and not refused:
            # Each module accepts its own change; two of them may still not go together
            # (automatic serials and items kept by quantity, say). Ask for all of them at once.
            refusal = self._module_refusal(changes)
            if refusal is not None:
                self.add_error(self._refused_field(refusal, changes), refusal.message)
        # Draft Invoices is a feature switch, kept on the company row: it stays off
        # while automatic serials are on, as the modules that work on serials do.
        # (Switching automatic serials on is checked by apply_changes above.)
        state = self.module_state
        if (state and state["auto_serials"] and "auto_serials" not in changes and self._drafts_ticked()
                and not self.instance.feature_enabled(company_modules.DRAFTS_FEATURE)):
            self.add_error(_feature_field_name(company_modules.DRAFTS_FEATURE),
                           company_modules.piece_option_refusal("Draft Invoices"))
        # The same for a company that keeps some items by quantity.
        if (state and state["auto_serial_items"] and "auto_serial_items" not in changes and self._drafts_ticked()
                and not self.instance.feature_enabled(company_modules.DRAFTS_FEATURE)):
            self.add_error(_feature_field_name(company_modules.DRAFTS_FEATURE),
                           company_modules.quantity_items_refusal("Draft Invoices"))
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.disabled_features = with_phone_app(
            with_look(
                [
                    key
                    for key in all_feature_keys()
                    if not self.cleaned_data.get(_feature_field_name(key), False)
                ],
                bool(self.cleaned_data.get(LOOK_FIELD, False)),
            ),
            bool(self.cleaned_data.get(PHONE_APP_FIELD, False)),
        )
        if commit:
            obj.save()
        return obj


CompanyAdminForm = type(
    "CompanyAdminForm", (_CompanyAdminFormBase,),
    {**_feature_form_fields(), **_module_form_fields(), **_look_form_fields(), **_phone_app_form_fields()}
)


def _feature_fieldsets():
    """One collapsible admin fieldset per feature category, main switches
    followed by their sub-features."""
    sets = []
    for title, groups in FEATURE_CATEGORIES:
        fields = []
        for group in groups:
            fields.append(_feature_field_name(group))
            fields += [
                _feature_field_name(f"{group}.{sub}")
                for sub in FEATURE_GROUPS[group]["subs"]
            ]
        sets.append(
            (
                f"Features — {title}",
                {
                    "fields": fields,
                    "classes": ("collapse", "feature-switches"),
                    "description": (
                        "Ticked = this company has it. Unticked items disappear from "
                        "the company's sidebar and screens, and their pages and data "
                        "endpoints are blocked. A new company starts with the default "
                        "plan; switch extras on here now or at any time later."
                    ),
                },
            )
        )
    return tuple(sets)


def _look_fieldset():
    return (
        LOOK_FIELDSET,
        {
            "fields": (LOOK_FIELD,),
            "classes": ("feature-switches",),
            "description": (
                "Which Dashboard and side panel this company's users see. Every other "
                "screen is the same in both."
            ),
        },
    )


def _phone_app_fieldset():
    return (
        PHONE_APP_FIELDSET,
        {
            "fields": (PHONE_APP_FIELD,),
            "classes": ("feature-switches",),
            "description": "Whether this company's users may use the system from the phone app.",
        },
    )


def _module_fieldset():
    return (
        MODULES_FIELDSET,
        {
            "fields": tuple(MODULE_FIELDS) + ("module__reason", MODULES_MARKER),
            # Left open, unlike the long lists below: what a company has is read at a glance.
            "classes": ("feature-switches",),
            "description": (
                "Ticked = this company has it. These are kept in the company's own "
                "records, with a history of who changed each one and why. Switching one "
                "off hides it and keeps everything already recorded; switching it on "
                "again continues from there."
            ),
        },
    )


class CompanyAdmin(admin.ModelAdmin):
    form = CompanyAdminForm
    list_display = (
        "name",
        "base_currency",
        "tax_environment",
        "provisioning_state",
        "schema_name",
        "is_active",
        "subscription_badge",
        "paid_until",
        "features_off",
        "new_look",
        "phone_app",
        "member_count",
        "created_at",
    )
    list_filter = (
        "base_currency", "tax_environment",
        "is_active", "is_suspended",
    )
    search_fields = ("name", "schema_name")
    readonly_fields = ("schema_name", "created_at", "subscription_badge")
    inlines = [SubscriptionPaymentInline, MembershipInline]
    actions = [
        "suspend_companies",
        "unsuspend_companies",
        "apply_default_features",
        "enable_all_features",
    ]

    class Media:
        js = ("js/admin_company_features.js",)

    fieldsets = (
        (
            "Company setup",
            {
                "fields": (
                    "name", "base_currency",
                    "tax_environment", "schema_name", "is_active", "created_at",
                    "provisioning_state", "provisioning_error_code",
                ),
                "description": (
                    "All companies use serial-number based inventory. Base "
                    "currency and tax environment can be corrected only before the "
                    "company has financial activity."
                ),
            },
        ),
        (
            "Subscription",
            {
                "fields": ("subscription_badge", "contact_email", "paid_until", "grace_days", "warn_days_before", "is_suspended"),
                "description": (
                    "Users of this company are blocked automatically once "
                    "<b>Paid until</b> + <b>Grace days</b> passes, or immediately when "
                    "<b>Suspended</b> is ticked. Leave <b>Paid until</b> empty to disable "
                    "subscription enforcement. Record a payment below to extend access. "
                    "Expiry/suspension emails go to <b>Contact email</b> (sender account "
                    "and contact details live in Billing &amp; email settings)."
                ),
            },
        ),
    ) + (_look_fieldset(), _phone_app_fieldset(), _module_fieldset()) + _feature_fieldsets()

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if not company_modules.has_records(obj):
            # No records yet (a new company, or one still being set up): nothing to switch.
            return tuple(entry for entry in fieldsets if entry[0] != MODULES_FIELDSET)
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        fields.extend(("provisioning_state", "provisioning_error_code"))
        if obj is not None:
            if obj.has_financial_activity():
                fields.extend(("base_currency", "tax_environment"))
        return tuple(fields)

    @admin.display(description="Subscription")
    def subscription_badge(self, obj):
        return subscription_badge_html(obj)

    @admin.display(description="Features off")
    def features_off(self, obj):
        count = switched_off_count(obj.disabled_features)
        return str(count) if count else "—"

    @admin.display(boolean=True, description="New look")
    def new_look(self, obj):
        return obj.new_look

    @admin.display(boolean=True, description="Phone app")
    def phone_app(self, obj):
        return obj.phone_app

    @staticmethod
    def _set_features(queryset, disabled):
        """Give each selected company these switches. Each keeps its look and its phone app."""
        updated = 0
        for company in queryset:
            # An update, not a save: nothing else about the company is rewritten.
            updated += Company.objects.filter(pk=company.pk).update(
                disabled_features=with_phone_app(with_look(disabled, company.new_look), company.phone_app)
            )
        return updated

    @admin.display(description="Members")
    def member_count(self, obj):
        return obj.memberships.count()

    @admin.action(description="Suspend selected companies (block access now)")
    def suspend_companies(self, request, queryset):
        newly_suspended = list(queryset.filter(is_suspended=False))
        updated = queryset.update(is_suspended=True)
        self.message_user(request, f"{updated} company(ies) suspended — their users are blocked immediately.")
        for company in newly_suspended:
            company.is_suspended = True
            self._notify_manual_suspension(request, company)

    @admin.action(description="Lift suspension for selected companies")
    def unsuspend_companies(self, request, queryset):
        updated = queryset.update(is_suspended=False)
        self.message_user(
            request,
            f"Suspension lifted for {updated} company(ies). Companies past their "
            "paid-until grace window remain blocked until a payment is recorded.",
        )

    @admin.action(description="Apply the default feature set to selected companies")
    def apply_default_features(self, request, queryset):
        updated = self._set_features(queryset, default_disabled_features())
        self.message_user(
            request,
            f"Default feature set applied to {updated} company(ies). Everything "
            "outside the default plan is now off until you switch it on. Each "
            "company keeps the Dashboard and side panel it has, and its phone app.",
        )

    @admin.action(description="Enable every feature for selected companies")
    def enable_all_features(self, request, queryset):
        updated = self._set_features(queryset, [])
        self.message_user(request, f"Every feature is now on for {updated} company(ies).")

    def save_model(self, request, obj, form, change):
        was_suspended = False
        if change:
            was_suspended = Company.objects.filter(pk=obj.pk, is_suspended=True).exists()
        super().save_model(request, obj, form, change)
        if change and obj.is_suspended and not was_suspended:
            self._notify_manual_suspension(request, obj)
        if change:
            self._save_modules(request, obj, form)

    def _save_modules(self, request, company, form):
        """Apply the module switches the form found changed, under the admin's own name."""
        changes = form.module_changes()
        if not changes:
            return
        reason = form.cleaned_data.get("module__reason") or company_modules.DEFAULT_REASON
        try:
            company_modules.apply_changes(company, changes, request.user.get_username(), reason)
        except company_modules.ModuleRefusal as refusal:
            # The form's trial run accepted it, so the company's records changed in between.
            self.message_user(
                request,
                f"The module switches of {company.name} were not changed: {refusal.message}",
                level=messages.ERROR,
            )
            return
        for line in company_modules.describe(changes):
            self.message_user(request, f"{company.name}: {line}")

    def _notify_manual_suspension(self, request, company):
        ok, detail = send_manual_suspension_email(company)
        if ok:
            self.message_user(
                request, f"Suspension email sent to {company.contact_email} ({company.name})."
            )
        else:
            self.message_user(
                request,
                f"No suspension email for {company.name}: {detail}.",
                level=messages.WARNING,
            )

    def save_formset(self, request, form, formset, change):
        # Stamp who recorded each new subscription payment.
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()
        for instance in instances:
            if isinstance(instance, SubscriptionPayment) and instance.pk is None:
                instance.created_by = request.user
            instance.save()
        formset.save_m2m()


class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "company", "created_at")
    list_filter = ("company",)
    search_fields = ("user__username", "user__email", "company__name")
    autocomplete_fields = ["user", "company"]


class SubscriptionPaymentAdmin(admin.ModelAdmin):
    list_display = (
        "company",
        "amount",
        "date_received",
        "months_covered",
        "paid_until_after",
        "note",
        "created_by",
        "created_at",
    )
    list_filter = ("company",)
    date_hierarchy = "date_received"
    search_fields = ("company__name", "note")
    autocomplete_fields = ["company"]
    readonly_fields = ("paid_until_after", "created_by", "created_at")

    def get_readonly_fields(self, request, obj=None):
        # Immutable once recorded: it already extended the company's paid_until.
        if obj is not None:
            return [f.name for f in self.model._meta.fields if f.name != "id"]
        return self.readonly_fields

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class BillingSettingsForm(forms.ModelForm):
    class Meta:
        model = BillingSettings
        fields = "__all__"
        widgets = {
            "app_password": forms.PasswordInput(render_value=True),
        }


class BillingSettingsAdmin(admin.ModelAdmin):
    """Singleton: the changelist jumps straight to the one settings form."""

    form = BillingSettingsForm
    readonly_fields = ("updated_at",)

    def get_fieldsets(self, request, obj=None):
        try:
            test_url = reverse("admin:tenancy_billingsettings_test_email")
            test_link = (
                f' <a class="button" href="{test_url}">Send a test email to the sender address</a>'
            )
        except Exception:
            test_link = ""
        return (
            (
                "Sender account (SMTP)",
                {
                    "fields": ("sender_name", "sender_email", "app_password", "smtp_host", "smtp_port", "use_tls", "emails_enabled"),
                    "description": (
                        "Subscription emails are sent from this account. For Gmail, create an "
                        "<b>app password</b> (Google Account &rarr; Security &rarr; 2-Step Verification "
                        "&rarr; App passwords) and paste it here. <b>Save first</b>, then verify with:"
                        + test_link
                    ),
                },
            ),
            (
                "Contact details shown in emails",
                {
                    "fields": ("whatsapp_number", "contact_phone", "contact_note", "updated_at"),
                    "description": (
                        "These appear in every expiry/suspension email so clients can reach "
                        "you easily to arrange payment."
                    ),
                },
            ),
        )

    def has_add_permission(self, request):
        return False  # the row is auto-created; there is only ever one

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        settings_row = BillingSettings.get_solo()
        return redirect(
            reverse("admin:tenancy_billingsettings_change", args=[settings_row.pk])
        )

    def get_urls(self):
        custom = [
            path(
                "send-test-email/",
                self.admin_site.admin_view(self.send_test_email_view),
                name="tenancy_billingsettings_test_email",
            ),
        ]
        return custom + super().get_urls()

    def send_test_email_view(self, request):
        settings_row = BillingSettings.get_solo()
        if not settings_row.sender_email:
            self.message_user(request, "Set and save a sender email first.", level=messages.WARNING)
        else:
            ok, detail = send_test_email(settings_row.sender_email)
            if ok:
                self.message_user(
                    request,
                    f"Test email sent to {settings_row.sender_email} — check the inbox.",
                )
            else:
                self.message_user(request, f"Test email failed: {detail}", level=messages.ERROR)
        return redirect(
            reverse("admin:tenancy_billingsettings_change", args=[settings_row.pk])
        )


class SubscriptionEmailLogAdmin(admin.ModelAdmin):
    """Read-only audit trail of every subscription email."""

    list_display = ("created_at", "company", "kind", "to_email", "paid_until", "status", "short_error")
    list_filter = ("kind", "status", "company")
    search_fields = ("to_email", "company__name", "error")
    date_hierarchy = "created_at"

    @admin.display(description="Error")
    def short_error(self, obj):
        return (obj.error[:80] + "…") if len(obj.error) > 80 else (obj.error or "—")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # Sent rows are the dedup guard for their billing cycle; deleting one
        # would allow a duplicate email for that cycle.
        return False


class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "symbol", "minor_units", "is_active")
    list_filter = ("is_active", "minor_units")
    search_fields = ("code", "name")
    ordering = ("code",)

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj is not None else ()

    def has_delete_permission(self, request, obj=None):
        return False


financee_admin_site.register(Company, CompanyAdmin)
financee_admin_site.register(Currency, CurrencyAdmin)
financee_admin_site.register(Membership, MembershipAdmin)
financee_admin_site.register(SubscriptionPayment, SubscriptionPaymentAdmin)
financee_admin_site.register(BillingSettings, BillingSettingsAdmin)
financee_admin_site.register(SubscriptionEmailLog, SubscriptionEmailLogAdmin)
