# Fixed Issues

This file records production/setup issues that were diagnosed and fixed, including the root cause, code or SQL changes, and verification steps.

## 2026-10-24: Purchase Line Items Squeezed Comments and Overflowed Small Screens

Multitenant retained the old five-column purchase row (minimum 780px before
padding/gaps), a 205px fixed serial input and vertically stacked actions.
Those purchase-specific rules occurred after the responsive rules and won on
phones too. Comments collapsed into the remaining serial-column space, while
many serials made a very tall row. An extra empty grid child also consumed
space in both new and loaded rows.

Accounting's current purchase screen instead gives item/price/quantity their
own tier, with full-width serial/comment pairs beneath and wrapping actions.
The local Multitenant fix adapts that layout in both row builders, keeps
comments at 100px, lets serials use the remaining pair width, and places
purchase breakpoint overrides after the desktop rules. The new empty serial
counter changes presentation only; quantity still counts filled serial inputs.
The Add Item Row button follows the rows. Coarse-pointer controls use 44px
targets and 16px input text. Semantic theme tokens remain in use.

Financee's separate credit/cash radio controls and vendor/date grid remain;
Accounting's different type selector and GST controls are not imported.
No posting, validation, autocomplete, tenant SQL or PDF calculation changes.
The intentional UI byte pin moves with this correction; financial and SQL
integrity anchors remain unchanged. Browser verification uses isolated
synthetic Financee data and read-only source-derived Accounting layout
snapshots, never Accounting's database or deployment.

The live corrected Financee form was checked at 320, 390, 768, 1024, 1280 and
1440px with no input/button/row overflow. Comments remain 100px. New and
loaded rows, item selection, bulk duplicates, serial add/remove, keyboard
entry, totals, cash/credit and both themes passed browser verification without
saving a purchase. Source/hygiene/theme and Django checks passed; see
`tests/PURCHASE_UI_SIZING_REVIEW.md`. This correction remains local pending
owner review, with no push or production deployment.

## 2026-10-24: Worker Rollback Test Assumed Ripgrep on the CI Runner

The first cumulative feature push (`6942f6e`, workflow `40109251996`) failed
the static-check job at `tests/test_report_worker_lifecycle.sh:21` with
`rg: command not found` (exit 127). The local developer environment had ripgrep,
so the existing rollback simulations passed locally while the runner failed
before their assertions could complete. Django and frontend checks had passed.

The test now uses standard `grep -Fq` for literal assertions and `grep -Eq`
for the one regular-expression assertion. This keeps all worker start/stop,
health and old-image rollback expectations intact without installing another
runner dependency. Application and production helper behavior are unchanged.
The original failure was reproduced with a system-only PATH excluding ripgrep;
the corrected script passes in that same environment.

## 2026-09-26: Sidebar Hid Sales Reports From Most Report Permissions and Showed an Empty Inventory Badge

### Symptoms

Two defects in the tenant sidebar (`templates/base/base.html`), found while
auditing the README against the code:

1. A user granted only some of the sales-report permissions (for example only
   *Sales Trend* or *Invoice Register*) saw no **Sales Reports** link in the
   sidebar, although `/sales-reports/` itself opened for them.
2. Every tenant page showed an empty badge with a barcode icon under the
   company name (`aria-label="Inventory mode"`).

### Root Cause

1. The link's condition ended in a literal placeholder:
   `{% if perms.auth.can_view_sales_summary or perms.auth.can_view_product_profitability or ... %}`.
   Django parses `...` as a variable, which resolves to an empty string
   (false), so only the first two of the eight `SALES_REPORT_PERMS` counted.
   The route guard in `financee/security.py` correctly accepts any one of all
   eight (mode `any`).
2. The badge rendered `request.tenant_company.get_inventory_mode_display`. That
   method went away with `Company.inventory_mode` in the serial-only
   consolidation, and Django renders a missing attribute as an empty string,
   so the badge stayed on screen with no text.

### Fix

- The condition now lists all eight `SALES_REPORT_PERMS`, with a comment
  pointing at `financee/security.py`.
- The inventory-mode badge is removed; there is no inventory mode left to
  display.
- `tests/phase2_serial_runtime_removal_contracts.py` now fails if any
  `SALES_REPORT_PERMS` entry is missing from the sidebar condition (or the
  condition contains `...`), and if `inventory_mode` appears in `base.html`.
  `base.html` is excluded from the UI byte-identity pin, so no hash changed.

Template only: no SQL, schema version, migration or static-file change.

### Verification

- The old and new templates were rendered with Django 6.0.6 for each of the
  eight permissions on its own. The old template hid the link for six of them;
  the new one shows it for all eight, and still hides it with no sales-report
  permission or when the `sales_reports` feature is switched off. The old
  template rendered the empty badge; the new one does not and still shows the
  company name.
- The two new contract checks pass on the fixed tree and fail against the old
  `base.html`. All 13 database-free contract scripts from the CI `checks` job
  pass.

**Deployed to production 2026-09-26** (19:18 UTC) as
`53a12e0966f6519e8372f652b215c85b71fc31c3` (pushed directly to `main`,
workflow run `36264512993`), replacing
`3c50327197e55cb7a35f585c239e9d48265fdc4c`. All 15 gate, staging and publish
jobs passed first. The Phase 30 controller then passed every gate: preflight
before and after (`tenant_company_1`, serial v6, identical contract
fingerprint), the continuity comparison across all tenant balances, health
through nginx, and the latency / 5xx / CPU / memory thresholds. No rollback
was triggered. The tenant SQL step reported
`ok -> tenant_company_1 (serial v6)`; no tenant SQL changed in this release.

## 2026-09-16: Expense Parties Counted as Receivables on the Dashboard

### Symptoms

Paying an ordinary shop expense — rent, salaries, a utility bill — made that
expense head appear on the dashboard as a customer who owed the business
money. The Smart Alerts popup raised entries such as:

```text
Risky Customer: Staff Salaries
High receivable PKR 165000.00 with no payment received in the last 45 days.

Stale Receivable: Shop Rent
Balance PKR 85000.00 - last activity 12 days ago.
```

`fn_dash_receivables_aging` counted the same amounts in its aging buckets and
in `total_overdue_amount` / `total_medium_amount` / `total_fresh_amount`, so
the dashboard's receivables totals were overstated by the value of every
expense paid.

Found while seeding realistic demo data for the user guide; reproduced on a
fresh serial tenant.

### Root Cause

`add_party_from_json` wires an **Expense** party with *both* `ar_account_id`
(the shared Accounts Receivable account) **and** `ap_account_id` (its own newly
created Expense chart-of-accounts row). That is correct: `make_payment` then
debits the Expense account and credits Cash, tagging the line with the expense
party's id.

`vw_dash_party_ar_balance` summed **every** journal line carrying a party id,
regardless of which account the line was posted to, and admitted any party
whose `ar_account_id` was not null:

```sql
WHERE (p.ar_account_id IS NOT NULL)
GROUP BY ...
HAVING (COALESCE(sum(jl.debit) - sum(jl.credit), 0) > 0)
```

So the expense debit was counted as a receivable. Inspecting a real tenant made
the shape of the bug obvious:

| party_type | account its party-tagged lines hit | `= ar_account_id` |
|---|---|---|
| Customer | Accounts Receivable | always |
| Both | Accounts Receivable | always |
| Expense | its own Expense account | never |
| Vendor | Accounts Payable | n/a (`ar_account_id` is NULL) |

**Not affected:** `get_accounts_receivable_json_excluding` reads
`vw_trial_balance` and already filtered `type NOT ILIKE '%Expense%'`, so the
Accounts Receivable *report* was always correct. Only the dashboard was wrong,
which is why this survived so long — the two surfaces disagreed and nobody
compared them.

### Fix

Added `tenancy/sql/fix_dashboard_expense_receivables.sql` (idempotent; folded
into `tenancy/sql/tenant_template.sql`,
`tenancy/sql/production_hardening.sql` and `build_multitenant_db.sql`). The view
is constrained to lines actually
posted to the party's own receivables account:

```sql
WHERE (p.ar_account_id IS NOT NULL)
  AND (jl.account_id = p.ar_account_id)
```

This is deliberately an **account** test rather than `party_type <> 'Expense'`,
so the rule stays correct if a new party type is ever added. Customer and Both
parties are untouched (all their party-tagged lines are already on the AR
account); Vendors were already excluded.

