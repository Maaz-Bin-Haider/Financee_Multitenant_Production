"""Spotlight capabilities mirror the target screen, never a broader search grant."""
from dataclasses import dataclass
from django.conf import settings
from django.utils.translation import gettext_lazy, gettext_noop
from tenancy.features import feature_for_path
from auto_serials.state import auto_serials_enabled, feature_hidden
from auto_serial_items.state import feature_hidden as quantity_feature_hidden


@dataclass(frozen=True)
class Target:
    label: str
    path: str
    perms: tuple = ()
    feature: str = ''
    report: str = ''
    words: str = ''

    def __post_init__(self):
        object.__setattr__(self, 'label', gettext_lazy(self.label))

    def allowed(self, request):
        company = getattr(request, 'tenant_company', None)
        feature = self.feature or feature_for_path(self.path)
        if not company or (feature and not company.feature_enabled(feature)):
            return False
        # A report that lists serial numbers is hidden while automatic serials are on.
        if feature and feature_hidden(request, feature):
            return False
        # Draft Invoices are not offered while some items are kept by quantity.
        if feature and quantity_feature_hidden(request, feature):
            return False
        if any(perm.startswith('create_') for perm in self.perms) and request.user.groups.filter(name='view_only_users').exists():
            return False
        if self.path.startswith('/draft/'):
            if not settings.DRAFT_SALES_ENABLED or request.user.groups.filter(name='view_only_users').exists():
                return False
        if self.path.startswith('/activity/') and not settings.TEAM_ACTIVITY_ENABLED:
            return False
        if self.path.startswith('/report-email/') and not settings.REPORT_EMAIL_ENABLED:
            return False
        return all(request.user.has_perm('auth.' + perm) for perm in self.perms)


DOCUMENTS = {
    'sale': Target(gettext_noop('Sale'), '/sale/sales/', ('view_sale',)),
    'purchase': Target(gettext_noop('Purchase'), '/purchase/purchasing/', ('view_purchase',)),
    'payment': Target(gettext_noop('Payment'), '/payments/payment/', ('view_payment',)),
    'receipt': Target(gettext_noop('Receipt'), '/receipts/receipt/', ('view_receipt',)),
    'contra': Target(gettext_noop('Contra Entry'), '/contra/contra/', ('view_contra_entry',)),
    'sale_return': Target(gettext_noop('Sale Return'), '/saleReturn/create-sale-return/', ('view_sale_return',)),
    'purchase_return': Target(gettext_noop('Purchase Return'), '/purchaseReturn/create-purchase-return/', ('view_purchase_return',)),
    'draft': Target(gettext_noop('Draft Invoice'), '/draft/', ('view_draft_invoice',)),
    'draft_return': Target(gettext_noop('Confirmed Draft Return'), '/draft/return/screen/', ('view_draft_return',)),
    'opening_stock': Target(gettext_noop('Opening Stock'), '/opening-stock/', ('view_opening_stock',)),
}
MASTERS = {
    'party': Target(gettext_noop('Parties'), '/parties/parties-dash/', ('view_party',)),
    'item': Target(gettext_noop('Items'), '/items/items-dash/', ('view_item',)),
}
PAGES = {
    'settings': Target(gettext_noop('Settings'), '/settings/', words='theme language preferences'),
    'home': Target(gettext_noop('Dashboard'), '/home/', words='home overview'),
    **DOCUMENTS, **MASTERS,
    'add_party': Target(gettext_noop('Add Party'), '/parties/add-new-party/', ('view_party', 'create_party'), words='new customer vendor'),
    'add_item': Target(gettext_noop('Add Item'), '/items/add-new-item/', ('view_item', 'create_item'), words='new product'),
    'confirm': Target(gettext_noop('Confirm Draft'), '/draft/convert/screen/', ('confirm_draft_invoice',)),
    'pending': Target(gettext_noop('Pending Drafts'), '/draft/pending/screen/', ('view_pending_drafts_report',)),
    'opening_cash': Target(gettext_noop('Opening Cash'), '/set-opening/', ('can_set_or_update_opening',)),
    'owner_equity': Target(gettext_noop('Owner Equity'), '/owner-equity/', ('can_manage_owner_equity',)),
    'month_close': Target(gettext_noop('Month-End Close'), '/month-close/', ('can_close_period',)),
    'daily_closing': Target(gettext_noop('Daily Closing'), '/daily-closing/', ('view_daily_closing',),
                            words='day end close cash count drawer today'),
    'team_activity': Target(gettext_noop('Team Activity'),'/activity/',('view_team_activity',),feature='team_activity',words='team contributions work history'),
    'email': Target(gettext_noop('Report Email'), '/report-email/', ('send_reports', 'can_view_sale_wise_profit'),
                    feature='report_email', words='mail schedule recipients'),
}
# Actual report paths, target permissions, and the existing form selector key.
for key, label, route, perm, tab, group in (
    ('ledger', gettext_noop('Party Ledger'), 'detailed-ledger', 'view_detailed_ledger', 'ledger', 'accounts'),
    ('ledger2', gettext_noop('Detailed Ledger'), 'detailed-ledger2', 'view_detailed_ledger', 'ledger2', 'accounts'),
    ('cash', gettext_noop('Cash Ledger'), 'cash-ledger', 'view_cash_ledger', 'cash-ledger', 'accounts'),
    ('trial', gettext_noop('Trial Balance'), 'trial-balance', 'view_trial_balance', 'trial', 'accounts'),
    ('receivable', gettext_noop('Accounts Receivable'), 'accounts-receivable', 'view_receivable', 'receivable', 'accounts'),
    ('payable', gettext_noop('Accounts Payable'), 'accounts-payable', 'view_payable', 'payable', 'accounts'),
    ('expenses', gettext_noop('Expenses'), 'expenses', 'view_trial_balance', 'expenses', 'accounts'),
    ('stock', gettext_noop('Stock Report'), 'stock-summary', 'view_stock_summary', 'summary', 'stock'),
    ('stock_serial', gettext_noop('Stock Serial Wise'), 'stock-report', 'view_serial_wise_stock', 'stock', 'stock'),
    ('worth', gettext_noop('Stock Worth'), 'stock-worth-report', 'view_stock_worth_report', 'worth', 'stock'),
    ('history', gettext_noop('Item History'), 'item-history', 'view_item_history', 'history', 'stock'),
    ('detail', gettext_noop('Item Detail'), 'item-detail', 'view_item_detail', 'item-detail', 'stock'),
    ('serial', gettext_noop('Serial Ledger'), 'serial-ledger', 'view_serial_ledger', 'serial', 'stock'),
    ('serial_purchase', gettext_noop('Serial Ledger Purchase'), 'serial-ledger-purchase-only', 'view_serial_ledger_purchase_only', 'serial-purchase-only', 'stock'),
    ('serial_sale', gettext_noop('Serial Ledger Sale'), 'serial-ledger-sale-only', 'view_serial_ledger_sale_only', 'serial-sale-only', 'stock'),
    ('serial_flag', gettext_noop('Serial Ledger Sold Flag'), 'serial-ledger-sold-flag', 'view_last_purchasing', 'seril-ledger-with-sold-flag', 'stock'),
    ('last_purchase', gettext_noop('Item Last Purchase'), 'item-last-purchase', 'view_last_purchasing', 'item-last-purchase', 'stock'),
    ('last_sale', gettext_noop('Items Last Sale'), 'item-last-sale', 'view_last_sale', 'item-last-sale', 'stock'),
    ('position', gettext_noop('Company Position'), 'monthly-position', 'view_sale_wise_profit_report', 'position', 'monthly'),
    ('income', gettext_noop('Income Statement'), 'monthly-income', 'view_sale_wise_profit_report', 'income', 'monthly'),
):
    page_perm = ('view_accounts_reports_page',) if group == 'accounts' else ('view_stock_reports_page',) if group == 'stock' else ()
    PAGES[key] = Target(label, '/accountsReports/' + route + '/', page_perm + (perm,), report=tab,
                        words={'trial': 'tb balance', 'expenses': 'expense ledger balance spent'}.get(key, ''))
