# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Financee is a Django + PostgreSQL multitenant accounting/inventory system. The defining architectural choice: **Django only handles HTTP (routing, auth, permissions, templates, tenant activation, admin). All business logic — accounting, inventory, returns, ledgers, reports — lives in PostgreSQL stored functions, triggers, and views.** Feature views are thin wrappers that validate input and call SQL functions via `connection.cursor()`. Do not port business logic into Python; extend the SQL.

Each company is an isolated PostgreSQL **schema** (`tenant_company_<id>`). Shared Django data (auth, sessions, permissions) and the tenant registry live in `public`.

Deeper context lives in `README.md`, `PROJECT_CONTEXT.md` (persistent engineering context — keep it current), and `FIXED_ISSUES.md` (diagnosed production/setup bugs). Read these before non-trivial work.

**Serial-only.** Financee tracks inventory by physical serial number and supports exactly one schema family. A second "quantity/FIFO" family was built but never used in production and has been retired in runtime, database and repository under `SERIAL_ONLY_REMOVAL_PLAN.md` (phase gates + audit trail; **complete** — checkpoint 4B deleted the replaced migration files and the 4C migration-record prune was deliberately skipped; read `PROJECT_CONTEXT.md` before touching migrations). There is no `inventory_mode` — `Company` has no such field, property or choice list, and the physical column and its constraint were dropped from production under the Phase 3B guarded, reversible cleanup. **Do not reintroduce an inventory-mode concept.** Note that the ordinary word "quantity" is *not* evidence of the retired family: serial purchases, sales, returns and stock reports legitimately store counts named `qty`/`quantity`, and those must be preserved. The Phase 3B archive and its restore tooling are the reversal path — never delete them.

## Multitenancy model — the core mechanism