Both consumers of the view — `fn_dash_smart_alerts` (the "Stale Receivable" and
"Risky Customer" alerts) and `fn_dash_receivables_aging` — are fixed by the
view change alone and needed no edit.

**Behaviour note.** For a *Both* party the view previously netted receivable
against payable, because it summed every line. It now reports only what they
owe, which is what a receivables view should show; their payable is still
reported by the payables report and the trial balance.

### Verification

On an isolated seeded stack (never production):

```bash
./fc.sh exec -T web python tests/suite/test_reports.py      # before: 61/65, 4 FAIL
./fc.sh exec -T web python manage.py apply_sql_all_tenants \
    tenancy/sql/fix_dashboard_expense_receivables.sql
./fc.sh exec -T web python tests/suite/test_reports.py      # after: 65/65
```

The four new checks in `tests/suite/test_reports.py`
(`_receivables_exclude_expenses`) fail against the old view and pass against
the new one, covering the view, `fn_dash_smart_alerts` and
`fn_dash_receivables_aging`, plus a guard that a genuine credit customer is
still reported.

Full regression after the patch: `tests/suite/run_all.py` **ALL MODULES
PASSED** (21 modules, including the phase gates), `tests/test_system.py` 0
failures, `tests/test_transaction_lifecycle_deep.py` fully passed,
`manage.py release_preflight` OK. Customer balances were byte-identical before
and after (Hassan Traders 1,111,600.00), confirming the change is surgical. A
tenant provisioned fresh from the updated template carries the fixed view;
rerunning `production_hardening.sql` on an already-patched tenant is a no-op.

**Deployed to production 2026-09-16** as
`3c50327197e55cb7a35f585c239e9d48265fdc4c` (PR #2, workflow run
`35116450398`), replacing `39dc506d610e930531271ef4e7c0a48a4d06ef80`. The
Phase 30 controller passed every gate: preflight, the pre/post continuity
fingerprint comparison across all tenant balances, health through nginx, and
the latency / 5xx / CPU / memory thresholds. No rollback was triggered. The
tenant SQL step reported `ok -> tenant_company_1 (serial v6)`, confirming the
fix rolled out with the schema version unchanged.

### Why there is no schema version bump

The first attempt bumped the tenant schema version to 7, following the
precedent of the v3/v4/v5 behaviour fixes. CI rejected it, and the reason is
worth recording: three separate places pin the serial schema version, and one
of them is
`serial_only_phase3_cleanup.registry`, which requires every tenant to be at
**exactly** version 6 before it will act. `operate()` routes *all* actions
through that guard — including `--action restore`, the Phase 3B reversal path
that `CLAUDE.md` says must be preserved. Bumping to 7 would therefore have left
a booby trap in disaster recovery: the reversal would refuse to run on a
production database until somebody edited a guarded, hash-pinned maintenance
command under incident pressure.

The bump bought nothing here. This change replaces one reporting view and is
compatible in both directions, and `production_hardening.sql` already applies
it to every tenant on every container start. The version gate exists for schema
changes that code depends on structurally; a reporting view is not one.

Two version pins were nevertheless made robust while investigating, because
both were latent bugs that would desync on any future bump:
`tests/phase0_serial_only_discovery_contracts.py` and
`serial_only_phase3_audit` now read the expected version from
`settings.TENANT_SCHEMA_VERSION` instead of a hardcoded literal (as the Phase 0
audit already did). `serial_only_phase3_cleanup` was deliberately left
untouched so its reviewed-source hash pin stays intact.

## 2026-07-27: Phase 28 Recovery Rehearsal Isolation and Portable Evidence

### Symptoms

The first disposable recovery source web container could not authenticate to
its database even though Compose was invoked with an isolated `--env-file`.
An interrupted retry also reused its constant local project volumes, and the
encrypted bundle sidecar named a temporary absolute path. The older Phase 27
stack helper also overwrote `deploy/.env` during local runs without restoring
the caller's file.

### Root causes

- Compose `--env-file` supplies substitution values but does not replace a
  service-level `env_file: .env`.
- A constant local project name makes interrupted disposable volumes reusable.
- `sha256sum` was initially invoked with the temporary absolute bundle path.
- The Phase 27 helper wrote its CI environment directly to `deploy/.env`.

### Fix and verification

- The rehearsal creates explicit source/restore service env-file overrides.
- Local project names include the process ID; CI uses `GITHUB_RUN_ID`.
- Sidecars contain only the relocatable bundle basename.
- The Phase 27 helper now saves and restores an existing `deploy/.env` (or
  removes its temporary file when none existed).
- The complete rerun passed in 163 seconds, restored in 43 seconds, rejected
  deliberately corrupted ciphertext, verified two serial schemas and restored
  media, provisioned quantity v22, ran the previous image against forward
  migrations, returned to the current image, and passed rollback simulation.

## 2026-07-25: Phase 1 Baseline Exposed a False-Green HTTP Harness and Fresh-Database Index Drift

### Symptoms

The comprehensive suite passed on a fresh isolated two-tenant stack, but the
separate `tests/test_http.py` harness printed 66/66 endpoint failures (all
tenant-guard 403 responses) and still exited with status 0. In the same fresh
stack, `tenant_company_1` had only 36 indexes while the newly provisioned
`tenant_company_2` had 86.

### Root Causes

1. The standalone HTTP harness looked for a user literally named `user1`, then
   fell back to the superuser. Fresh CI creates `ci_user1`, while the superuser
   intentionally has no tenant membership. The tenant middleware correctly
   denied every business route. Unlike `tests/suite/test_http.py`, the legacy
   harness did not attach a temporary membership.
2. The harness printed failures but never returned a non-zero process status,
   so CI treated the failing HTTP stage as green.
3. The 50 secondary indexes from `tenant_indexes.sql` were present at the end
   of `tenant_template.sql`, so tenants provisioned at runtime received them.
   The bootstrap tenant from `build_multitenant_db.sql` did not. Deploy scripts
   apply the index patch later, but the web entrypoint/CI startup path ran only
   `production_hardening.sql`, leaving the first tenant unindexed during CI and
   on a fresh startup before a deploy-script pass.

### Fix

- `tests/test_http.py` now uses the superuser with a temporary membership in
  the first active provisioned company, removes only the membership it created,
  and exits non-zero when any endpoint fails.
- `deploy/entrypoint.sh` now applies the idempotent `tenant_indexes.sql` patch
  after tenant hardening on every web-container start.

### Verification

- The repaired standalone HTTP harness exercises all 66 endpoints successfully
  on a fresh isolated tenant and returns status 0.
- Applying `tenant_indexes.sql` to both fresh tenants is idempotent and brings
  the bootstrap tenant to the same required secondary-index set as a tenant
  provisioned from `tenant_template.sql`.
- The comprehensive suite, SQL business-function harness, and deep transaction
  lifecycle suite remain green; full baseline details are recorded in
  `tests/PHASE1_BASELINE_RESULTS.md`.

## 2026-07-08: Freshly Provisioned Tenants 403'd Until the Next Container Restart (missing v6 bump in tenant_template.sql)

### Symptoms

The first CI run failed with "No active tenant memberships found." /
tenant-guard 403s ("No active company is assigned to this user.") against the
tenant that CI provisioned at runtime — while the same suite passed locally.

### Root Cause

When `add_document_attachments.sql` was folded into `tenant_template.sql`, the
`document_attachments` table was copied but its **schema version bump to 6 was
not**: the template's highest bump was `GREATEST(version, 5)`. A tenant
provisioned from the template therefore sat at version 5 while the middleware
requires `TENANT_SCHEMA_VERSION` (6) and returned 403 for its users. Locally
the bug was invisible because `deploy/entrypoint.sh` reruns
`production_hardening.sql` (which bumps to 6) on every container start — so
the window only existed for tenants provisioned *between* restarts. In CI the
second tenant is provisioned after startup, exposing it immediately.
(`add_document_attachments.sql` and `build_multitenant_db.sql` both had the
bump; only the template copy was missing it.)

### Fix

Added the `UPDATE tenant_schema_version ... GREATEST(version, 6)` bump to the
attachments section of `tenancy/sql/tenant_template.sql`. Verified by
provisioning a throwaway schema from the updated template: it reports
version 6 immediately. Existing tenants were never affected (hardening had
already bumped them).

