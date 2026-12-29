#!/usr/bin/env python3
"""Database-free contracts for the Phase 2 quantity-runtime removal."""

import ast
import hashlib
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


RUNTIME_FILES = (
    "items/quantity_views.py",
    "purchase/quantity_views.py",
    "sale/quantity_views.py",
    "purchaseReturn/quantity_views.py",
    "saleReturn/quantity_views.py",
    "tenancy/audit_urls.py",
    "tenancy/audit_views.py",
    "tenancy/count_urls.py",
    "tenancy/count_views.py",
    "tenancy/quantity_tax.py",
    "tenancy/report_catalog.py",
    "tenancy/report_urls.py",
    "tenancy/report_views.py",
    "tenancy/transfer_urls.py",
    "tenancy/transfer_views.py",
    "tenancy/warehouse_urls.py",
    "tenancy/warehouse_views.py",
)

UI_FILES = (
    "templates/opening_stock_templates/quantity_opening_stock_template.html",
    "templates/purchase_return_templates/quantity_purchase_return_template.html",
    "templates/purchase_templates/quantity_purchasing_template.html",
    "templates/reports/quantity_reports.html",
    "templates/sale_return_templates/quantity_sale_return_template.html",
    "templates/sale_templates/quantity_sale_template.html",
    "templates/tenancy_templates/quantity_audit.html",
    "templates/tenancy_templates/quantity_counts.html",
    "templates/tenancy_templates/quantity_transfers.html",
    "templates/tenancy_templates/quantity_warehouses.html",
    "static/css/quantity_reports.css",
    "static/css/quantity_workflow.css",
    "static/js/quantity_counts.js",
    "static/js/quantity_opening_stock.js",
    "static/js/quantity_purchase_returns.js",
    "static/js/quantity_purchases.js",
    "static/js/quantity_reports.js",
    "static/js/quantity_sale_returns.js",
    "static/js/quantity_sales.js",
    "static/js/quantity_transfers.js",
    "static/js/quantity_warehouses.js",
    "static/js/quantity_workflow.js",
)

urls = "\n".join(read(path) for path in (
    "financee/urls.py", "items/urls.py", "purchase/urls.py",
    "purchaseReturn/urls.py", "saleReturn/urls.py",
))
business_views = "\n".join(read(path) for path in (
    "purchase/views.py", "sale/views.py", "purchaseReturn/views.py",
    "saleReturn/views.py", "opening_stock/views.py", "home/views.py",
))
capabilities = read("tenancy/capabilities.py")
middleware = read("tenancy/middleware.py")
families = read("tenancy/schema_families.py")
rollout = read("tenancy/management/commands/apply_sql_all_tenants.py")
preflight = read("tenancy/management/commands/release_preflight.py")
entrypoint = read("deploy/entrypoint.sh")
features = read("tenancy/features.py")
security = read("financee/security.py")
attachments = read("attachments/utils.py")
base = read("templates/base/base.html")
workflow = read(".github/workflows/ci.yml")
stack = read("tests/ci_phase27_stack.sh")
suite = read("tests/suite/run_all.py")

# The sidebar shows Sales Reports when the user holds ANY of the route guard's
# SALES_REPORT_PERMS. The template has to repeat that list, and a literal "..."
# placeholder once hid the link from users holding only six of the eight.
sales_report_perms = next(
    ast.literal_eval(node.value)
    for node in ast.parse(security).body
    if isinstance(node, ast.Assign)
    and any(getattr(target, "id", None) == "SALES_REPORT_PERMS"
            for target in node.targets)
)
sales_sidebar_condition = next(
    (line for line in base.splitlines()
     if line.strip().startswith("{% if perms.auth.can_view_sales_summary")),
    "",
)