for key, label, perm in (
    ('summary', gettext_noop('Sales Summary'), 'sales_summary'),
    ('product_profitability', gettext_noop('Product Profitability'), 'product_profitability'),
    ('customer_profitability', gettext_noop('Customer Profitability'), 'customer_profitability'),
    ('sales_by_product', gettext_noop('Sales by Product'), 'sales_by_product'),
    ('sales_by_customer', gettext_noop('Sales by Customer'), 'sales_by_customer'),
    ('sale_wise', gettext_noop('Sale-wise Profit'), 'sale_wise_profit'),
    ('trend', gettext_noop('Sales Trend'), 'sales_trend'),
    ('invoice_register', gettext_noop('Invoice Register'), 'invoice_register'),
):
    PAGES[key] = Target(label, '/sales-reports/', ('can_view_' + perm,),
                        feature='sales_reports.' + key, report=key)

# Quick actions open forms only; the resolver checks target scope and uniqueness.
ACTIONS = {
    'sale': ('party', ('Customer', 'Both'), Target(gettext_noop('New sale'), '/sale/sales/', ('view_sale', 'create_sale'))),
    'purchase': ('party', ('Vendor', 'Both'), Target(gettext_noop('New purchase'), '/purchase/purchasing/', ('view_purchase', 'create_purchase'))),
    'payment': ('party', ('Customer', 'Vendor', 'Both', 'Expense'), Target(gettext_noop('New payment'), '/payments/payment/', ('view_payment', 'create_payment'))),
    'receipt': ('party', ('Customer', 'Vendor', 'Both', 'Expense'), Target(gettext_noop('New receipt'), '/receipts/receipt/', ('view_receipt', 'create_receipt'))),
    'draft': ('party', ('Customer', 'Both'), Target(gettext_noop('New draft'), '/draft/', ('view_draft_invoice', 'create_draft_invoice'))),
    'ledger': ('party', (), PAGES['ledger']),
    'history': ('item', (), PAGES['history']),
    'detail': ('item', (), PAGES['detail']),
}


def serial_access(request):
    # A company with automatic serials never sees a serial number: no serial results at all.
    if auto_serials_enabled(request):
        return dict(search=False, bought=False, sold=False, reserved=False)
    bought = DOCUMENTS['purchase'].allowed(request) or any(PAGES[key].allowed(request) for key in ('serial', 'serial_purchase', 'serial_flag'))
    sold = DOCUMENTS['sale'].allowed(request) or any(PAGES[key].allowed(request) for key in ('serial', 'serial_sale'))
    reserved = DOCUMENTS['sale'].allowed(request) or DOCUMENTS['draft'].allowed(request) or PAGES['confirm'].allowed(request)
    search = bought or sold or any(DOCUMENTS[key].allowed(request) for key in ('sale_return', 'purchase_return', 'draft')) or PAGES['serial'].allowed(request)
    return dict(search=search, bought=bought, sold=sold, reserved=reserved)