CI itself gained `tests/ci_bootstrap.py`, which creates one tenant user +
membership per active company, because the suite discovers tenants through
`tenancy_membership` — a freshly seeded database has companies but no users.

## 2026-07-08: CSV Export Button Survived the excel_export Feature Switch (JSON double-encoding)

### Symptoms

With the new per-company feature flags, disabling **CSV / Excel export** in the
admin removed the template-rendered CSV buttons, but the **JS-injected**
toolbars (Accounts/Stock report pages build their toolbar in
`accounts_reports.js` / `stock_reports.js` after each report render) still
showed a fully working CSV button — even in an incognito window, so it was not
browser cache.

### Root Cause

`tenancy.context_processors.company_features` pre-serialized the feature map
with `json.dumps()` and passed that **string** to the `json_script` template
filter in `base.html`. `json_script` JSON-encodes whatever it receives, so the
map was double-encoded: `JSON.parse` in the browser returned a *string*, not
an object. `window.FinanceeFeatures["excel_export"]` was therefore
`undefined`, and `financeeFeatureEnabled()` — which deliberately fails open
for unknown keys — reported every feature as enabled. Server-side rendering
(sidebar, template-gated buttons, middleware URL blocking) uses the `features`
dict directly and was unaffected, which made the page look "half gated".

The test suite missed it because the Django test client never executes JS,
and the server-side substring assertions matched the escaped string too.

### Fix

- `tenancy/context_processors.py` now exposes only the raw `features` dict;
  `templates/base/base.html` passes that dict straight to
  `json_script` (which performs the one and only serialization).
- `tests/suite/test_feature_flags.py` now asserts the page embeds a JSON
  **object** (the literal substring `"excel_export": {"enabled": ...` — a
  double-encoded string would have `\"`-escaped quotes), in both the enabled
  and disabled states, so this class of bug fails the suite.

### Verification

`tests/suite/test_feature_flags.py` — 76/76 (includes the two new
double-encoding guards); rendered `/accountsReports/stock-summary/` as a
Company_2 member and confirmed the embedded `financee-features` script starts
with `{` and carries `"excel_export": {"enabled": false`.

## 2026-07-08: 502 Bad Gateway After Rebuilding Only the web Container

### Symptoms

After `docker compose up -d --build web`, browsing `http://localhost/`
returned `502 Bad Gateway (nginx)`, while the web container was healthy and
answering its own healthcheck.

### Root Cause

Nginx resolves the `web` upstream hostname **once at startup**. Recreating the
web container gives it a new internal Docker IP; the long-running nginx
container kept proxying to the old IP (`connect() failed (111: Connection
refused) ... upstream: "http://172.19.0.3:8000"` in `logs nginx`).

### Fix / Operational Rule

Restart nginx whenever the web container is recreated:

```bash
docker compose -f deploy/docker-compose.yml restart nginx
```

Diagnosis recipe: `ps` (is web healthy?), `logs --tail=100 web` (backend
tracebacks?), `logs --tail=50 nginx` (stale-upstream connection refused =
this issue).

**Permanent fix applied later the same day** (with the CI/CD work): the static
`upstream` block in `deploy/nginx/financee.conf` was replaced with
`resolver 127.0.0.11 valid=10s` + a variable `proxy_pass`, so nginx re-resolves
the `web` hostname at request time. Verified by force-recreating the web
container without touching nginx: port 80 answered 200 within 5 seconds
(previously a permanent 502 until an nginx restart). The `restart nginx` rule
above is now only needed on stacks without the updated config.

## 2026-07-03: Cash-Party Feature Ported to All Tenants (last drift item healed)

### Symptoms

The cash-party feature (`parties.is_cash`, `get_cash_party_id`, cash-aware
journal builders) existed only on `tenant_company_2` (deferred item #5 of the
2026-07-01 drift heal; tracked in `todo.md`). On `tenant_company_1`:

- The cash sale/purchase path in `sale/views.py` / `purchase/views.py` calls
  `get_cash_party_id(...)` and reads `COALESCE(is_cash,false)` unconditionally,
  so submitting a cash sale/purchase **errored** (the function and column did
  not exist) — worse than the silent AR/AP misclassification originally feared.
- The invoice-description feature was also missing (no `description` columns on
  `salesinvoices`/`purchaseinvoices`/`salesreturns`/`purchasereturns`; older
  `get_current_*` fetchers read `je.description`), and the views' description
  `UPDATE` would fail.

### Root cause

`add_cash_transactions.sql`, `add_cash_party_ledger.sql`, and
`add_invoice_description.sql` were applied to `tenant_company_2` but never to
`tenant_company_1` — classic tenant drift. The port had been deferred over fear
that replaying `add_cash_transactions.sql` would overwrite integrity-fixed
functions. Live-DB inspection (pg_get_functiondef diffs on both tenants) showed
the fear was moot: **no integrity patch redefines the four `rebuild_*` journal
builders or `detailed_ledger`/`detailed_ledger2`** — the COGS-reflow fix only
*calls* `rebuild_sales_journal`. The cash-aware bodies live on
`tenant_company_2` were byte-identical to the patch files and already pass the
full suite + deep lifecycle together with the integrity guards.

### Fix

Added `tenancy/sql/fix_cash_party_port.sql` (idempotent; folded into
`tenant_template.sql`, `production_hardening.sql`, and
`build_multitenant_db.sql`; tenant schema version bumped to **5**):

1. Invoice-description prerequisite: the four `description` columns and the
   four read-only `get_current_*` fetchers (from `add_invoice_description.sql`).
2. `parties.is_cash` + `get_cash_party_id(kind)`.
3. The four cash-aware `rebuild_*` journal builders (bodies proven on
   `tenant_company_2`).
4. Cash-aware `detailed_ledger` / `detailed_ledger2` (also carry the
   description enrichment).
5. Eager seeding of the "Cash Sale" / "Cash Purchase" sentinel parties.
6. **Pre-flag journal backfill** (added after the port, same day): documents of
   a cash party posted *before* the party carried `is_cash = true` had journals
   with party AR/AP lines instead of Cash lines. They were invisible to the
   cash-party ledger (which reads Cash-account lines of the party's documents)
   and left a residual, never-collectable party balance (`Cash Sale` on
   `tenant_company_1` sat at +500 AR). The patch rebuilds the journal of every
   cash-party document whose journal still carries a party-tagged line — a
   balance-sheet-neutral swap (AR/AP → Cash) that is a no-op on later runs.
   Symptom that surfaced it: the Detailed Ledger for "Cash Sale"/"Cash
   Purchase" appeared to show only returns. (Also note: seeded test invoices
   carry fixture dates in 2025 while returns default to `CURRENT_DATE`, so a
   date range starting in 2026 legitimately excludes those invoices.)

`tests/suite/test_sales.py` now asserts the cash path unconditionally on every
tenant (feature-detection branch removed) and checks the sentinel parties and
`get_cash_party_id` resolution.

### Verification

```bash
docker compose -f deploy/docker-compose.yml exec -T web \
  python manage.py apply_sql_all_tenants tenancy/sql/fix_cash_party_port.sql
docker compose -f deploy/docker-compose.yml exec web python tests/suite/run_all.py
docker compose -f deploy/docker-compose.yml exec web python tests/test_transaction_lifecycle_deep.py
```

Result: suite `ALL MODULES PASSED` (both tenants at 60/60 reports, 30/30 sales
including the cash path on each; 70/70 HTTP); deep lifecycle fully passed on
both tenants; the updated `tenant_template.sql` builds cleanly in a throwaway
schema; the updated `production_hardening.sql` reruns cleanly on both tenants
(it self-heals this feature on container start). Both tenants report
`tenant_schema_version = 5` and 2 seeded cash parties.

## 2026-07-01: Full-System Test Suite Added; Tenant Schema Drift Diagnosed

### Summary

A comprehensive test suite was added under `tests/suite/` covering every domain
(parties, items, purchases, sales, returns, cash movement, opening cash/stock,
owner equity, month close), every report (accounts, stock, serial, sales
analytics, monthly, dashboard functions + views), and the HTTP endpoint layer.
It runs against every active tenant and asserts real accounting invariants
(double-entry balance, party balances, COGS, stock/serial coherence). Latest
run: **ALL MODULES PASSED** (570 real checks across both tenants).

Run it with:

```bash
docker compose -f deploy/docker-compose.yml exec web python tests/suite/run_all.py
```

Details and per-module counts are in `tests/suite/RESULTS.md`.

### Tenant schema drift — diagnosed and healed

The suite surfaced that several idempotent `tenancy/sql/` patches had been applied
to one tenant but not the other. These were healed by
`tenancy/sql/fix_tenant_drift.sql` (idempotent; applied to all tenants and folded
into `tenant_template.sql`, `production_hardening.sql`, and
`build_multitenant_db.sql`; tenant schema version bumped to 4).

1. **Fixed** — `create_purchase_return` on `tenant_company_1` had **no in-stock
   guard**: a sold serial could be purchase-returned and serials double-returned
   (`tenant_company_2` already blocked both). The guard was added on all tenants.
   A fresh `CREATE OR REPLACE` was used rather than replaying the historical
   `fix_return_serial_integrity.sql`, because that older patch also redefines
   `create_sale_return`/`update_sale_return` and would have regressed the later
   sale-return lifecycle guards.
2. **Fixed** — `item_transaction_history(text)` (1-arg) was ambiguous on
   `tenant_company_1` (a 3-arg-with-defaults variant collided). The redundant
   1-arg overload was dropped; the 3-arg defaulted form covers 1-arg calls, as on
   `tenant_company_2`.
3. **Fixed** — `get_item_names_like` was broken on PostgreSQL 16 (ambiguous
   `item_name`) on both tenants; the column is now qualified. (It is not used by
   the active item autocomplete, which runs an inline query, but is now correct.)
4. **Not a report** — `item_history_view` existed only on `tenant_company_1` and
   was hardcoded to `%iPhone 15 Pro%` (a debug artifact). It is left in place and
   excluded from the suite rather than replicated.
5. **Deferred** — the cash-party feature (`parties.is_cash`, `get_cash_party_id`)
   is absent on `tenant_company_1`. Porting it means replaying
   `add_cash_transactions.sql`, which redefines `rebuild_*` journal functions and
   risks regressing the transaction-integrity fixes, so it was intentionally left
   for a dedicated migration. The suite feature-detects and exercises the cash
   path only where the feature is present.

### Verification

```bash
docker compose -f deploy/docker-compose.yml exec -T web \
  python manage.py apply_sql_all_tenants tenancy/sql/fix_tenant_drift.sql
docker compose -f deploy/docker-compose.yml exec web python tests/suite/run_all.py
docker compose -f deploy/docker-compose.yml exec web python tests/test_transaction_lifecycle_deep.py
```

Result: suite `ALL MODULES PASSED` with 0 `XFAIL`; deep lifecycle 2702/2702 on
both tenants; the folded `tenant_template.sql` builds cleanly.

## 2026-07-01: Transaction Integrity Guards (delete_purchase, qty vs serials, COGS reflow)

### Symptoms

A deep coverage review of the sale / purchase / sale-return / purchase-return
lifecycle found three latent data-integrity defects. Each was reproduced on both
`tenant_company_1` and `tenant_company_2` with a non-persistent probe and then
encoded in `tests/test_transaction_lifecycle_deep.py`.

1. Deleting a purchase invoice whose serial had already been sold succeeded and
   silently destroyed the sale.
2. A sale with a `qty` that did not match the number of serials was accepted,
   charging the customer for a different quantity than was shipped.
3. After the supported price-only purchase edit, a later sale return recorded a
   different cost basis than the sale's COGS, drifting inventory/COGS.

### Root Cause

1. `soldunits_unit_id_fkey` is `ON DELETE CASCADE`, and `delete_purchase` deleted
   `PurchaseUnits` unconditionally, so the `SoldUnits` rows were cascade-deleted
   while the `SalesInvoice` and revenue journal survived — an orphaned sale with
   destroyed COGS and stock. Unlike `update_purchase_invoice`, `delete_purchase`
   had no guard.
2. `create_sale` / `update_sale_invoice` set `SalesItems.quantity` and
   `total_amount` from the payload `qty` while shipping only the listed serials.
   Revenue and units shipped diverged; the trial balance still balanced, hiding
   the discrepancy.
3. `update_purchase_invoice` rebuilt only the purchase journal. The sale's COGS
   stayed frozen at the original cost while the return recaptured cost from the
   edited `PurchaseItems.unit_price`.

### Fix

Added `tenancy/sql/fix_transaction_integrity_guards.sql` (idempotent) and folded
the same SQL into `tenancy/sql/tenant_template.sql`,
`tenancy/sql/production_hardening.sql`, and `build_multitenant_db.sql`. Tenant
schema version bumped to 3.

- New `assert_purchase_invoice_deletable(...)`; `delete_purchase` blocks when any
  serial has sale or purchase-return history.
- `create_sale` / `update_sale_invoice` reject a `qty` that does not equal the
  number of serials supplied.
- `update_purchase_invoice` rebuilds the journal of every sale that consumed a
  unit from the edited purchase, keeping COGS in sync with the corrected cost.

### Verification

Applied to both tenants and re-ran the deep suite:

```bash
docker compose -f deploy/docker-compose.yml exec -T web \
  python manage.py apply_sql_all_tenants tenancy/sql/fix_transaction_integrity_guards.sql
docker compose -f deploy/docker-compose.yml exec -T web python tests/test_transaction_lifecycle_deep.py
```

Result:

```text
tenant_company_1: 2702/2702 real checks passed
tenant_company_2: 2702/2702 real checks passed
PASSED: all deep lifecycle checks passed.
```

`test_system.py` (111/111 per tenant), `test_returns_full.py` (21/21), and
`test_cash.py` (20/20) still pass. The updated `tenant_template.sql` was verified
to build cleanly in a throwaway schema. `production_hardening.sql` runs on every
container start, so existing tenants self-heal.

### Note (out of scope)

`tests/test_return_fix.py` has one pre-existing failing assertion unrelated to
this change: it greps for the message "not sold to this customer" when updating a
re-sold sale return, but the sale-return hardening already returns "…has since
been re-sold. Reverse the later sale first." The stale substring should be
updated separately.

## 2026-07-01: Tenant Login Redirect Loop and Admin Login Regression

### Symptoms

- A normal company user could sign in, but the browser showed:

```text
This page isn't working
localhost redirected you too many times.
ERR_TOO_MANY_REDIRECTS
```

- The web logs repeated this pattern:

```text
GET /home/ 302
GET /authentication/login/ 302
GET /home/ 302
GET /authentication/login/ 302
```

- After the redirect-loop prevention change, signing in as `admin` showed:

```text
No active company is assigned to this user.
```

instead of opening the admin panel.

### Root Cause

There were two related issues.

First, the existing bootstrapped tenant schema `tenant_company_1` had business tables but did not have the tenant schema version marker:

```sql
tenant_schema_version
```

`TenantSchemaMiddleware` checks `tenant_schema_version` for authenticated tenant users. When the table is missing, the middleware treats the tenant as inactive or outdated.

The resulting loop was:

1. User signs in successfully.
2. Login redirects the authenticated user to `/home/`.
3. Middleware rejects `/home/` because the assigned tenant schema is not version-valid.
4. Middleware redirects to `/authentication/login/`.
5. Login view sees an already-authenticated user and redirects back to `/home/`.
6. Browser repeats until it reports too many redirects.

Second, the login page used AJAX and always redirected successful logins to `/home/`. Staff/admin users without a company should go to `/admin/`, but the frontend ignored that distinction.

### Fix

#### Bootstrap SQL

`build_multitenant_db.sql` now creates and seeds `tenant_schema_version` inside the example tenant schema before resetting `search_path` to `public`:

```sql
CREATE TABLE IF NOT EXISTS tenant_schema_version (
    id boolean PRIMARY KEY DEFAULT true,
    version integer NOT NULL,
    applied_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT tenant_schema_version_singleton CHECK (id)
);

INSERT INTO tenant_schema_version (id, version)
VALUES (true, 1)
ON CONFLICT (id) DO UPDATE
SET version = GREATEST(tenant_schema_version.version, EXCLUDED.version),
    applied_at = CURRENT_TIMESTAMP;
```

This prevents fresh Docker databases from bootstrapping an invalid `tenant_company_1`.

#### Existing Tenant Self-Healing

`deploy/entrypoint.sh` now applies the existing idempotent hardening patch after public Django migrations:

```bash
python manage.py apply_sql_all_tenants tenancy/sql/production_hardening.sql
```

This repairs older tenant schemas on container start. The patch is safe to rerun because it uses idempotent SQL patterns.

#### Redirect Loop Prevention

`financee/security.py` changed `tenant_required_response()` so authenticated users with invalid tenant state receive a stable HTTP 403 response instead of being redirected to login.

This prevents authenticated users from bouncing between `/home/` and `/authentication/login/`.

#### Correct Admin Login Redirect

`authentication/views.py` now returns `redirect_url` in successful AJAX login responses:

- Staff/admin user without an active company: `/admin/`
- Normal tenant user: `/home/`

`templates/authentication_templates/login_template.html` now uses `data.redirect_url` instead of always sending users to `/home/`.

### Verification

Rebuild and restart:

```powershell
docker compose -f deploy\docker-compose.yml up -d --build
```

Check startup logs:

```powershell
docker compose -f deploy\docker-compose.yml logs --tail=80 web
```

Expected log lines:

```text
[entrypoint] applying required tenant hardening SQL ...
applying 'tenancy/sql/production_hardening.sql' to 1 schema(s).
  ok   -> tenant_company_1
Done. 1 succeeded, 0 failed.
```

Verify tenant version:

```powershell
docker compose -f deploy\docker-compose.yml exec -T db psql -U financee -d financee -c "set search_path to tenant_company_1, public; select * from tenant_schema_version;"
```

Expected result includes:

```text
id | version
t  | 1
```

Run Django checks:

```powershell
docker compose -f deploy\docker-compose.yml exec -T web python manage.py check
```

Expected:

```text
System check identified no issues (0 silenced).
```

Confirmed behavior:

- `user1` reaches `/home/` with HTTP 200.
- `admin` login response points to `/admin/`.
- Authenticated users with invalid/no tenant state receive HTTP 403 instead of a redirect loop.

### Operational Notes

- Clearing browser cookies for `localhost` or using a private window may be needed after a previous redirect loop.
- Public Django migrations do not update tenant business schemas. Tenant SQL patches must be applied through:

```bash
python manage.py apply_sql_all_tenants tenancy/sql/<patch>.sql
```

- For Docker deployments, required tenant patches should remain idempotent if they run from `deploy/entrypoint.sh`.

## 2026-07-01: Legacy Profit Reports UI Removed

### Symptoms

The sidebar still exposed an outdated `Profit Reports` section even though its replacements already existed in other parts of the application.

The retired page contained:

- Company Valuation
- Sale-wise Profit

### Root Cause

The legacy page remained wired into the sidebar, URLconf, views, template, and JavaScript after replacement reporting surfaces were added.

Replacement coverage now lives in:

- Dashboard Sales & Profit widgets
- Dashboard Revenue & Profit Trend
- Monthly Reports
- Sales Reports

### Fix

Removed the retired UI/routing layer:

- Removed the `Profit Reports` sidebar link from `templates/base/base.html`.
- Removed `/accountsReports/company-valuation/` and `/accountsReports/sale-wise-report/` from `accountsReports/urls.py`.
- Removed `company_valuation_report` and `sale_wise_report` from `accountsReports/views.py`.
- Removed `templates/display_report_templates/profit_reports_template.html`.
- Removed `static/js/profit_reports.js`.
- Removed the old `/accountsReports/company-valuation/` probe from `tests/test_http.py`.

### What Was Intentionally Kept

No database objects were removed.

The following were intentionally left in place for compatibility:

- SQL functions/views such as `standing_company_worth_view` and `sale_wise_profit(...)`.
- Historical permissions such as `auth.view_company_valuation` and `auth.view_sale_wise_profit_report`.
- `static/css/profit_reports.css`, because `templates/display_report_templates/monthly_reports_template.html` still imports it for shared report styling.

### Verification

Reference scan confirmed:

- `static/js/profit_reports.js` was only used by the retired Profit Reports template.
- `static/css/profit_reports.css` is still used by Monthly Reports, so it was not removed.

Expected behavior:

- No `Profit Reports` item appears in the sidebar.
- `/accountsReports/company-valuation/` returns 404.
- `/accountsReports/sale-wise-report/` returns 404.
- Monthly Reports, Sales Reports, and dashboard sales/profit widgets remain available.

## 2026-07-01: Sale Return Lifecycle Guards Hardened

### Symptoms

The deep transaction lifecycle test found failures in serial return workflows:

- Duplicate sale returns could be accepted for already-returned serials.
- A sale invoice could be updated or deleted even after one of its serials had sale-return history.
- Cash-sale versus credit-sale return lookup could bind to historical sale rows instead of the currently active sale.
- The same mutation risks reproduced on multi-item invoices with mixed serial states.

### Root Cause

Some tenant schemas still had older sale-return functions that did not consistently resolve the currently active `SoldUnits.status = 'Sold'` row. Sale invoice update/delete functions also lacked a guard against downstream sale-return history.

### Fix

Added `tenancy/sql/fix_sale_return_lifecycle_guards.sql` and folded the same idempotent SQL into `tenancy/sql/production_hardening.sql`, `tenancy/sql/tenant_template.sql`, and `build_multitenant_db.sql`.

The fix:

- Resolves sale returns against the newest active sold unit only.
- Blocks duplicate sale returns when no active sold unit remains.
- Enforces the active sale customer for cash and credit returns.
- Blocks `update_sale_invoice(...)` and `delete_sale(...)` when any serial in the sale has return history.
- Preserves journal rebuild behavior for valid sale updates.

### Verification

Applied the hardening SQL to both tenant schemas:

```bash
docker compose -f deploy/docker-compose.yml exec -T web python manage.py apply_sql_all_tenants tenancy/sql/production_hardening.sql
```

Regression results:

```text
PASSED: all deep lifecycle checks passed.
tenant_company_1: 111/111 passed, 0 failed
tenant_company_2: 111/111 passed, 0 failed
All CI/CD is applied
```

## 2026-10-23: Report Email Raw JSONB Results Needed Explicit Decoding

The first Phase 2 integration run found that Django's PostgreSQL connection
returns raw-cursor `jsonb` values as text (the ORM normally decodes them for
`JSONField`). The new settings schedule and delivery-history code expected
objects, so those paths failed although actual local SMTP delivery worked.
`reportmailer.service.query` now decodes JSON/JSONB by cursor type OID, keeping
ordinary text and numeric values unchanged and preserving Decimal parsing.
All 15 real-PostgreSQL report-email integration scenarios passed after the fix,
including concurrent claims, actual local SMTP capture and per-company logs.

## 2026-10-23: Parallel Local Review Databases Shared Browser Cookies

Opening the dark-mode and email review stacks on `127.0.0.1` at different
ports caused login to be lost: browser cookies are scoped by host, not port,
and the other stack's polling request could reject/delete the new stack's
session cookie. Review handoffs now use a validated per-project `.localhost`
hostname and matching allowed hosts/CSRF origins. Those names resolve to
loopback in the browser without changing the host's DNS configuration.
The capture inbox uses a separate `.localhost` name. Port publication remains
loopback-only; production cookie behavior and Accounting are unchanged.

## 2026-10-23: Inherited Database Variables Overrode Isolated Restore Credentials

A database-only restore rehearsal failed because the caller's `DB_USER` and
`DB_NAME` took precedence over Compose's explicit `--env-file`. Both restore
helpers now unset inherited database connection variables before resolving
their isolated environment file. The matching web and report worker use that
same file, with report delivery disabled throughout the rehearsal.
A real encrypted database restore passed with deliberately conflicting caller
credentials: five tenant schemas verified, worker healthy, recovery time 50
seconds. No production database was used.

## 2026-10-23 — Recovery helper pins missed the report worker changes

The broader Phase 3 local verification found that
`tests.test_phase3_recovery_remote.RecoveryTests.test_host_helper_hashes_match_reviewed_source`
failed. `HOST_HASHES` still named the pre-report-worker Compose and DB-only
restore-rehearsal bytes. Both changed helpers were already present unchanged in
the approved Phase 2 handoff `82f3d7e`: the matching-image worker and the muted,
credential-isolated restore drill. Their behavior and real encrypted restore
evidence are recorded in the Phase 2 review document.

Re-reviewed those exact diffs from main and updated only the two expected
hashes in `deploy/phase3_recovery_remote.py`. Backup status/bootstrap pins and
the fail-closed source verification remain intact; no helper implementation,
production state or review data changed. All 51 remote-helper unit tests pass.