- Tenancy rests on **two ORM models**, `Company` and `Membership` (`tenancy/models.py`). The only other models are `Currency` and the billing trio (`SubscriptionPayment`, `BillingSettings`, `SubscriptionEmailLog`) — all in `public`. A user belongs to exactly one company (OneToOne); a company has many members. Business tables are **not** Django models.
- `tenancy/middleware.py` (`TenantSchemaMiddleware`) resolves the user's membership per request, runs `SET search_path TO "<schema>", public`, and **resets to `public` in `process_response` / `process_exception`**. Tenant context lives only on the connection for the request's duration — never in module/global state. Gunicorn runs thread-local `gthread` workers; never switch to gevent/eventlet (requests could interleave on one connection).
- `tenancy/utils.py` holds the schema helpers. Schema names are never bound parameters (identifiers aren't parameterizable) — they're validated against `SCHEMA_NAME_RE` and double-quoted. Reuse these helpers; never interpolate a raw schema name into SQL.
- Provisioning (`tenancy/provisioning.py`): saving a `Company` fires a post_save signal that materializes the schema from `tenancy/sql/tenant_template.sql`. Idempotent — skips if tables already exist.
- Any management command or admin utility that activates a tenant schema manually **must reset `search_path`** afterward.

## Changing the tenant business database (critical workflow)

Business schema changes require **coordinated edits**, or new tenants and existing tenants diverge:

1. Update `tenancy/sql/tenant_template.sql` (so new tenants get it).
2. Add/update an **idempotent** patch under `tenancy/sql/` using `CREATE OR REPLACE FUNCTION`, `CREATE INDEX IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`.
3. Register a new patch filename in `rollout_files` in `tenancy/schema_families.py` — `apply_sql_all_tenants` refuses any unregistered file (24 of the 33 files are registered today).
4. Apply to existing tenants: `python manage.py apply_sql_all_tenants tenancy/sql/<patch>.sql`
5. Re-pin `tests/phase2_serial_runtime_removal_contracts.py` in the same commit — it pins the count and bytes of every tenant SQL file and the bootstrap's example-tenant section, so any SQL change fails CI until re-pinned.

**Do not make `build_multitenant_db.sql` create the `public` tenancy tables or seed a `tenancy` row into `django_migrations`.** It used to, and that left the serial-only squashed migration *partially* applied — Django only uses a replacement when all or none of what it replaces is applied, so it replayed the original chain and recreated the retired `inventory_mode` column on every fresh install. Migrations own the public tenancy schema; the bootstrap builds the example `tenant_company_1` business schema and the entrypoint registers it with `manage.py register_bootstrap_tenant`.

Keep `tenant_template.sql`, `build_multitenant_db.sql`, and `tenancy/sql/production_hardening.sql` aligned — `production_hardening.sql` is re-run on every Docker container start (`deploy/entrypoint.sh`) to self-heal older schemas, so anything critical must live there and be safe to rerun.

Every tenant schema must have a `tenant_schema_version` row at **or above** `TENANT_SCHEMA_VERSION` (default **6**, `financee/settings.py`). A schema with business tables but no version row triggers a 403 and, historically, a login redirect loop — see `FIXED_ISSUES.md`. **Keep the version at 6** unless code depends on the change: the Phase 3B restore guard requires exactly 6, so a bump blocks that reversal path. The bootstrap seeds `tenant_company_1` at version 4 and relies on the entrypoint's `production_hardening.sql` run to lift it to 6.

## Permissions & guards

Route-level guards live in `financee/security.py` and are enforced in `TenantSchemaMiddleware.process_view`. `PROTECTED_PREFIX_PERMS` maps URL prefixes to required `auth.*` perms (mode `all`); `/sales-reports/` uses `SALES_REPORT_PERMS` with mode `any`. Permissions are seeded via migrations in `authentication/migrations/` — except draft-invoice, report-email, Team Activity, stock location and Daily Closing permissions, which their apps seed with idempotent `post_migrate` handlers so that no new migration row trips the Phase 4 migration-history audit. A permission seeded that way must also be named in `tests/phase4b_migration_transition.sh`, whose gate otherwise fails on the changed permission count. Views also re-check perms individually. JSON error responses are scrubbed of internal detail by the middleware. Rate limits (dashboard/reports/lookup/login) are cache-backed — set `REDIS_URL` in production so they apply across workers.

## Common commands

```bash
# Local dev
pip install -r requirements-lock.txt
python manage.py migrate                      # applies ONLY public/shared Django migrations
python manage.py createsuperuser
python manage.py provision_tenant "Demo Co" --owner alice   # default feature plan; --all-features for everything
python manage.py runserver

# Tenant SQL rollout
python manage.py apply_sql_all_tenants tenancy/sql/<patch>.sql
python manage.py apply_sql_all_tenants tenancy/sql/<patch>.sql --dry-run
python manage.py apply_sql_all_tenants tenancy/sql/<patch>.sql --only tenant_company_3
```

`python manage.py migrate` never touches tenant business schemas — only `public`.

## Tests (require the Docker stack)

The suite runs inside the running `web` container, not the host venv:

```bash
chmod +x tests/run_tests.sh
./tests/run_tests.sh            # copies tests in, runs test_system.py + test_http.py
./tests/run_tests.sh --reset    # ALSO drops + re-provisions tenant schemas for a clean signal

# run one harness directly (after the runner has copied tests in once)
docker compose -f deploy/docker-compose.yml exec web python tests/test_transaction_lifecycle_deep.py
```

Harnesses in `tests/` (see `tests/README.md`): `test_system.py` (SQL business functions per tenant; always exits 0 — read its `TOTAL FAILURES` line), `test_http.py` (Django client over real views/permissions), `test_transaction_lifecycle_deep.py` (serial lifecycle stress: purchase→sale→return→resale, mixed invoices, return guards). `test_transaction_lifecycle_deep.py` intentionally **fails** on duplicate returns / invalid serial-state transitions rather than treating them as no-ops. Opening cash (singleton) and month close (one per period) are single-shot — use `--reset` for a pristine run.

The comprehensive suite is `tests/suite/` (run `python tests/suite/run_all.py` in the container; see `tests/suite/README.md` and `tests/suite/RESULTS.md`). It covers **every** domain and **every** report against all tenants, asserting real accounting invariants (double-entry balance, party balances, COGS, stock/serial coherence), and supports an `XFAIL`/`known_bug` channel. It is the only harness CI runs (the `full-regression` gate). Latest recorded run (2026-09-16): all 21 modules pass — see `FIXED_ISSUES.md`; `tests/suite/RESULTS.md` is the older 2026-07-06 matrix.

The suite surfaced genuine **tenant schema drift** — idempotent `tenancy/sql/` patches applied to one tenant but not the other. It is now **fully healed**: `tenancy/sql/fix_tenant_drift.sql` (tenant schema version 4) fixed the `create_purchase_return` in-stock guard, the ambiguous `item_transaction_history(text)` overload, and `get_item_names_like`; `tenancy/sql/fix_cash_party_port.sql` (tenant schema version 5) ported the cash-party feature (`is_cash`, `get_cash_party_id`, cash-aware journal builders/ledgers) and its invoice-description prerequisite to every tenant. The suite asserts the cash path unconditionally. When you change tenant SQL, apply it to *all* tenants (`apply_sql_all_tenants`) to avoid widening drift.

## Gotchas

- **Django version:** the `financee/settings.py` header comment says Django 5.2, but `requirements*.txt` pin **Django 6.0.6**. Dependency files are the source of truth.
- Some view files keep older **commented-out implementations**; the active function is the uncommented one, usually later in the file. The same applies to the alerts migration: the previous inline `Swal.fire` calls in `static/js/*.js` and feature templates were commented out (not deleted) next to their `Alerts.*` replacements.
- **Alerts:** all user-facing alerts go through the `Alerts` helper (`static/js/alerts.js`, styled by `static/css/alerts.css`, loaded in `base.html`). Use `Alerts.success/error/warning/notify/confirm/loading/dialog` — don't call `Swal.fire` directly. Fixed conventions (positions, animations, which alerts get a confirmation dialog) are documented in `PROJECT_CONTEXT.md` → Frontend Alert Layer.
- Retired **Profit Reports** routes (`/accountsReports/company-valuation/`, `/sale-wise-report/`) 404 by design; their DB objects and permissions were intentionally left in place for compatibility. Don't remove them without an audit.
- The admin uses a **custom admin site** (`financee/admin_site.py`), not Django's default. Its pages are the project's own (`financee/admin_panel.py`, `templates/admin/`, `static/js/admin_panel.js`) around Django's forms: plain words, always English, no inline styles, every page usable on a phone; put styles in `static/css/financee_admin.css`. A new permission needs a plain name in `financee/admin_rights.py`, and the ready-made sets never touch `use_mobile_app`. See `PROJECT_CONTEXT.md` → Admin UI Notes.
- Deployment: Docker stack in `deploy/` (Postgres 16, Redis, Gunicorn, Nginx and a matching-image report worker). Static is collected at image build with `ManifestStaticFilesStorage` and synced into the shared volume by the entrypoint. Production deploys run `deploy/phase30_foundation_deploy.sh` from the CI `deploy` job (see `PHASE30_PRODUCTION_FOUNDATION_RUNBOOK.md`); rollback restores web and its matching worker, leaving the worker stopped for an older image without the command.
- **CI byte-pins:** `tests/phase2_serial_runtime_removal_contracts.py` hashes 337 files under `static/` and `templates/` (all but `templates/base/base.html`), every tenant SQL file, the bootstrap's example-tenant section and 12 serial document views. A deliberate change there must re-pin the hash in the same commit. `build_multitenant_db.sql` is also pinned whole as a reviewed host helper by the production recovery and cleanup gates (`deploy/phase3_recovery_remote.py`, `deploy/phase3b_cleanup_remote.py`); fix a tenant function in the template and `production_hardening.sql`, which reaches the example tenant at every start, and leave the bootstrap alone.
- **Doc contracts:** `tests/phase4_repository_hygiene_contracts.py` requires exact sentences in `README.md`, `CLAUDE.md` and `PROJECT_CONTEXT.md` (e.g. "There is no inventory-mode concept left to configure" in the README). Keep each one verbatim and on a single line.
- **Draft invoices (`draft` app, `tenancy/sql/add_draft_invoices.sql`):** a serial reserved on a draft is guarded by the trigger `trg_protect_reserved_units` on `purchaseunits`, so every path that would sell, return or delete it is refused — no accounting function was forked, and conversion goes through the unchanged `create_sale`. Switching drafts off (`DRAFT_SALES_ENABLED` or the company's `draft_invoices` flag) hides the UI but never frees reserved serials. The patch is appended to the template and hardening files but deliberately not to `build_multitenant_db.sql`. See `PROJECT_CONTEXT.md` → Draft Sale Invoices.
- **Several amounts in one save (`financee/entry_groups.py`, `tenancy/sql/add_entry_groups.sql`):** the Receipt, Payment and Contra screens save several amounts for one party as ordinary entries that share an `entry_group_id`, and correct or delete them together. A group never posts: it calls the existing make, update and delete functions, so every guard still holds. Membership is read, never maintained: the same group number, date and party, so an entry corrected alone leaves its group by itself. Keep every rule in the patch, keep the one-amount form posting what it always posted, and keep the version check that refuses an old screen. See `PROJECT_CONTEXT.md` → Several amounts in one save.
- **The date of a return:** the return functions date a new return today and leave a saved one's date alone; the views then call `set_return_date` in the same transaction, which books the date typed on the screen and refuses one before the sale or purchase. A new way to make a return must call it too. See `PROJECT_CONTEXT.md` → The date of a return.
- **One press of Save (`financee/save_once.py`, `static/js/save_once.js`):** every screen that saves money or stock sends a key with its save, and the view's `@save_once` answers a repeat without saving again. A new save screen must use both halves. After a refused correction the Receipt, Payment and Contra screens come back on the same entry (`_again`), never as a new one. See `PROJECT_CONTEXT.md` → One press of Save.
- **A document and its files:** call `save_document_attachments` inside the transaction that saves the document, so a file that cannot be stored saves nothing. See `PROJECT_CONTEXT.md` → Refusals, dates, refunds and who may only look.
- **One date:** the server, the database sessions and the screens go by Pakistan's date (`TIME_ZONE` in `financee/settings.py`). In a screen use `financeeToday()`, never `new Date().toISOString()`. See `PROJECT_CONTEXT.md` → One date.
- **One currency per company:** a screen, a script or a PDF names money by `company_currency` (`tenancy/context_processors.py`), which `base.html` hands to the scripts as `window.FINANCEE_CURRENCY`; never write a fixed "PKR". See `PROJECT_CONTEXT.md` → Per-Company Feature Flags.
- **An item by its name:** always through `item_id_for_name(name)`, which ignores capitals; a look-up of its own makes a second item. See `PROJECT_CONTEXT.md` → Which item, party and piece a document may name.
- **Undoing in order:** a customer return, an opening stock load and a sale are changed or deleted only while nothing later stands on them, and a corrected purchase price reaches the returns of its pieces. Every new way to change one of them must go through the same functions. See `PROJECT_CONTEXT.md` → Undoing in order.
- **What the reports count:** a returned piece is taken off the day it was sold, everywhere; a line on an expense or revenue account names its party; and a ledger starts with one row without a journal, the balance brought forward. See `PROJECT_CONTEXT.md` → What the reports and the dashboard count.
- **Two looks, one per company (`tenancy/features.py` → `CLASSIC_LOOK`):** a company has the earlier Dashboard and side panel (`home_template.html`, `home_script.js`, `base_styling.css`, the side panel written in `base.html`) or the new ones (`home_dashboard.html`, `home_dashboard.js`, `home_dashboard.css`, `base_new_look.css`, `base/new_look_side_panel.html`). The key `classic_look` in `disabled_features` means the NEW look; it is not a feature switch, a new company is created with it, an existing one is switched on the admin's company page, and no company row is written for it at deploy. Keep the earlier look's files as they are unless the owner asks for a change in both looks, change the frame's styles in both stylesheets when both need it, and never count the key as a feature. Both looks keep Opening Cash, Opening Stock and Owner Equity in one Opening group and the draft screens in one Draft Bills group, run by the shared `templates/base/nav_groups.html`. See `PROJECT_CONTEXT.md` → Dashboard pages and the side panel.
- **Dashboard pages and the side panel (`templates/home_templtes/home_dashboard.html`, `static/css/home_dashboard.css`):** in the new look `/home/` holds Overview and Insights as two panes of one address; a page has no route, permission or switch of its own. Keep every rule of `home_dashboard.css` under `.fd` or `body.fd-page` so no other screen changes, keep the ids the loaders and the tests read, show net profit for the month so far and never call a day a loss, and keep each side panel link as `<i></i> Label</a>`. Open every list through the one pop-up (`data-fd-dlg`), draw icons as `fi` classes (`static/css/financee_icons.css`), work no figure out in the browser, and keep the side panel tests accepting the words before and after. See `PROJECT_CONTEXT.md` → Dashboard pages and the side panel.
- **The sale invoice PDF (`invoice_pdf` app, `tenancy/sql/add_invoice_pdf.sql`):** drawn by `static/js/sale_invoice_pdf.js` with the company's details and ready texts from Settings and the "Notes on the PDF" of the sale; the Description is never printed. Notes post nothing and an invoice keeps the wording it was saved with. Every way to save a sale calls `save_sale_notes` inside its transaction, and a save that changes only the notes must not write the invoice again. See `PROJECT_CONTEXT.md` → The PDF of a sale invoice.
- **Invoices & Bills (`invoices` app, `/invoices-and-bills/`):** one side panel entry with a tab for each thing about invoices, listed in `invoices/tabs.py`. The page has no right or switch of its own: each tab keeps the check it had before it moved, and Allocations keeps `/invoice-allocations/`. Linked Expenses is a tab here, no longer a stock report. Sales Invoices and Purchase Bills only read (`tenancy/sql/add_invoice_lists.sql`); paid and due show only for a company that allocates, and cost and profit only with the Sale-wise Profit right. See `PROJECT_CONTEXT.md` → Invoices & Bills.
- **Daily Closing (`daily_closing` app, `tenancy/sql/add_daily_closing.sql`):** one day's cash, sales and profit, and the cash somebody counted. A closing never posts and never locks a day: an entry made afterwards is found by comparison and shown as "Changed after closing". Keep every rule in the patch, add no trigger, keep every name beginning with `daily_closing`, keep its figures those of the Cash Ledger, the Income Statement and the Company Position, and send profit and balances only to people who may open those reports. The phone app makes its PDF and CSV with the website's own script. See `PROJECT_CONTEXT.md` → Daily Closing.
- **Refusals, dates and who may only look:** a view never shows `str(error)`; it uses `refused_save` or `database_reason` (`financee/db_errors.py`), and a new SQL rule needs its own error code or a line in `PLAIN`. Check typed dates with `financee/entry_dates.py` and typed values with `financee/typed_values.py`. The `view_only_users` group is refused every change. See `PROJECT_CONTEXT.md` → Refusals, dates, refunds and who may only look.
- **Feature switches (`tenancy/features.py`):** every module, report, dashboard widget, PDF, CSV and attachment has a per-company switch, and a new company starts with `default_disabled_features()`. The admin add form and `provision_tenant` write that default plan; the model never does — its `default=list` is frozen in the migration, so companies created in code and the bootstrap "Company One" keep everything on, and existing companies are untouched. Keep `disabled_features` a list of strings (the Phase 3/3B/4 audits parse it), never map `/home/` to a switch (every denial redirects there), keep the shared pickers (`/parties/autocomplete-party`, `/items/autocomplete-item/`) unrestricted, and never write company rows from `post_migrate` (the checkpoint-4B gate needs them byte-identical). HTTP test harnesses must switch on the features they exercise. See `PROJECT_CONTEXT.md` → Per-Company Feature Flags.
- **Module switches on the admin's company page (`tenancy/company_modules.py`):** invoice allocation, linked expenses, shipping on purchase bills and stock locations are not feature switches. Their settings live in the company schema, so the page only reads them and calls the same SQL functions as `manage.py invoice_allocations|landed_cost|stock_locations`, with the admin as actor. Keep every rule in SQL (the form validates with a trial run that is rolled back), keep the `module__shown` marker so a partial post changes no module, and put the caller's search path back after every call. See `PROJECT_CONTEXT.md` → Per-Company Feature Flags.
- **The phone app, Financee Go (`mobile_app/` in Flutter, `mobile/` in Django, `/mobile/`):** it uses the website's own addresses and session, so a new save or report needs no second set of rules. Three locks: `MOBILE_APP_ENABLED` (on since the owner's release; `False` shuts the app for everybody), and two that start shut, the company's tick (`phone_app` in `disabled_features` means the company HAS the app, like `classic_look`; never count it as a feature) and `auth.use_mobile_app`. Never add `/mobile/` to `TENANT_GUARD_EXEMPT_PREFIXES`; only views marked `answers_in_every_state` pass the company checks, and they give no business data. A phone with a PIN keeps what it read, encrypted, to show it without internet; it never saves then, and only addresses that read may stand in `mobile/ahead.py`. Run `scripts/run_mobile_tests.sh` after a change to it. See `MOBILE_APP_PLAN.md` and `PROJECT_CONTEXT.md` → The phone app: Financee Go; no push, company tick or right without the owner's instruction.
- `TENANCY_CROSS_TENANT_ACTIVITY` defaults to **False** (`financee/settings.py`), so the admin user-activity pages are empty unless it is enabled; the comment in `tenancy/apps.py` saying "on by default" is outdated.

## When you change things

Dark mode defaults to dark unless `localStorage['theme']` is explicitly `light`.
Keep the pre-paint scripts in base/login/suspended templates and
`static/js/dark_mode.js` consistent. Run `node tests/test_dark_mode.js` after
theme behavior changes. Use semantic tokens; admin/PDFs keep their fixed theme.

For the dark mode, report email, Spotlight and Team Activity rollout, follow
`FEATURE_PORT_ROLLOUT_PLAN.md`. The owner requires small local commits, an
isolated running Financee build for manual review after each completed feature,
and an explicit push instruction before any push. Stop at each feature gate;
do not begin the next feature while owner review/release approval is pending.
Accounting Plus Inventory is a read-only reference and must not be modified.

Report emails reuse `sale_wise_profit_json(day, day)` unchanged. The tenant
patch adds settings, recipients and durable attempt history; schema version
stays 6. Recheck the saving member's permissions and company subscription at
delivery, reserve before SMTP, and never automatically retry an unknown SMTP
outcome. See `REPORT_EMAIL_RUNBOOK.md` for setup, scheduling, worker lifecycle,
rollback, restore and the isolated Mailpit review environment.

Update `PROJECT_CONTEXT.md` when architecture, routes, permissions, tenant SQL, deployment, env vars, or tests change. Log diagnosed production/setup fixes in `FIXED_ISSUES.md`.


Spotlight uses the request's company only. `spotlight/policy.py` must mirror
source-screen permissions and company switches, including report sub-features.
Keep serial cost/sale/reservation projections separate. Recents persist IDs
only, scoped by company/user, and are revalidated server-side. Use the existing
read endpoints/renderers and report functions; quick actions only prefill.
Run `node tests/test_spotlight.js` and the disposable `test_spotlight.py` suite
for search/link changes. The Phase 3 local authorization and review checkpoint
are recorded in `tests/PHASE3_SPOTLIGHT_REVIEW.md`; no push is authorized.

Team Activity uses tenant-local append-only events and manager permission
`auth.view_team_activity`; analytics access and recording are independent.
Keep recording before tenant reset, preserve successful business transactions
when recording fails, and retain server-derived actors/source permissions.
Never import history during startup. `backfill_team_activity` previews one
company and requires an explicit cutoff plus exact schema confirmation to
execute; production import needs separate owner authorization. See
`TEAM_ACTIVITY_RUNBOOK.md` and `tests/PHASE4_TEAM_ACTIVITY_REVIEW.md`. Run the
activity integration suite only against a disposable review database.

Landed cost (`landed_cost` app, `tenancy/sql/add_landed_cost.sql`) links paid
expenses and per-piece bill shipping to serials. Both per-company options
default to off (`python manage.py landed_cost status --company-id <id>`).
A link never posts: stock value and cost of goods sold stay at purchase price,
and final cost is a reporting figure only. Keep every rule in the patch, keep
the `landed_cost_ui` tags inline so unused pages stay byte-identical, and keep
the eight safeguards and the commit-time shipping check intact. A new
`landed_cost_*` table must also be added to the table sets in
`tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`. See
`LANDED_COST_PLAN.md` and `PROJECT_CONTEXT.md` → Landed cost; no push or
company opt-in is authorized without the owner's instruction.

Stock locations (`stock_locations` app, `tenancy/sql/add_stock_locations.sql`)
record where each serial is and ship stock between a company's locations.
The per-company option defaults to off (`python manage.py stock_locations
status --company-id <id>`; `enable` needs `--starting-location` the first
time, and `--actor` and `--reason`). A location never posts: no journal
entry, no stock movement, no change to a purchase, sale, return, cost or
in-stock flag, and it never blocks a sale, a return or a bill edit. Keep
every rule in the patch, add no trigger and alter no existing object there,
keep every name beginning with `stock_location`, and keep the
`stock_locations_ui` tags inline so unused pages stay byte-identical. The
existing report functions stay untouched: locations reach the stock reports
page through the app's own read requests. A new `stock_location*` table must
also be added to the table sets in `tests/phase24_serial_matrix.py` and
`tests/phase30_additive_upgrade.py`. See `STOCK_LOCATIONS_PLAN.md`,
`tests/STOCK_LOCATIONS_REVIEW.md` and `PROJECT_CONTEXT.md` → Stock locations;
no push or company opt-in is authorized without the owner's instruction.

Automatic serials (`auto_serials` app, `tenancy/sql/add_auto_serials.sql`) let
a company enter purchases, opening stock, sales and returns by item, quantity
and price. The database gives every piece its own serial (`AS-` and ten
digits), never shown to the company, and a sale takes the oldest pieces first,
so the serial engine, the books and first-in-first-out cost stay those of any
serial company. A sale line has an optional typed serial for each piece, kept
as a note. The Income Statement of every company, not only of such a one,
subtracts the cost of goods sold (`auto_serial_income_statement`), not the
period's purchases; `monthly_income_statement` stays and no screen asks it. The per-company option defaults to
off (`python manage.py auto_serials status --company-id <id>`) and switches
only while the company has no stock documents; while it is on, Draft Invoices, stock locations,
shipping on purchase bills and invoice allocation are refused. Keep every rule
in the patch, add no trigger and alter or replace no existing object there,
keep every name beginning with `auto_serial`, word every refusal in items and
quantities, and never let a generated serial reach a screen, PDF, CSV, message
or search result. The `auto_serials_lines` and `auto_serials_reports` tags
render nothing for other companies, so their pages stay byte-identical. A new
`auto_serial*` table must also be added to the table sets in
`tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`. The
serial test harnesses leave such a company to `tests/suite/test_auto_serials*.py`.
See `AUTO_SERIALS_PLAN.md`, `tests/AUTO_SERIALS_REVIEW.md` and
`PROJECT_CONTEXT.md` → Automatic serials; no push or company opt-in is
authorized without the owner's instruction.

Serial items and quantity items in one company (`auto_serial_items` app,
`tenancy/sql/add_auto_serial_items.sql`) let a new company keep some items by
serial number and others by quantity, chosen on each item ("By serial number"
or "By quantity") and fixed from the item's first purchase. It is one serial
engine underneath, not a company type and not an inventory mode: a line of an
item kept by quantity is given generated serials (`AS-` and ten digits) after
the view's own checks, saved by the unchanged serial functions with the oldest
pieces sold first, and shaped back into item and quantity on the way out. The
per-company option defaults to off (`python manage.py auto_serial_items status
--company-id <id>`), switches only while the company has no stock documents,
and never shares a company with automatic serials, stock locations or Draft
Invoices; shipping on purchase bills, linked expenses and invoice allocation
work with it. Keep every rule in the patch, add no trigger and alter or
replace no existing object there, keep every name beginning with
`auto_serial_items`, word a refusal about a quantity line in items and
quantities, and never let a generated serial reach a screen, PDF, CSV,
message, email or search result: every answer passes
`auto_serial_items.state.at_the_door` in the tenant middleware, and the tests
fail if it ever has to take one out. A new report or lookup that shows a
serial needs a reader that leaves the generated ones out. The
`auto_serial_items_ui` tags render nothing for other companies, so their pages
stay byte-identical. A new `auto_serial_items*` table must also be added to
the table sets in `tests/phase24_serial_matrix.py` and
`tests/phase30_additive_upgrade.py`. The serial test harnesses leave such a
company to `tests/suite/test_auto_serial_items*.py`. See
`AUTO_SERIAL_ITEMS_PLAN.md`, `tests/AUTO_SERIAL_ITEMS_REVIEW.md` and
`PROJECT_CONTEXT.md` → Serial items and quantity items in one company; no push
or company opt-in is authorized without the owner's instruction.