# Extracted from deployed Phase 1 commit 102e55e857bbffa8bd4318e6afaec42e048c8e67.
# These are independent regression anchors, not hashes of the candidate itself.
# Re-pinned 2026-09-30 for draft sale invoices: purchase/views.py only, where
# _serial_purchasing now lists serials reserved on a draft invoice in its
# edit/delete refusal (validate_purchase_update2/delete report them). Nothing
# else in the four serial document views changed.
# Re-pinned 2026-11-29: gettext wrappers and named interpolation in user-facing
# responses only. Posting SQL and serial lifecycle guards are unchanged.
# Re-pinned 2026-12-05 for the purchase transaction and party account errors.
# The sale and return implementations keep their existing pins.
# Re-pinned 2026-12-13 for landed cost: sale/views.py only, where _serial_sales
# compares the selling price of a piece that carries linked expenses with its
# final cost before the existing buying-price check. Only the confirmation
# changes; validation, posting SQL and serial lifecycle guards are unchanged.
# Re-pinned 2026-12-13 for shipping on purchase bills: purchase/views.py only,
# where _serial_purchasing runs the bill shipping step inside its transaction
# (release before update_purchase_invoice and delete_purchase, save after
# create_purchase and update_purchase_invoice) and puts the delete in one.
# bill_shipping() returns None unless the company has the option switched on,
# and then the view runs the statements it ran before.
# Re-pinned 2026-12-13 for stock locations: purchase/views.py only, where
# _serial_purchasing saves the bill's location inside its transaction (after
# create_purchase; first of all before update_purchase_invoice, so that a bill
# edit and a stock transfer wait in the same order). bill_location() returns
# None unless the company tracks stock locations, and then the view runs the
# statements it ran before.
# Re-pinned 2026-12-14 for automatic serials: purchase/views.py only. For a
# company with the option, _serial_purchasing hands a save to
# auto_serials.purchase.purchase_submit after the attachment check and counts
# the pieces of a refused delete instead of listing their serials, and
# _serial_get_purchase reopens a bill without its serials. For every other
# company auto_serials_enabled() is false and the view runs the statements it
# ran before.
# Re-pinned 2026-12-14 for automatic serials on the sale screen: sale/views.py
# only. For a company with the option, _serial_sales hands a save to
# auto_serials.sale.sale_submit after the attachment check and words a refused
# delete without listing serials, _serial_get_sale reopens an invoice without
# its serials, and both serial lookups refuse. For every other company
# auto_serials_enabled() is false and the view runs the statements it ran before.
# Re-pinned 2026-12-14 for automatic serials on the two return screens:
# saleReturn/views.py and purchaseReturn/views.py only. For a company with the
# option, _serial_create_sale_return and _serial_create_purchase_return hand
# every post to auto_serials.returns.return_post right after parsing it, and
# _serial_get_sale_return and _serial_get_purchase_return reopen a return as
# lines of invoice (or bill), item and quantity; both serial lookups refuse.
# For every other company auto_serials_enabled() is false and the views run the
# statements they ran before.
# Re-pinned 2026-12-15 for the date of a return: saleReturn/views.py and
# purchaseReturn/views.py only. Saving or correcting a return also calls
# set_return_date with the date from its screen, in one transaction with the
# return itself, and shows that function's refusal. The return functions, their
# serial guards and the walk-in refund are unchanged.
# Re-pinned 2026-12-16 for the order of undoing: sale/views.py only. _serial_sales
# saves just the note of an invoice one of whose pieces came back, when nothing
# else on it changed. Every other save runs the statements it ran before.
# Re-pinned 2026-12-16 for one press of Save: sale/views.py, purchase/views.py,
# saleReturn/views.py and purchaseReturn/views.py. Each save view has the one
# decorator save_once; a request without a key is answered as before.
# Re-pinned 2026-12-20 for items kept by quantity beside items kept by serial
# number: purchase/views.py. For a company with that option, _serial_purchasing
# has its lines by quantity checked right after the request is parsed
# (auto_serial_items.documents.check_lines) and given their serial numbers once
# its own checks have passed (fill_bill), and counts the pieces of a refused
# delete; _serial_get_purchase reopens such a line as item, quantity and price;
# and the serial check looks up no number of the system's look. For every
# other company auto_serial_items_enabled() is false and the view runs the
# statements it ran before.
# Re-pinned 2026-12-20 for the same option on the sale screen: sale/views.py.
# For a company with it, _serial_sales has its lines by quantity checked right
# after the request is read (check_sale), asks before selling such a line
# below cost and gives it its pieces once its own checks have passed
# (fill_sale), and counts the returned pieces of a refused delete;
# _serial_get_sale reopens such a line as item, quantity and price. For every
# other company each of those calls returns at once and the view runs the
# statements it ran before.
# Re-pinned 2026-12-20 for the same option on the return screens:
# saleReturn/views.py and purchaseReturn/views.py. For a company with it,
# _serial_create_sale_return and _serial_create_purchase_return have the
# return's lines by quantity read right after the request (check_return) and
# turned into the pieces they mean once the view's own checks have passed
# (fill_return); _serial_get_sale_return and _serial_get_purchase_return
# reopen those pieces as lines of invoice or bill, item and quantity
# (return_by_kind). For every other company each call returns at once.
# Re-pinned 2026-12-23 for the notes on the invoice PDF: sale/views.py. Each
# path of _serial_sales that saves a sale also saves what prints on its PDF, in
# the same transaction, and a save that changes nothing else no longer rewrites
# the invoice; _serial_get_sale returns the note and texts of the invoice. A
# request without them, and a company with the switch off, runs what it ran.
SERIAL_FUNCTION_BASELINES = {
    "purchase/views.py": "64d2eb274d67ae701b2d98d6f1615a63b1a262613d2c458a4923f369bf6de237",
    "sale/views.py": "9c5ebd7a1570b0a9e3c9b33f43b7a718c4f795d112ce7fd1d9faa42327dd5a6c",
    "purchaseReturn/views.py": "14adf86e6fa0b028ba1472f89a9fe9f239e0a36e71375221fd33e660c64df5bc",
    "saleReturn/views.py": "5e950ce61a0ff4f0cef0c853580736ae82f0804acf32983c893af3a927f45ac9",
}


def function_hash(path):
    source = read(path)
    functions = [node for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef) and node.name.startswith("_serial_")]
    # Hash exact source, not ast.dump(), whose formatting varies by Python version.
    return hashlib.sha256("\n".join(
        ast.get_source_segment(source, node) for node in functions
    ).encode()).hexdigest()


def files_hash(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.encode() + b"\0" + (ROOT / path).read_bytes() + b"\0")
    return digest.hexdigest()


serial_ui_paths = [path.relative_to(ROOT).as_posix()
                   for directory in ("static", "templates")
                   for path in (ROOT / directory).rglob("*")
                   if path.is_file() and not path.name.startswith((".", "quantity_"))
                   and path.relative_to(ROOT).as_posix() != "templates/base/base.html"]
serial_sql_paths = [path.relative_to(ROOT).as_posix()
                    for path in (ROOT / "tenancy/sql").glob("*.sql")
                    if not path.name.startswith("quantity_")]

# Checkpoint 4A had to change build_multitenant_db.sql: seeding
# ('tenancy','0001_initial') left the squashed replacement permanently
# partially applied, so Django replayed the original chain and recreated the
# retired inventory_mode column on every fresh install. Only the Django
# migration bookkeeping changed. Hashing the bootstrap as one blob would hide
# that distinction, so its 12,248-line tenant business-schema build is pinned
# separately and must stay byte-identical to deployed Phase 1.
bootstrap = read("build_multitenant_db.sql")
BOOTSTRAP_TENANT_START = "-- 2. Example tenant schema: tenant_company_1"
BOOTSTRAP_TENANT_END = (
    "-- reset search_path back to shared after building the tenant schema"
)
bootstrap_tenant_section = bootstrap[
    bootstrap.index(BOOTSTRAP_TENANT_START):bootstrap.index(BOOTSTRAP_TENANT_END)
]