## 2026-10-24: Activity watch dates and large day lists

Phase 4 validation found two issues in the initial local activity port. Reading
only a document's post-edit date could miss an edit to an old document when
that same save changed its date. The observer now captures the tenant's date
before mutation and uses that snapshot only after a successful update; a real
payment create/update/watch test verifies it. Cash redirects use the same
snapshot without changing their posting SQL.

The day/watch views initially resolved each event link separately. They now
batch existence checks by kind under Spotlight's source capabilities, so a
1,000-event day does not make a thousand individual document queries. Missing
or forbidden targets remain unlinked. Tenant selection still comes exclusively
from the current request, and labels expose no financial amounts.

## 2026-10-24: Team Activity used the reference project's link-helper name

The first browser pass caught a startup exception: Accounting exposes
`takeNumber`, while Financee's released Spotlight helper exposes `take` and
`number`. Team Activity now consumes/validates the user parameter using the
actual Financee API, then matches it against the company-scoped roster. No
existing record-link helper or target document behavior was changed.

## 2026-10-24: Team Activity calendar expanded the phone page

A real 390px browser viewport showed the year grid increasing the main flex
item's automatic minimum width. The activity stylesheet now sets that parent
minimum to zero only when it contains this page, and constrains filter fields.
The calendar/hour grids and team tables retain their own horizontal scrollers;
shared report/sidebar styles are unchanged.

## 2026-12-13: Review stack seed failed at commit after walk-in payments

`deploy/review_stack.py start` stopped in `tests/review_seed.py` with
`relation "salesinvoices" does not exist` raised from `verify_walk_in_journal()`.
The walk-in payment and invoice allocation checks are commit-time (deferred)
constraint triggers that read company tables by name. The seed creates its
sales inside one outer transaction and returned to `public` before that
transaction committed, so the checks ran outside the company schema. The seed
now settles the pending checks while the company schema is still active. Only
the synthetic review fixture changed; the web application commits inside the
request while the company schema is active and was never affected.

## 2026-12-14: Invoice allocation report test failed by the time of day

A local rehearsal of the complete regression gate failed one check,
"open filter excludes partially settled invoices", in both companies of a new
database, on a change that touches no allocation code. The check searched the
allocation report for an invoice number and expected an empty page. The report
search matches a party name as well as a document number, and the test's
parties are named from the clock time and the process number, so whenever
those digits contained the invoice number the page listed that party's other
open invoices. New databases have one- and two-digit invoice numbers, which
makes the clash likely. Proven on a database where the next number was 266:
with `RUN_TAG=T266T` the check failed for that company only, with a tag free
of digits it passed. The check now asserts what it means: the partially
settled invoice is not listed and no listed row is partial. Only
`tests/suite/test_invoice_allocations_http.py` changed; the report and its
search are as they were.

## 2026-12-15: Income Statement showed no expenses for a closed month

Found while writing the automatic serials Income Statement: Monthly Reports →
Income Statement summed every expense account's journal lines dated in the
period, including the Month-End Close entry. That entry (dated the month's last
day, described `Month-End Close YYYY-MM`) credits every expense account back to
zero, so once a month was closed its statement listed no expenses and its net
profit rose by the month's expenses. Every other Month Close function already
leaves that entry out by its description. `monthly_income_statement` now does
the same; sales and purchases come from the documents and were never affected.
The fixed definition is in `tenancy/sql/tenant_template.sql` and appended to
`tenancy/sql/production_hardening.sql`, so every existing company, the example
one included, gets it at the next container start (no new SQL file, schema
version stays 6). `build_multitenant_db.sql` is left as it was: the production
recovery and cleanup gates (`deploy/phase3_recovery_remote.py`,
`deploy/phase3b_cleanup_remote.py`) pin its bytes as a reviewed host helper. A
first push that also edited it failed CI in `tests.test_phase3_recovery_remote`
and was corrected by restoring it. The same push failed the Phase 3B job, which
runs the current suite against the previously published image: there the old
statement still loses a closed month's expenses. The two new closed-month
checks now run only where `monthly_income_statement` leaves the close entry
out and print a line saying so elsewhere; recording them as known bugs was
not an option, because `tests/phase24_serial_matrix.py` allows this module no
XFAIL. The statement's
purchases basis is unchanged, as the owner decided. The same page also
right-aligned its amounts, which in Urdu, Arabic and Persian put them at
different places in each section; `monthly_reports.css` now uses
`text-align: end`.

Production, read-only on 2026-12-15: no company has closed a month yet, so no
statement showed the wrong figure.

Verification: on a restored review database, both closed months (October 2026
in two companies, 1,050 of expenses each at close) showed 0.00 before the fix
and 1,050.00 after. `tests/suite/test_month_close.py` now pays an expense in
July 2025 and checks that closing and reopening the month leave its statement
unchanged and that the closed month's expenses equal the close's: 17/17 in
every company. Full regression on that database: 49/50 suite modules (the
known first-run stock locations check, which passes 111/111 when run again),
`test_system.py` 0 failures, `test_http.py` 66/0, the deep lifecycle harness
passed; Phase 2 contracts 35/35 after re-pinning the UI and tenant SQL
hashes.

## 2026-12-15: Six older problems, found while several amounts in one save was built

Each was confirmed in the code and, where it shows figures, on production (read-only) before the fix.

1. **A purchase bill could not be edited in a company without item number 1.**
   `update_purchase_invoice` rewrites a bill through a temporary line that held
   its serials and pointed at `item_id = 1`. Items are never deleted, but the
   number is lost for good when the save that makes a company's very first item
   fails (a duplicate serial, say): the sequence moves on and the item becomes
   number 2. From then on every edit of a bill failed on the foreign key.
   Reproduced on a new company. The line now uses an item of the bill itself.
2. **An emptied note came back.** `update_payment`, `update_receipt` and
   `update_contra` read an empty description as "leave it". They now clear a
   description that is sent empty and keep one that is not sent, which is what
   shipping on a purchase bill relies on.
3. **The dashboard counted the cost of goods sold as an expense.** That account
   has the type Expense, and `vw_dash_expenses` took every such account. It is
   left out by name, as `monthly_income_statement` already did.
4. **The revenue chart was too high.** `fn_dash_sales_last7days` and
   `fn_dash_sales_range` joined the invoices to their pieces for the profit and
   summed the invoice total over the same rows, so an invoice of six pieces
   counted six times. One company's last seven days read 6% too high. Revenue is
   now added up per invoice; the profit was right and is unchanged.
5. **A return was always saved on today's date.** Both return screens have a
   date field, and the views checked the date that was typed and then dropped
   it, on a new return and on a correction. `set_return_date` now books it; see
   `PROJECT_CONTEXT.md`, The date of a return. Returns saved before the fix keep
   the date they have.
6. **Receipt and Payment were wider than a phone.** The row of keyboard hints
   did not fit; it is hidden below 640px, also on Contra.

Verification: `tests/suite/test_corrections.py` and
`tests/suite/test_return_dates.py` in every company, the dates in
`tests/suite/test_auto_serials_returns_http.py`, and the three pages at 375px.

## 2026-12-16: Release 1 of the full system test: wrong stock, wrong entries and wrong figures

The full system test of 2026-12-16 reproduced 57 problems; the owner approved fixing 51 in four
releases. These 13 could damage books or stock, save an entry twice or wrongly, or show a wrong
figure. A read-only check of production found no company with damaged stock, returns or books.

**Undoing in the right order**

1. A customer return could be changed or deleted after its piece had gone back to the vendor or been
   returned again later, which put one piece in two places. `assert_sale_return_changeable` now asks
   that the pieces are still in stock from that return.
2. An opening stock load could be deleted after its pieces were sold, which took the sold pieces with
   it. It is refused while any piece of it was ever sold.
3. A sale could not be corrected once any piece on it had ever been returned, also from an earlier
   sale. `sale_invoice_has_returns` looks only at returns of the sale itself.
4. A corrected purchase price did not reach the returns of its pieces, so the Inventory account and
   the stock drifted apart. `refresh_returns_of_purchase` writes the journals of those returns again;
   a bill keeps its vendor while part of it is back with them.

**Saving screens**

5. After a refused correction, Receipt, Payment and Contra came back as a new entry, so the next save
   made a second one. They come back on the same entry now, with what was typed.
