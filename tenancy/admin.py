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
* Recording a **Subscription payment** (**Record payment** on the company's page
  and on Home, or from the list of payments) extends ``paid_until`` by the months
  covered and lifts a manual suspension — so "client paid" is a single admin
  action.
* Payments are an immutable audit log: editing or deleting one never shrinks
  ``paid_until``.

The company's page is one form in tabs (``templates/admin/tenancy/company/``): a
fieldset says with a ``tab-…`` class where it is shown, and with an ``opt-…``
class in which group of options. Every field stays in the one form, so a save
sends the whole company as before.
"""
import datetime
from uuid import uuid4

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from financee import admin_panel
from financee.admin_rights import shown_rights
from financee.admin_site import financee_admin_site
from financee.save_once import save_once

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
    BillingSettings,
    Company,
    Currency,
    Membership,
    SubscriptionEmailLog,
    SubscriptionPayment,
)
from .subscription_emails import send_manual_suspension_email, send_test_email


def subscription_badge_html(company):
    state, words, _ = admin_panel.subscription_words(company)
    return format_html('<span class="ap-pill {}">{}</span>', admin_panel.PILLS[state], words)


class MembershipInline(admin.TabularInline):
    model = Membership
    template = "admin/panel/members.html"
    extra = 0
    autocomplete_fields = ["user"]
    verbose_name = "person with a sign-in"
    verbose_name_plural = "People"

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user").order_by("user__username").annotate(
            rights=models.Count("user__user_permissions", filter=shown_rights("user__user_permissions__")))


class DayInput(forms.DateInput):
    """The browser's own calendar."""

    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%Y-%m-%d")


class RecordPaymentForm(admin_panel.PlainLabels, forms.ModelForm):
    """A payment the company made. What it does to the company is ``SubscriptionPayment.save()``'s to say."""

    amount = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2, label="Amount received")
    months_covered = forms.IntegerField(min_value=1, max_value=60, initial=1, label="Months it pays for")

    class Meta:
        model = SubscriptionPayment
        fields = ("amount", "months_covered", "date_received", "note")
        labels = {"date_received": "Date received", "note": "Note"}
        widgets = {"date_received": DayInput(),
                   "note": forms.TextInput(attrs={"placeholder": "For example: bank transfer"})}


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
                "On: the new Dashboard (Overview and Insights) and the new side panel. Off: "
                "the earlier ones. Only the look changes; every figure, screen, permission "
                "and record stays as it is. A new company starts with it on."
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
                "People of this company may use the app at /mobile/ if they also have the "
                "permission “Can use the phone app”. The website is the same either way. Off "
                "by default."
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


COMPANY_WORDS = {  # field -> its name and help on the page
    "name": ("Company name", ""),
    "base_currency": ("Currency", "Every amount of the company is in this currency."),
    "tax_environment": ("Tax", "Whether the company works with sales tax."),
    "is_active": ("Company is active", "Switched off, nobody can work in it. To stop a company that has not paid, "
                                       "suspend it instead."),
    "paid_until": ("Paid until", "The last day that is paid for. Leave it empty and the company is never blocked."),
    "grace_days": ("Grace days", "How many more days it can work after that date."),
    "warn_days_before": ("Reminder days", "How many days before the date its people start to see a reminder."),
    "is_suspended": ("Suspended", "Stops everybody in the company now, whatever the date says. A payment lifts it."),
    "contact_email": ("Contact email", "Where emails about the subscription go. Leave it empty to send none."),
}