checks = {
    "12 serial document implementations match the reviewed payable safeguards baseline":
        all(function_hash(path) == expected for path, expected in SERIAL_FUNCTION_BASELINES.items()),
    # Re-pinned 2026-11-29 for Settings, explicit template/browser translation
    # hooks, RTL layout and Unicode PDF text. No tenant SQL changes.
    # Re-pinned 2026-10-23 for the deliberate Phase 1 dark-theme port.
    # SQL and the serial document implementations remain unchanged.
    # Re-pinned 2026-10-02 for per-module feature switches (223 -> 225):
    # templates/home_templtes/quick_actions.html and
    # static/js/admin_company_features.js are new; the dashboard template and
    # script gate each widget; every PDF button (document templates, report
    # templates and toolbars, draft screens, dashboard) follows pdf_export;
    # draft cross-links follow their screen switches; financee_admin.css nests
    # the admin sub-switches.
    # Previously re-pinned 2026-09-30 for draft sale invoices (212 -> 223).
    # Re-pinned 2026-12-13 for the landed cost attach screen (249 -> 254): new
    # templates/landed_cost/entry.html and shortcut.html, static/js/landed_cost.js
    # and landed_cost_shortcut.js, static/css/landed_cost.css. The Payment and
    # Contra templates load one tag that renders nothing unless the company
    # attaches expenses to stock or already holds links.
    # Re-pinned 2026-12-13 for shipping on purchase bills (258 -> 260): new
    # templates/landed_cost/bill_shipping.html and static/js/landed_cost_purchase.js.
    # The purchase template loads one more tag that renders nothing unless the
    # company has the option switched on, and purchasing_script.js calls into
    # window.BillShipping only where that script is on the page.
    # Re-pinned 2026-12-13 after the owner's review (260 -> 259): Linked Expenses
    # is one of the stock reports, drawn in that page's form card and table, so
    # templates/landed_cost/report.html is gone. stock_reports.js gains the
    # report's entry, clears what linked expenses added when another report is
    # chosen, and exports a totals row and a cell's plain number.
    # Re-pinned 2026-12-13 for stock locations on bills (259 -> 264): new
    # templates/stock_locations/page.html and bill_box.html,
    # static/js/stock_locations.js and stock_location_bill.js,
    # static/css/stock_locations.css. The purchase and opening stock templates
    # load one tag that renders nothing unless the company tracks locations, and
    # their scripts call into window.BillLocation only where the box is on the page.
    # Re-pinned 2026-12-13 for stock transfers (264 -> 265): new
    # static/js/stock_location_transfers.js. templates/stock_locations/page.html
    # gains the transfers list, the new transfer form and one transfer's card,
    # stock_locations.js and the transfers script tell each other when the list
    # of locations changes, and stock_locations.css styles them. No page of a
    # company that does not track locations loads any of these files.
    # Re-pinned 2026-12-13 for locations in the stock reports and on the sale
    # screens (265 -> 269): new templates/stock_locations/reports_include.html
    # and sale_panel.html, static/js/stock_location_reports.js and
    # stock_location_sale.js. The stock reports, sale, draft and confirm draft
    # templates load one tag that renders nothing unless the company tracks
    # locations, stock_reports.js calls into window.FinanceeStockLocationReports
    # only where that script is on the page, and stock_locations.css styles the
    # new parts. The reports' own requests and answers are unchanged.
    # Re-pinned 2026-12-14 for the module switches on the admin's company page
    # (still 269): static/js/admin_company_features.js also indents a text box
    # or a list under its main switch, and static/css/financee_admin.css keeps
    # a switch's name on one line. No screen of the application itself changed.
    # Re-pinned 2026-12-14 for automatic serials on the purchase and opening
    # stock screens (269 -> 272): new templates/auto_serials/lines.html,
    # static/js/auto_serial_lines.js and static/css/auto_serials.css. Both
    # templates load one tag that renders nothing unless the company has the
    # option on, and purchasing_script.js and opening_stock_page.js call into
    # window.AutoSerials only where that script is on the page.
    # Re-pinned 2026-12-14 for automatic serials on the sale screen (still
    # 272): sale_template.html loads the same tag, sales_script.js calls into
    # window.AutoSerials only where that script is on the page, and
    # auto_serial_lines.js and auto_serials.css gain the sale line.
    # Re-pinned 2026-12-14 for automatic serials on the return screens (272 ->
    # 273): new static/js/auto_serial_returns.js. The two return templates load
    # the same tag, which picks that script for them; sale_return_script.js and
    # purchase_return_script.js call into window.AutoSerialReturns only where it
    # is on the page; auto_serials.css gains the return line.
    # Re-pinned 2026-12-14 for automatic serials in the reports (273 -> 275):
    # new templates/auto_serials/reports.html and static/js/auto_serial_reports.js,
    # which the stock and sales reports pages load through one tag that renders
    # nothing unless the company has the option on. The attach screen
    # (landed_cost/entry.html) words its texts for pieces and bills and leaves
    # out the serial card for such a company; landed_cost.js and
    # landed_cost_reports.js read a bill's lines where the server sends them;
    # detailed_ledger2.js shows a document by item where the server says so.
    # The stock reports page's subtitle leaves out the serial ledger for such a
    # company through an inline filter, so other companies' pages are unchanged.
    # Re-pinned 2026-12-15 for the owner's review of automatic serials (still
    # 275): auto_serial_lines.js gives a sale line a serial box for each piece,
    # auto_serials.css puts the column headings on the lines' grid, and
    # auto_serial_reports.js draws the Income Statement with the cost of goods
    # sold, which monthly_reports_template.html loads through the same tag. The
    # tag renders nothing for other companies, so their pages are unchanged.
    # Re-pinned 2026-12-15 for the shared Income Statement (still 275):
    # monthly_reports.css aligns the Company Position and Income Statement
    # amounts with text-align: end, the same in English and one column in
    # right-to-left languages.
    # Re-pinned 2026-12-15 for several amounts in one save (275 -> 278): new
    # templates/components/entry_lines.html, static/js/entry_lines.js and
    # static/css/entry_lines.css. The Receipt, Payment and Contra templates
    # include the part and mark the amount and the note it replaces while more
    # than one amount is entered, and their scripts tell window.EntryLines which
    # entry is shown. One amount is still entered and posted as before.
    # Re-pinned 2026-12-15 for phones (still 278): payment.css hides the row of
    # keyboard hints below 640px, which made the Receipt and Payment pages wider
    # than a phone's screen.
    # Re-pinned 2026-12-16 for the saving screens (278 -> 279): new save_once.js.
    # Every screen that saves money or stock sends its saves through it, a sale or
    # bill line with a piece but no price stops the save and is marked, and
    # entry_lines.js shows the entry that a refused correction stayed on.
    # Re-pinned 2026-12-16 for the periods: sales_reports.js and home_script.js.
    # A month, year, 7 or 30 days start on the right day in every time zone.
    # Re-pinned 2026-12-17 for the report screens: accounts_reports.js keeps its
    # dates apart from the money format of detailed_ledger2.js, which shows and
    # prints the balance brought forward, and home_script.js fills View Items.
    # Re-pinned 2026-12-17 for Release 4 (279 -> 280): new older_history.js, which
    # adds the documents before the latest 20 to the four History popups. The Sale
    # and Draft lines and the attachment cards fit a tablet, a saved return keeps
    # its party, Recent Transactions asks for one kind, Month-End Close waits for the
    # month's last day, Owner Equity shows older entries, and the forms of Owner
    # Equity, Opening Cash and Month-End Close are left out for the view-only group.
    # Re-pinned 2026-12-18 for a company with nothing in stock (still 280):
    # auto_serial_lines.js and auto_serials.css offer its items on a sale too,
    # marked "0 in stock". Other companies do not load either file.
    # Re-pinned 2026-12-18 for Stock Worth's totals row (still 280): only
    # auto_serial_reports.js changed, which other companies do not load.
    # Re-pinned 2026-12-18 for the bill panel of a company with automatic serials
    # (still 280): landed_cost_reports.js and landed_cost.css draw its bill's sum,
    # expenses and lines anew; the panel of a serial company draws as before.
    # Re-pinned 2026-12-18 for Linked Expenses of a company with automatic serials
    # (still 280): landed_cost_reports.js, landed_cost.css and auto_serial_reports.js
    # draw its seven columns; stock_reports.js leaves an opened row out of its
    # search and files and reads a cell's data-pdf. Other reports draw as before.
    # Re-pinned 2026-12-19 for the new side panel (still 280): base_styling.css
    # draws it, locale.css mirrors it for right-to-left languages and dark_mode.css
    # leaves its links alone. Other screens draw as before.
    # Re-pinned 2026-12-19 for the Dashboard's two pages (280 -> 281): new
    # home_dashboard.css; home_template.html and home_script.js hold Overview and
    # Insights. No other screen loads the new file.
    # Re-pinned 2026-12-19 for the design's own icons (281 -> 282): new
    # financee_icons.css, drawn by the side panel; base_styling.css sizes them and
    # dark_mode.js swaps the moon for the sun. Other screens keep Font Awesome.
    # Re-pinned 2026-12-19 for the Dashboard as the design draws it (still 282):
    # home_template.html, home_dashboard.css and home_script.js hold its pop-up,
    # its list of stock, its bars of sale and profit and its cards. No other
    # screen loads them.
    # Re-pinned 2026-12-19 for two looks, one per company (282 -> 286): the
    # earlier Dashboard and side panel are back as they are on main
    # (home_template.html, home_script.js, base_styling.css, locale.css), and
    # the new ones have their own files: home_dashboard.html, home_dashboard.js,
    # base_new_look.css and base/new_look_side_panel.html. dark_mode.css and
    # dark_mode.js act for the new look only where it is marked.
    # Re-pinned 2026-12-19 for the new look on a phone (still 286):
    # base_new_look.css hides the floating menu and search buttons while the
    # new side panel is open. The earlier look's files are untouched.
    # Re-pinned 2026-12-20 for items kept by quantity beside items kept by serial
    # number (286 -> 291): new auto_serial_items.js, auto_serial_items_choice.js,
    # auto_serial_items.css and templates/auto_serial_items/lines.html and
    # choice.html. purchasing_script.js, opening_stock_page.js and
    # landed_cost_purchase.js call in only where that script is on the page, and
    # the item, purchase and opening stock templates load one tag that renders
    # nothing for any other company. Re-pinned the same day for the sale screen:
    # sales_script.js calls in at four places behind the same check, and the
    # sale template loads the same tag. Re-pinned the same day for the return
    # screens: sale_return_script.js, purchase_return_script.js and
    # invoice_allocation_return.js call into a new script,
    # auto_serial_items_returns.js, behind window.AutoSerialItemReturns, and
    # the two return templates load the tag at the end of the card's body.
    # Re-pinned 2026-12-21 for that company's reports: the stock, sales and
    # monthly report templates load one more tag before the end of the page,
    # which renders nothing for any other company; landed_cost.js shows a
    # quantity where a share of a bill has no serial (no other company's answer
    # has such a row); and landed_cost/entry.html words a bill's share in
    # pieces when the page is given auto_serial_items, which is false for
    # every other company.
    # Re-pinned 2026-12-21 for the company's own currency (still 293): the sale,
    # purchase, return and opening stock screens, their PDFs and history lists, the
    # shipping of a bill and both Dashboards name it where they wrote PKR or Rs. A
    # rupee company reads as before.
    # Re-pinned 2026-12-21 for five small faults (still 293): both frame stylesheets
    # let the page be as narrow as a phone, sales_reports.js starts without the PDF
    # button, Serial Ledger Sold Flag has the id that marks it as open, and Update
    # Party says that the party was saved.
    # Re-pinned 2026-12-23 for the side panel's Opening group (293 -> 294): new
    # templates/base/nav_groups.html, the script the new side panel had, which the
    # earlier one now includes too. new_look_side_panel.html and base_styling.css
    # hold the group, financee_icons.css has its flag, and base_new_look.css sets the
    # links a little closer on a short laptop screen. No other screen changed.
    # Re-pinned 2026-12-23 for the earlier look's Draft Bills group: base_styling.css
    # lets a long name in a group take a second line. base.html is not pinned.
    # Re-pinned 2026-12-23 for the Expenses report in Accounts Reports: its button,
    # its form and request (accounts_reports.js, and the selector detailed_ledger2.js
    # puts in its place), two column names (locale_ui.js) and the style of a choice
    # in a report's form (accounts_reports.css). No other report changed.
    # Re-pinned 2026-12-23 for the sale invoice PDF (294 -> 300): new
    # sale_invoice_pdf.js draws it, new invoice_notes.js and
    # invoice_pdf/sale_notes.html are the notes on the sale screen, new
    # invoice_pdf_settings.js and invoice_pdf/settings_card.html the company's
    # details and ready texts on the Settings page, and new invoice_pdf.css styles
    # both. sales_script.js gathers and sends them, locale_pdf.js can draw every
    # character when it is asked to, and the sale and Settings templates load one
    # tag each. The purchase, return, draft and report PDFs are unchanged.
    # Re-pinned 2026-12-23 for the Invoices & Bills page (300 -> 303): new
    # invoices.css, invoices/header.html (its name and tabs) and
    # invoices/linked_expenses.html. Linked Expenses left the stock reports for it
    # (reports_include.html, stock_reports.js), Allocations is its other tab
    # (outstanding.html, entry.html), and the new side panel has its entry, with links
    # as close on a 768 high screen as on a lower one (base_new_look.css). What the
    # two show and work out is unchanged.
    # Re-pinned 2026-12-23 for its Sales Invoices and Purchase Bills tabs (303 -> 306):
    # new invoice_lists.js and invoices/list.html draw them, and the drawing of the
    # purchase PDF moved from purchasing_script.js to the new purchase_invoice_pdf.js,
    # which both use; landed_cost_purchase.js names the bill's shipping line for it.
    # The sale and purchase screens open the document a link names (?invoice=).
    # Re-pinned 2026-12-24 for the admin panel's own pages (306 -> 334): every new file is
    # under templates/admin/ or is static/js/admin_panel.js, financee_admin.css is written
    # anew, and the admin's Home, activity and base templates are redrawn. No page of a
    # company, no report and no PDF changed.
    # Re-pinned 2026-12-29 for the Daily Closing (334 -> 337): three new files, its page,
    # styles and script; the new side panel has its link and Team Activity its name.
    "337 serial UI source files match the saving screens baseline":
        len(serial_ui_paths) == 337
        and files_hash(serial_ui_paths) == "328378b0265b42f2d285a298bf031b8597cdb500e4ee4a07c06824d1eea1e0c7",
    # Re-pinned 2026-09-16 for the dashboard receivables fix (tenant schema
    # version 7). These baselines exist to catch ACCIDENTAL drift in serial
    # behaviour; this change was deliberate and reviewed, so the pins move with
    # it exactly as checkpoint 4A moved the bootstrap pin. What changed:
    #   * new file tenancy/sql/fix_dashboard_expense_receivables.sql (16 -> 17)
    #   * tenant_template.sql + production_hardening.sql: vw_dash_party_ar_balance
    #     constrained to jl.account_id = p.ar_account_id
    #   * build_multitenant_db.sql: the same view change inside the example
    #     tenant section. No schema version bump — see FIXED_ISSUES.md.
    # Nothing in the serial document lifecycle (purchase/sale/return) changed —
    # the 12 serial document implementations above are still pinned to their
    # deployed Phase 1 hashes and still pass untouched. See FIXED_ISSUES.md.
    # Re-pinned 2026-09-30 for draft sale invoices (17 -> 18): new
    # tenancy/sql/add_draft_invoices.sql, appended byte-identically to the end
    # of tenant_template.sql and production_hardening.sql. It is deliberately
    # NOT in build_multitenant_db.sql (the bootstrap pin below is unchanged);
    # production_hardening.sql brings the bootstrap tenant up at first start.
    # Re-pinned 2026-12-05 for the party account patch and credit purchase
    # journal guard. Startup and provisioning share the party account patch.
    # Re-pinned 2026-12-13 for landed cost (24 -> 25): new
    # tenancy/sql/add_landed_cost.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-13 for stock locations (25 -> 26): new
    # tenancy/sql/add_stock_locations.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-13 for the stock location reports: add_stock_locations.sql
    # gains three read-only functions (stock_location_stock_json,
    # stock_location_summary_json, stock_location_transfer_report_json). No other
    # tenant SQL file changed, and no existing report function was touched.
    # Re-pinned 2026-12-14 for automatic serials (26 -> 27): new
    # tenancy/sql/add_auto_serials.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-14 for automatic serials returns: add_auto_serials.sql
    # only, which gains the return guard, two return readers and the price of
    # what is returnable. No other tenant SQL file changed.
    # Re-pinned 2026-12-14 for automatic serials in the reports and linked
    # expenses: add_auto_serials.sql only, which gains read-only report readers
    # by item and line and refuses a linked expense on one piece. No other
    # tenant SQL file changed, and no existing report function was touched.
    # Re-pinned 2026-12-14 for the automatic serials load check: add_auto_serials.sql
    # only, whose generator makes a bill's serials in one query planned on every
    # call (auto_serial_new_serials), and whose bill panel sums the serial reader's
    # own pieces by line instead of reading them again. No other tenant SQL file changed.
    # Re-pinned 2026-12-15 for the owner's review of automatic serials:
    # add_auto_serials.sql only, which keeps a sale line's typed serials one per
    # piece and gains auto_serial_line_notes and auto_serial_income_statement.
    # No other tenant SQL file changed, and no existing report function was touched.
    # Re-pinned 2026-12-15 for the shared Income Statement: tenant_template.sql
    # and production_hardening.sql, where monthly_income_statement leaves the
    # Month-End Close entry out of a month's expenses. No other file changed.
    # Re-pinned 2026-12-15 for several amounts in one save (27 -> 28): new
    # tenancy/sql/add_entry_groups.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-15 for three corrections, in tenant_template.sql and
    # production_hardening.sql: update_purchase_invoice rewrites a bill through a
    # line of that bill's own item, not item number 1 (also in
    # fix_transaction_integrity_guards.sql, which carries the same function);
    # update_payment, update_receipt and update_contra clear a note sent empty,
    # so add_entry_groups.sql no longer does it for them; and the dashboard leaves
    # the cost of goods sold out of expenses and adds revenue up per invoice.
    # Re-pinned 2026-12-15 for the date of a return: new set_return_date in
    # tenant_template.sql and production_hardening.sql; the comment in the draft
    # invoice SQL that named the problem says how it is done. No other change.
    # Re-pinned 2026-12-16 for the order of undoing, in tenant_template.sql and
    # production_hardening.sql, with the same text in add_draft_invoices.sql and
    # fix_transaction_integrity_guards.sql where those carry the function: a
    # customer return is changed or deleted only while its pieces are still in
    # stock from it, an opening stock load only while no piece of it was ever
    # sold, a sale only while none of its own pieces is returned; a corrected
    # purchase bill reaches the returns of its pieces and keeps its vendor while
    # part of it is back with them. add_auto_serials.sql words the same rules in
    # quantities, and add_walk_in_sale_payments.sql lets that cost correction
    # reach a refunded return, whose refund stays untouchable.
    # Re-pinned 2026-12-16 for the report figures: monthly_company_position and
    # set_opening_cash_from_json in tenant_template.sql and production_hardening.sql,
    # get_cash_ledger_with_party in add_walk_in_sale_payments.sql and the template.
    # The position counts only entries up to its date and every piece once, and
    # the Cash Ledger keeps an opening cash that was saved more than once.
    # Re-pinned 2026-12-17 for what the reports count (Release 3): returned pieces,
    # refunds from expense parties, the month close, View Items, the ledgers'
    # opening balance and the returns in Item History, in tenant_template.sql and
    # production_hardening.sql; the ledgers also in fix_cash_party_port.sql, the
    # receivables view in fix_dashboard_expense_receivables.sql and Item History
    # by document line in add_auto_serials.sql.
    # Re-pinned 2026-12-17 for Release 4: refunds to a customer and money back from a
    # vendor, an emptied item box, the month close from the month's last day, one kind
    # of recent transaction, a fixed order of the same day's documents, and an opening
    # load that raises its error, in tenant_template.sql and production_hardening.sql;
    # an opening balance in either direction in fix_party_account_links.sql; a bill
    # dated after its own return in add_walk_in_sale_payments.sql. With it, a saved
    # allocation or link is removed while its option is off (add_invoice_allocations.sql,
    # add_landed_cost.sql).
    # Re-pinned 2026-12-18: auto_serial_stock_json in add_auto_serials.sql returns
    # every item for the sale screen, 0 for one with nothing in stock.
    # Re-pinned 2026-12-18 again: Item History's rows come from the new
    # auto_serial_item_history_lines, and auto_serial_item_history_expenses names
    # each linked expense of a purchase line (add_auto_serials.sql only).
    # Re-pinned 2026-12-18 for Linked Expenses: auto_serial_linked_expense_bills_json
    # reads each voucher's bills and items (add_auto_serials.sql only).
    # Re-pinned 2026-12-19 for the Dashboard's stock worth: new read-only
    # fn_dash_stock_worth in tenant_template.sql and production_hardening.sql.
    # Re-pinned 2026-12-20 for items kept by quantity beside items kept by serial
    # number: one new file, tenancy/sql/add_auto_serial_items.sql. No existing
    # tenant SQL file changed. Re-pinned with each part of that work, for the
    # same one file.
    # Re-pinned 2026-12-23 for the Expenses report: new read-only
    # expense_balances_json in tenant_template.sql and production_hardening.sql.
    # Re-pinned 2026-12-23 for the sale invoice PDF: one new file,
    # tenancy/sql/add_invoice_pdf.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-23 for the lists of Invoices & Bills: one new file that only
    # reads, tenancy/sql/add_invoice_lists.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-23 for the phone app: one new file with one table,
    # tenancy/sql/add_mobile_requests.sql. No existing tenant SQL file changed.
    # Re-pinned 2026-12-29 for the Daily Closing: one new file with one table,
    # tenancy/sql/add_daily_closing.sql. No existing tenant SQL file changed.
    "33 tenant SQL files match the reviewed December corrections baseline":
        len(serial_sql_paths) == 33
        and files_hash(serial_sql_paths) == "60dfbf856d6b6b114b9bb5d2e664a5b9e444c296bc1cab168cee1001a556a646",
    "party account safeguards are installed on startup and provisioning":
        'SQL_DIR / "fix_party_account_links.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and "for sql_path in definition.bootstrap_paths" in read("tenancy/provisioning.py")
        and entrypoint.index("tenancy/sql/production_hardening.sql")
        < entrypoint.index("tenancy/sql/fix_party_account_links.sql"),
    "walk-in payment SQL follows hardening for existing and fresh schemas":
        'SQL_DIR / "add_walk_in_sale_payments.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and entrypoint.index("tenancy/sql/production_hardening.sql")
        < entrypoint.index("tenancy/sql/add_walk_in_sale_payments.sql"),
    "invoice allocation SQL follows the existing payment schema on startup and provisioning":
        'SQL_DIR / "add_invoice_allocations.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and entrypoint.index("tenancy/sql/add_walk_in_sale_payments.sql")
        < entrypoint.index("tenancy/sql/add_invoice_allocations.sql"),
    "landed cost SQL follows invoice allocations on startup and provisioning":
        'SQL_DIR / "add_landed_cost.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_landed_cost.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_invoice_allocations.sql")
        < entrypoint.index("tenancy/sql/add_landed_cost.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql"),
    # Stock locations add tables, views and functions of their own and no
    # trigger: nothing that exists is replaced, so the patch only has to follow
    # the purchase tables it points at.
    "stock location SQL follows landed cost on startup and provisioning":
        'SQL_DIR / "add_stock_locations.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_stock_locations.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_landed_cost.sql")
        < entrypoint.index("tenancy/sql/add_stock_locations.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and "CREATE TRIGGER" not in read("tenancy/sql/add_stock_locations.sql")
        and not re.search(r"(?i)^(ALTER|DROP) ", read("tenancy/sql/add_stock_locations.sql"), re.M),
    # Automatic serials add their own tables and functions and call the existing
    # purchase, sale and return functions unchanged: no trigger, and nothing that
    # exists is altered or dropped.
    "automatic serial SQL follows stock locations on startup and provisioning":
        'SQL_DIR / "add_auto_serials.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_auto_serials.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_stock_locations.sql")
        < entrypoint.index("tenancy/sql/add_auto_serials.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and "CREATE TRIGGER" not in read("tenancy/sql/add_auto_serials.sql")
        and not re.search(r"(?i)^(ALTER|DROP) ", read("tenancy/sql/add_auto_serials.sql"), re.M),
    # Entry groups add one empty column to the receipts, payments and contra
    # entries and functions of their own, which call the existing ones: no
    # trigger, and nothing that exists is replaced or dropped.
    "entry group SQL follows automatic serials on startup and provisioning":
        'SQL_DIR / "add_entry_groups.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_entry_groups.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_auto_serials.sql")
        < entrypoint.index("tenancy/sql/add_entry_groups.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and "CREATE TRIGGER" not in read("tenancy/sql/add_entry_groups.sql")
        and set(re.findall(r"(?im)^(?:ALTER|DROP) .*", read("tenancy/sql/add_entry_groups.sql")))
        == {f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS entry_group_id bigint;"
            for table in ("receipts", "payments", "contra_entries")},
    # Items kept by quantity add tables and functions of their own, which turn
    # a document's lines by quantity into serial lines for the existing purchase,
    # sale and return functions: no trigger, and nothing that exists is altered,
    # replaced or dropped. Every name begins with auto_serial_items, or with
    # set_auto_serial_items for the two that change a setting.
    "items kept by quantity SQL follows entry groups on startup and provisioning":
        'SQL_DIR / "add_auto_serial_items.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_auto_serial_items.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_entry_groups.sql")
        < entrypoint.index("tenancy/sql/add_auto_serial_items.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and "CREATE TRIGGER" not in read("tenancy/sql/add_auto_serial_items.sql")
        and not re.search(r"(?i)^(ALTER|DROP) ", read("tenancy/sql/add_auto_serial_items.sql"), re.M)
        and all(re.fullmatch(r"(set_)?auto_serial_items\w*", name) for name in re.findall(
            r"(?im)^CREATE (?:OR REPLACE FUNCTION|TABLE IF NOT EXISTS) (\w+)",
            read("tenancy/sql/add_auto_serial_items.sql")))
        and len(re.findall(r"(?im)^CREATE ", read("tenancy/sql/add_auto_serial_items.sql")))
        == len(re.findall(r"(?im)^CREATE (?:OR REPLACE FUNCTION|TABLE IF NOT EXISTS) \w+",
                          read("tenancy/sql/add_auto_serial_items.sql"))),
    # The invoice PDF adds tables and functions of its own for a company's
    # details, its ready texts and the notes of each invoice: no trigger, and
    # nothing that exists is altered, replaced or dropped.
    "invoice PDF SQL follows items kept by quantity on startup and provisioning":
        'SQL_DIR / "add_invoice_pdf.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_invoice_pdf.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_auto_serial_items.sql")
        < entrypoint.index("tenancy/sql/add_invoice_pdf.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and "CREATE TRIGGER" not in read("tenancy/sql/add_invoice_pdf.sql")
        and not re.search(r"(?i)^(ALTER|DROP) ", read("tenancy/sql/add_invoice_pdf.sql"), re.M)
        and all(re.fullmatch(r"(save_)?invoice_pdf_\w+", name) for name in re.findall(
            r"(?im)^CREATE (?:OR REPLACE FUNCTION|TABLE IF NOT EXISTS) (\w+)",
            read("tenancy/sql/add_invoice_pdf.sql")))
        and len(re.findall(r"(?im)^CREATE ", read("tenancy/sql/add_invoice_pdf.sql")))
        == len(re.findall(r"(?im)^CREATE (?:OR REPLACE FUNCTION|TABLE IF NOT EXISTS) \w+",
                          read("tenancy/sql/add_invoice_pdf.sql"))),
    # The lists of Invoices & Bills only read: functions of their own, no table,
    # no trigger, nothing that writes, and nothing that exists is altered or replaced.
    "invoice list SQL follows the invoice PDF on startup and provisioning and only reads":
        'SQL_DIR / "add_invoice_lists.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_invoice_lists.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_invoice_pdf.sql")
        < entrypoint.index("tenancy/sql/add_invoice_lists.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and not re.search(r"(?im)^\s*(ALTER|DROP|INSERT|UPDATE|DELETE|TRUNCATE|CREATE (?!OR REPLACE FUNCTION invoice_list_\w+\())",
                          read("tenancy/sql/add_invoice_lists.sql"))
        and read("tenancy/sql/add_invoice_lists.sql").count("LANGUAGE sql STABLE")
        == read("tenancy/sql/add_invoice_lists.sql").count("CREATE OR REPLACE FUNCTION "),
    # The phone app keeps the keys of its saves in one table that nothing else
    # reads: no function, no trigger, and nothing that exists is altered.
    "phone app SQL follows the invoice lists on startup and provisioning and adds one table":
        'SQL_DIR / "add_mobile_requests.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_mobile_requests.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_invoice_lists.sql")
        < entrypoint.index("tenancy/sql/add_mobile_requests.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and re.findall(r"(?im)^\s*((?:CREATE|ALTER|DROP|INSERT|UPDATE|DELETE|TRUNCATE)\b.*)",
                       read("tenancy/sql/add_mobile_requests.sql"))
        == ["CREATE TABLE IF NOT EXISTS mobile_requests ("],
    # Closing a day writes one row of its own table and nothing else. The one thing
    # that exists and changes is the list of names Team Activity accepts.
    "daily closing SQL follows the phone app on startup and provisioning and posts nothing":
        'SQL_DIR / "add_daily_closing.sql",' in families.split("bootstrap_paths=(", 1)[1]
        and '"add_daily_closing.sql",' in families.split("rollout_files=(", 1)[1].split("bootstrap_paths=(", 1)[0]
        and entrypoint.index("tenancy/sql/add_mobile_requests.sql")
        < entrypoint.index("tenancy/sql/add_daily_closing.sql")
        < entrypoint.index("tenancy/sql/tenant_indexes.sql")
        and {line.split("(")[0].strip() for line in re.findall(
            r"(?im)^\s*((?:CREATE|ALTER|DROP|INSERT|UPDATE|DELETE|TRUNCATE)\b.*)", read("tenancy/sql/add_daily_closing.sql"))
            if not line.startswith("CREATE OR REPLACE FUNCTION daily_closing_")}
        == {"CREATE TABLE IF NOT EXISTS daily_closings", "INSERT INTO daily_closings",
            "CREATE INDEX IF NOT EXISTS daily_closings_day ON daily_closings",
            "ALTER TABLE activity_events DROP CONSTRAINT activity_events_kind_check;",
            "ALTER TABLE activity_events ADD CONSTRAINT activity_events_kind_check CHECK"},
    # The serial gate lets only stored functions differ between the bootstrap
    # tenant (hardening) and a provisioned one (template), so the draft invoice
    # patch must stay byte-identical in all three places.
    "draft invoice SQL is folded byte-identically into the template and the hardening file":
        read("tenancy/sql/add_draft_invoices.sql") in read("tenancy/sql/tenant_template.sql")
        and read("tenancy/sql/add_draft_invoices.sql") in read("tenancy/sql/production_hardening.sql"),
    "bootstrap tenant business schema is byte-identical to the reviewed 2026-09-16 baseline":
        hashlib.sha256(bootstrap_tenant_section.encode()).hexdigest()
        == "b72da12191984c2c262b8e395403ffac8fe6a5930239589f4b35a289a4d7d2e3",
    "bootstrap no longer defeats the serial-only squashed migration":
        "CREATE TABLE IF NOT EXISTS public.tenancy_company" not in bootstrap
        and "'tenancy', '0001_initial'" not in bootstrap
        and "INSERT INTO public.tenancy_company" not in bootstrap
        and "register_bootstrap_tenant" in bootstrap,
    "first-boot tenant registration runs after migrate and cannot touch tenants":
        "register_bootstrap_tenant" in entrypoint
        and entrypoint.index("manage.py migrate")
        < entrypoint.index("register_bootstrap_tenant")
        and "Company.objects.exists()" in read(
            "tenancy/management/commands/register_bootstrap_tenant.py"),
    "quantity HTTP adapter and route modules are absent":
        all(not (ROOT / path).exists() for path in RUNTIME_FILES),
    "quantity templates and static assets are absent":
        all(not (ROOT / path).exists() for path in UI_FILES),
    "root and app URL configurations expose no quantity routes":
        "quantity" not in urls
        and "warehouse_urls" not in urls
        and "transfer_urls" not in urls
        and "count_urls" not in urls,
    "business views import no quantity adapter or dispatcher":
        "quantity_views" not in business_views
        and "dispatch_inventory_view" not in business_views,
    "business views execute no quantity SQL or templates":
        "quantity_" not in business_views,
    "serial document wrappers retain the trusted request boundary":
        business_views.count("return serial_inventory_view") == 12
        and "reject_non_serial_payload(payload)" in capabilities,
    "capability module contains no quantity runtime catalogue or parser":
        "INVENTORY_MODE_QUANTITY" not in capabilities
        and "parse_quantity_payload" not in capabilities
        and "reject_serial_payload" not in capabilities,
    "schema-family registry describes the serial family only":
        "INVENTORY_MODE_QUANTITY" not in families
        and "quantity" not in families.lower()
        and "SERIAL_SCHEMA_FAMILY" in families
        and "Unsupported schema family" in families,
    "middleware still fails closed on schema verification alone":
        "request.tenant_is_active = verification.ok" in middleware
        and "runtime_enabled" not in middleware
        and "enabled_path_prefixes" not in middleware
        and "schema_family" not in middleware,
    "tenant SQL rollout command accepts serial only":
        "choices=[SERIAL_SCHEMA_FAMILY]" in rollout
        and "Only serial tenant SQL rollout is supported" in rollout
        and "inventory_mode" not in rollout
        and "quantity" not in rollout.lower(),
    "container startup performs serial SQL maintenance only":
        "--family serial" in entrypoint
        and "--family quantity" not in entrypoint
        and "quantity_reports_dashboards.sql" not in entrypoint
        and "quantity_platform_controls.sql" not in entrypoint,
    "release preflight accepts and probes serial only":
        'choices=("serial",)' in preflight
        and "SERIAL_SCHEMA_FAMILY" in preflight
        and "inventory_mode" not in preflight
        and "quantity_run_report" not in preflight
        and "SELECT get_trial_balance_json()" in preflight,
    "serial feature registry exposes no retired controls":
        "quantity_controls" not in features
        and "purchase_reports" not in features,
    "security path map contains no retired route permissions":
        "/quantity-reports/" not in security
        and "/warehouses/quantity/" not in security
        and "/physical-counts/" not in security,
    "serial attachment lookup contains no schema-family fallback":
        "QUANTITY_DOCUMENT_CONFIG" not in attachments
        and "manage_quantity_attachments" not in attachments,
    "shared base template has no quantity branch, link or inventory-mode badge":
        "is_quantity_company" not in base
        and "quantity_" not in base
        and "Quantity Reports" not in base
        and "inventory_mode" not in base,
    "sidebar Sales Reports link accepts every SALES_REPORT_PERMS entry":
        bool(sales_report_perms)
        and all(f"perms.{perm}" in sales_sidebar_condition
                for perm in sales_report_perms)
        and "..." not in sales_sidebar_condition,
    "quantity SQL and the replaced migration history are both retired":
        not any((ROOT / "tenancy/sql").glob("quantity_*.sql"))
        # Checkpoint 4B removed the replaced files; only the squashed
        # serial-only migration remains in each app.
        and sorted(p.name for p in (ROOT / "tenancy/migrations").glob("*.py"))
        == ["0001_serial_only.py", "__init__.py"]
        and sorted(p.name for p in (ROOT / "authentication/migrations").glob("*.py"))
        == ["0001_serial_only.py", "__init__.py"],
    "mandatory Phase 2 local and CI gates are wired":
        "phase2_serial_runtime_removal_contracts.py" in workflow
        and "runtime-removal-gate:" in workflow
        and "phase2_serial_runtime_removal.py" in stack
        and "phase2_serial_runtime_removal.py" in suite,
    "test cleanup is confined to a uniquely named disposable Compose project":
        '--project-name "$test_project"' in stack
        and 'test_project="phase27_' in stack
        and 'cat > "$WEB_ENV_FILE"' in stack
        and "deploy/.env" not in stack,
    "one-shot generated static retirement is itself fully retired":
        "retire_quantity_static" not in entrypoint
        and not (ROOT / "deploy/retire_quantity_static.py").exists()
        and "test_phase2_static_retirement" not in workflow,
    "protected exact-SHA production workflow remains intact":
        "environment: production" in workflow
        and "PHASE30_RELEASE_SHA='${{ github.sha }}'" in workflow,
}

failed = [name for name, passed in checks.items() if not passed]
for name, passed in checks.items():
    print(f"{'PASS' if passed else 'FAIL'}: {name}")
print(f"{len(checks) - len(failed)}/{len(checks)} Phase 2 contracts passed")
raise SystemExit(1 if failed else 0)