6. A sale or bill line with a piece but no price was left out without a word. It stops the save and
   is marked. An empty line is still ignored.
7. Pressing Save twice, or again after the answer was lost, saved twice. See `PROJECT_CONTEXT.md`,
   One press of Save.

**Report figures**

8. Company Position for an earlier date showed the cash, other assets, liabilities and equity of
   today: the date was a condition of the entry's outer join, which keeps the lines of later entries.
9. Company Position counted a piece as stock when it was returned and sold again on one day. It read
   the latest movement by kind; it now counts how often a piece left and came back.
10. In Pakistan every period of the Sales Reports and the dashboard began a day early, because the
    browser's midnight is the evening before in UTC. The 7 and 30 days had one day too many.
11. The Cash Ledger lost the opening cash once it was saved a second time: the other side of the entry
    was left empty, and nothing plus an amount is nothing. The save writes 0 now, and the ledger also
    reads an entry that still has an empty side.

No table, column or migration is added and no old entry is rewritten. Verification:
`tests/suite/test_undo_order.py`, `test_saving_screens_http.py` and `test_report_figures.py`, each of
which fails on the version before; `node tests/test_save_once.js` and `tests/test_report_periods.js`;
and one invented business of 1,438 saves in seven companies put through the version before and this
one. The books were identical after every save, 8,006 of 8,164 report answers were the same, and the
rest were the corrected Company Position and report pages that load the new script.

## 2026-12-16: Release 2 of the full system test: stock, parties, drafts and the date around midnight

Fourteen of the 51 approved problems. A read-only check of production found nothing that needs to be
corrected there.

**Stock and documents**

1. Two people who saved a vendor return of the same piece at the same moment both succeeded, so the
   vendor was charged twice. `create_purchase_return` locks the pieces before it looks at them.
2. An item typed in small letters was refused on a sale and made a second item on a bill.
   `item_id_for_name` finds the exact name first, then the same name in other letters, and every
   bill, sale, draft and automatic serials line asks it.
3. A bill could change the item of a piece that was already sold, returned or reserved, so the bill
   and the sale named two items. `validate_purchase_update2` refuses that line; the others can change.
4. Automatic serials: saving a bill again could swap the prices of its pieces between two lines of one
   item, and so change an old vendor return. `auto_serial_bill_places` gives every piece its own line back.
5. A bill's shipping, location and files were saved one by one on an unchanged bill, so a refused one
   left the others behind. They are one transaction now.

**Screens**

6. Enter in the price box saved the invoice. Enter in a box of a line goes to the next box
   (`static/js/save_once.js`); only the Save button saves.
7. Opening a document wrote its number on the screen before it was loaded. When the load failed, the
   next save overwrote that document with the one on the screen. The number now comes with the document.
8. A saved sale refused its own serial when it was removed and typed again. The look-up is told which
   sale is open. Both return screens and both draft screens had the same fault.

**Parties and drafts**

9. A customer with sales could become only a vendor, after which none of its documents could be
   corrected. `party_stands_on` refuses a type that loses an account with entries and suggests Both,
   which also makes the old documents of a party that was already changed work again.
10. A credit sale could be made to an expense party, which has no customer account.
    `assert_credit_customer` refuses it; a sale that already exists can still be corrected.
11. Editing a party dated its opening entry today. The entry keeps its number and its date.
12. The built-in cash parties could be renamed, and the next cash sale made a second one.
13. A draft whose sale was deleted still said "Converted". It says "Sale deleted" or "Sale partly
    deleted". It stays closed, and its pieces are free.

**Around midnight**

14. The server went by the date in UTC. From midnight to five in the morning in Pakistan it was still
    yesterday: an entry dated today was refused as a future date, and the screens offered yesterday.
    The server, the database session and the screens go by Pakistan's date. See `PROJECT_CONTEXT.md`,
    One date.

No table, column or migration is added and no old entry is rewritten. Verification:
`tests/suite/test_stock_party_rules.py` and the new parts of `test_auto_serials.py`, which fail on the
version before; `node tests/test_document_screens.js` and `tests/test_report_periods.js`; the whole
suite also ran in a time zone where the new day had already begun.

## 2026-12-17: Release 3 of the full system test: what the reports and the dashboard count

Nine of the 51 approved problems. Apart from number 2, only what the reports show changes. A read-only
check of production found no closed month, no returned opening stock and nothing that needs to be corrected.

1. Opening stock sent back to a vendor counted as a purchase return of the month, so the Income
   Statement showed a profit nobody made. Opening stock was never a purchase of it, so its return is
   not one either.
2. Money an expense party gave back was booked on Accounts Receivable, so the expense stayed as it was,
   and after the party was edited the receipt was refused ("No AR account found"). A receipt or a
   contra entry from an expense party now makes its expense smaller. Entries already saved stay as they
   are until they are corrected.
3. After a month close the Trial Balance rows no longer added up to the totals: the closing entry
   emptied the expense accounts without naming the expense parties. `close_period_from_json` names them.
4. The dashboard showed a party of type Both as a debtor while we owed it more, left returned pieces in
   the sales chart, today's sales, the top customers and the fast-moving items, and pieces sent back in
   the top vendors. A returned piece is taken off the day it was sold, as in the sales reports.
5. The negative cash warning read the first account or party with "cash" in its name.
6. View Items showed 0 units, 0.00 and N/A for every item, because `get_items_json` sent only the name
   and the brand. Who may not see stock figures gets a dash for the units.
7. The PDF and CSV of the Cash Ledger and the Party Ledger said "From: 2,026.00 To: 2,026.00": a money
   format in `detailed_ledger2.js` replaced the date format of the same name in `accounts_reports.js`.
8. A ledger of a quiet period said only that there are no transactions, and the Party Ledger never
   showed the balance before its first day. Both ledgers start with the row "Opening Balance", on the
   screen and in the PDF and CSV.
9. Item History left the returns out and put a same-day sale before its purchase.

No table, column or migration is added and no old entry is rewritten. Verification:
`tests/suite/test_report_rows.py` and the new parts of `test_http.py`, `test_corrections.py`,
`test_auto_serials.py` and `test_auto_serials_reports_http.py`, and `node tests/test_report_screens.js`;
each of the nine fails on the version before. Every report of five companies was compared before and
after: only the figures above changed.

## 2026-12-17: Release 4 of the full system test: plain refusals, refunds, rights and small screens

The last sixteen of the 51 approved problems.

1. A refusal showed the database's own text, or "try again" for something that could never work. Every
   refusal now gives its reason in plain words: `financee/db_errors.py` passes on only the sentences
   written for people and answers the rest with one general sentence. `create_opening_stock` and the
   month close raise their errors instead of answering with the raw text.
2. A customer could not be refunded with a payment, nor money received from a vendor. A payment or
   contra entry to a customer now goes to its receivable account, a receipt or contra entry from a
   vendor to its payable account, so both stand on the one account the party has.
3. An opening balance could only be what a customer owes us or we owe a vendor, and only a whole
   number. Either direction is possible, with two decimals (`party_opening_account`).
4. A name, code or price that is too long is refused with the box and its limit, and a duplicate item
   code is named as a code, not as a name.
5. Emptying the brand, category or code of an item left the old one. An emptied box is now empty.
6. The party on a saved return could be typed over, but nothing changed. It is locked on the screen and
   a changed one is refused.
7. Entries could be dated in the year 0202. Every entry refuses a date before 2000; opening stock and
   owner equity also refuse a future date, as the other screens did. A bill cannot be dated after its
   own return (`WIP13`). A month can be closed from its last day, never a future month.
8. The lines of Sale and Draft Invoice did not fit between 601 and 1,279 pixels (iPads and small
   laptops). Item, price and quantity stand on one line there, the serials and the buttons under them.
9. The view-only group could change owner equity, opening cash, the month close and opening stock.
10. A plain form request skipped the permission to update an item.
11. The whole list of parties or items answered everybody; it needs the permission to view them. The
    search boxes are as before.
12. Team Activity left out a document that was saved with a file.
13. Sale, purchase and return histories ended at the latest 20 and owner equity at 100: "Show older"
    adds the ones before. The type buttons of Recent Transactions asked the mixed list of 20, so a kind
    could be missing; each button now gets its own latest 20.
14. A link with a bad date or number answered with an error page. It gets a message, and a link to an
    allocation that does not exist gets "not found".