class _CompanyAdminFormBase(admin_panel.PlainLabels, forms.ModelForm):
    """
    Renders ``Company.disabled_features`` as on/off switches — one main switch
    per feature plus one per sub-feature — instead of raw JSON. Ticked = the
    company has it. A new company starts with the default plan
    (``tenancy.features.default_disabled_features``).

    The ``module__`` fields are different: they show settings kept in the
    company's own records. The form only works out what changed and asks the
    modules whether they would accept it; ``CompanyAdmin.save_model`` applies it.
    """

    WORDS = COMPANY_WORDS

    class Meta:
        model = Company
        exclude = (
            "disabled_features",
            "provisioning_state",
            "provisioning_error_code",
        )
        widgets = {"paid_until": DayInput()}
        # For the currency and the tax, which are only shown once the company has entries.
        labels = {name: words[0] for name, words in COMPANY_WORDS.items()}
        help_texts = {name: words[1] for name, words in COMPANY_WORDS.items()}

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
                    "classes": ("tab-options", "feature-switches"),
                    "description": (
                        "What is switched off disappears from the company's side panel and "
                        "screens, and its pages are closed. Nothing already recorded is lost."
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
            "classes": ("tab-options", "opt-main", "feature-switches"),
        },
    )


def _phone_app_fieldset():
    return (
        PHONE_APP_FIELDSET,
        {
            "fields": (PHONE_APP_FIELD,),
            "classes": ("tab-options", "opt-main", "feature-switches"),
        },
    )


def _module_fieldset():
    return (
        MODULES_FIELDSET,
        {
            "fields": tuple(MODULE_FIELDS) + ("module__reason", MODULES_MARKER),
            "classes": ("tab-options", "opt-main", "feature-switches"),
            "description": (
                "Kept in the company's own records, with a history of who changed each one "
                "and why. Switching one off hides it and keeps everything already recorded; "
                "switching it on again continues from there."
            ),
        },
    )


class SubscriptionFilter(admin.SimpleListFilter):
    """The chips above the list. Which state a company is in is ``subscription_state()``'s answer."""

    title = "subscription"
    parameter_name = "state"
    template = "admin/panel/chips.html"
    CHOICES = (
        ("active", "Active", ("active",)),
        ("ending", "Ending soon", ("expiring",)),
        ("grace", "In grace days", ("grace",)),
        ("blocked", "Blocked", ("blocked", "suspended")),
        ("open", "No end date", ("unrestricted",)),
        ("off", "Switched off", ("off",)),
    )

    def __init__(self, *args, **kwargs):
        self.states = {company.pk: admin_panel.subscription_words(company)[0] for company in Company.objects.all()}
        super().__init__(*args, **kwargs)

    def _having(self, key):
        states = {name: states for name, _, states in self.CHOICES}.get(key, ())
        return [pk for pk, state in self.states.items() if state in states]

    def lookups(self, request, model_admin):
        return [(key, label) for key, label, _ in self.CHOICES if self._having(key) or key == self.value()]

    def queryset(self, request, queryset):
        return queryset.filter(pk__in=self._having(self.value())) if self.value() else queryset

    def choices(self, changelist):
        for choice, key in zip(super().choices(changelist), [None, *(key for key, _ in self.lookup_choices)]):
            yield {**choice, "count": len(self._having(key)) if key else len(self.states)}