Found on the way and fixed with them: the opening stock list stayed empty for a member who may look but
not load, because the page's script needed the form; the histories had no fixed order for documents of
one day; and a correction of a vendor return on the oldest company did not check the vendor of a serial
typed into it, which every other company did.

No table, column or migration is added and no saved entry is rewritten. Verification:
`tests/suite/test_plain_refusals_http.py`, the new parts of `test_auto_serials_returns_http.py` and
`test_team_activity.py`, and `node tests/test_older_history.js`.

## 2026-12-17: Six suspected problems that proved real, fixed with Release 4

The full system test had left eight suspicions. All eight proved real; the owner left out the two about
the report email (it shows generated serials for a company with automatic serials, and a day on which the
mail server cannot be reached is not sent later).

1. With no room on the disk, a sale, purchase or return sent with a file was saved and the screen said it
   had failed, so it was entered twice. The document and its files are now saved together or not at all,
   the person is told to save without the file, and a replaced file goes only once the document is saved.
   Payments, receipts and contra entries already did this.
2. On Purchase and Opening Stock a barcode scanner, which ends every serial with Enter, put every second
   serial into the comment box. Enter goes to the next serial box; the comment is reached with Tab.
3. With invoice allocation, linked expenses or shipping on bills switched off, an entry that used it could
   not be deleted until the option was on again. A saved allocation or link can now be removed while its
   option is off, with a reason as before, and a bill is deleted with its shipping. Adding and changing
   stay refused.
4. A slow sales report could take the place of the one opened after it. Only the newest question's answer
   is shown.
5. The serials of one line ran off the page of the invoice PDF from 97 pieces on a purchase and about 245
   on a sale. They go on over the next pages, and a line that is too wide is broken. An invoice that fitted
   prints as before (1,200 invented invoices compared drawing by drawing).
6. Search everything listed an opening stock load as a purchase that did not open. It is a result of its
   own, opens on the Opening Stock screen and follows that screen's permission.

No table, column or migration is added and no saved entry is rewritten. Verification:
`tests/suite/test_document_files_http.py`, the new parts of the invoice allocation, landed cost and
Spotlight modules and of `test_auto_serials_reports_http.py`, and `node tests/test_document_screens.js`,
`test_report_screens.js`, `test_split_payment_pdf.js` and `test_older_history.js`.

## 2026-12-17: The ARM64 check failed twice on slow GitHub machines

`arm64-smoke` (run 49986635018, both attempts) ended with "web-1 is unhealthy": every start-up step had
finished and Gunicorn was just starting when the time limit ended, after 185 and 211 seconds. The check
runs the ARM image in emulation; a first start used to be healthy after about 156 seconds, so there was
little room. Both machines were 1.4 to 1.6 times slower than the day before, already in the build steps
that come before the project is copied in (apt and pip, with the same packages and the same tools). The
release itself was not slower: a first start without emulation takes 7.4 seconds before and after it.

`tests/ci_phase27_stack.sh` now gives only this emulated start 300 seconds instead of 120 before failed
health checks count. An early success is healthy at once, so a usual run does not take longer. Production
and the other gates keep their limits. Verified with an image that waits 200 seconds before it starts:
the old script fails, the new one passes.

## 2026-12-18: The sale screen suggested no items to a company without stock

Cell Zone (automatic serials) reported that the sale screen suggested customers but no items on a phone,
while it worked on a desktop. The phone was not the cause. The item search listed only items with pieces in
stock, and the company's trial purchase and opening stock load had been deleted six minutes before the phone
opened the screen. With nothing in stock the list stayed closed without a word, on every device, and so did
the search for a single item that was sold out.

`auto_serial_stock_json` now returns every item, 0 for one with nothing in stock. The list offers the items in
stock first and then the others, each marked "0 in stock", and the line says the same under the item once it
is chosen. A sale of such an item is refused as before. At most 20 items are shown, so the items in stock are
never pushed out. The label was already translated. No table, column or saved entry changes, and only a company
with automatic serials has this list.

Every other screen that suggests names was checked at phone size (purchase, opening stock, both returns,
payment, receipt, contra, items, parties, drafts, the reports and Search everything); all of them worked.
Verification: `node tests/test_auto_serials.js` and `tests/suite/test_auto_serials_sale_http.py`.

## 2026-12-21: Six small faults found while the redesign was planned

`UI_REDESIGN_PLAN.md` lists them. The owner approved fixing them first, as a change of their own, so a
company has the fixes in either look.

### Money was always called PKR

A company keeps its books in its own currency (`Company.base_currency`), and the draft screens, the report
email and Search everything name it. The sale, purchase, return and opening stock screens, their PDFs and
history lists, the shipping on a purchase bill and both Dashboards wrote a fixed "PKR" or "Rs" instead. Only
the word was wrong; every amount was right.

`tenancy.context_processors.company_features` now gives every template `company_currency`, and `base.html`
hands it to the scripts and PDFs as `window.FINANCEE_CURRENCY`, the name the draft screens already used. The
new Dashboard keeps its short "Rs" for a rupee company and shows the code of any other currency. The database
words the Dashboard's alerts with "PKR"; the two Dashboard scripts put the company's code there, so no tenant
SQL changed. A rupee company's screens and papers read as before. In the four translations the currency is a
part of the sentence that is filled in, and the message that was only "PKR" and an amount is gone.

Verification: `node tests/test_split_payment_pdf.js` (all four papers in PKR and AED),
`node tests/test_dashboard_pages.js`, `node tests/test_landed_cost.js` and `tests/suite/test_http.py`.

### A page could be wider than a phone

On a phone the whole page moved sideways on Stock Reports, Pending Drafts, Month-End Close, Report Email,
Owner Equity, Sales Reports and on every report with a wide table, so titles and buttons were cut off at the
edge. The page's main part refuses to be narrower than its widest table (a flex item's `min-width: auto`),
although every such table already has a box of its own to scroll in.

One line in the phone part (up to 768px) of both frame stylesheets, `min-width: 0` on `.main-content`. It is
not set on a computer: there a wide report still moves with the window's own bar, which someone with a mouse
can always reach. Checked with 62 pages, every report opened, at 360, 390 and 768 pixels, in English, Urdu and
Arabic, in both looks: nothing is cut off. One thing is left: the four quick buttons of the earlier Dashboard
still pass the edge of a 390 pixel phone by 28 pixels (99 before); that look's own files are kept as they are.

### Sales Reports did not start without the PDF button

For a company with PDF export switched off, `sales_reports.js` asked the missing button to listen, stopped
there, and no report on the page could be opened. The button is now looked for first, as the CSV button is.

### Serial Ledger Sold Flag was never marked as the open report

Its button was the only one without the id that `selectReport` marks.

### "+ Serial" and "− Serial" read the same in four languages

The Urdu, Arabic, Persian and Hindi words had lost the sign, so the button that adds a serial box and the one
that takes one away were both called "Serial". "✕ Remove" had lost its sign too. The signs are back, and the
catalogue test now asks for them.

### Update Party said nothing after a save

The page put the message into the script as an HTML element, which stopped the whole script. It is now a line
of script, whatever signs are in the party's name. An error was already said by `base.html`, and is said once.

Verification: `node tests/test_report_screens.js`, `python tests/test_translation_catalogues.py` and
`tests/suite/test_http.py`.

## 2026-12-24: The phone app showed its logo for a second when swiped back on an iPhone

The owner found that the arrow goes back at once, while the swipe from the edge
of the screen shows the blue opening page with the logo for one to two seconds
and only then the page before.

Cause: not a reload, the server is asked nothing. Flutter keeps one entry of its
own in the browser's history, above the one the app was opened on. For its swipe
an iPhone's browser slides in a picture it took of the entry before, which is
always that of the app opening, and leaves it there while it waits for the page.

Fix: the app keeps the browser from the edges of the screen on an iPhone and
iPad (`holdEdges` in `mobile_app/web/phone.js`) and goes back by itself
(`mobile_app/lib/screens/back_swipe.dart`). No server file changed.

Checked: the swipe filmed before and after on a simulated iPhone, in Safari and
from the Home Screen; `mobile_app/test/back_swipe_test.dart`, of which five of
the tests failed on the old code; `tests/test_phone_app.js` and the built app in
Chrome (`tests/test_phone_app_browser.js`).