STOCK_KINDS = {company_modules.AUTO_SERIALS: "Automatic serials",
               company_modules.AUTO_SERIAL_ITEMS: "Serial and quantity items"}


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
    list_filter = (SubscriptionFilter, "base_currency", "tax_environment")
    search_fields = ("name", "schema_name")
    readonly_fields = ("schema_name", "created_at")
    inlines = [MembershipInline]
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
            "Company",
            {
                "fields": ("name", "base_currency", "tax_environment", "is_active"),
                "classes": ("tab-overview",),
                "description": (
                    "The currency and the tax setting can be corrected only until the "
                    "company has its first entry."
                ),
            },
        ),
        (
            "More details",
            {
                "fields": ("created_at", "schema_name", "provisioning_state", "provisioning_error_code"),
                "classes": ("tab-overview", "more"),
            },
        ),
        (
            "Rules",
            {
                "fields": ("paid_until", "grace_days", "warn_days_before", "is_suspended", "contact_email"),
                "classes": ("tab-subscription",),
                "description": (
                    "After the paid-until date and the grace days the company is blocked by "
                    "itself. With no paid-until date it is never blocked. A payment moves the "
                    "date for you."
                ),
            },
        ),
    ) + (_look_fieldset(), _phone_app_fieldset(), _module_fieldset()) + _feature_fieldsets()

    def get_list_filter(self, request):
        # Only the currencies in use: the whole catalogue made the filter longer than the list.
        return tuple(("base_currency", admin.RelatedOnlyFieldListFilter) if name == "base_currency" else name
                     for name in super().get_list_filter(request))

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

    def _note(self, request, company, words):
        """One line in the company's history, for what is done without its form."""
        if request.user.pk:
            self.log_change(request, company, words)

    @admin.action(description="Suspend selected companies (block access now)")
    def suspend_companies(self, request, queryset):
        newly_suspended = list(queryset.filter(is_suspended=False))
        updated = queryset.update(is_suspended=True)
        self.message_user(request, f"{updated} company(ies) suspended — their users are blocked immediately.")
        for company in newly_suspended:
            company.is_suspended = True
            self._note(request, company, "Suspended.")
            self._notify_manual_suspension(request, company)

    @admin.action(description="Lift suspension for selected companies")
    def unsuspend_companies(self, request, queryset):
        lifted = list(queryset.filter(is_suspended=True))
        updated = queryset.update(is_suspended=False)
        for company in lifted:
            company.is_suspended = False
            self._note(request, company, "Suspension lifted.")
        self.message_user(
            request,
            f"Suspension lifted for {updated} company(ies). Companies past their "
            "paid-until grace window remain blocked until a payment is recorded.",
        )

    @admin.action(description="Apply the default feature set to selected companies")
    def apply_default_features(self, request, queryset):
        updated = self._set_features(queryset, default_disabled_features())
        for company in queryset:
            self._note(request, company, "Default feature set applied.")
        self.message_user(
            request,
            f"Default feature set applied to {updated} company(ies). Everything "
            "outside the default plan is now off until you switch it on. Each "
            "company keeps the Dashboard and side panel it has, and its phone app.",
        )

    @admin.action(description="Enable every feature for selected companies")
    def enable_all_features(self, request, queryset):
        updated = self._set_features(queryset, [])
        for company in queryset:
            self._note(request, company, "Every feature switched on.")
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

    def construct_change_message(self, request, form, formsets, add=False):
        """What History says: which switches were turned on and off, by name."""
        if add:
            return super().construct_change_message(request, form, formsets, add)
        said = admin_panel.changed_words(form, [name for name in form.changed_data if name != MODULES_MARKER])
        for formset in formsets or ():
            said += [f"{member.user} added." for member in formset.new_objects]
            said += [f"{member.user} removed." for member in formset.deleted_objects]
        return " ".join(said) or super().construct_change_message(request, form, formsets, add)

    # ── The pages ──
    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("<int:company_id>/record-payment/", view(self.record_payment_view),
                 name="tenancy_company_record_payment"),
            path("<int:company_id>/payment-preview/", view(self.payment_preview_view),
                 name="tenancy_company_payment_preview"),
            path("<int:company_id>/suspend/", view(self.suspend_view), name="tenancy_company_suspend"),
            *super().get_urls(),
        ]

    def _company(self, request, company_id):
        company = get_object_or_404(Company, pk=company_id)
        if not self.has_change_permission(request, company):
            raise PermissionDenied
        return company

    def _head(self, company):
        """The company's name, badge and sentence, at the top of each of its pages."""
        state, words, sentence = admin_panel.subscription_words(company)
        return {"company": company, "initials": admin_panel.initials(company.name), "state": state,
                "badge": words, "pill": admin_panel.PILLS[state], "sentence": sentence}

    @staticmethod
    def _page_of(company, tab="subscription"):
        return f"{reverse('admin:tenancy_company_change', args=[company.pk])}#{tab}"

    def record_payment_view(self, request, company_id):
        return save_once(self._record_payment)(request, company_id)

    def _record_payment(self, request, company_id):
        """One payment, saved once however often the button is pressed."""
        company = self._company(request, company_id)
        form = RecordPaymentForm(request.POST or None, instance=SubscriptionPayment(company=company))
        if request.method == "POST" and form.is_valid():
            with transaction.atomic():
                payment = form.save(commit=False)
                payment.created_by = request.user
                payment.save()
                until = f"{payment.paid_until_after:%d %b %Y}"
                self._note(request, company, f"Payment of {payment.amount:,.2f} recorded for "
                                             f"{admin_panel.months(payment.months_covered)}. Paid until {until}.")
            company.refresh_from_db()
            still = " It is still blocked, because that date has passed." if company.subscription_blocked else ""
            self.message_user(request, f"Payment saved. {company.name} is paid until {until}.{still}", messages.SUCCESS)
            return redirect(self._page_of(company))
        return TemplateResponse(request, "admin/tenancy/company/record_payment.html", {
            **self.admin_site.each_context(request), **self._head(company), "title": "Record a payment",
            "payment_form": form, "save_key": uuid4().hex, "opts": self.opts})

    def payment_preview_view(self, request, company_id):
        """What a payment would do, before it is recorded. Reads only."""
        company = self._company(request, company_id)
        try:
            months = int(request.GET.get("months", ""))
            received = datetime.date.fromisoformat(request.GET.get("date", ""))
            if not 1 <= months <= 60:
                raise ValueError
            until = company.paid_until_after(received, months)
        except (ValueError, OverflowError):
            return JsonResponse({"until": ""})
        today = timezone.localdate()
        works = company.is_active and today <= until + datetime.timedelta(days=company.grace_days)
        if not works:
            note = ("The company is switched off, so nobody can work in it." if not company.is_active
                    else "That date has passed, so the company stays blocked.")
        elif company.is_suspended:
            note = "This also lifts the suspension, so the company can work again straight away."
        elif company.subscription_blocked:
            note = "The company can work again straight away."
        else:
            note = "The company goes on working."
        return JsonResponse({"until": f"{until.day} {until:%B %Y}", "works": works, "note": note})

    def suspend_view(self, request, company_id):
        """Suspends a company or lifts the suspension, after asking."""
        company = self._company(request, company_id)
        if request.method != "POST":
            return TemplateResponse(request, "admin/tenancy/company/suspend.html", {
                **self.admin_site.each_context(request), **self._head(company), "opts": self.opts,
                "title": "Lift the suspension" if company.is_suspended else "Suspend this company"})
        lift = request.POST.get("do") == "lift"
        action = self.unsuspend_companies if lift else self.suspend_companies
        action(request, Company.objects.filter(pk=company.pk))
        return redirect(self._page_of(company, "overview"))

    def add_view(self, request, form_url="", extra_context=None):
        return super().add_view(request, form_url, {"title": "New company", **(extra_context or {})})

    def change_view(self, request, object_id, form_url="", extra_context=None):
        company, more = self.get_object(request, object_id), {}
        if company is not None:
            keys = all_feature_keys()
            more = {
                **self._head(company), "title": company.name, "people": company.memberships.count(),
                "kind": STOCK_KINDS.get(company_modules.stock_kinds([company]).get(company.pk), "Serial numbers"),
                "features_on": sum(company.feature_enabled(key) for key in keys), "features": len(keys),
                "payments": company.subscription_payments.select_related("created_by"),
                "changes": admin_panel.changes(limit=30, content_type__app_label="tenancy",
                                               content_type__model="company", object_id=str(company.pk)),
                "payment_form": RecordPaymentForm(instance=SubscriptionPayment(company=company), auto_id="pay_%s"),
                "save_key": uuid4().hex,
            }
        return super().change_view(request, object_id, form_url, {**more, **(extra_context or {})})

    def response_add(self, request, obj, post_url_continue=None):
        # On to the new company's own page, where its people and its first payment are added.
        if "_addanother" not in request.POST and "_popup" not in request.POST:
            request.POST = request.POST.copy()
            request.POST["_continue"] = 1
        return super().response_add(request, obj, post_url_continue)

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, {"title": "Companies", **(extra_context or {})})
        listing = getattr(response, "context_data", None) and response.context_data.get("cl")
        if listing:
            companies = list(listing.result_list)
            people, kinds = admin_panel.people_in(companies), company_modules.stock_kinds(companies)
            keys = all_feature_keys()
            response.context_data["rows"] = [{
                **self._head(company), "people": people.get(company.pk, 0),
                "kind": STOCK_KINDS.get(kinds.get(company.pk), "Serial numbers"),
                "features_on": sum(company.feature_enabled(key) for key in keys), "features": len(keys),
            } for company in companies]
        return response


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
    list_select_related = ("company", "created_by")
    date_hierarchy = "date_received"
    search_fields = ("company__name", "note")
    autocomplete_fields = ["company"]
    readonly_fields = ("paid_until_after", "created_by", "created_at")

    formfield_overrides = {models.DateField: {"widget": DayInput}}

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("company", "amount", "months_covered", "date_received", "note")
        return super().get_fields(request, obj)

    def get_readonly_fields(self, request, obj=None):
        # Immutable once recorded: it already extended the company's paid_until.
        if obj is not None:
            return [f.name for f in self.model._meta.fields if f.name != "id"]
        return ()

    def add_view(self, request, form_url="", extra_context=None):
        return super().add_view(request, form_url, {"page_name": "Record a payment", **(extra_context or {})})

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class BillingSettingsForm(admin_panel.PlainLabels, forms.ModelForm):
    WORDS = {
        "sender_name": ("Sender name", "The name people see on the email."),
        "sender_email": ("Sender email", "The account the emails are sent from."),
        "app_password": ("App password", "The app password of that account, not its normal password."),
        "smtp_host": ("Mail server", "For Gmail: smtp.gmail.com"),
        "smtp_port": ("Port", "For Gmail: 587"),
        "use_tls": ("Secure connection (TLS)", ""),
        "emails_enabled": ("Send subscription emails", "Switched off, no email about a subscription is sent to any company."),
        "whatsapp_number": ("WhatsApp number", "The number companies message about a payment, for example +92 300 1234567."),
        "contact_phone": ("Phone", ""),
        "contact_note": ("Extra line", "Optional, for example office hours or a bank account."),
    }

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
                f' <a href="{test_url}">Send a test email to the sender address</a>'
            )
        except Exception:
            test_link = ""
        return (
            (
                "The account emails are sent from",
                {
                    "fields": ("sender_name", "sender_email", "app_password", "smtp_host", "smtp_port", "use_tls", "emails_enabled"),
                    "description": (
                        "For Gmail, create an <b>app password</b> (Google Account &rarr; Security &rarr; "
                        "2-Step Verification &rarr; App passwords) and paste it here. <b>Save first</b>, "
                        "then try it:" + test_link
                    ),
                },
            ),
            (
                "How companies can reach you",
                {
                    "fields": ("whatsapp_number", "contact_phone", "contact_note", "updated_at"),
                    "description": (
                        "This is shown in every email about a subscription that ends or is "
                        "suspended."
                    ),
                },
            ),
        )

    def change_view(self, request, object_id, form_url="", extra_context=None):
        return super().change_view(request, object_id, form_url, {"page_name": "Email settings", **(extra_context or {})})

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

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {
            "page_name": "Sent emails", "about": "Every email about a subscription. Nothing here can be changed.",
            **(extra_context or {})})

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

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {"add_words": "Add currency", **(extra_context or {})})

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
