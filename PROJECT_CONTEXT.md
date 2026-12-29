# Project Context

Last updated: 2026-12-14

This file is the persistent engineering context for Financee. Update it on every meaningful project change, especially changes to architecture, routes, permissions, tenant SQL, deployment behavior, environment variables, tests, or data model assumptions.

## Session Resume Checkpoint

- **Settings/language main push authorized (2026-11-29):** after reviewing the
  local Settings module, the owner explicitly instructed pushing to `main`
  and watching CI complete and pass. This supersedes the Settings local-only
  push stop; local-only translation remains in effect. Push the reviewed
  implementation, catalogues and tests, preserve unrelated untracked files,
  and monitor the exact pushed SHA. Protected staging/production approvals
  remain owner-controlled.

- **Settings/language module local implementation (2026-11-29):** the owner requested
  personal dark-mode/language settings and whole-application Urdu, Arabic,
  Hindi and Persian alongside English. `/settings/` and the locale machinery
  are implemented locally. The owner explicitly chose local-only translations;
  no interface text was sent to a translation service. All 2,127 distinct
  extracted messages now have Urdu, Arabic, Hindi and Persian translations,
  including both Django/browser domains and curated database errors. Catalogue
  completeness, fuzzy-entry and placeholder-parity checks run in CI. See
  `tests/SETTINGS_LANGUAGE_REVIEW.md`. Original untracked
  `output/`, `tmp/` and `tests/demo_seed.py` are unrelated user files.
  The clean disposable build passed all 25 regression modules; Settings request,
  Node, all 24 screens in all five locales, desktop/mobile preferences, live
  localized validation and four-script invoice PDF visual checks also passed.
  Financial values and identifiers stayed unchanged; no migrations are needed.
  The isolated review is on port 8196; production has not been changed.

- **Purchase sizing main push authorized (2026-10-24):** following local
  handoff `9e8f868`, the owner instructed "now push to main and watch CI to
  complete". This supersedes the preceding local-only stop for this purchase
  correction. Remote main at `dbd7d7e` is an ancestor of the clean feature
  branch. Fast-forward main with the focused commits intact, push normally
  and monitor the exact pushed SHA through CI. Protected staging/production
  approvals remain with the owner. Preserve Accounting and local review data;
  record actual CI/release results rather than inferring deployment success.

- **Purchase sizing ready for local owner review (2026-10-24):** on
  `codex/purchase-ui-sizing`, the purchase page now adapts Accounting's
  field/serial tiers, readable 100px comments, wrapping actions, bottom add
  button and final mobile overrides. Shared new/edit markup preserves the
  original Financee credit/cash flow and all posting/validation functions.
  JS syntax, 29 serial/source contracts, hygiene, 11 theme checks and Django
  checks passed. Browser checks covered 320–1440px, new/loaded rows, item
  suggestions, serial add/remove, bulk duplicates, keyboard entry and both
  themes; no purchase was saved. See `tests/PURCHASE_UI_SIZING_REVIEW.md`.
  Leave the separate review stack on 8187 running; the private temporary
  `financee_review_activity_purchase/handoff.txt` names its final image and
  credentials. Accounting is unchanged. STOP for review; no new push or
  deployment is authorized.

- **Purchase sizing comparison authorized (2026-10-24):** the owner confirmed
  the new features are deployed and working, then requested a purchase-page
  comparison against Accounting because Multitenant has sizing problems.
  Work locally on `codex/purchase-ui-sizing` from deployed `dbd7d7e`.
  Accounting remains read-only. Its purchase rows use separate field/serial
  tiers; Multitenant still has a minimum-width five-column row and a fixed
  205px serial input. Its purchase-type radios sit outside the vendor/date
  grid, unlike Accounting's type selector; preserve this Financee flow. Its final
  purchase rules also override earlier mobile rules. Adapt presentation only,
  preserving tenant checks, autocomplete, serial validation, posting and PDFs.
  Commit focused increments, verify at desktop/tablet/phone sizes, and stop
  with an isolated local review build; no new push/deployment is authorized.

  The implementation uses a shared serial-tier markup helper in the new and
  loaded purchase row builders, full-width serial grids, readable comments,
  wrapping row actions and final purchase-specific mobile overrides. The add
  button sits below the rows. Quantity/submission/validation logic is retained;
  the extra serial count reports displayed input slots. JavaScript syntax,
  29 source contracts, repository hygiene and 11 theme checks pass before
  isolated browser review. See `FIXED_ISSUES.md` for the root cause.

- **Feature release confirmed (2026-10-24):** main `dbd7d7e` and workflow
  `40109385644` completed successfully, including all 13 test gates, image
  publication and owner-approved EC2 deployment. The owner confirmed production
  works. Report Email, Spotlight Search and Team Activity are already separate
  default-off Add Company/Edit Company switches under Features — Add-on
  modules; the local admin form was verified without saving a company.
  Dark mode remains available globally, outside company feature plans.

- **Main CI portability correction (2026-10-24):** push `6942f6e` reached
  `origin/main`; run `40109251996` failed the static-check job because
  `tests/test_report_worker_lifecycle.sh` invoked `rg`, absent on the runner.
  Reproduced locally with a system-only PATH (exit 127). Replace these test-only
  assertions with equivalent standard `grep -Fq` / `grep -Eq`; no application
  or deployment helper changes. Verify the same no-ripgrep environment, commit
  the focused correction and push under the owner's active main/CI instruction.
  Follow the new exact-SHA run; the failed run is not release success.

- **Main push authorized (2026-10-24):** after the completed local Team Activity
  handoff `4d74f11`, the owner instructed "now push to main and watch CI to
  complete". This supersedes the preceding no-push stop for the cumulative
  report-email, Spotlight and Team Activity work. Remote `main` was verified
  at `da30168` and is an ancestor of the clean local branch. Fast-forward
  `main`, preserving every focused implementation commit, and push normally;
  monitor the exact resulting SHA through CI. Record actual results separately.
  Do not self-approve protected staging/production environments or run a
  production historical import. Accounting and local review data stay intact.

- **Phase 4 Team Activity ready for owner review (2026-10-24):** application
  `703be6c` is complete locally on `codex/team-activity`, above unpushed
  Spotlight checkpoint `7e4e01e`. All 25 regression modules passed on
  `da2e17b`; all 18 activity integration scenarios passed again on `703be6c`
  after the export-label and phone-layout fixes. Historical migration,
  immutable staging, source/release contracts, two-company encrypted
  activity-table restore, and browser account/theme/export checks passed.
  See `tests/PHASE4_TEAM_ACTIVITY_REVIEW.md` for exact coverage and limits.
  Leave `http://financee-review-activity.localhost:8185/activity/` running;
  the private temporary handoff names its exact final committed image and
  synthetic credentials. Earlier review data/branches are preserved; their
  stacks were not running when this phase began. Accounting is unchanged.
  Owner review remains pending. STOP: no push, merge, deployment or production
  historical import. Phase 2 remains manually approved but unpushed; Phase 3
  approval has not been inferred from the local Phase 4 instruction.

- **Phase 4 locally authorized (2026-10-24):** the owner instructed "continue
  to next phase on local". The workspace already contains completed Spotlight
  at `7e4e01e`; continue with Team Activity on `codex/team-activity` from that
  clean checkpoint. This permits local implementation before releasing the
  earlier phases; it does not assert that Spotlight manual review passed.
  No push, merge, deployment or production backfill is authorized. Preserve
  all three existing review stacks/data and Accounting as a read-only source.
  Make focused commits, verify in disposable resources and stop with a fourth
  isolated local review stack for the owner.

- **Phase 3 Spotlight ready for owner review (2026-10-23):** implemented locally
  on `codex/spotlight` above Phase 2 handoff `82f3d7e`, by explicit owner
  instruction to keep Phase 2 local and start Phase 3. Application `f7e21b0`
  passed all 24 regression modules, 13 targeted integration scenarios, source/
  release/recovery contracts, compatibility and browser checks. See
  `tests/PHASE3_SPOTLIGHT_REVIEW.md`. The separate review app is
  `http://financee-review-spotlight.localhost:8183/`; its private temporary
  handoff records the exact final image/credentials. Preserve all three review
  stacks/data. No Phase 2/3 push, merge or deployment is authorized; Spotlight
  owner review is pending and Team Activity remains unstarted. STOP here.

- **Phase 3 locally authorized (2026-10-23):** the owner instructed "keep phase 2 on local and start phase 3", explicitly allowing local Spotlight work before Phase 2 release. Work on `codex/spotlight`, based on the clean Phase 2 handoff `82f3d7e`. Phase 2 remains unpushed and reviewed at `c2a63b3`. No push, merge or deployment is authorized. Preserve both existing review stacks/data; build Phase 3 separately on its own ports. Stop for owner review after Spotlight; do not start Team Activity.

- **Phase 2 owner manual review passed; do not push (2026-10-23):** the owner
  confirmed "its working dont push but start new session". Record the passed
  review and carry this context into a fresh chat; do not push, merge, deploy
  or start Phase 3 without a further instruction. The approved application
  commit is `c2a63b3`; subsequent handoff updates are documentation only.
  Report emails are
  implemented locally on `codex/report-emails`. All 23 regression modules,
  targeted tenant isolation/concurrency/SMTP recovery checks, historical
  migration transition, encrypted DB-only and DB/media recovery, worker
  lifecycle/rollback and immutable staging acceptance passed. See
  `tests/PHASE2_REPORT_EMAIL_REVIEW.md` for scope, evidence and the checklist,
  and `REPORT_EMAIL_RUNBOOK.md` for operations. Leave the isolated review app
  at `http://financee-review-email.localhost:8181/report-email/` and capture
  inbox at `http://financee-review-email-mail.localhost:8182/` running; the
  private temporary `financee-review-501/financee_review_email/handoff.txt`
  records its exact committed image and synthetic password. Alpha is enabled
  with yesterday's scheduled report already delivered; Beta is paused.
  Accounting remains unchanged. Manual review has passed; STOP for a new
  explicit instruction. No Phase 2 push/merge/deployment or Phase 3 work yet.
- **Phase 2 report emails authorized (2026-10-23):** the owner confirmed Phase 1
  works in production and instructed moving to Phase 2. Main release `da30168`,
  workflow `39972044447`, including production deployment, is verified successful.
  Work locally on `codex/report-emails`; no Phase 2 push is authorized. Follow
  `FEATURE_PORT_ROLLOUT_PLAN.md`, keep Accounting read-only, make small commits,
  and stop with an isolated email review stack plus local capture inbox running.
  Report figures come from `sale_wise_profit_json(date,date)` unchanged: rows
  use sale_price/purchase_price/profit_loss/profit_loss_percent/vendor_name;
  totals use units/revenue/cost/profit/margin_pct. Markup per row differs from
  the total margin, and neither should be replaced by GST calculations.
  Schedule authorization belongs to the configuring company member and must
  be rechecked on every delivery. Reserve attempts before SMTP under a
  tenant-specific lock; uncertain delivery outcomes require reconciliation
  and explicit re-arming, rather than an automatic duplicate retry.
- **Phase 1 review/branch CI passed; main merge authorized (2026-10-23):** dark mode matches the
  Accounting theme with dark as the default, while explicit light preferences
  persist. All 22 regression modules, 75 HTTP checks, four-company isolation,
  20 compatibility checks and the applicable source/release contracts passed
  locally. See `tests/PHASE1_DARK_MODE_REVIEW.md` for exact scope, limitations,
  commits, accounts and the manual checklist. The synthetic review stack is at
  `http://127.0.0.1:8180/`; its private temporary handoff file has credentials
  and exact image/commit. The owner reported manual review passed and said
  "push it and watch the Ci to complete" for reviewed application `9ec223e`.
  Branch `codex/financee-feature-rollout` was pushed at `41c8151`; CI run
  `39970474964` passed all 13 test gates (main-only approval/publish/deploy
  jobs skipped). The owner then instructed "merge to main before starting
  phase 2", authorizing the main merge and push. Fast-forward to preserve the
  small commits and watch main CI. Approval documentation changes no code.
  Protected staging/production approvals remain with the owner; do not start
  report emails without the preceding release gates.
- **New requested work (2026-10-23):** the owner wants Accounting Plus
  Inventory's dark mode, report emails, Spotlight and Team Activity adapted to
  this multitenant product. See `FEATURE_PORT_ROLLOUT_PLAN.md` for the ordered
  feature phases and implementation details. The owner authorized Phase 1 on
  2026-10-23: isolated local review environment and Accounting-style dark mode
  with dark as the default. Phases 2-4 remain gated. Accounting Plus Inventory is a read-only
  reference and must not be modified. Commit each meaningful increment locally.
  After each completed feature, run Financee in an isolated local environment,
  hand it to the owner for manual review, and stop. Never push without the
  owner's explicit instruction; do not start the next feature while review or
  its owner-controlled release approval is pending.
- **Release state verified read-only on 2026-10-23:** remote `main` and the
  latest successful production workflow are `7a0e6af5335047b6e1596edfd23eb3a3f7f5f178`
  (run `37010222942`, deployed 2026-10-02). The later preserved local
  `feature/dark-mode` commit is `6e4fe68`; it is not in that deployed release.
  The older release notes below are historical. The plan is on local branch
  `codex/financee-feature-rollout`, based on that `main`; its Phase 1 branch
  push and CI have passed and the owner authorized merging to main. Consult
  the subsequent main workflow for release state; branch CI did not deploy
  production.
- **Local review helper (Phase 1):** standalone
  `deploy/docker-compose.review.yml`, managed by `python3 deploy/review_stack.py`
  (`start/status/stop/remove/test --project financee_review_darkmode`). Only
  named review projects on a local Docker Unix socket are allowed; suite runs
  require a separate `financee_review_regression*` project and removal requires
  exact confirmation. Generated env/credentials live in the user's temporary
  directory, outside the checkout. The application/data network has no outbound SMTP,
  DB/Redis have no host ports, and Nginx publishes only on loopback (8180 by
  default). Only Nginx also joins a separate edge network: Docker Desktop does
  not publish host ports on an internal-only network. Startup verifies HTTP
  from the host before handing over credentials. `tests/review_seed.py` requires the review project/database markers,
  creates synthetic Alpha/Beta companies and a suspended user, disables billing
  email, and preserves reviewer edits on repeated startup. No real data is used.
- **System state:** serial-only, and the consolidation is **complete**. The
  quantity company family is retired in runtime, database and repository.
  Serial business behaviour is unchanged throughout.
- **Governing plan:** `SERIAL_ONLY_REMOVAL_PLAN.md` — **STATUS: COMPLETE**. All
  phases 0–4 carry an explicit owner production PASS.
  - Phase 0 discovery, Phase 1 creation freeze, Phase 2 runtime removal,
    Phase 3 database cleanup (3A compatibility release, 3B guarded reversible
    cleanup) — all PASS and deployed.
  - Phase 4 repository hygiene and the migration transition — PASS. Checkpoint
    4A (`a4f915f`) shipped the squashed replacements beside the originals;
    checkpoint 4B (`5f42cd1`) deleted the replaced files and removed
    `replaces`, so each squash is now an ordinary initial migration.
- **Recent releases:** each deploy leaves its evidence in
  `deploy/phase30-evidence/<sha>/` on the server, which is the record of what
  ran. Since `cf12d6a` (Draft Sale Invoices, 2026-10-01) seventeen releases
  have gone out. The latest: `31d75d2` personal settings and languages
  (2026-11-29); `3121ce7`, `a3af4fb`, `c18f80d` (2026-12-03); `7066458`,
  `78beff0`, `be04bcd`, `b3de2d2` (2026-12-05 to 12-08, payable safeguards and
  walk-in payments); `ca8a3b5` invoice allocation (2026-12-09); `d1aaaa3` Trial
  Balance totals from posted journal amounts (2026-12-10); `deec19b` landed cost
  (2026-12-13); `93dfd85` stock locations and `809deae` the module switches on
  the admin company page (both 2026-12-14).
- **Production today (checked read-only on 2026-12-14):** image
  `809deae2fb082d42f958b921ee4b84dcc976facd` (deployed 2026-12-14 08:44 UTC,
  workflow run `49242926104`); the previous release was
  `93dfd855b649945ab6eaf9d8dcb0ff49bd4aa4da`. Web, report worker, PostgreSQL 16,
  Redis and Nginx (HTTPS through the Cloudflare origin certificate) are
  healthy. **Four serial companies**, each at tenant schema version 6 with the
  same 59 tables and 307 functions and balanced journals: `tenant_company_1`
  (the bootstrap tenant, trading since 2026-09-01; invoice allocation and stock
  locations on), `tenant_company_3` (created 2026-12-03; walk-in bank and split
  payments on), `tenant_company_4` (created 2026-12-14) and `tenant_company_5`
  (created 2026-12-14, no documents yet; stock locations on). At the owner's
  request `tenant_company_4` was reset the same day to a new company's state:
  its schema was dropped and rebuilt by `provision_schema` in one transaction
  that refused to commit if anything outside it changed, and its feature
  switches were set to `default_disabled_features()`. Its user, permissions
  and paid-until date were kept. The restore points are GitHub backup
  `db-backup-20261214T132503Z`, taken just before, and
  `~/company4-reset-20261214/` on the server: a `pg_dump -n tenant_company_4`
  file and the company's earlier feature switches. There is no `tenant_company_2` schema. Eight
  users, one superuser, no groups (every permission is granted per user), 141
  permissions, and no recorded subscription payments (paid-until dates are set
  by hand). No company has a month close, an attachment or a report email
  mailbox yet. The database is 31 MB. There is no `inventory_mode` column. The
  Phase 3B archive remains `applied` and is the reversal path — do not delete
  it.
- **Production server:** EC2 `t4g.medium` with an **8 GB** EBS volume, and
  deploys refuse to start below 1 GiB free. On 2026-12-14 the root file
  system was 79% full (1.5 GB free); a cleanup that day emptied the Nginx
  container log (190 MB since 2026-07-09), capped the system journal at
  100 MB (`/etc/systemd/journald.conf.d/size.conf`; it was 210 MB, and the cap
  left history back to 2026-11-29), removed three disabled snap revisions and
  ran `apt-get clean`, leaving 2.0 GB free. The Nginx container log is still
  not rotated and grows by roughly 1 MB a day. The nightly `financee-db-backup.timer` (02:20 UTC) keeps only the newest
  encrypted dump in `/var/lib/financee-backup` (about 2 MB) once GitHub has
  confirmed the upload; the evidence folders beside it are part of the
  reversal path. A reboot is pending to load the installed kernel. Each deploy
  produces a few seconds of Nginx 502s while web is recreated, and the report
  worker logs one line per company per minute for every company whose report
  email is off or has no mailbox.
- **Tenant schema version stays at 6** after the 2026-09-16 dashboard
  receivables fix. That fix replaces one reporting view and is compatible in
  both directions, so it needs no version gate — and bumping would have blocked
  the Phase 3B reversal path, whose registry guard requires each tenant to be at
  exactly serial version 6 (`serial_only_phase3_cleanup.registry`). Reserve
  version bumps for schema changes that code actually depends on.
- **Deployed image is not `main` HEAD.** `main` carries later documentation
  commits made with `[skip ci]`, which deliberately publish and deploy nothing.
  Check the last successful `CI/CD` run for what is actually deployed rather
  than assuming `main` HEAD.
- **Migrations:** only `tenancy/migrations/0001_serial_only.py` and
  `authentication/migrations/0001_serial_only.py` exist on disk. Production's
  `django_migrations` holds **36** rows for these two apps — 34 replaced
  (9 tenancy + 25 authentication) plus the 2 replacements. The 34 have **not**
  been pruned, deliberately; see the prune section below.
- **Serial-only is proven physically.** There is no registry mode value to
  trust: `verify_company_schema` checks each schema's own
  `tenant_schema_version`, and `Company` has no `inventory_mode` field,
  property or choice list. The retired keyword is refused by `Model.__init__`.
- **Docs audited 2026-09-26.** `README.md`, `CLAUDE.md`, `DEPLOYMENT_GUIDE.md`
  and this file were corrected against the code (no code or SQL changed).
  Known remaining doc drift is listed under Known Documentation Caveats.
- **Draft Sale Invoices (Proforma)** were added on 2026-09-30 and released in
  `cf12d6a`. See the section of that name below: new tenant SQL, a `draft`
  app, 11 permissions seeded without a migration, and a Phase 30 audit change.
- **Per-module feature switches and the new-company default plan** were added
  on 2026-10-02 (branch `feature/company-feature-defaults`; not yet released
  when this was written). Every module now has a switch and a new company
  starts with the default plan; existing companies keep what they have. See
  Per-Company Feature Flags. No SQL, model or migration change.

### Three migration rules to know before touching this again

1. **Pruning breaks rollback, and a rollback attempted afterwards corrupts the
   history.** Django drops a replacement from `applied_migrations` when the
   migrations it replaces are absent, *even though the replacement's own row
   exists*. So after a prune every `replaces`-carrying image believes nothing is
   applied and re-plans the initial migration. That does **not** fail cleanly:
   the `authentication` replacement is pure `RunPython`, so it re-applies and
   re-records its rows before the `tenancy` replacement dies on `CREATE TABLE`,
   leaving a half-applied history and an app that will not start.
   The loss is recoverable — `serial_only_phase4c_prune --action restore` resets
   the rows from its archive and repairs even that damaged state — but only if
   whoever rolls back knows to run it. Nothing in the deployment path prunes,
   and a contract enforces that.
2. **Prune is per-app.** Django refuses a project-wide prune:
   `migrate tenancy --prune`, `migrate authentication --prune`.
3. **A fresh install has no pre-4B rollback path**, because it never had the
   replaced rows. Only an upgraded database retains one.

### The read-only Phase 4 audit

`serial_only_phase4_audit` **discovers** which migration history the estate
holds rather than being told: `pre-4A` (original chain), `post-4A` (chain plus
both replacement records) or `pruned` (replacements only). It reports the state
and fails closed on anything unrecognised. `--expect-state` is an optional
assertion. Its workflow derives the deployed SHA from the commit it runs from
and requires that commit to be an ancestor of the ref; the remote wrapper still
refuses to proceed unless it matches the running container. Nothing needs
repinning after a release.

### The migration-record prune — decided: skipped

Production keeps the 34 replaced `django_migrations` rows. `migrate --prune`
would remove them, and `serial_only_phase4c_prune` implements that guarded and
**reversibly** (it archives the rows first). It was proven on real PostgreSQL and
then deliberately not run.

The reason is a hazard found while building it: a rollback attempted against a
pruned database does not fail cleanly. The `authentication` replacement is pure
`RunPython`, so it re-applies and re-records before the `tenancy` replacement
dies on `CREATE TABLE`, leaving a half-applied history and an app that will not
start. `restore` repairs that, but the trap would exist for anyone rolling back
without knowing. Removing 34 inert rows is not worth it.

If it is ever run: `inspect` first for the digest, then `apply` with the typed
confirmation and a backup reference under 30 minutes old. Never plain
`migrate --prune`, which is refused project-wide and must be per-app.

### Deliberate leftovers, not oversights

- **`tests/serial_api_compat.py`** and the pre-3B fixture reconstruction in the
  Phase 3 inventory proof. The Phase 3B cleanup rehearsal still needs a pre-3B
  database, which only the 3A image produces, so the shim must survive as long
  as that rehearsal targets 3A. Every gate passes with it present.
- **`tests/retired_permissions_reference.json`** — the 14 retired permission
  codenames frozen from the deleted migrations, so the Phase 3 audit and
  Phase 3B cleanup catalogues keep an *independent* cross-check instead of the
  tooling agreeing with itself.
- **The Phase 3B archive** in production and its restore tooling.
- **19 `tests/PHASE*_RESULTS.md` evidence documents** and `todo.md`, which is
  banner-marked as a historical record of the retired family.

### Do not

- Reintroduce an inventory-mode concept.
- Delete the Phase 3B archive or its restore tooling.
- Assume "quantity" in code means the retired family — serial purchases, sales,
  returns and stock reports legitimately store counts named `qty`/`quantity`.

## System Identity

Financee is a multitenant accounting and inventory system for multiple companies. It uses Django for request handling and PostgreSQL for business logic. Each tenant/company has a separate PostgreSQL schema named `tenant_company_<id>`.

## Current Architecture

- Shared `public` schema stores Django auth, sessions, admin tables, permissions, and tenancy registry tables.
- Tenant schemas store all business tables, functions, views, triggers, and tenant schema version metadata.
- `TenantSchemaMiddleware` resolves the authenticated user's `Membership`, sets `search_path` to `"<tenant_schema>", public`, and resets it after the response.
- Users are mapped to exactly one company through `tenancy.Membership`.
- Creating a `tenancy.Company` provisions a tenant schema from `tenancy/sql/tenant_template.sql`.
- Most feature views are thin wrappers around PostgreSQL stored functions.

## Source-of-Truth Files

- Django settings: `financee/settings.py`
- Root routes: `financee/urls.py`
- Security and permission guard: `financee/security.py`
- Tenant switching helpers: `tenancy/utils.py`
- Tenant provisioning: `tenancy/provisioning.py`
- Tenant registry models: `tenancy/models.py`
- Tenant SQL template: `tenancy/sql/tenant_template.sql`
- Existing-tenant SQL rollout command: `tenancy/management/commands/apply_sql_all_tenants.py`
- Docker production stack: `deploy/docker-compose.yml`, `deploy/Dockerfile`, `deploy/entrypoint.sh`
- Functional test docs: `tests/README.md`
- Fixed issue log: `FIXED_ISSUES.md`
- Serial-only consolidation plan and audit trail: `SERIAL_ONLY_REMOVAL_PLAN.md`
- Phase 3B reversal runbook: `PHASE3B_MAINTENANCE_RUNBOOK.md`

## Key Business Modules

- Dashboard: `home`
- Party master: `parties`
- Item master: `items`
- Purchases: `purchase`
- Sales: `sale`
- Draft sale invoices (proforma), their conversion and returns: `draft`
- Purchase returns: `purchaseReturn`
- Sales returns: `saleReturn`
- Payments: `payments`
- Receipts: `receipts`
- Contra entries: `contra`
- Accounting/inventory reports: `accountsReports`
- Sales analytics: `sales_reports`
- Opening cash: `set_opening`
- Opening stock: `opening_stock`
- Owner equity: `owner_equity`
- Month close: `month_close`
- Daily Closing (one day's cash, sales and profit, and the cash that was counted): `daily_closing`
- Landed cost (expenses linked to stock): `landed_cost`
- Stock locations (where each serial is, and transfers between locations): `stock_locations`
- Authentication: `authentication`
- Tenancy/admin support: `tenancy`, `financee/admin_site.py`

### Walk-in sale payments

Bank and split payments use the existing Cash Sale invoice, with tenant-local settlement and refund allocations installed from `tenancy/sql/add_walk_in_sale_payments.sql`. The sale records inventory once and debits each payment destination in a single journal. The selected bank uses its existing debit-side posting account and bank party attribution. Posted refunds credit the original payment destinations and retain the normal stock and cost reversal.

The per-company switch defaults to disabled. `python manage.py walk_in_payments status --company-id <id>` checks installation and reconciliation. Disabling checkout keeps existing split invoices and refunds available. Keep a split-aware image as the production rollback target after activation. See [the rollout plan](SPLIT_PAYMENT_ROLLOUT_PLAN.md) for the staged verification, pilot criteria, and rollback procedure.

### Several amounts in one save: Receipt, Payment and Contra

For every company, with no switch and no new permission, installed from `tenancy/sql/add_entry_groups.sql`. Built and pushed to `main` on the owner's word on 2026-12-15.

**What it does.** "Add another amount" turns the screen's amount and note into a list of up to 20. One save makes one ordinary entry of each line, with its own number, ledger line and note, all or nothing. An entry saved with others shows "Saved together" with Edit all and Delete all: Edit all changes the date or the party of every entry, corrects, adds and takes out amounts in one save, and keeps the entry numbers. A save of more than one amount first names the party and the total. One amount is entered and posted exactly as before.

**Rule.** A group is only a number: `entry_group_id` on `receipts`, `payments` and `contra_entries`, from `entry_group_seq`. Entries belong together while they share the number, the date and the party (both parties for a contra), which is worked out when it is read. So an entry corrected alone to another party or date leaves the group, and a later Edit all cannot move it back. Each correction gives the entries a new number. Entries saved before the feature have none, and an upgrade never puts old entries together.

**Where the logic lives.** In the patch: `entry_group_json` (the group an entry belongs to, or NULL), `create_entry_group`, `update_entry_group` and `delete_entry_group`, which call the existing make, update and delete functions for each entry, so the journal triggers, invoice allocations and linked expenses rule as they do for a single entry. Each is one statement, so a refusal leaves nothing behind. `entry_group_json` carries a version; a correction or deletion from a screen that is out of date is refused. Refusals use `ALC01`, with the line or the entry they are about in the error detail. `financee/entry_groups.py` reads the form for all three views (`handle`, and the read request `<screen>/group/?current_id=`), checks the permissions, records each entry in Team Activity and words the answers. `templates/components/entry_lines.html`, `static/js/entry_lines.js` and `static/css/entry_lines.css` are the shared part of the screens.

**Permissions.** Saving several needs the screen's create permission. Edit all needs update, also create when an amount is added and delete when one is taken out. Delete all needs delete.

**Good to know.** Files go on the first entry. An entry that is applied to an invoice or attached to stock refuses a change of party and is named in the message. The offer to attach a new expense to stock follows a single save only; after a save of several, open the entry and use Attach to stock.

**Rollback.** An older build ignores the column: its entries open, change and delete one by one, and the groups are there again after an upgrade.

**Tests.** `tests/suite/test_entry_groups.py` (the rules in every company), `tests/suite/test_entry_groups_http.py` (the screens), `node tests/test_entry_lines.js`, the upgrade check in `tests/phase30_additive_upgrade.py`, and the UI and tenant SQL pins.

### The date of a return

The Sale Return and Purchase Return screens save the date that is typed on them, for every company. `set_return_date(kind, return id, date)` (`tenant_template.sql` and `production_hardening.sql`, fixed 2026-12-15) is called right after `create_sale_return`, `update_sale_return`, `create_purchase_return` or `update_purchase_return`, in the same transaction, by `saleReturn/views.py`, `purchaseReturn/views.py` and `auto_serials/returns.py`. It refuses a future date and a date before the sale or purchase of anything on the return, naming that document and its date (`ALC01`, worded in `auto_serials/state.py`; it never names a serial), then moves the return and writes its journal again on the new date. The four return functions are unchanged: without it a new return is dated today and a saved one keeps its date, so returns made before the fix keep theirs. Draft returns and walk-in bank refunds have dates of their own. Tests: `tests/suite/test_return_dates.py` and the dates in `tests/suite/test_auto_serials_returns_http.py`.

### Undoing in order

A document is changed or deleted only while nothing later stands on it (fixed 2026-12-16, `tenant_template.sql` and `production_hardening.sql`):

- a customer return, while each of its pieces is still in stock from that return (`sale_return_blockers`, `assert_sale_return_changeable`); a walk-in sale's refunded return is held by `protect_walk_in_sales_return_items`;
- an opening stock load, while none of its pieces was ever sold;
- a sale, while none of **its own** pieces is returned (`sale_invoice_has_returns`); a piece that came back from an earlier sale does not hold a later one.

Each refusal names the document to undo first and writes nothing, and the note stays free to change. A corrected purchase price reaches the returns of its pieces through `refresh_returns_of_purchase`, which keeps the Inventory account equal to the stock, and a bill keeps its vendor while part of it is back with them. The automatic serials screens word the same refusals in items and quantities. Tests: `tests/suite/test_undo_order.py`.

### One press of Save

Each save of money or stock carries a key made on the page (`static/js/save_once.js`: `SaveOnce.fetch` sends `X-Save-Key`, `<form data-save-once>` sends `save_key`). The view's decorator `@save_once` (`financee/save_once.py`) keeps the answer of a successful save in the cache for 24 hours, by company schema, user and key. The same key again gets that answer and saves nothing; while the first is still being saved it gets 409. A refused save frees its key. The page keeps Save off until the answer arrives and keeps the key when the answer is lost, so the next press repeats the same save. Two separate sales that look alike have different keys and are both saved, and a request without a key is answered as before. A repeated answer is not recorded again in Team Activity (`response.saved_before`).

Covered: sale, purchase, both returns, opening stock, owner equity, receipt, payment and contra. Not covered, on purpose: draft screens, where the reserved serials refuse a second save, and opening cash, where saving again changes nothing. A new save screen of money or stock must use both halves. Tests: `node tests/test_save_once.js`, `tests/suite/test_saving_screens_http.py`.

### One date

The companies' date is Pakistan's (`TIME_ZONE = 'Asia/Karachi'` in `financee/settings.py`, fixed 2026-12-16; it was UTC). Django applies it to the Python process, so `date.today()` follows it, and `DATABASES['default']['TIME_ZONE']` gives it to every database session, so `CURRENT_DATE` in the business functions does too. `base.html` hands it to the page as `data-time-zone`, and a screen asks `financeeToday()` (`static/js/locale_ui.js`) for today; `node tests/test_report_periods.js` fails when a script works it out by itself. A direct `psql` session is still in UTC. The older columns without a time zone (`date_created`, `created_at` of items, `movement_date`, `closed_at` of a closed month) hold the local time from this release on and UTC before it; they are shown, never used in a calculation. Report emails and Team Activity keep their own time zone settings.

### Which item, party and piece a document may name

Added 2026-12-16 (`tenant_template.sql`, `production_hardening.sql`, `add_draft_invoices.sql`, `fix_party_account_links.sql`):

- `item_id_for_name(name)` is the one way to find an item by its name: the exact name, else the same name in other letters. Every new screen or function that takes an item name must use it, or a second item is made.
- A corrected bill cannot give another item to a piece that is sold, returned or reserved (`validate_purchase_update2` returns it as `changed_serials`).
- `assert_credit_customer(party, sale)`: a credit sale needs a party of type Customer or Both. A sale that already exists for another party can still be corrected.
- `party_stands_on` keeps a party's type while entries stand on the account it would lose (messages `PPA07` and `PPA08` in `tenancy/party_errors.py`), and `PPA09` keeps the name and type of the built-in cash parties. The opening entry keeps its journal and its date.
- `draft_status_label(draft)` adds "Sale deleted" and "Sale partly deleted" to a draft's status; it is worked out when read, never stored.

Screens: Enter in a box of a line goes to the next box (`static/js/save_once.js`); a document's number is written on the screen with the document, never before it is loaded (`navigateSale("current", id)` and the same on the other screens); and a saved document takes its own serials back. Tests: `tests/suite/test_stock_party_rules.py`, `node tests/test_document_screens.js`.

### What the reports and the dashboard count

Settled 2026-12-17 (`tenant_template.sql`, `production_hardening.sql`):

- A returned piece is taken off the day it was sold, never the day it came back. `vw_sold_serial_profit`, the sales chart, today's sales and profit, the top customers and the fast-moving items all follow this, so they agree; the top vendors leave out pieces sent back.
- Opening stock is no purchase of the period, and sending it back is no purchase return of it (`monthly_income_statement`).
- Money back from an expense party, by receipt or contra entry, is credited to its own expense account (`trg_receipt_journal`, `trg_contra_journal`). `vw_dash_expenses` counts debit less credit and leaves the Month-End Close entry out.
- The Month-End Close entry names the expense party on each of its lines, so the rows of `vw_trial_balance` (accounts without their party lines, and parties) still add up to the journal. A line on an expense or revenue account must always carry the party it belongs to.
- `vw_dash_party_ar_balance` is the balance of all of a party's lines, as in the Accounts Receivable report, without expense parties and bank accounts (`party_reporting_classifications`; a bank is a party of type Both).
- `ledger_opening_balance(party, date)` is what a ledger stood at before a date. `detailed_ledger` and `detailed_ledger2` start with it as a row of their own, "Opening Balance", the one row without a `journal_id`; it is left out when it is zero, and no total counts it. The Cash Ledger has had the same row before.
- `item_transaction_history` orders a day by purchases, then sales and customer returns in turn, then vendor returns; `auto_serial_item_history_costs` does the same by document line.
- `get_items_json` sends the units in stock; `home/views.py` takes them out for a user without a stock permission.

The functions keep their columns, so an earlier image can still be put back. Tests: `tests/suite/test_report_rows.py`, `node tests/test_report_screens.js`.

### The Expenses report

The owner's request of 2026-12-23: one of the Accounts Reports, after Payable, not a page of its own (`/accountsReports/expenses/`, button `btn-expenses`, `renderExpensesForm` and `fetchExpenses` in `static/js/accounts_reports.js`; `selectReport` is replaced by the one in `detailed_ledger2.js`, so a report is registered in both).

- **Figures.** `expense_balances_json(p_from, p_to)` in `tenant_template.sql` and `production_hardening.sql`, which carries it to existing companies at the next container start. Read only, no table and no change of an existing function. Without dates it gives every expense party with its current balance, the one of its row in the Trial Balance. With two dates it gives `spent` (all of the party's lines from the first to the last day, debit less credit) and `closing_balance` (its balance at the end of the last day). One day is a range of one day.
- **A closed month.** The Month-End Close entry empties the balance, so a closed month leaves the current balance; it is left out of what was spent, as in the Income Statement and the dashboard.
- **Which accounts.** Expense parties only, so Cost of Goods Sold is not in it.
- **Who may see it.** `auth.view_accounts_reports_page` with `auth.view_trial_balance`, whose report shows the same balances: no permission was added. Its switch is `accounts_reports.expenses`, on for existing and new companies.
- **Elsewhere.** Search everything finds it ("Expenses"), Team Activity records a run and an export as for the other reports, and the PDF and CSV are the ones of the page.
- **Tests.** `tests/suite/test_expense_report.py` (the figures), `check_expense_report` in `tests/suite/test_http.py` (page, refused dates, permissions, switch) and `node tests/test_report_screens.js` (the form and its requests).

### The PDF of a sale invoice: layout, notes and ready texts

The owner's request of 2026-12-23. Only the sale invoice changed: the PDFs of purchases, returns and drafts are drawn as before.

- **Layout.** `static/js/sale_invoice_pdf.js` (`SaleInvoicePdf.build(jsPDF, invoice)`) draws it from plain values: company and INVOICE, "Bill to" with the customer's phone and address, number, date and quantity, the items with their serials, the total, how a walk-in sale was paid, notes, terms, a line to sign on and page numbers. A line whose serials are longer than a page goes on over the next ones under the same column titles, and each piece is printed once. `downloadInvoicePDF` in `sales_script.js` collects the values from the screen and is asynchronous: it first asks `GET /sale/invoice-pdf/?party=<name>` (`auth.view_sale`, switch `pdf_export.documents`) for the company's name and lines and the customer's phone and address. The cash party has neither.
- **What prints.** The company's name is the one of the admin; an empty line is left out. The sale's Description stays inside the program and is never printed.
- **Tenant SQL.** `tenancy/sql/add_invoice_pdf.sql`: `invoice_pdf_settings` (address, phone, email), `invoice_pdf_texts` (the ready texts) and `invoice_pdf_sale_notes` (one row for an invoice that has a note or texts, gone with the invoice). It posts nothing and changes no existing object. It is not folded into the template or the hardening file: `deploy/entrypoint.sh` applies it at every start and a new company gets it from `bootstrap_paths`. Schema version stays 6.
- **Wording is kept.** A ticked text is copied onto the invoice, so a text corrected or deleted later changes no saved invoice, also when that invoice is saved again. A newly ticked text takes the wording of the day; one that was deleted meanwhile is refused.
- **Saving.** The sale screen sends `pdf_notes: {note, text_ids}` with every save. `invoice_pdf/notes.py` → `save_sale_notes` runs in the transaction that saves the sale, so a refused note saves nothing; a save without the key leaves the notes alone. When only the notes differ (`sale_notes_differ`) the stored update function is not called, so the journal is not written again, and an invoice with a returned piece or a paid walk-in sale still takes a note. Every new way to save a sale must call it; a confirmed draft gets the texts that come ticked on every new sale (`save_new_sale_texts`).
- **Settings.** The Invoice PDF card on `/settings/` saves to `POST /settings/invoice-pdf/` with `auth.manage_invoice_pdf` ("Can Change Invoice PDF Details and Ready Texts", seeded by `post_migrate` in `invoice_pdf/apps.py` and given to nobody). Details and texts are saved together with the version the page was opened with, so an old page is refused. Every limit is in the SQL.
- **Switch.** `pdf_export.invoice_notes`, on for existing and new companies: off, the box and the texts leave the sale screen, the PDF and the Settings card, what is saved stays, and the company's details can still be changed.
- **Letters.** `FinanceePdfText.attach(doc, true)` draws every character the PDF's own font has not (Urdu, ₨, a star) as an image; the other PDFs do not pass `true` and are unchanged.
- **Elsewhere.** A new `invoice_pdf*` table must also be added to the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`.
- **Tests.** `tests/suite/test_invoice_pdf_http.py` (settings, saving, switches, permissions) and `node tests/test_sale_invoice_pdf.js` (what is printed and where).

### Refusals, dates, refunds and who may only look

Settled 2026-12-17 (Release 4 of the full system test):

- **Every refusal is a sentence for people.** A view never sends `str(error)`: it uses `refused_save(error)` or `database_reason(error)` of `financee/db_errors.py`. `CURATED` lists the error codes whose text was written for a person; a plain `RAISE EXCEPTION` (code `P0001`) reaches the user only when `PLAIN` knows its wording. A new rule in SQL needs its own code or a line in `PLAIN`, and its translation in `user_settings/database_messages.py` when it carries a name or a date.
- **Dates.** `financee/entry_dates.py`: an entry is dated from 2000 on, and where a screen refuses a future date it says so with the same function. A bill is not dated after the day one of its pieces was sold or went back (`WIP13` in `add_walk_in_sale_payments.sql`). `close_period_from_json` closes a month from its last day.
- **Refunds.** A customer has only a receivable account and a vendor only a payable one, so a payment to a customer and a receipt from a vendor stand on that account (`trg_payment_journal`, `trg_receipt_journal`, `trg_contra_journal`). `party_opening_account(type, direction, receivable, payable)` chooses the account of an opening balance, in either direction; an expense party's is always a debit.
- **Typed values.** `financee/typed_values.py` checks amounts, lengths, entry numbers and the values of a link. `BadLink` is answered by the tenant middleware with its message and status 400; `Http404` becomes the "not found" page.
- **Who may only look.** The `view_only_users` group is refused every change, whatever other rights a member has: also owner equity, opening cash, month close and opening stock. Their pages leave the forms out, so a page script must not expect them.
- **Older entries.** `financee/history.py` answers `?skip=20` of the four summaries, twenty documents at a time, and `static/js/older_history.js` adds them to the popup. `fn_dash_recent_transactions(limit, type)` gives the latest of one kind.
- **A saved return keeps its party**: locked on the screen (`lockParty`) and refused by the view.
- **Widths.** Between 601 and 1,279 pixels a sale or draft line puts the serials under item, price and quantity (`purchasing_styling.css`, and `auto_serials.css` for automatic serials).

- **Files.** `save_document_attachments` is called inside the transaction that saves the document. A file that cannot be stored raises a `ValidationError` in plain words, so the document is not saved without it; a replaced file is deleted only after the commit.
- **A switched-off option never holds an entry.** Invoice allocation and linked expenses: while the option is off, the SQL functions accept only amount 0, with a reason, so a saved allocation or link can be removed and its entries deleted. A bill with shipping can be deleted with its voucher while shipping on bills is off. Everything else stays refused.
- **Serial boxes.** A barcode scanner ends a serial with Enter: on Sale, Draft Invoice, Purchase and Opening Stock it goes to the next empty serial box or makes one, never to the comment.
- **Invoice PDFs.** A line whose serials are longer than a page goes on over the next pages (`downloadInvoicePDF` in `sales_script.js` and `purchasing_script.js`).

Tests: `tests/suite/test_plain_refusals_http.py`, `tests/suite/test_document_files_http.py`, `node tests/test_older_history.js`, `node tests/test_document_screens.js`.

### Invoices & Bills

One entry in the side panel of both looks (`invoices` app, `/invoices-and-bills/`), with a tab for each thing about invoices. `invoices/tabs.py` lists the tabs and who sees each; the page has no right, permission or company switch of its own, a user without a tab has no entry, and `/invoices-and-bills/` opens the first tab the user has. Built in two steps on the owner's word (2026-12-23): first Allocations and Linked Expenses, then the lists of the sales invoices and purchase bills.

- **Sales Invoices** and **Purchase Bills** (`invoices/lists.py`, `templates/invoices/list.html`, `static/js/invoice_lists.js`) show for whoever may open the Sale or Purchase screen. A list has number, date, party, items, pieces, total, returned and net, opens on this month newest first, and is searched by party or number. `?invoice=<id>` on the tab opens one document in full: items, serials, returns, payments applied, linked expenses and files. Nothing is entered or changed here; Edit opens the entry screen, which takes `?invoice=<id>` too.

- **Allocations** is the Outstanding Invoices & Bills report, shown by `allocation_report_kinds` as before. It keeps its address, `/invoice-allocations/`, so saved links still open it.
- **Linked Expenses** is shown by `landed_cost.reports.report_available` as before, which still asks for the stock reports page and switch.

**What the lists read.** `tenancy/sql/add_invoice_lists.sql` holds readers only (`invoice_list_*`): it saves nothing, adds no table and replaces nothing that exists. Returned is counted from the pieces, so a piece sold twice counts on each invoice for its own part. An opening stock load is not a purchase bill and is not listed. Paid, due and status show only while the company uses Invoice Allocations, because nobody else's receipts name an invoice; an invoice from before the option is "Unverified" and shows no amounts. Linked expenses and final cost show where `linked_costs_visible` says so, cost and profit of a sale only with `auth.can_view_sale_wise_profit` and the Sale-wise Profit switch. The serials made for items kept by quantity are left out in SQL (`invoice_list_serials_hidden`). A list sends at most 2,000 rows, says so on the page and in its PDF, and its totals count every one. PDF and CSV of a list follow the `pdf_export.reports` and `excel_export` switches; the document's PDF follows `pdf_export.documents` and is drawn by the code of its entry screen (`sale_invoice_pdf.js`, and `purchase_invoice_pdf.js`, taken out of `purchasing_script.js`).

**Tests.** `tests/suite/test_invoice_lists_http.py`, `tests/suite/_invoice_lists.py` (called by the report modules of the companies that enter items by quantity) and `node tests/test_invoice_lists.js`. The url names are `invoices:sale_page` and `invoices:purchase_page`: the earlier side panel lights Sales and Purchases by the names `sales` and `purchasing`.

A tab's address is a page of its own under the shared header (`{% invoices_header %}`, `static/css/invoices.css`). Colour a tab's words on the elements inside the link: dark mode paints every link blue, and only the open tab may look chosen.

### Daily Closing: one day, and the cash that was counted

`/daily-closing/` (`daily_closing` app, `tenancy/sql/add_daily_closing.sql`), built on the owner's word of 2026-12-28 for the website and the phone app. It shows one day: the cash drawer from the morning to what should be in it at night, the sales and the profit of the day, and what the company has and owes when the day ends. Whoever may close writes the cash they counted; the page says what is short or extra, and keeps who counted it and when. Under it stand the days of the month.

- **It never posts and never locks.** A closing writes one row in `daily_closings` and nothing else: no journal entry, no correction for what is short. The owner chose that entries of a closed day stay allowed, with a clear warning (2026-12-28). A closing keeps the figures and the entries of its day; an entry saved, changed or deleted later is found by comparing those with what is there now (`daily_closing_changes`), so nothing had to be added to any save. Such a day says "Changed after closing", lists each entry with before and now, and names the figures it moved. A day whose own entries are the same but whose morning cash is not says so more quietly. A day may be counted again; every count stays.
- **The figures are those of the other reports.** Cash follows the Cash Ledger, sales, cost and expenses follow the Income Statement (`auto_serial_income_statement`), so the days of a month add up to it; balances follow the Company Position of that day. A return is therefore taken off the day it came back, not the day of the sale as on the Dashboard: "Sales today" there and "Net sales" here differ by today's returns, and "Profit today" also by the expenses. The Month-End Close entry is left out.
- **Who sees what.** `auth.view_daily_closing` opens it, `auth.close_daily_cash` closes; both are seeded by `daily_closing/apps.py` after `migrate` and given to nobody. Profit, the balances and the worth of the stock are sent only to people who may open the reports they come from (`_shown` in `daily_closing/views.py`), so a cashier can count the cash and see no profit. The `view_only_users` group only looks. The company switch is `daily_closing`: off in the default plan of a new company, on in every company that existed before it, as with every new switch.
- **Closing.** The page sends the cash that should be there as it showed it; if that has changed meanwhile the server refuses (`ALC01`) and the page shows the day as it is. One press counts once (`@save_once`; `DAILY_CLOSING` in `mobile/saving.py` for the phone). Team Activity records it as `daily_closing`: the patch adds that word to `activity_events_kind_check`, the only thing it changes of what existed.
- **One script for both.** `static/js/daily_closing.js` words the page and makes the PDF (one page) and the CSV; the phone app has the same script make its files (`file`, `list`) and words its own page in `mobile_app/lib/closing.dart`, held to the script by the cases in `mobile_app/test/website_cases.json`. Times are the server's, wherever they are read.
- **Tests.** `tests/suite/test_daily_closing.py` (every figure against the reports, late entries of every kind), `test_daily_closing_http.py` (rights, one press, refusals, switch, Team Activity), `node tests/test_daily_closing.js`, and for the phone `test_mobile_rare_jobs_http.py` and `mobile_app/test/closing_test.dart`.

### Landed cost: expenses linked to stock

Two per-company options, both off for every existing and new company, installed from `tenancy/sql/add_landed_cost.sql`. The patch is registered for rollout and provisioning and applied at every container start after the allocation patch. Tenant schema version stays 6, there is no public migration, and nothing was added to the bootstrap database script.

- **Attach a paid expense.** A Payment or Contra entry posted to an Expense party can be attached, in whole or in part, to purchase bills, opening stock loads or single serials. The attach screen is `/landed-cost/<payment|contra>/<id>/`, reached from the Payment and Contra screens. A bill-level link is shared over the bill's serials equally or by purchase value.
- **Shipping on the purchase bill.** Each item line takes an optional shipping amount per piece. Saving the bill posts one voucher for the bill's shipping to the company's default shipping account, with one link per serial at its line's rate. "Paid from" decides the voucher: a payment for Cash, a contra entry for a bank account, or a shipping charge (`landed_cost_charges`, reference `SHP-n`, its own balanced journal entry) when the vendor or another party is owed it.

**Accounting rule.** A link never posts. Expenses stay in their expense accounts, and stock value and cost of goods sold stay at purchase price. Final cost (purchase cost plus linked expenses) is a reporting figure: it shows on the Serial Ledger, Stock Worth, the purchase bill and the Linked Expenses report, and the sale screen's below-cost warning compares against it. Do not move it into `create_sale`, the journal builders or the profit reports without a new owner decision; `LANDED_COST_PLAN.md` records the decisions.

**Where the logic lives.** Every rule is in the patch: `save_landed_cost_links`, `save_landed_cost_bill_shipping`, `release_landed_cost_bill_shipping`, `set_landed_cost_settings` and the `landed_cost_*` readers. No existing function, view or trigger body is replaced. The `landed_cost` app holds thin views (`views.py` for the attach screen, `reports.py`, `selling.py`, `purchase.py`) and the `landed_cost_ui` template tags. Each tag renders nothing for a company that does not use the feature, and must stay on a neighbouring element's line, so that company's pages stay byte-identical. The purchase view calls `landed_cost.purchase.bill_shipping()`: release before `update_purchase_invoice` or `delete_purchase`, save after the bill is written, all in the bill's transaction.

**Safeguards.** Eight triggers, reported by `landed_cost_status_json()` as `safeguards_installed`, refuse deleting a linked voucher, bill or serial, lowering a voucher below what is attached, and changing a bill's shipping voucher from the Payment or Contra screen. A deferred constraint trigger refuses to commit a change that leaves a bill's shipping voucher out of step with the bill: amount, account, date, and the vendor where the vendor is charged. Refusals use error code `ALC01`, which the screens show as worded.

**Linked Expenses report.** A tab of Invoices & Bills since 2026-12-23 (see below), on the owner's word; until then one of the stock reports. Its page (`templates/invoices/linked_expenses.html`) has the form card, `#reportTable` and script of the stock reports, and names its one report in `data-single-report`, so `selectReport('linked-expenses')` hands over to `FinanceeLandedCostReports.report()` and the toolbar, search box, PDF and CSV are the ones every stock report has. `?report=linked-expenses` on the stock reports page goes on to the tab. `{% landed_cost_reports %}` on the stock reports page now holds only what the breakdown under a Serial Ledger needs. `stock_reports.js` clears what linked expenses added whenever another report is chosen, exports a totals row from the table's footer while no row is filtered out, and writes a cell's `data-csv` value to a CSV in place of its grouped text. The rows come from `/landed-cost/lookup/report/`.

**Permissions.** No new permission. Attaching needs view and update on the voucher's screen plus `auth.view_purchase`. Linked Expenses needs the stock reports page (`auth.view_stock_reports_page` and the company's `stock_reports` switch) and a Payment or Contra screen with `auth.view_purchase`, and lists only the voucher types the user may open. Shipping on a bill needs the purchase permission for the action plus `auth.create_payment` for Cash or `auth.create_contra_entry` for a bank account; charging a party needs only the purchase permission.

**Operating it.** The company page of the admin panel has both switches and the two defaults (see Per-Company Feature Flags, module switches). From a terminal: `python manage.py landed_cost status|enable|disable|configure --company-id <id>` with `--option attach|bill-shipping`, `--shipping-account`, `--paid-from cash|vendor|party`, `--paid-from-party`, `--actor` and `--reason`. Bill shipping needs attaching on, a default shipping account and a default "Paid from". Switching an option off keeps links and breakdowns readable and the safeguards in force; a bill that has shipping can then be edited only where its voucher would not be left behind.

**Rollback.** Rehearsed on 2026-12-13 with the previous build (`d1aaaa3`) started on a database holding hand-made links and bills with shipping charged to the vendor, paid from Cash and paid from a bank. It started without a refusal and left every `landed_cost_*` object in place. Journals, ledgers, Trial Balance and stock read exactly as under the new build, and shipping charged to a vendor still shows on that vendor's ledger because it is an ordinary journal entry. The triggers kept refusing, with their own messages, deleting a linked payment, contra entry or bill, removing a serial that carries shipping, and moving such a bill's date. A build without the feature cannot change a bill's shipping, so return to the new build for that. Returning to it found the data unchanged. Switching an option off for a company is the first response to a problem and changing the build is the second; neither needs a data change.

**Tests.** `tests/suite/test_landed_cost*.py` (six modules), `node tests/test_landed_cost.js`, the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`, and the UI, tenant SQL and purchase-view pins in `tests/phase2_serial_runtime_removal_contracts.py`. `tests/landed_cost_baseline.py` captures and compares table fingerprints, definitions and recorded responses across a release.

### Stock locations: where each serial is

One per-company option, off for every existing and new company, installed from `tenancy/sql/add_stock_locations.sql`. The patch is registered for rollout and provisioning and applied at every container start after the landed cost patch. Tenant schema version stays 6, there is no public migration, and nothing was added to the bootstrap database script.

- **Locations.** A company keeps a list of locations by name. The starting location is named once, when the option is switched on; stock bought before, and any bill saved without a location, counts there. One location is the default for new bills. A location is never deleted, and can be deactivated only when it holds no stock and no open transfer leaves it or heads to it.
- **On the purchase bill.** The purchase screen and the opening stock screen get one Location box for the whole bill. It can be corrected until one of the bill's serials has been shipped.
- **Transfers.** The stock locations screen (`/stock-locations/`, in the menu for a company that uses the option) ships serials from one location to another under a number `TR-n`, receives the ones that arrived, undoes a receipt, cancels pieces still in shipping and prints a transfer slip as a PDF. `?transfer=<id>` on that screen opens one transfer.
- **Reports and sale screens.** The Stock Report, Stock Summary, Item Detail and the serial ledgers show where each piece is; Stock Transfers is one of the stock reports. The Sale, Draft Invoice and Confirm Draft screens show where each entered serial is and warn, without stopping the save, when one is in shipping.

**Tracking rule.** A location never posts: shipping, receiving or changing a location creates no journal entry and no stock movement, and changes no purchase, sale, return, cost or in-stock flag. Where a serial is, is read by the view `stock_location_units`: in shipping while it is on a shipped line of a transfer, otherwise at the destination of its latest receipt, otherwise at its bill's location (`stock_location_bills`), otherwise at the starting location. A sale or a return needs no step, so a customer return is back where the piece was sold from. For every item, the quantity at all locations plus the quantity in shipping equals the stock quantity. Location never restricts a sale, a return or a bill edit: a transfer line keeps the serial number as text and shows the piece as sold, returned to the vendor or removed from its bill. Do not make a location post, block a document or change a stock figure without a new owner decision; `STOCK_LOCATIONS_PLAN.md` records the decisions.

**Where the logic lives.** Every rule is in the patch: `set_stock_location_settings`, `save_stock_location`, `set_stock_location_bill`, `create_stock_location_transfer`, `add_stock_location_transfer_serials`, `update_stock_location_transfer`, `receive_stock_location_transfer`, `undo_stock_location_receipt`, `cancel_stock_location_transfer` and the `stock_location_*` readers. Every object's name begins with `stock_location`. No existing table is altered, no existing function, view or trigger body is replaced, and the patch adds no trigger (a contract refuses `CREATE TRIGGER` and any `ALTER` or `DROP` line in it). Refusals use error code `ALC01`, which the screens show as worded and translated. The `stock_locations` app holds thin views (`views.py` for the screen and the list of locations, `transfers.py`, `purchase.py`, `reports.py`) and the `stock_locations_ui` template tags. Each tag renders nothing for a company that does not use the option, and must stay on a neighbouring element's line, so that company's pages stay byte-identical. The purchase and opening stock views call `stock_locations.purchase.bill_location()` and save the location in the bill's transaction. The existing report functions and requests are untouched: the locations come from the app's own read requests and `static/js/stock_location_reports.js` merges them into the stock reports page, called from `stock_reports.js` only behind `if (window.FinanceeStockLocationReports)`.

**Routes.** All under `/stock-locations/`: the screen itself, `lookup/locations/`, `locations/save/`, `lookup/bill/<purchase|opening>/<bill id>/`, `opening-stock/<bill id>/location/`, `lookup/transfers/`, `lookup/transfer/<id>/`, `lookup/serials/`, `transfers/create/`, `transfers/<id>/<add|update|receive|undo|cancel>/`, `reports/stock/`, `reports/serial/`, `reports/transfers/` and `lookup/sale-serials/<sale|draft|convert>/`. Shipping, adding serials, receiving, undoing and cancelling each carry a request key, so a repeated submission cannot act twice.

**Stock Transfers report.** One of the stock reports, not a page of its own: `{% stock_location_reports %}` adds a `report-btn` button to the stock reports side panel, and `?report=stock-transfers` on the stock reports page opens it directly. Keep the entry a `<button>`, as for Linked Expenses.

**Permissions.** Four, seeded by an idempotent `post_migrate` handler in `stock_locations/apps.py` so that no migration row is added: `auth.view_stock_transfer` (open the screen and the Stock Transfers report), `auth.create_stock_transfer` (ship, change a transfer before its first receipt, cancel pieces in shipping), `auth.receive_stock_transfer` (receive and undo a receipt) and `auth.manage_stock_locations` (add, rename and deactivate locations, choose the default for new bills). The Location column beside a stock report needs exactly what that report needs. Choosing the location on a bill needs the purchase or opening stock permission for that action. The panel on a sale screen needs what that screen's own serial lookup needs. The view-only group is refused every change. Users are not tied to a location. There is no route guard prefix and no feature switch in `tenancy/features.py`: the views check the company's own setting and the permissions. The four codenames are named in `tests/phase4b_migration_transition.sh`: that gate requires every other permission to be retained across an upgrade, so it leaves the `post_migrate` ones out of its count and asserts separately that a fresh install and an upgrade each seed exactly four and grant them to no one.

**Operating it.** The company page of the admin panel has the switch and the starting location (see Per-Company Feature Flags, module switches). From a terminal: `python manage.py stock_locations status|enable|disable --company-id <id>` with `--starting-location <name>` the first time a company is switched on, and `--actor` and `--reason` for every change. Several `--company-id` values are all or nothing. Switching off keeps every location, transfer and history row and returns the purchase, opening stock, sale and report pages to their earlier form; the stock locations screen then shows what is recorded, read only, and bills saved meanwhile count at the starting location. Switching on again continues from the recorded state. The starting location cannot be changed afterwards. `stock_location_status_json()` reports, per company, the switch, the counts, `stock_without_location` and `pieces_in_two_transfers`, which must both be 0.

**Rollback.** Rehearsed on 2026-12-14 with the previous build (`deec19b`) started on a database where every company had the option on, a second location and a transfer in progress. It started without a refusal, applied none of this patch and left every `stock_location` object in place, and its own suite passed there. Through its purchase and sale screens a bill whose pieces were on a transfer was repriced, a piece in shipping was taken off its bill, another was sold, another returned to the vendor, the sold one returned by the customer, and new stock was bought; nothing was refused, because the patch adds no trigger. Back on the new build the company read the same as under the previous build, the sold, removed and returned pieces showed as such on their transfer, the stock bought meanwhile counted at the starting location, and the transfer could be finished. A build without the feature shows no location and cannot ship or receive. Switching the option off for a company is the first response to a problem and changing the build is the second; neither needs a data change.

**Tests.** `tests/suite/test_stock_locations*.py` (six modules: rules, switch and isolation, the screens, transfers, reports and sale screens, and the matrix of every document action on a piece in each place), `node tests/test_stock_locations.js`, the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`, and the UI, tenant SQL and purchase-view pins in `tests/phase2_serial_runtime_removal_contracts.py`. `tests/stock_locations_baseline.py` captures and compares table fingerprints, definitions and recorded responses across a release. `tests/STOCK_LOCATIONS_REVIEW.md` records the complete system test and the owner's review checklist.

### Automatic serials: stock by item, quantity and price (in progress)

One per-company option, off for every existing and new company, installed from `tenancy/sql/add_auto_serials.sql`; `AUTO_SERIALS_PLAN.md` is the plan and its record. Phases 2 to 7 of 8 are done on the local branch `feature/auto-serials`: storage, rules and the switch, the purchase and opening stock screens, the sale screen, the two return screens, the reports, Spotlight and linked expenses, then the complete system test, recorded in `tests/AUTO_SERIALS_REVIEW.md` with the owner's manual checklist. The owner's review on 2026-12-15 asked for three fixes, made on the branch: a serial box for each piece on the sale, the purchase screen's column headings, and the Income Statement's cost. On the owner's word `main` was fast-forwarded to `f78985d` and pushed on 2026-12-15; CI passed every gate and the owner approved the deploy and switched company 4 (Global Mobile Enterprise) on from the admin page the same day, before it had any documents. Its first real purchase and sale remain to be checked against the client's figures. The patch is registered for rollout and provisioning and applied at every container start after the stock locations patch. Tenant schema version stays 6, there is no public migration, and nothing was added to the bootstrap database script.

**Rule.** The serial engine stays. For a company with the option, the database gives every piece bought its own serial number (`AS-` and ten digits, from `auto_serial_number_seq`), a sale takes the item's oldest pieces in stock (bill date, bill, bill line, piece; within a bill line a piece a customer returned goes last), a customer return names an invoice, an item and a quantity and brings back the pieces that invoice took last, and a return to a vendor names a bill and returns its pieces still in stock. Edits keep the pieces a document already has. The existing `create_purchase`, `update_purchase_invoice`, `create_opening_stock`, `create_sale`, `update_sale_invoice`, return functions and journal builders are called unchanged, so the books are those of any serial company and cost of goods sold is first in, first out. The numbers are never to be shown to the company. Refusals are worded in items and quantities and never name a serial. A sale line has an optional serial box for each piece; what is typed is kept as a note in `auto_serial_sale_notes`, one row per line and box (`piece`, 1 to the line's quantity), and never matched to stock. A serial typed twice on one sale, in any case, is refused. `auto_serial_new_serials(count)` makes a bill's or a load's numbers in one query, planned on every call, and passes over a number a piece already has; `auto_serial_next()` asks it for one. A cached plan made the passing-over check slow down within a connection (`CONN_MAX_AGE`) as the table grew, which the load test found.

**Where the logic lives.** Every rule is in the patch: `set_auto_serial_settings`, `auto_serial_status_json`, the request functions `auto_serial_create_purchase`, `auto_serial_update_purchase`, `auto_serial_create_opening_stock`, `auto_serial_create_sale`, `auto_serial_update_sale`, `auto_serial_create_sale_return`, `auto_serial_update_sale_return`, `auto_serial_create_purchase_return`, `auto_serial_update_purchase_return`, the previews `auto_serial_sale_preview_json`, `auto_serial_stock_json`, `auto_serial_sale_returnable_json` and `auto_serial_bill_returnable_json` (what each line can still return, at its price when all its pieces share one), the readers `auto_serial_sale_return_lines_json` and `auto_serial_purchase_return_lines_json` (a saved return as invoice or bill, item, quantity, price and amount), and the guard `auto_serial_assert_sale_return_changeable` (a customer return whose pieces were sold again, or came back on a later return, can be neither changed nor deleted). Each request takes one lock per company until it commits (`auto_serial_lock`), so two sales cannot pick the same last pieces. Every object's name begins with `auto_serial`; no existing object is altered or replaced, and the patch adds no trigger (a contract holds it to that). Refusals use error code `ALC01`.

**Switch.** Switched on or off only while the company has no purchase, opening stock, sale, return or draft. While it is on, Draft Invoices, stock locations, shipping on purchase bills and invoice allocation are refused; while any of them is on, the option is refused. Linked expenses can be on with it. The admin company page has the switch (see Per-Company Feature Flags, module switches). From a terminal: `python manage.py auto_serials status|enable|disable --company-id <id> --actor <name> --reason <text>`; several `--company-id` values are all or nothing.

**Screens.** The `auto_serials` app (no models) holds the screen side. `state.py` decides per request whether the option is on (`auto_serials_enabled`, which also answers no for a schema without the patch), translates the refusals that carry figures (`worded`) and drops any message that names a generated serial (`safe_message`). `purchase.py` turns a bill's lines of item, quantity and price into `auto_serial_create_purchase` or `auto_serial_update_purchase` in one transaction with the description and attachments, matches item and party names without regard to case (an edit passes the party's stored name, which `update_purchase_invoice` and `update_sale_invoice` match exactly), reopens a bill as quantities and words a delete refusal as a count of pieces; `opening_stock.py` does the same for opening stock loads and their details. `sale.py` turns a sale's lines of item, quantity, price and the optional serials typed in its boxes (`notes`, at most one for each piece and 200 characters each) into `auto_serial_create_sale` or `auto_serial_update_sale`, asks before saving a line priced at or below the buying price of the pieces it would take (`auto_serial_sale_preview_json`; against final cost when linked expenses are shown and raise it), refuses bank payments on a cash sale, reopens a sale as item, quantity, price and the typed serials in their boxes, and refuses to delete or change a sale whose pieces have been through a customer return. `purchase/views.py`, `opening_stock/views.py` and `sale/views.py` hand over to these only when the option is on, so other companies keep their code path unchanged; the serial checks and lookups of all three screens refuse a company with the option. The inline tag `{% auto_serials_lines "purchase" %}` (or `"opening"`, `"sale"`) renders nothing unless the option is on; otherwise it sends the screen's labels, and for the sale every item with its pieces in stock, 0 for none (`auto_serial_stock_json`; the item search offers those in stock first and marks the others "0 in stock", so an empty stock does not look like a broken list), and loads `static/js/auto_serial_lines.js` and `static/css/auto_serials.css`, which reshape the existing rows into item, price and quantity, and on the sale add the item search, the stock left under each line and a serial box for each piece of the typed quantity (numbered, stacked and scrolling as other companies' serial boxes do; Enter moves to the next box, serials pasted one to a line fill the boxes, and a serial typed twice is marked). The column headings share the lines' grid, with a Remove column of fixed width. The sale PDF prints the typed serials where serials were. `returns.py` serves both return screens (`saleReturn/views.py` and `purchaseReturn/views.py` hand every post to `return_post` when the option is on): it answers what a customer or vendor can return (`action: returnable`), turns lines of sale invoice (or bill), item and quantity into the create or update functions in one transaction with the description and attachments, keeps a saved return's party, refuses walk-in refunds, checks the guard before deleting a customer return, and reopens a return as lines. Over-returning is refused in quantities, counting every line of one invoice (or bill) and item together. `{% auto_serials_lines "sale_return" %}` and `"purchase_return"` load `static/js/auto_serial_returns.js` instead, which turns each row into a search over those lines with the quantity that can come back under it, and prints the return PDFs by invoice or bill, item, quantity and amount. No route was added.

**Reports, Spotlight and linked expenses.** For a company with the option, the reports that list serial numbers (Stock Serial Wise, the four Serial Ledgers and Item Detail) are hidden whatever their switches say: `auto_serials.state.HIDDEN_FEATURES` is passed to `features_map` by the context processor and to `enabled_sibling_path`, the middleware refuses their requests (a page opens the first report left, a data request gets 403), and Spotlight leaves them out. The other reports read new functions of the patch instead of the serial ones, chosen in the views only when the option is on: `auto_serial_stock_worth` (Stock Worth by bill line in stock, oldest first, with linked expenses and final cost when they are shown), `auto_serial_item_history` (Item History by document line, with the serials typed on a sale line, through `auto_serial_line_notes`), `auto_serial_sale_wise_json` (Sale-wise Profit by sale line, returned pieces left out, with the report's own totals), `auto_serial_detailed_ledger2` (the Detailed Ledger, its document panels by item and quantity through `auto_serial_ledger_details`; the ledger rows are unchanged) and `auto_serial_income_statement` (the Monthly Reports Income Statement with the cost of goods sold in place of purchases: the purchase price of the pieces sold in the period, less that of the pieces customers returned in it, as posted to Cost of Goods Sold, with the gross profit; month-end close entries are left out of cost and expenses, as the close itself leaves them out). Spotlight has no serial results for such a company (`policy.serial_access`) and finds a sale by a serial typed on one of its lines (`auto_serial_noted_sales`). Linked expenses attach to a bill or an opening stock load only (`auto_serial_save_landed_cost_links` refuses a piece; the serial lookup refuses), bills are found by number, vendor or date (`auto_serial_find_bills_json`), and the preview and a bill's costs come by line (`auto_serial_preview_json`, `auto_serial_bill_cost_json`); the Linked Expenses report has no serial filter and the cost of one piece is refused. On the pages, `{% auto_serials_reports "stock" %}`, `"sales"` and `"monthly"` (after each page's own script) load `static/js/auto_serial_reports.js`, which names the new columns, gives Sale-wise Profit its columns by line and draws the Income Statement (and its PDF) with the cost of goods sold when the server sends it so (`cost_basis: "sold"`); the attach screen and the stock reports subtitle word their text for pieces through inline conditions, and `landed_cost.js`, `landed_cost_reports.js` and `detailed_ledger2.js` read the lines where the server sends them. No existing report function changed, and other companies' pages render as before. Report emails still use `sale_wise_profit_json`; they are outside this release.

**The final cost of one piece.** Where such a company uses linked expenses, three screens also say what one piece costs in the end: the purchase price plus the piece's share of the expenses on its bill. They are the bill panel's "Each line" table, Stock Worth and Item History (on purchase and opening stock lines; a sale line has none). `auto_serial_piece_cost(total, pieces)` is the one place it is worked out, rounded to the paisa, so the three agree. It is a reporting figure like every final cost: nothing posts it. The two reports read it from `auto_serial_stock_worth_costs()` and `auto_serial_item_history_costs()`, readers of their own: the image of an earlier release creates `auto_serial_stock_worth()` and `auto_serial_item_history()` again at every start, and PostgreSQL refuses to create a function again with other columns, so those two must keep theirs or that image could not be put back. The same holds for every function that returns a table.

**Fewer columns in the stock reports (2026-12-18, on the owner's request).** For such a company Stock Summary leaves out the item number and the pieces reserved on drafts (it cannot keep drafts), and Stock Worth leaves out the item number, the market price and the three running totals; the views simply select fewer columns of the same readers (`stock_summary()`, `auto_serial_stock_worth()`, `auto_serial_stock_worth_costs()`). `auto_serial_reports.js` adds Stock Worth's totals under its last row instead (quantity, pieces, purchase value and, with linked expenses, linked expenses and final cost; a price of one piece is not added). The row is the table's `tfoot.auto-serial-totals`, so the page's PDF and CSV take it while every row shows, and it hides while the filter leaves rows out. Item History, where the company uses linked expenses, reads `auto_serial_item_history_expenses()`: the same rows with a `linked_expenses` column that names each expense on a purchase or opening stock line, with its voucher and the amount that line carries ("CARRY (CON-2) 148500.00", the next after "; "), next to the price and the final cost per piece. The rows of every Item History reader come from `auto_serial_item_history_lines()`, unordered, with the document line each came from. Other companies' reports keep every column.

**The bill panel reads as a sum (2026-12-18, on the owner's request).** For such a company the "Expenses on this bill" panel under a purchase bill (`autoPanel` and the pure `autoBill` in `static/js/landed_cost_reports.js`) shows what the bill comes to first, "Purchase cost + Linked expenses (their share of the purchase cost) = Final cost", then a table of the expenses alone (name, voucher, date, how it is shared, amount) with a "Total expenses" row, then the always-open "Each line" table: item, quantity, purchase price, expense per piece, final cost per piece and where the pieces are. The expense per piece is the final cost per piece less the purchase price, so the sum on screen always adds up; a bill with several lines also gives each line's own sum under its item. On a phone (640px and below) each row is a small card of "column: value" lines, read from each cell's `data-label`, so nothing is cut off. The note is shorter: "Final cost is for your information. The books keep the purchase cost." The server's answer (`auto_serial_bill_cost_json`) is unchanged, and so are the panel of a serial company and the labels it is sent: the new labels are in `AUTO_LABELS` (`landed_cost/reports.py`), sent only to a company with automatic serials.

**Linked Expenses in seven columns, with links (2026-12-18, on the owner's request).** For such a company the Linked Expenses report (`list.no_serials` in `landed_cost_reports.js`, `autoCells`/`autoRow`) shows Date, Voucher (its number linked to the voucher screen, its kind under it), Expense (who paid it under it), Amount, Attached to (each bill or opening stock load linked to its own screen, with its vendor, and its share when there are several), Where it is now (only the parts that are not zero) and Status (coloured; what is left, and "Attach the rest" or "Attach to stock" linked to the voucher's attach screen). An "Items" button under the bills opens a row of each bill's items: pieces, this expense per piece, its amount and the final cost per piece, the bill panel's figure. The data come from `report_data`, which for such a company adds `bills` (from `auto_serial_linked_expense_bills_json(p_vouchers)`, a reader of the patch) and `attach_url` to each row, each link only for a user who may open that screen (`can_see_bill_cost`, `can_see_opening_stock`, `can_attach` while attaching is switched on). The opened row is marked `data-detail-row` and its items are a grid, not a table, because `stock_reports.js` reads every table row inside the report: the page's search, row count, PDF and CSV leave it aside, and the PDF reads a cell's `data-pdf` in place of what it draws. On a phone each row is a card of "column: value" lines. `auto_serial_reports.js` hides the page's own PDF and CSV buttons above the table, since each report adds a set beside the search box. The new labels (`AUTO_LIST_LABELS`) go to such a company only; other companies' report and page are unchanged.

**Tests.** `tests/suite/test_auto_serials.py` (provisions a company of its own and drops it at the end: every rule, the refusals, two connections racing for the last pieces, the books afterwards and the plan's acceptance example) and `tests/suite/test_auto_serials_switch.py` (the command, the admin page, the refusals between options and isolation), `tests/suite/test_auto_serials_http.py` (the purchase and opening stock screens, their refusals and permissions, and another company's screens unchanged), `tests/suite/test_auto_serials_sale_http.py` (the sale screen: the acceptance example's cost of goods sold, the below-cost questions, refusals, permissions, edits, deletion, two users selling the last pieces at once, and another company still selling by serial), `tests/suite/test_auto_serials_returns_http.py` (both return screens: the acceptance example's returns leaving 7 in stock, over-returning refused in quantities, refusals, permissions, reopening as lines, edits, deletion, the sold-again guard, a cash sale's return, and another company still returning by serial), `tests/suite/test_auto_serials_reports_http.py` (every report, dashboard read, Spotlight search and linked-expense screen: hidden reports refused, figures by line, no generated serial in any response, and another company's serial reports unchanged), `tests/suite/test_auto_serials_company_http.py` (the rest of what the client uses, on a company with the client's switches: items and parties, opening cash, payments, receipts, contra, owner equity and month close around the acceptance example, the balances and cost of goods sold, the closed month's Income Statement agreeing with its close, every switched-on screen opening and every switched-off feature refused), `tests/test_auto_serials.js` (the line and return line rules, the screen hooks and the reports script, run in CI), the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`, and the tenant SQL pin and registration contract in `tests/phase2_serial_runtime_removal_contracts.py`. `tests/auto_serials_baseline.py` captures and compares table fingerprints, definitions and recorded responses across a release. The serial harnesses (`test_system.py`, `test_transaction_lifecycle_deep.py` and the suite's serial modules through `_harness.discover_tenants`) leave a company with the option to these modules and print a line saying so (`_harness.uses_automatic_serials`): its screens refuse the serials they enter.

### Serial items and quantity items in one company

One per-company option, off for every existing and new company, installed from `tenancy/sql/add_auto_serial_items.sql`; `AUTO_SERIAL_ITEMS_PLAN.md` is the plan and its record, `tests/AUTO_SERIAL_ITEMS_REVIEW.md` the test record and the owner's checklist. Built on the branch `feature/auto-serial-items` (2026-12-20 and 21) and pushed to `main` on the owner's word on 2026-12-21, after a local review copy; no company has it until the owner switches it on. It is for a new company that sells phones by serial number and accessories by quantity. It is not a company type and not a second kind of stock: there is still one serial engine, and no inventory-mode concept.

**Rule.** With the option on, each item says how its stock is kept: "By serial number" (the default, as in every serial company) or "By quantity". The choice is made on the item pages and is fixed from the item's first purchase or opening stock load. A line of an item kept by serial number is entered with its serials, as always. A line of an item kept by quantity is entered as item, quantity and price: the database gives each piece a serial number of its own (`AS-` and ten digits, the numbering of automatic serials), a sale takes the item's oldest pieces in stock, a customer return names the invoice, the item and a quantity, and a return to a vendor names the bill. One document holds both kinds of line. The existing `create_purchase`, `update_purchase_invoice`, `create_opening_stock`, `create_sale`, `update_sale_invoice`, the return functions and the journal builders are called unchanged, so the books are those of any serial company and cost of goods sold is first in, first out. A typed serial may not look like a generated one, so in such a company the look alone tells the two apart, and a generated number is never shown: not on a screen, PDF, CSV, message, email or search result.

**Where the logic lives.** Every rule is in the patch, which adds three tables (`auto_serial_items_settings`, its history, and `auto_serial_items`, the items kept by quantity), no trigger, and alters or replaces no existing object; every name begins with `auto_serial_items`. It is carried by path in `rollout_files` and `bootstrap_paths` of `tenancy/schema_families.py`, not copied into the template. The settings and the choice: `set_auto_serial_items_settings`, `auto_serial_items_status_json`, `set_auto_serial_items_kind`, `auto_serial_items_by_quantity`. The translation at the door: `auto_serial_items_check_typed`, `auto_serial_items_checked_lines`, `auto_serial_items_bill_lines`, `auto_serial_items_opening_data`, `auto_serial_items_sale_lines`, `auto_serial_items_sale_return_serials` and `auto_serial_items_purchase_return_serials` turn the quantity lines of a document into the serial lines the unchanged functions take. The readers shape a saved document and each report back. `auto_serial_items_require_on` refuses all quantity work while automatic serials or stock locations are on beside the option.

**Screens.** The `auto_serial_items` app (no models of its own) holds the screen side. `state.py` answers whether the request's company has the option (`auto_serial_items_enabled`, also no for a schema without the patch), words the refusals, and holds the last check before an answer leaves. `documents.py` has the decorator `kept_by_quantity`, which holds the company's lock for one save and passes the answer through that check, and the helpers the purchase, opening stock and sale views call after their own checks (`check_lines`, `fill_bill`, the sale's lines and stock preview); `returns.py` does the same for the two return views and the allocation release preview; `items.py` saves and shows the choice on an item. The views call in only when the option is on, so for every other company they run the statements they ran before. The template tags of `auto_serial_items_ui` (`auto_serial_items_lines`, `_choice`, `_script`, `_reports`) render nothing for any other company, which keeps its pages byte-identical. In the browser: `auto_serial_items.js` (a line by quantity on a bill, an opening stock load and a sale), `auto_serial_items_choice.js` (the choice on an item), `auto_serial_items_returns.js` (quantity lines on both return screens), styled by `auto_serial_items.css`.

**Reports.** Each report reads a reader of the patch that holds both kinds, chosen in the view only when the option is on (`auto_serial_items/reports.py`): a piece of an item kept by serial number is a row with its serial, and the pieces of an item kept by quantity are one row for each document line, with how many they are. Stock Serial Wise and Item Detail (`auto_serial_items_stock_report`, `auto_serial_items_item_stock`), Stock Worth (`auto_serial_items_stock_worth`), Item History (`auto_serial_items_item_history`), Sale-wise Profit (`auto_serial_items_sale_wise_json`) and the Detailed Ledger's panel (`auto_serial_items_detailed_ledger2`). Each takes the rows of the report it stands in for, so the totals are the report's own. The Income Statement is `auto_serial_income_statement`, by cost of goods sold. The Serial Ledgers, Spotlight, the serial's cost and the Linked Expenses filter answer a generated number as a serial nobody has. Linked expenses: a bill's expense is shared over all its pieces, the preview shows a quantity for a line (`auto_serial_items_preview_json`), and an expense is attached to one piece only for an item kept by serial number (`auto_serial_items_save_landed_cost_links`). The report email reads what the screen reads and gains a Quantity column (`reportmailer/reports.py`); other companies' emails are unchanged. The three report pages are drawn by the script of the reports by item and line (`auto_serial_reports.js`).

**The check at the door.** `TenantSchemaMiddleware.process_response` passes every answer through `auto_serial_items.state.at_the_door` before the search path is put back. An answer that holds no text with the generated look is not even asked about. One that does, for a company with the option, has the number taken out, and the slip is logged at ERROR and recorded in `TAKEN_OUT`, which the tests read: it must stay empty, since each reader is meant to do its own work.

**Switch.** Switched on or off only while the company has no purchase, opening stock, sale, return or draft. It never shares a company with automatic serials, stock locations or Draft Invoices: the admin page and the commands refuse whichever is switched on second, and the draft screens, report and dashboard card are hidden for such a company whatever its own switches say (`auto_serial_items.state.HIDDEN_FEATURES`). Shipping on purchase bills, linked expenses, invoice allocation, walk-in bank payments, split payments and the report email work with it. The admin company page has the tick "Serial items and quantity items" (see Per-Company Feature Flags, module switches). From a terminal: `python manage.py auto_serial_items status|enable|disable --company-id <id> --actor <name> --reason <text>`; several `--company-id` values are all or nothing.

**Rollback.** An image without the feature treats such a company as a serial company: its books stay correct, but its screens would show the generated serials of its quantity items and ask for a serial to sell one. Prefer fixing forward.

**Tests.** `tests/suite/test_auto_serial_items.py` (the rules in the database, on a company of its own), `test_auto_serial_items_http.py` (items, purchases and opening stock), `test_auto_serial_items_sale_http.py` (sales), `test_auto_serial_items_returns_http.py` (both returns, refunds and allocation), `test_auto_serial_items_reports_http.py` (every report against the serial report's own totals, Spotlight, linked expenses, the email, the draft screens, every page swept and the door) `test_auto_serial_items_switch.py` (the command, the admin page and the refusals between options) and `test_auto_serial_items_company_http.py` (the rest of what the company uses, with the books worked out by hand); `tests/test_auto_serial_items.js` for the browser side. `tests/auto_serial_items_baseline.py` captures what every other company's pages and reports answer, to compare before and after. The serial harnesses leave a company with the option to these modules.

## Database Change Rule

For any tenant business database change:

1. Update `tenancy/sql/tenant_template.sql` for new tenants.
2. Add or update an idempotent patch SQL file under `tenancy/sql/` for existing tenants.
3. Register a new patch filename in `rollout_files` (`tenancy/schema_families.py`); `apply_sql_all_tenants` refuses unregistered files (23 of the 32 are registered today).
4. Apply with `python manage.py apply_sql_all_tenants <sql-file>`.
5. Fold critical changes into `tenancy/sql/production_hardening.sql` and the example-tenant section of `build_multitenant_db.sql`, and re-pin the Phase 2 byte-identity contract (`tests/phase2_serial_runtime_removal_contracts.py`) in the same commit.
6. Leave the tenant schema version at 6 unless code depends on the change — the Phase 3B restore guard requires exactly 6.
7. Update this file and `README.md` if the operational contract changes.

Idempotent SQL should use patterns such as `CREATE OR REPLACE FUNCTION`, `CREATE INDEX IF NOT EXISTS`, and `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`.

## CI/CD

- `.github/workflows/ci.yml`: on every push/PR — a `checks` job on a plain
  runner (compile, django check, missing-migration guard, the database-free
  contracts and release gates below, `pip check`) plus stack gates that each
  boot a disposable Compose stack through `tests/ci_phase27_stack.sh`.
  `full-regression` builds the production image, bootstraps a CI superuser +
  a second tenant via `provision_tenant`, and runs `tests/suite/run_all.py`
  inside the container; `test_system.py`, `test_http.py` and
  `test_transaction_lifecycle_deep.py` are not run in CI. On `main`, after the
  protected `staging-release-approval`, `publish` rebuilds the commit as a
  multi-arch image and pushes it to `ghcr.io/maaz-bin-haider/financee-web`
  (`<sha>` + `latest`).
- **Serial-only gates (mandatory on every push/PR).** `ci.yml` runs the phase
  contract set in `checks` — `phase0_serial_only_discovery_contracts`,
  `phase1_serial_only_creation_contracts`,
  `phase2_serial_runtime_removal_contracts`,
  `phase3_metadata_inventory_contracts`, `phase3a_compatibility_contracts`,
  `phase3b_cleanup_contracts`, `phase3b_executor_contracts`,
  `phase4_repository_hygiene_contracts` — plus the dedicated jobs
  `serial-gate`, `creation-freeze-gate`, `runtime-removal-gate`,
  `metadata-inventory-gate`, `compatibility-gate`, `cleanup-rehearsal-gate`,
  `isolation-gate`, `arm64-smoke`, `full-regression`, `recovery-gate` and
  `staging-security-gate`. Publication and deployment are blocked until they
  pass. `migration-transition-gate` also runs on every push: it proves on
  disposable stacks that a fresh database records only the two squashed
  migrations and creates no retired column, constraint or permission; that a
  database carrying the post-4A history upgrades as a no-op with a
  byte-identical registry; that per-app `--prune` removes exactly the stale
  rows; and that the release stays rollback-safe before pruning. It is **not**
  listed in the `needs` of `staging-release-approval` or `publish`, so today it
  does not block publication. The
  Phase 2 contracts additionally pin byte-identity baselines for the 12 serial
  document view implementations, 225 serial UI files (everything under
  `static/` and `templates/` except `templates/base/base.html`), the 18 serial
  tenant SQL files (re-pinned 2026-09-30 for draft invoices) and the bootstrap's 12,248-line
  tenant business-schema build, so any accidental change to serial behavior
  fails CI; a deliberate change must re-pin in the same commit.
- `deploy` job: gated by repo variable `DEPLOY_ENABLED=true` AND manual
  approval via the `production` GitHub environment; SSHes to EC2 (secrets
  `EC2_HOST`/`EC2_USER`/`EC2_SSH_KEY`/optional `EC2_APP_DIR`, plus
  `BACKUP_DEST`/`BACKUP_PASSPHRASE_FILE`), runs `git pull --ff-only` in the host
  checkout, then `deploy/phase30_foundation_deploy.sh` with the SHA tag and the
  `PHASE30_*` release metadata (see `PHASE30_PRODUCTION_FOUNDATION_RUNBOOK.md`).
- `deploy/phase30_foundation_deploy.sh`: requires the host HEAD to equal the
  release SHA, runs `release_preflight`, audits the candidate image, takes an
  encrypted backup only when `PHASE30_BACKUP_MODE=encrypted` (default
  `external`), calls `deploy_pull.sh`, then checks the continuity fingerprint,
  container health, three consecutive nginx 200s and resource thresholds. Its
  EXIT trap rolls web back to the previous image on **any** failure after the
  deploy starts.
- `deploy/deploy_pull.sh`: pull-based deploy — pulls the pinned image,
  recreates web+nginx, health-checks through nginx, rolls back web to the
  previous image on failure, then `apply_sql_all_tenants tenant_indexes.sql`.
  `deploy/deploy.sh` stays as the manual build-on-server fallback (a fixed
  5-second wait instead of a health check, no preflight, no rollback). A
  rollback restores the web image only: public migrations, tenant SQL (the new
  container's entrypoint has already applied `production_hardening.sql`), nginx
  and the host checkout are not rolled back — keep migrations/tenant SQL
  backward-compatible.
- `deploy/docker-compose.yml` web service now carries
  `image: ${WEB_IMAGE:-ghcr.io/maaz-bin-haider/financee-web:latest}` so local
  builds tag the same name CI pushes and the server can `compose pull web`.
- Nginx stale-upstream fix (2026-07-08): the shared `location /` (now in
  `deploy/nginx/financee_common.conf`) uses `resolver 127.0.0.11` + variable
  `proxy_pass` instead of a static `upstream` block, so recreating web never
  needs an nginx restart (upstream `keepalive` was retired with it; negligible
  on the Docker network).
- HTTPS / custom domain (2026-07-09): production domain
  `financee-swisstech.com` (+ `www`) is on **Cloudflare, proxied**, TLS handled
  by a **Cloudflare Origin Certificate** on nginx with SSL mode **Full
  (strict)** — no certbot/Let's Encrypt, no renewal (15-yr cert). Nginx config
  is split so the HTTP (`financee.conf`, port 80, kept for localhost health
  checks) and HTTPS (`financee_tls.conf`, port 443) servers share one body
  (`financee_common.conf`) and cannot drift. The 443 listener + cert mount
  (`/etc/nginx/cloudflare/{origin.pem,origin.key}`, server-only, uncommitted)
  live in the `deploy/docker-compose.tls.yml` overlay, which
  `deploy_pull.sh`/`deploy.sh` add **automatically once `origin.pem` exists on
  the host** (HTTP-only before that — no flag day). Local dev + the CI stack gates
  use base `docker-compose.yml` only, so neither needs a cert. Once HTTPS is
  live, drop `SECURE_COOKIES=False` from the server `.env` and set
  `CSRF_TRUSTED_ORIGINS` to the `https://` origins. Full runbook:
  `DEPLOYMENT_GUIDE.md` Part F.

## Runtime and Deployment Notes

- Dependencies are pinned in `requirements.txt` and `requirements-lock.txt`.
- Docker production uses PostgreSQL 16, Redis, Gunicorn, and Nginx.
- Static files are collected at Docker image build time and synced into the shared static volume on container start.
- `python manage.py migrate` applies only public/shared Django migrations.
- Business schemas are not managed by Django migrations.
- `REDIS_URL` should be set in production so cache/rate-limit state is shared across workers.
- Existing/bootstrapped tenant schemas must have `tenant_schema_version`. If an authenticated tenant user is denied after login, verify their `Membership`, company `is_active`, physical schema existence, and `SELECT * FROM tenant_schema_version` under that tenant search path.
- `build_multitenant_db.sql` includes the tenant schema version marker for the example `tenant_company_1` schema, and `deploy/entrypoint.sh` applies `tenancy/sql/production_hardening.sql` on every container start so older tenant schemas self-heal.
- Authenticated users with invalid tenant state receive a stable 403 tenant error instead of being redirected to login, preventing `/home/` and `/authentication/login/` redirect loops.
- AJAX login responses include `redirect_url`; staff users without an active company are sent to `/admin/`, while tenant users are sent to `/home/`.
- Keep `FIXED_ISSUES.md` updated when a production/setup issue is diagnosed and fixed, especially if the fix affects tenant provisioning, login routing, deployment startup, or recovery commands.
- Monthly Reports → Income Statement is Sales − Cost of Goods Sold − Expenses for every company (`auto_serial_income_statement`), by the owner's decision of 2026-12-28. Until then a company without automatic serials or items by quantity got `monthly_income_statement` (Sales − Purchases − Expenses), under which goods bought and not yet sold lowered the profit and sold opening stock never did; that function stays in the database and no screen asks it. The page draws it with `static/js/auto_serial_reports.js`, which `{% auto_serials_reports "monthly" %}` now brings to every company, and the phone app by the answer's `cost_basis`; checked by `tests/suite/test_report_rows.py`. Expenses leave out the Month-End Close entry, which empties every expense account into Retained Earnings, so closing a month does not change its statement (fixed 2026-12-15 in `tenant_template.sql` and `production_hardening.sql`, which carries it to existing companies at the next container start; the bootstrap script is a pinned recovery helper and stays as it was; checked by `tests/suite/test_month_close.py`). The page aligns amounts with `text-align: end`, one column in right-to-left languages.
- Legacy Profit Reports routes `/accountsReports/company-valuation/` and `/accountsReports/sale-wise-report/` are retired from the UI/routes. Replacement coverage is in Monthly Reports, Sales Reports, and dashboard sales/profit widgets. Do not remove related DB objects or historical permissions unless a separate compatibility audit is completed.

## Subscription Control (manual billing, admin-driven)

Clients pay monthly outside the system (direct bank transfer, no payment
gateway). The operator controls access entirely from the custom admin panel.
Everything lives in the **public** schema (Django ORM) — no tenant SQL involved.

Data model (`tenancy/models.py`; introduced by migration `0002_subscription_control`, now squashed into `tenancy/migrations/0001_serial_only.py`):

- `Company.paid_until` (date, nullable): subscription paid through this date
  (inclusive). **NULL disables enforcement** for that company (default for
  pre-existing companies, so the migration blocks nobody).
- `Company.grace_days` (default 3): extra access days after `paid_until`
  before the automatic block.
- `Company.warn_days_before` (default 7): renewal banner window before expiry.
- `Company.is_suspended`: manual kill switch, blocks immediately regardless of
  dates.
- `SubscriptionPayment`: immutable audit log (company, amount, date_received,
  months_covered, note, paid_until_after, created_by). Saving a **new** payment
  atomically extends `paid_until` by `months_covered` — from the current
  `paid_until` if still in the future, else from `date_received` (calendar-aware
  month math via `add_months`, clamping e.g. Jan 31 + 1 → Feb 28) — and clears
  `is_suspended`. Edits/deletes never re-shrink `paid_until`.
- `Company.subscription_state()` returns one of `unrestricted / active /
  expiring / grace / blocked / suspended`; `BLOCKED_STATES = {suspended,
  blocked}` deny access.

Enforcement (`tenancy/middleware.py` + `financee/security.py`):

- `TenantSchemaMiddleware._resolve_schema` now also returns the `Company`
  (stored as `request.tenant_company`; zero extra queries). `process_view`
  checks `subscription_state()` after the tenant guard and before permissions.
- Blocked users get `subscription_blocked_response()`: a branded 403
  suspension page (`templates/tenancy_templates/subscription_suspended.html`)
  that mentions the overdue payment; AJAX/API paths get scrubbed 403 JSON.
- Exemptions: **superusers are never blocked** (the operator), and
  `TENANT_GUARD_EXEMPT_PREFIXES` (`/admin/`, `/authentication/`, `/static/`,
  `/media/`) stay reachable — login/logout always work; users log in and land
  on the suspension page. `Company.is_active` remains the separate,
  pre-existing hard registry switch (generic 403, middleware `tenant_ok=False`).
- Warning banner: middleware stamps `request.subscription_state`; the
  `tenancy.context_processors.subscription_notice` context processor
  (registered in settings) feeds a dismissible banner in
  `templates/base/base.html` for the `expiring`/`grace` states (dismissal is
  per-session via sessionStorage). Styles in `static/css/subscription.css`
  (banner + suspension page, incl. dark mode).

Admin (`tenancy/admin.py`, superuser-only custom site):

- The list of companies shows each one's state as a badge, its paid-until date and
  chips for Active, Ending soon, In grace days, Blocked and No end date. Bulk
  actions: suspend / lift suspension.
- A company's Subscription tab holds the rules and the payments received
  (existing rows immutable). "Record payment", there or on the Payments page,
  extends access and lifts a suspension in one step; `created_by` is stamped
  automatically. See Admin UI Notes.
- Home names the companies that are blocked, in grace days or about to end, and
  the payments of the month.

Tests: `tests/suite/test_subscription.py` (wired into `run_all.py`) covers the
state machine boundaries, payment-extension math, and HTTP enforcement
(suspension page, JSON denial, logout exemption, superuser exemption,
banner rendering, payment-restores-access). It mutates only public-schema
registry fields and restores them in `finally`.

### Subscription notification emails

Automatic emails to the **company's billing address** (`Company.contact_email`
— never to individual users), fully configured from the admin panel. Introduced by migration
`0003_subscription_emails` (now squashed into
`tenancy/migrations/0001_serial_only.py`); engine in
`tenancy/subscription_emails.py`.

- Two date-driven emails per billing cycle: **expired** (sent the day
  `paid_until` lapses: "you have N grace days, access restricted after X") and
  **suspended** (sent the day the grace window ends: "access is suspended,
  resumes after payment"). Companies with `is_suspended=True` are skipped by
  the scanner — the operator-triggered email covers them.
- `BillingSettings` (singleton, `tenancy_billing_settings`): sender account
  (SMTP host/port/TLS + sender email + **app password**, defaults to Gmail
  smtp.gmail.com:587 TLS), `emails_enabled` master switch, and the contact
  details embedded in every email (WhatsApp number, phone, free-text note).
  Its admin changelist redirects to the single change form, which has a
  **Send a test email** button (custom admin URL
  `tenancy_billingsettings_test_email`).
- `SubscriptionEmailLog` (`tenancy_subscription_email_log`): audit trail and
  dedup guard. Date-driven sends INSERT the row first under the unique
  `(company, kind, paid_until)` constraint (condition: date-driven kinds only),
  so a cycle can never email twice across gunicorn workers; a `failed` row is
  reclaimed and retried on the next scan. Read-only in the admin (no
  add/change/delete — deleting a sent row would allow a duplicate email).
- Delivery loop: `start_email_scheduler()` is invoked from **`financee/wsgi.py`**
  (only serving processes, never management commands) and runs an hourly
  daemon-thread scan; workers coordinate via a shared-cache tick lock
  (`subscription_email_tick`, Redis in production). Manual run:
  `python manage.py send_subscription_emails [--dry-run]`.
- Manual suspension from the admin (Suspend action or ticking Suspended on the
  form) sends the suspension email immediately (`manual_suspension` kind, no
  dedup) and reports the outcome via admin messages.
- `SUBSCRIPTION_EMAIL_BACKEND` (optional Django setting) overrides the mail
  backend — the test suite points it at locmem.
- Tests: `tests/suite/test_subscription_emails.py` (singleton behavior,
  scanner states/dedup/retry, content incl. WhatsApp/contact details, manual +
  test emails, admin screens and suspend-action email). Nothing real is sent.

## Per-Company Feature Flags (admin-controlled)

The operator switches features on/off **per company** from the company admin
form, to sell the system in plans. Everything lives in the public schema — no
tenant SQL. Introduced by migration `0004_company_feature_flags` (now squashed
into `tenancy/migrations/0001_serial_only.py`); registry, defaults and
enforcement helpers in `tenancy/features.py`.

The look of the Dashboard and the side panel is kept in the same list, as
`classic_look`, but is not a feature switch: see Dashboard pages and the side
panel → Two looks, one per company.

Every module has a switch (keys are stable — they are persisted). A main
switch off hides all of its sub-features; while it is on, each sub-feature
follows its own switch. The **new-company default plan** is
`DEFAULT_DISABLED_FEATURES`:

| Main feature (key) | Sub-features | New company |
|---|---|---|
| Dashboard (`dashboard`) | `sales_overview`, `cash_balance`, `stock_overview`, `balances` (party & item lists), `top_parties`, `receivables_aging`, `recent_transactions`, `expenses`, `smart_alerts` | on |
| Sales, Sale Returns, Purchases, Purchase Returns, Payments, Receipts, Contra Entry, Items, Parties (`sales`, `sale_returns`, `purchases`, `purchase_returns`, `payments`, `receipts`, `contra`, `items`, `parties`) | — | on |
| Accounts Reports (`accounts_reports`) | Party Ledger `detailed_ledger`, Cash Ledger, Trial Balance, Accounts Receivable, Accounts Payable, Expenses on; Detailed Ledger `detailed_ledger2` **off** | on |
| Stock Reports (`stock_reports`) | Stock Report `stock_summary`, Stock Serial Wise `stock_report`, Serial Ledger, Item History, Stock Worth on; Serial Ledger Sold Flag / Purchase / Sale, Item Detail, Item Last Purchase, Items Last Sale **off** | on |
| Monthly Reports (`monthly_reports`) | Income Statement on; Company Position **off** | on |
| PDF generation (`pdf_export`) | `documents` (sale, purchase, both returns, draft proforma and history), `reports` (every report, owner equity, month close, pending drafts, dashboard; includes the Monthly Reports Print button), `invoice_notes` (notes and ready texts on the sale invoice PDF) | on |
| Sales Reports (`sales_reports`) | the 8 tabs | **off** |
| Draft Invoices (`draft_invoices`) | `drafts`, `confirm`, `returns`, `pending_report`, `dashboard_card` | **off** |
| Opening Stock, Opening Cash, Owner Equity, Month-End Close, Daily Closing (`opening_stock`, `opening_cash`, `owner_equity`, `month_close`, `daily_closing`) | — | **off** |
| CSV / Excel export (`excel_export`), Document attachments (`attachments`) | — | **off** |

Sub key names follow the URLs; admin labels follow the UI button text (note
`/detailed-ledger/` renders as "Party Ledger" and `/detailed-ledger2/` as
"Detailed Ledger"; `/stock-summary/` as "Stock Report" and `/stock-report/` as
"Stock Serial Wise"). Keys must never start with `quantity` or
`purchase_reports`: the Phase 3/3B/4 audits reserve those prefixes.

Semantics and storage:

- `Company.disabled_features` (JSONField, list of **disabled** keys).
  `Company.feature_enabled(key)` — disabling a group disables all of its subs;
  unknown keys fail open. The list is exactly what is off: a key not in it is
  on.
- **Defaults are written at creation, never read at request time.** The admin
  add form pre-ticks the default plan and `provision_tenant` stores
  `default_disabled_features()` (`--all-features`, `--enable KEY`,
  `--disable KEY` adjust it; enabling a sub-feature also enables its main
  switch). The model keeps `default=list` — changing it would need a
  migration, which the migration-history gates refuse — so a company created
  in code (tests) and the example "Company One" a fresh install registers keep
  every feature. Existing companies are untouched by the deploy that
  introduced the plan; the changelist actions **Apply the default feature
  set** and **Enable every feature** move companies in one click.
- `excel_export` removes only the **CSV/Excel** download buttons across all
  report screens plus Month-End Close and Owner Equity.
- `pdf_export` hides PDF (and the Monthly Reports Print) buttons. PDFs are
  built in the browser (jsPDF), so there is no URL to block; the jsPDF
  `<script>` tags stay because several scripts read `window.jspdf` before
  checking it.
- `attachments` hides the whole document-attachment widget (upload **and**
  existing-file preview/download) and blocks `/attachments/`; files are never
  deleted, so re-enabling restores them. `attachments/utils.py`
  (`validate_request_attachments` raises / `save_document_attachments`
  no-ops) guards uploads server-side.

Enforcement (`tenancy/middleware.py` after the subscription guard, applied to
**every** user of the company, superusers included):
`tenancy.features.feature_for_path` maps the request path to a feature key —
`FEATURE_EXACT_PATHS` first (the Draft Invoices screen is `/draft/`), then the
**longest** matching prefix in `FEATURE_PATH_PREFIXES` (order no longer
matters). A `None` key keeps a path open whatever is switched off: the shared
pickers `/parties/autocomplete-party` (11 screens in 9 modules) and
`/items/autocomplete-item/` (Purchases, Opening Stock, Stock Reports).
**`/home/` is never mapped**: every denial redirects there, so blocking it
would loop; the dashboard is switched off in its template (a plain welcome
page with quick links) and its widget data endpoints (`/home/api/...`) are
mapped to the dashboard sub-features. `/draft/get/` and `/draft/summary/` map
to the Draft Invoices main switch because both the Draft and Confirm screens
load drafts through them. Disabled paths get `feature_disabled_response`
(`financee/security.py`): non-GET/AJAX/API → scrubbed 403 JSON ("This feature
is not enabled for your company."); a plain GET on a disabled **sub-feature
page** redirects to the first enabled sibling of the group
(`GROUP_LANDING_PATHS`: the three report groups and the draft screens) so
entry points keep working, else to the dashboard.

UI hiding: `tenancy.context_processors.company_features` (registered in
settings) exposes `features` — per group `enabled` (main switch on **and**, for
groups with sub-features, at least one of them on), `subs`, and `landing` (the
first enabled page of a report group) — to every template. `base.html` gates
every sidebar link (report groups link to `landing`; each draft screen to its
own sub-feature) and embeds `window.FinanceeFeatures` +
`financeeFeatureEnabled()` by passing the **raw dict** through `json_script`
(pre-serializing with `json.dumps` double-encodes it into a string and every
JS feature check fails open — the suite asserts the page embeds a JSON
object; `enabled` must stay each group's first key). JS-built toolbars
(`accounts_reports.js`, `stock_reports.js`, `detailed_ledger2.js`,
`monthly_reports.js`, `pending_drafts_page.js`, the draft history popups)
gate their CSV and PDF buttons and re-check in the handlers; report-page init
handlers start on the first *visible* report button. The report templates
gate each sub-report button; the 7 document templates gate the attachment
widget include; `home_template.html` wraps each widget in its switch and
`home_script.js` skips loading switched-off widgets. Quick actions
(`templates/home_templtes/quick_actions.html`) follow the module switches.
The same processor gives every template `company_currency`, the code of the
currency the company keeps its books in; `base.html` hands it to the scripts as
`window.FINANCEE_CURRENCY`. A screen, a script or a PDF names money by it and
never by a fixed "PKR" (the new Dashboard says "Rs" for a rupee company).

Admin (`tenancy/admin.py`): `CompanyAdminForm` renders the JSON column as
Boolean switches in four collapsible sections (Core modules, Reports, Add-on
modules, Export & documents — `FEATURE_CATEGORIES`); each main switch is
followed by its sub-features, which `static/js/admin_company_features.js`
indents and dims while the main switch is off (their ticks are kept). Help
text says how each switch starts for a new company. `fieldsets` stays a static
attribute (the Phase 30 deploy audit reads it). The changelist shows a
"Features off" count. Tests: `tests/suite/test_feature_flags.py` (wired into
`run_all.py`; checks that need the default plan skip on older images).

Module switches kept in the company's own records. Invoice allocation,
linked expenses, shipping on purchase bills, stock locations, automatic
serials and items kept by quantity are **not** in `disabled_features`: each
keeps its setting and its history in the company schema. The company page
shows them in one more section, "Features — Invoice allocation, linked
expenses, stock locations, automatic serials, items by quantity", left open
and shown for an existing company only.
`tenancy/company_modules.py` reads the settings and hands a change to
`set_invoice_allocations_enabled`, `set_landed_cost_settings`,
`set_stock_location_settings`, `set_auto_serial_settings` or
`set_auto_serial_items_settings` (the functions the five management commands
call) with the admin's user name as the actor and the page's optional reason.
Automatic serials never share a company with Draft
Invoices, stock locations, shipping on purchase bills or invoice allocation:
the page and the commands refuse whichever is switched on second (Draft
Invoices is a feature switch, so the form checks it against the ticks being
saved). Items kept by quantity ("Serial items and quantity items" on the page)
never share a company with automatic serials, stock locations or Draft
Invoices, refused the same way; when two modules are changed in one save the
form also asks for all of them together, so a pair that cannot go together is
refused on the page.
The form asks each module in a trial run that is rolled back, so a refusal is
the database's own sentence under the field it concerns and nothing is saved;
`save_model` applies what was accepted inside the admin's own transaction. Two
checks come before the database is asked, the same two the commands make: only
an active company is switched on, and a starting location is named only while
stock locations are being switched on. The hidden `module__shown` field marks
a rendered page: a post without it changes no module. The search path the
request had is put back after every read and change. There is no SQL, model,
migration or schema version change behind this. Test:
`tests/suite/test_admin_module_switches.py`.

Rollback: an older image ignores keys it does not know (they fail open, so
e.g. Owner Equity reappears for a company that had it off), and saving a
company in an older admin drops them from its list. Nothing else changes —
there is no SQL, model or migration behind the switches.

When adding a feature later: add its key to `FEATURE_GROUPS` and a category,
decide its default (add it to `DEFAULT_DISABLED_FEATURES` if new companies
should not get it), map its URLs, and gate its UI. Existing companies see a
new key as **on** (it is not in their list); to keep it off for them, apply
the change with the admin action or a one-off update after the deploy —
never in a `post_migrate` handler, which would change the registry rows the
checkpoint-4B transition gate requires to stay byte-identical.

## Security and Permission Notes

- Route-level guards live in `financee/security.py` and are enforced by `TenantSchemaMiddleware`.
- Authenticated users without an active company cannot access tenant features.
- Admin/auth/static/media routes are tenant-guard exempt.
- JSON errors are scrubbed by middleware to avoid leaking internal exception details.
- Login, dashboard, report, and lookup endpoints have lightweight cache-backed rate limits.
- `/draft/` is not in `PROTECTED_PREFIX_PERMS`: each draft view checks its own permission (screen and endpoint differ, e.g. Confirm Draft needs `confirm_draft_invoice`, not `view_draft_invoice`), after the deployment switch and before any cursor opens. The 11 draft permissions are seeded by a `post_migrate` handler in `draft/apps.py`, not by a migration (see Draft Sale Invoices).
- The sidebar's Sales Reports link shows when the user holds any one of the eight `SALES_REPORT_PERMS`, the same rule as the `/sales-reports/` route guard. The template has to repeat that list; `tests/phase2_serial_runtime_removal_contracts.py` fails CI if the two drift (a literal `...` placeholder hid the link from six of the eight until 2026-09-26).

## Admin UI Notes

The admin panel is for superusers only (`FinanceeAdminSite.has_permission`). It is still Django's admin underneath: the
same addresses, forms, checks and History; only the pages around them are the project's own.

- **Where things are.** Pages in `templates/admin/` (parts in `panel/`, the company's in `tenancy/company/`, the person's in `auth/user/`), all styles in `static/css/financee_admin.css`, all behaviour in `static/js/admin_panel.js`; `admin_company_features.js` still switches the parts of a feature with it. What the pages show is worked out in `financee/admin_panel.py` (menu, Home, badges, changes, search), `financee/admin_rights.py` (permissions) and `tenancy/admin.py`.
- **Words.** Plain English for an owner, given in the `WORDS` of a form (`admin_panel.PlainLabels`), never the name of a field. The panel is always English and left to right, whatever language the person chose for the website (`_speak_english`), because its words are not translated.
- **Menu.** Home, Companies, Payments, People, Activity, then Setup: Email settings, Sent emails, Currencies, Permission groups. On a phone the first four are at the bottom of the screen and the rest behind the menu button. The number at Companies counts those that are blocked, suspended, in grace days or about to end. The search box finds companies and people (`admin:panel_find`).
- **Home** lists what needs the owner, one row for each company (`needs_attention`), the month's payments and the latest changes. A company's state, badge and sentence always come from `subscription_words`, which only puts `Company.subscription_state()` into words.
- **A company** has the tabs Overview, Subscription, People, Options and features, and History. All tabs are one form with one Save; the address keeps the open tab (`#options`), and a refused save opens the tab with the mistake. A fieldset names its tab with the class `tab-…` and its group of options with `opt-…`.
- **A payment** is recorded in a drawer of the company page, or on `…/record-payment/`, through `save_once`. The date announced before saving and the date saved come from one function, `Company.paid_until_after`. A saved payment cannot be changed. Suspending asks first, on a page of its own (`…/suspend/`).
- **Permissions.** Every permission in the database is on the person's page as a tick of its own, under a plain name from `DOCUMENTS` and `SECTIONS` in `financee/admin_rights.py`; one without a name there appears under "Other permissions". Give a new permission its name there: `tests/suite/test_admin_panel.py` fails until it has one. The ready-made sets (`PRESETS`: Everything, Salesperson, Accountant, Only look, Nothing) and "copy from" only fill in ticks, nothing is linked to a set afterwards, and neither ever touches `use_mobile_app`. History says which permissions were given and taken away.
- **A new person** is added with the company and a set in one step. The panel never lets an administrator switch off or demote their own account.
- **Look.** A dark blue side menu, white cards on a light grey page, one blue for the main button of a page, green, amber and red only for a state, red outline for what stops somebody. Fixed light theme. No inline styles in the templates. Every page fits a phone, an iPad and a small laptop without scrolling sideways: lists become cards below 700 px. Use logical properties (`inset-inline`, `margin-inline`).
- **User activity** aggregates across tenant schemas only when `TENANCY_CROSS_TENANT_ACTIVITY=True`; it defaults to False in `financee/settings.py`, so "People and their entries" counts no entries by default and says so (the comment in `tenancy/apps.py` saying "on by default" is outdated).

## Dark Mode & Sidebar Identity

Phase 1 restores the reviewed theme foundations from preserved commit `6e4fe68`
and changes the preference rule to match Accounting: dark is the default and
only an explicit `light` value opts out. Head scripts in the base, login and
suspended templates run before stylesheets, including when localStorage is
unavailable. The base body follows the head's class. `dark_mode.js` owns the
sidebar toggle, accessible state, persistence, cross-tab updates and a bounded
cross-fade; clearing preferences returns to dark. Node behavior tests run in CI.

Colours come from semantic tokens in `base_styling.css` (and in
`base_new_look.css`, which a company with the new look is sent in its place);
soft `--tint-*` backgrounds pair with `--ink-*` text. Do not redefine base
tokens in page CSS. The custom admin and PDF/print output retain their own
fixed light treatment. In the new look the sidebar names the user, and the
company's name is the Dashboard's heading and the tooltip of the user's name
(see Dashboard pages and the side panel). On a phone `.main-content` may be
narrower than what it holds (`min-width: 0` in both frame stylesheets), so a
wide table needs a box of its own to scroll in. `dark_mode.js` turns the theme
button's icon in either look (`fa-moon`/`fa-sun`, or `fi-moon`/`fi-sun` when
the icon is one of Financee's own).
Screen-specific colour parity covers transactions, master data, cash flow, reports, dashboard, opening
stock/cash, equity, month close, attachments and subscription surfaces. The
dashboard chart and monthly report print window keep fixed light export
colours. See the rollout plan for automated/browser verification and the
owner-controlled local review gate.

## Dashboard pages and the side panel

Rebuilt 2026-12-19 from the owner's approved design (concept A, kept outside
the repository in `Financee-Dashboard-Concepts`), and made to match that
prototype part for part the same day: its pop-ups, its list of stock, its bars
of sale and profit and its own icons. Only the Dashboard and the side panel
changed; every other screen keeps its look.

**Two looks, one per company.** The owner's rule of 2026-12-19: the new
Dashboard and side panel are for new companies; a company that was there
before keeps the earlier ones until the admin switches it over. So both are in
the repository, and a company is sent one or the other:

| | Earlier look | New look |
|---|---|---|
| Dashboard page | `templates/home_templtes/home_template.html` | `templates/home_templtes/home_dashboard.html` |
| Dashboard script | `static/js/home_script.js` | `static/js/home_dashboard.js` |
| Dashboard styles | `static/css/home_styling.css` | the same, and `static/css/home_dashboard.css` |
| Side panel | written in `templates/base/base.html` | `templates/base/new_look_side_panel.html` |
| Frame styles | `static/css/base_styling.css` | `static/css/base_new_look.css`, `static/css/financee_icons.css` |

- **Where it is kept.** In `Company.disabled_features`, as the key
  `classic_look` (`tenancy/features.py`, `CLASSIC_LOOK`), read the other way
  round: a company whose list holds the key has the NEW look
  (`Company.new_look`). A company that existed before has no key and so keeps
  the earlier look without its row being written, which the migration and
  checkpoint gates need. The key is not in `FEATURE_GROUPS`: it hides and
  blocks nothing, the lists of switches do not count it
  (`switched_off_count`), and `with_look` keeps it last and once.
- **Who gets which.** The admin's add form (the tick starts set) and
  `provision_tenant` create a company in the new look. Companies created in
  code, the example "Company One" and every existing company have the earlier
  one.
- **The switch.** Admin → Tenancy → Companies → the company → "Dashboard and
  side panel" → "New Dashboard and side panel". Unticking gives the earlier
  look back. The list of companies has a "New look" column. The two bulk
  actions that set feature switches leave each company its look.
- **How a page chooses.** `tenancy.context_processors.company_features` puts
  `new_look` in every template; `base.html` then links one frame stylesheet,
  draws one side panel and gives `<body>` the class `new-look`, and
  `home_view` renders one Dashboard page. Both Dashboards read the same
  `/home/api/` requests.
- **What must stay true.** The earlier look's files are the ones on `main`
  before the redesign (`home_template.html`, `home_script.js`,
  `base_styling.css`, `locale.css`), and the earlier branch of `base.html` is
  that file's own text; they change only for something the owner asks of
  them, such as the Opening and Draft Bills groups. Three shared files serve both and act for the new
  look only where it is marked: `dark_mode.css` (`body.new-look`, `.fd`),
  `dark_mode.js` (an icon with the class `fi`) and `locale.css` (untouched;
  the new side panel's right-to-left rules are in `base_new_look.css`). A
  change to the frame's styles that both looks need goes into both
  stylesheets. `check_looks` in `tests/suite/test_feature_flags.py` holds a
  company in each look and compares another screen between them.

Everything below describes the new look.

**The Opening group (both looks).** The owner's request of 2026-12-23: Opening
Cash, Opening Stock and Owner Equity stand under one "Opening" entry of the
side panel that opens on a press. Before, the earlier look had the three
directly in the panel (Opening Cash as "Set Opening") and the new look had
them in More. The pages, their addresses, permissions and switches are the
ones they were. Each look writes its own group
(`<details class="nav-group" data-nav-group="opening">`, only for a user who
may open one of the three), and both include `templates/base/nav_groups.html`,
the script that runs a panel's groups. `base_styling.css` draws the earlier
look's group. Tests: `node tests/test_side_panel.js`, and `check_groups` in
`tests/suite/test_feature_flags.py` for each look.

**The Draft Bills group (both looks).** The owner's request of 2026-12-23,
after Opening: the earlier look's four draft links (Draft Invoices, Confirm
Draft, Confirmed Draft Return, Pending Drafts), until then directly in the
panel after Sales, stand under one "Draft Bills" entry in the same place, the
name the new look's group already had (`data-nav-group="drafts"`). It works as
the Opening group does. Only the new look's entry carries the count of drafts.

**One address, two pages.** `/home/` holds Overview and Insights as two panes
of `templates/home_templtes/home_dashboard.html` (`#fd-overview`,
`#fd-insights`); `home_dashboard.js` shows one of them and keeps `#insights` in
the address. There is no new route, permission or company switch for a page:
each box still follows its `dashboard.*` switch, and is also left out for a
user without the permission its request checks, so nobody sees an empty box.
Overview loads at once; the Insights requests go out when that page is first
opened, and again on Refresh. `static/css/home_dashboard.css` styles both
pages and the pop-up; every rule starts at `.fd` or `body.fd-page` (set
through `{% block body_class %}` in `base.html`, which only the new look
has), so it reaches no other screen. `home_styling.css` still gives the grey bars shown while a figure
loads and the plain welcome page of a company whose dashboard is off.

**Nothing is worked out in the browser.** Every figure comes from the
`/home/api/` requests that were there before; the script only lays them out.
No tenant SQL, view, route or permission was added for the rebuild.

**Overview** is made to fit a laptop screen without scrolling: the four daily
jobs (New Sale, Receive Money, Pay Money, New Purchase), Today (sale, profit on
goods, expenses, net profit of the month), Stock, and Right now (cash in hand,
in bank, money to collect, money to pay). The rules behind the figures:

- Summary figures are whole rupees with a small "Rs" (`fmtRs`, `rsHtml`,
  `setMoney`), with lakh and crore in words beside the large ones. A list
  keeps the paisas where an amount has any (`rsExactHtml`).
- **Net profit is the month so far**, never one day: profit on goods of the
  month (`fn_dash_sales_range` from the first of the month) less
  `fn_dash_expense_kpi().this_month`. A day without a sale therefore never
  reads as a loss. A month in which expenses are ahead is shown in amber with
  "Expenses are ahead of profit so far"; the word loss is not used. It is
  worked out on its own, apart from the Income Statement (both by cost of goods).
- **Stock worth** is `fn_dash_stock_worth()` (template and hardening; read
  only, the same pieces as `stock_worth_report`) through
  `/home/api/dash/stock/worth/`. It is the Stock Worth report's total, so it
  needs `view_dash_stock_overview`, `view_stock_reports_page` and
  `view_stock_worth_report`, and the `stock_reports.stock_worth` switch.
- "N items running out" counts items with one to four pieces
  (`low_stock_count`); an item with none is out of stock, not running out.
  "N entries today" is counted from the latest 20 of Recent Transactions, so
  it reads "20+" when all of them are today's.

**One pop-up for every list.** `#fd-pop` is one frame that the script fills
for the list that was asked (`DLG`, `VIEW`, `openDlg`); a button opens one
with `data-fd-dlg="<kind>"` and may pre-set its button row with
`data-fd-filter`. It closes on Escape, on the dark area and on its cross, keeps
the keyboard inside, and is a sheet from the bottom on a phone. Each list is
asked again every time it opens. The kinds:

- `stock` — Available stock, behind the pieces on the Stock card, View stock
  and "N items running out". It is `/home/api/dash/stock/low/` asked with the
  largest threshold, so it holds every item of `vw_dash_stock_overview` under
  the Stock card's own switch and permission, and its three buttons count as
  the card does. The second line of a row is the item's category; the data
  has no brand.
- `collect`, `pay` — the names behind Money to collect and Money to pay, with
  the total and a search box. Where the user may see the ages, a customer also
  carries how long since their last entry.
- `bank` — cash in hand and each bank account, with the two added up.
- `expenses` — the day's expenses: one row for each description
  (`fn_dash_top_expense_descriptions` for today) and a last row, "Other
  entries" or "Money back", that makes the rows add up to the day's figure.
- `activity` — the latest entries by day, with a button for each kind.
- `alerts` — the bell's list. The bell carries a count and never opens by
  itself. `fn_dash_smart_alerts` words its four alerts in English; the script
  says each in plain, translatable words, shows a customer who is both long
  unpaid and long quiet once, and shows an alert worded any other way as it
  came. It adds what the page already knows: items running out (counted),
  items out of stock and draft bills holding pieces (listed, not counted).
- `balances`, `expbal`, `reports`, and `actions` (the phone's More sheet).

**Where a button of a list leads.** The addresses reach the script as
`data-u-…` on `#fd-root`, each written only when the company has the page on,
so a button for a switched-off page is not drawn. Receive, Pay, Sell and Buy
open the plain screen. A customer is carried over (`?party=<id>&sp_action=…`)
and an entry opens its document (`?open=<id>`) only where Search everything is
on (`data-spot`), because those links are its own, and only where the request
gave an id. The balance lists give names without ids.

**Insights** shows the rest as cards the script draws from the same requests:
Sale and profit, Money to collect by age, Expenses, Top customers, Top
suppliers, Running out, Selling fast, Not selling, Draft bills, Customers and
suppliers, and Recent entries. Each card's row of buttons is its time or its
kind (`data-fd-k`, `data-fd-v`).

- Sale and profit is two rows of bars the page draws itself (`salesSeries`,
  `salesBars`): one bar for each day, a nought for a day without a sale, a bar
  for each month of the year, the figure above each bar. Chart.js is no longer
  loaded.
- **The ages are since the last entry of any kind**, as
  `fn_dash_receivables_aging` counts them, so the page says "No entry for N
  days", not "No payment". Days since the last payment would need a change to
  that function.
- The card's PDF button writes a table of what the card shows (`PDF`,
  `exportCardPdf`) and follows the `pdf_export.reports` switch; jsPDF is loaded
  only then.

**Side panel.** One flat navy panel in both themes: the coins logo, one search
box (Search everything where the company has it, the menu's own filter
otherwise), the daily links, then five groups that open and shut (Returns,
Reports, Draft Bills, Opening, More) and a foot with the user's initials, name, dark
mode and sign out. Its words are the design's: Receive Money, Pay Money,
Transfer Money, Customers & Suppliers, Ledgers & Balances, Sales & Profit
Reports, Opening Cash. The pages, their addresses and their permissions are
the ones they were. A script right after the menu
(`templates/base/nav_groups.html`) removes a group with nothing
in it and shows the single link of a group with one; the group of the open
page opens by itself, and only what the user opens or shuts is remembered
(`localStorage["financee_nav_open"]`). Settings is a link in More and a round
button on the Dashboard. Every link keeps the `<i></i> Label</a>` shape the
feature-flag suite reads. The number beside Draft Bills is written by the
Dashboard's script, so it shows on the Dashboard only. On a phone the
Dashboard has its own menu button and a bar at the bottom (Menu, New Sale,
More), and hides the floating menu and search buttons that other pages keep.

**Icons.** The Dashboard and the side panel draw Financee's own line icons:
`<i class="fi fi-name" aria-hidden="true"></i>` from
`static/css/financee_icons.css`, loaded in `base.html` for the new look. Each is a mask filled
with the text colour, so it follows both themes; `fi-flip` mirrors an arrow in
a right-to-left language. Other screens keep Font Awesome.

Tests: `node tests/test_dashboard_pages.js` runs the whole of
`home_dashboard.js` on a page of named boxes (figures, month so far, the
bell's words and count, the stock list, money to collect, the day's expenses,
the bars, entries today), and `check_dashboard_pages` in
`tests/suite/test_http.py` puts the company in each look in turn: the earlier
one must be the one-page Dashboard, and the new one is read whole (both pages,
the pop-up and what opens it, who sees what, stock worth against the report,
the stock list against the Stock card). `tests/suite/test_feature_flags.py`
runs every switch in both looks (`LOOK`), and `check_looks` covers the key,
the admin's tick, the bulk actions and a screen that must not change. The side
panel checks there and in `tests/phase24_serial_matrix.py` accept the words of
both looks. All of them first ask whether the build has two looks
(`CLASSIC_LOOK`), because CI also runs them against the image published
before. `tests/test_report_periods.js` and `tests/test_older_history.js` read
both Dashboard scripts. Checked by eye in light and dark, English and Urdu, on a
laptop (1366x768), a tablet and a phone.

## Frontend Alert Layer (SweetAlert2)

All user-facing alerts go through a single helper, **`static/js/alerts.js`** (global `Alerts`), which wraps SweetAlert2 v11. Animations and per-type theming live in **`static/css/alerts.css`**. Both are loaded in `templates/base/base.html` immediately after the SweetAlert2 CDN, and also directly in `templates/authentication_templates/login_template.html` (the only page that does not extend `base.html`). **Do not call `Swal.fire` directly in new code — use the `Alerts` helper** so behavior stays consistent system-wide.

The five standardized types and their fixed placement/behavior:

| Helper | Use | Position | Dismissal | Buttons |
| --- | --- | --- | --- | --- |
| `Alerts.success(msg, {title})` | an action completed | top-right toast | auto ~2.5s | none |
| `Alerts.error(msg, {title})` | an action failed | top-right toast | **manual close only (no timer)** | none (close ×) |
| `Alerts.notify(msg, {title})` | neutral status / navigation boundary | top-right toast | auto ~3s | none |
| `Alerts.warning(msg, {title})` | validation / can't-proceed | bottom-center toast | auto ~4s | none |
| `Alerts.confirm({title,text,confirmText,danger})` → `Promise<boolean>` | consequential/irreversible action | centered modal | — | Confirm + Cancel |

Plus `Alerts.loading(msg)` / `Alerts.close()` (centered blocking spinner) and `Alerts.dialog(opts)` (centered modal for detail/history views and date-range/bulk-paste input forms — pass raw SweetAlert2 options like `html`, `preConfirm`, `didOpen`). `Alerts.raw` exposes the underlying `Swal`.

Conventions:
- **Only consequential actions get a confirmation dialog** (deletes, month close/reverse, opening-balance reclassify, sale-price-override). Everything else is a non-blocking toast.
- Message text is the first arg; `{ title }` overrides the default heading. `.then()` chains are preserved (success/confirm return the SweetAlert2 promise; `confirm` resolves to a boolean).
- Animations are defined as keyframe classes in `alerts.css` and referenced via SweetAlert2 `showClass`/`hideClass`; they honor `prefers-reduced-motion`. Put alert styling there, not inline.
- The migration commented out (did not delete) the previous inline `Swal.fire` calls across `static/js/*.js` and the feature templates, leaving `Alerts.*` calls in their place.

## Test Strategy

- `tests/test_system.py` exercises tenant stored functions and report functions through direct SQL.
- `tests/test_http.py` exercises real Django endpoints through the Django test client.
- `tests/test_transaction_lifecycle_deep.py` stress-tests real serial lifecycles across purchase, sale, sale return, resale, second return, purchase return, mixed purchase invoice corrections, partial returns, sale-return update/delete after resale, sale invoice update/delete after returns, cash-sale vs credit-sale returns, multi-item mixed serial invoices, and report execution after every entry.
- `tests/test_transaction_lifecycle_deep.py` also asserts financial invariants at every checkpoint (trial balance balances, no orphaned journal lines, no negative amounts, in_stock vs active-Sold coherence) and supports a `known_bug`/`XFAIL` channel for documenting confirmed-but-unfixed defects without failing the suite.
- `tests/TRANSACTION_LIFECYCLE_FLOW_RESULTS.md` records the latest deep lifecycle flow matrix and current pass/fail status.
- `tests/suite/` is the comprehensive full-system suite (own harness `_harness.py`, one module per domain plus `test_reports.py` for every report and `test_http.py` for endpoints; run with `python tests/suite/run_all.py`). It runs against every active tenant and asserts real accounting invariants (double-entry balance, party balances, COGS, stock/serial coherence), not just "did not error". It reuses the `XFAIL`/`known_bug` convention. See `tests/suite/README.md` and `tests/suite/RESULTS.md`.
- `tests/suite/test_reports.py` asserts that an Expense party which has been paid never appears in `vw_dash_party_ar_balance`, `fn_dash_smart_alerts` or `fn_dash_receivables_aging`, while a genuine credit customer still does (`_receivables_exclude_expenses`). These four checks fail against the pre-2026-09-16 view.
- `tests/suite/test_subscription.py` covers the subscription-control layer: the paid-until/grace/suspension state machine, calendar-aware payment extension, and HTTP enforcement (suspension page, JSON denial, exemptions, warning banner).
- `tests/suite/test_subscription_emails.py` covers the subscription email layer: BillingSettings singleton, expiry/suspension emails with per-cycle dedup and failure retry, contact-detail embedding, manual-suspension/test emails, and the admin email screens (locmem backend, nothing real sent).
- `tests/suite/test_drafts.py` covers draft sale invoices on every tenant (the reservation guard against sale, purchase return, purchase delete and sale return; the lifecycle; a books snapshot proving no draft operation moves the journal, stock, invoices or balances; conversion; the Confirmed Draft Return incl. its date and segregation; reports; a two-connection proof that a reservation and a sale of one serial serialise on the row lock) plus the HTTP layer as a non-superuser (permission per endpoint, the deployment switch, the company flag, the read-only group, and the Sale / Sale Return / Purchase Return lookups). It prints SKIP and exits 0 on a build without the feature (the Phase 3B rehearsal runs it inside the 3A image).
- `tests/suite/test_feature_flags.py` covers the per-company switches; on builds with the new-company default plan it also checks the plan itself, the admin add view and its two actions, `provision_tenant`, and the module, dashboard-widget, PDF and draft-screen switches (older images in the Phase 3B rehearsal skip those). Because companies created by `provision_tenant` or the admin now start on the default plan, HTTP harnesses switch on the features they exercise and restore the company's own switches afterwards (`test_attachments.py`, `test_http.py`, `test_drafts.py`); companies created directly in code keep everything on.
- `tests/suite/test_attachments.py` adds dedicated document-attachment coverage for sale, purchase, sale return, purchase return, payment, receipt, and contra documents: upload/update/replacement, preservation of the unselected file kind, metadata/preview/download endpoints, invalid file validation, cleanup, failed-delete preservation, attachment-only bypass for sale/purchase/returns, and no bypass for payments/receipts/contra.
- `node tests/test_dashboard_pages.js` covers the Dashboard's Overview without a browser: whole-rupee figures with lakh and crore, the net profit of the month so far (never a loss for one day), the bell, the popup of the day's expenses and the count of today's entries. `tests/suite/test_http.py` checks the two pages, the boxes a member may see and the stock worth against the Stock Worth report.
- `node tests/test_side_panel.js` covers the side panel's groups without a browser: an empty group goes, a single link stands alone, the open page's group is open, only the user's own presses are remembered, and the menu's filter opens a group that holds a match.
- `tests/run_tests.sh` runs `test_system.py` and `test_http.py` in Docker and can reset tenant schemas with `--reset`. `test_system.py` always exits 0, so read its `TOTAL FAILURES` line.
- **Serial-only enforcement tests.** `tests/phase1_serial_only_creation.py`
  proves no supported path can express a non-serial company (the retired
  keyword is refused by `Model.__init__`, the database rejects a retired-mode
  write, and the migration precondition still blocks conflicting rows).
  `tests/phase2_serial_runtime_removal.py` proves retired routes/modules are
  unreachable, the schema-family registry refuses the retired key, the request
  boundary fails closed without a resolved tenant, and the rollout registry
  refuses a retired SQL filename. `tests/phase24_serial_matrix.py` certifies no
  retired table, function or route exists in a fresh serial schema;
  `tests/phase25_four_company_isolation.py` runs four concurrent serial
  companies and rejects a non-serial schema shape.

## Document Attachment Feature

The `attachments` app adds optional image/PDF support for sale, purchase, sale return, purchase return, payment, receipt, and contra documents.

- Tenant SQL: `tenancy/sql/add_document_attachments.sql` creates `document_attachments` with `(document_type, document_id, file_kind)` uniqueness. It is folded into `tenancy/sql/tenant_template.sql`, `tenancy/sql/production_hardening.sql`, and `build_multitenant_db.sql`; tenant schema version is 6.
- Storage: metadata lives in the active tenant schema; file bytes live below `PRIVATE_MEDIA_ROOT/document_attachments/<tenant>/<document_type>/<document_id>/`. `financee/settings.py` defines `MEDIA_ROOT` and `PRIVATE_MEDIA_ROOT`.
- Security: `/attachments/<document_type>/<document_id>/` returns metadata only. Preview/download endpoints stream the file through Django after authentication, tenant activation, and the relevant view permission check. Nginx blocks direct `/media/private/` access.
- Limits: one image and one PDF per document. Images are JPG/JPEG, PNG, WEBP, or GIF up to 10 MB. PDFs are `application/pdf` up to 20 MB.
- Replacement semantics: uploading a new image replaces only the image; uploading a new PDF replaces only the PDF. Missing file kinds on update are preserved.
- Delete semantics: document delete flows call attachment cleanup only after the business delete succeeds, so a failed accounting/inventory delete does not remove files.
- Frontend: `templates/components/document_attachments.html`, `static/css/document_attachments.css`, and `static/js/document_attachments.js` provide the shared widget. Metadata loads asynchronously after the business document renders; file bytes load only on explicit preview/download.
- Update locking: sale, purchase, sale-return, and purchase-return views detect attachment-only updates and save files without calling the stored update function when the submitted business payload matches the current document. Payments, receipts, and contra intentionally do not use this bypass.

## Draft Sale Invoices (Proforma)

Goods are often promised to a customer before the price is agreed. A **draft**
reserves specific serial numbers for a named customer and moves nothing else —
no stock, journal or balance. When the rate is agreed, a tranche converts into
an ordinary **credit** sale invoice and the rest stays reserved. Ported on
2026-09-30 from the single-tenant Financee (`Accounting-Plus-Inventory-System`,
commit `80e8f8a` plus its post-release fixes; design in its
`DRAFT_SALES_PLAN.md`, user guide `DRAFT_INVOICE_FEATURE_GUIDE.md`). Its
Spotlight search, Team Activity and lookup-by-id pickers do not exist here and
were not ported.

- **Tenant SQL:** `tenancy/sql/add_draft_invoices.sql`, registered in
  `rollout_files` and appended byte-identically to the end of
  `tenant_template.sql` and `production_hardening.sql` (the serial gate allows
  only stored functions to differ between the bootstrap tenant and a
  provisioned one, so tables, indexes, triggers and views must match). It is
  deliberately **not** in `build_multitenant_db.sql`: the bootstrap tenant gets
  it from `production_hardening.sql` at first start, like `tenant_indexes.sql`.
  That keeps the bootstrap pins (including the hash in
  `deploy/phase3_recovery_remote.py`) and the Phase 3B rehearsal — which seeds
  this bootstrap under the old 3A image and its 24-table template — unchanged.
  Tenant schema version stays 6.
- **Tables:** `draftinvoices`, `draftitems` (`unit_price` NULL = no rate yet),
  `draftunits` (one row per reserved unit; `Reserved` / `Converted` /
  `Released`, history kept; partial unique index
  `draft_units_one_live_reservation`; `unit_id` cascades on a purchase-unit
  delete), `draftreturns`; discriminators `salesinvoices.draft_invoice_id` and
  `salesreturns.draft_return_id`. "Partially Converted" is derived, never
  stored.
- **The guard (no accounting function forked):** `trg_protect_reserved_units`
  (BEFORE UPDATE OR DELETE on `purchaseunits`) refuses taking a reserved unit
  out of stock or deleting it. That covers `create_sale`,
  `update_sale_invoice`, `create_purchase_return`, sale-return undo,
  `delete_purchase`, `update_purchase_invoice` and `delete_opening_stock`
  without editing them. `trg_reserve_only_stocked_units` takes the same row lock
  as `create_sale`, so reserving and selling one serial serialise. Conversion
  flips its units to `Converted` first and then calls the unchanged 4-arg
  `create_sale`.
- **Returns:** a Confirmed Draft Return is an ordinary `salesreturns` row (so
  every ledger and the trial balance see it) under a `draftreturns` header,
  booked on the date picked (never in the future or before the sale). The
  description lives on the `salesreturns` row. `create_sale_return` is now a
  wrapper over `sale_return_core(...)`; ordinary paths refuse draft-sold
  serials and draft paths refuse ordinary ones on create **and** update;
  `delete_sale_return` refuses a row that still has a draft-return header.
  Ordinary Sale Return navigation and history leave draft returns out.
- **Existing functions changed:** `get_serial_number_details` (3 reservation
  columns appended; guarded DROP + CREATE, which also replaces the bootstrap's
  old multi-row version with the single-row one), `stock_summary()`
  (`reserved_on_drafts`), the `stock_report` view (`reserved_for`,
  `reserved_on_draft`), `get_serial_ledger` / `get_serial_ledger_sales` (draft
  events, qty 0/0), `validate_purchase_update2` / `validate_purchase_delete`
  (`reserved_serials`), `delete_opening_stock` (reserved pre-check),
  `create/update/delete_sale_return`, and the ordinary sale-return listing
  functions.
- **Django:** app `draft` at `/draft/` (Draft Invoices, Confirm Draft,
  Confirmed Draft Return, Pending Drafts, plus JSON endpoints). The 11
  permissions (`view/create/update/delete_draft_invoice`,
  `confirm_draft_invoice`, `view/create/update/delete_draft_return`,
  `view_pending_drafts_report`, `view_dash_draft_reservations`) are seeded by a
  `post_migrate` handler in `draft/apps.py`, **not** by a migration: the
  Phase 4 migration audit recognises only the two squashed initial migrations
  and would fail closed on a new row. `tests/phase4b_migration_transition.sh`
  therefore compares permission counts excluding `%draft%` codenames. The
  `view_only_users` group is refused every draft action.
- **Switches:** `DRAFT_SALES_ENABLED` (env, deployment-wide: endpoints 404,
  screens redirect, sidebar and card hidden), the per-company `draft_invoices`
  feature flag (admin; **off for a new company**; the middleware blocks
  `/draft/` and `/home/api/dash/drafts/`) with one sub-feature per screen —
  `drafts`, `confirm`, `returns`, `pending_report`, `dashboard_card` (see
  Per-Company Feature Flags) — and `DRAFT_AGE_WARNING_DAYS` (default 30).
  **Switching drafts off hides the interface but does not free reserved
  serials** — release or convert open drafts first.
- **Elsewhere in the UI:** four sidebar entries after Sales; the dashboard card
  "Stock Reserved on Drafts"; the Sale, Sale Return and Purchase Return lookups
  name the reservation (Sale has no override); Purchase edit/delete messages
  list reserved serials; Serial Wise Stock and Stock Report columns (the Stock
  Reports table renderer now escapes cell text); the Proforma PDF through
  `static/js/report_pdf.js` (`FinanceePdf`). The draft customer picker uses
  `/parties/autocomplete-party?receivable=1` (Customer / Both, never cash), so
  a draft user also needs `view_party` for suggestions, as on the Sale screen.
- **Deploy continuity:** `production_foundation_audit` leaves empty tables out
  of `table_counts`. The Phase 30 "before" snapshot is taken before the new
  container's hardening run creates the draft tables, so without this the
  first release would fail its continuity comparison and roll back. A table
  that gains or loses rows still changes the map.
- **Rollback:** the old image re-runs its own `production_hardening.sql`,
  restoring the old `create/update/delete_sale_return` bodies (no draft
  segregation — harmless). Draft tables, triggers and the other functions stay,
  and **reserved serials stay blocked while the old UI has no Release
  screen**: before rolling back, cancel or convert open drafts
  (`SELECT cancel_draft(draft_invoice_id) FROM draftinvoices WHERE
  status = 'Open'` per tenant). Running the registered
  `fix_sale_return_lifecycle_guards.sql` by hand likewise reverts those three
  functions until the next container start.
- **Not ported / known limits:** Spotlight, Team Activity, `?party=` links.
  There is no period locking, so a back-dated conversion or return posts into
  a closed month (pre-existing, as for any document; the walk-in bank refund is
  the exception and refuses one).

## The phone app: Financee Go

`MOBILE_APP_PLAN.md` holds the owner's decisions, the design and the progress; this is what a change elsewhere must know.

- **What it is.** A Flutter web app (`mobile_app/`), opened from the Home Screen at `/mobile/`. It calls the website's own addresses with the website's session, so rights, switches, rate limits and Team Activity are the website's. The Django side is the `mobile` app: the start page, its manifest and the start answer `/mobile/api/start/`.
- **Three locks.** `MOBILE_APP_ENABLED` (environment; on by default since the owner's release, `False` shuts the app for everybody), and two that start shut: the company's tick "Phone app (Financee Go)" on the admin's company page, and the right `auth.use_mobile_app`, seeded after each migrate and given to nobody. The tick is kept in `disabled_features` as `phone_app` and, like `classic_look`, means the opposite of a switch: the key there means the company HAS the app. It is no feature, is not counted as one, and no company row is written for it at a release.
- **A request of the app** carries the header `X-Financee-Go` with the code of this person, company and sign-in. `mobile.middleware.PhoneAppMiddleware` answers it in JSON: 401 `signed_out`, 403 with `phone_app` when a lock is shut, 409 `changed` when somebody else has signed in since. Requests without the header are not touched.
- **Every state.** Only the three views marked `answers_in_every_state` pass the company and subscription checks of `TenantSchemaMiddleware`; they give no business data. Never add `/mobile/` to `TENANT_GUARD_EXEMPT_PREFIXES`.
- **Its PIN and its use without internet** (`MOBILE_APP_PLAN.md`, section 13). `mobile/pin.py` keeps a record of a phone among the sessions (no table) and signs its person in again by PIN; the middleware keeps such a session to `/mobile/` and the app's own requests. A phone with a PIN keeps what it was answered, encrypted under the PIN (`web/vault.js`, `lib/shelf.dart`), for `MOBILE_APP_OFFLINE_DAYS` (default 7, 0 for never) without a word from the server and never past the subscription's end. `mobile/ahead.py` answers many reads in one request, each through the website's own view and checks, and only the route names in its `GETS` and `POSTS`: a new page of the app that should open without internet needs its address there, its question in `Asks.all`, `askedOf…` or `lib/ahead.dart`, and a refusal when it writes. Never put an address there that changes something. Reads made ahead are not recorded as opened in Team Activity. `web/worker.js`, served as `/mobile/worker`, keeps the app's own files and nothing of the business. Nothing is saved without internet.
- **Its swipe back.** On an iPhone the app keeps the browser from the edges of the screen (`holdEdges` in `web/phone.js`), because the browser's own swipe shows an old picture of the app opening; `lib/screens/back_swipe.dart` goes back in its place wherever a page does not follow the finger by itself. A new kind of page needs nothing for it, as long as the phone's Back works on it.
- **Face ID or a fingerprint** (section 13): a passkey's PRF secret unlocks the PIN kept encrypted on the phone (`web/vault.js`), and the PIN then goes its usual way; the server knows nothing of it. Never add a face check that is only a yes or no: without the secret it would lock nothing.
- **Its files.** `scripts/build_mobile_app.sh` makes `mobile_dist/` (not in git); the Dockerfile puts its files under `/static/financee-go/<build>/`. An image without it runs the website as before. Every file, letter and script comes from this server.
- **Languages.** `mobile_app/tool/words.py` takes the app's sentences from the website's catalogues, and what they lack from `mobile_app/words/own.json`. Letters for all five languages are packed in the app. A PDF is drawn by the website's own scripts, `locale_pdf.js` before `report_pdf.js`. What those scripts leave in English in every language ("Sale Invoice", "Dr", "Drafts", the months) the app reads once more: `web/phone.js` (`reworded`) puts the words of `leftInEnglish` (`lib/files.dart`) into every PDF and CSV, whole words only, never in English, so an English file stays the website's own but for the company's name. A new fixed word in one of those scripts belongs in that list. `test/layout_test.dart` opens every page in five languages, also in letters twice as large, and fails where a line does not fit.
- **Its dashboard.** Home asks the same `/home/api/` addresses as the website and shows a card by the same right and switch (`mobile_app/lib/figures.dart`). What `static/js/home_dashboard.js` makes of those answers is written again in `mobile_app/lib/board.dart`; `mobile_app/tool/website_cases.js` runs the website's script over made-up answers into `mobile_app/test/website_cases.json`, and both are held to it. After a change to that script: run the tool, then the app's tests.
- **Its look.** One place: `mobile_app/lib/screens/look.dart` (colours, corners, buttons, the night-blue card `Night`, the icon on its ground `Stamp`); the pages use the parts of `parts.dart` (`Section`, `Door`, `Pairs`, `Answers`, `ruled`) and stand under each other in a `Spaced`, where a part with nothing to show leaves no space; they take their colours from the theme; only the charts (`chart.dart`), Team Activity's greens and the camera's black are named elsewhere. Every style there must name the packed letters: a button's own style takes none from the page, and Urdu or Hindi then shows as empty boxes (`test/layout_test.dart` looks at every word). A menu entry is a `Door`; a row of a list that is no `ListTile` says `implements Lined`, or it gets no line under it.
- **Its menu.** `mobile/pages.py` lists the pages this person may open, by the website's own guards; the app shows what is in that list and nothing else.
- **Its search.** Parties and items for whoever may see them; serials and documents come from Spotlight and only where the company has it.
- **Its saves.** The app saves through the website's own addresses with a key of its own in `X-Financee-Go-Key`; `mobile/saving.py` runs the website's view and writes the key into `mobile_requests` (tenant table, `tenancy/sql/add_mobile_requests.sql`) in one transaction, so a save happens once however often it is sent. `/mobile/api/settle/` tells what became of a key and uses up one that saved nothing. A change or a delete also sends the version of the document it was opened in and is refused with 409 when somebody changed it since; the website itself has no such check. An address that is not in `KINDS` or `WITHOUT_KEY` refuses the app's POST. Receipts, payments, transfers and allocations stay forms (`form=True`): their messages become the JSON answer. In every answer to a save, `entry` is what says that it was saved; `status` may be the view's own word, as `attached` for a linked expense.
- **What a page carries.** The website's pages have their lists inside them; `mobile/screens.py` gives the app the same lists from the same functions (`/mobile/api/screen/<name>/`). A list added to a page of the website must be added there. A page whose data stands only in its HTML (invoice allocation, linked expenses of one entry) is given as data by `mobile/shown.py`, from the context of the website's own view and after its own checks.
- **Its documents.** `mobile_app/lib/unsaved.dart` names the kinds (`Doc`), keeps an unfinished entry on the phone under company and user, and sends it; `lib/sale.dart` holds the rules of a sale, `lib/intake.dart` those of a purchase and of opening stock (goods that come in), `lib/returns.dart` those of both returns, `lib/vouchers.dart` those of receipts, payments and transfers with their slips, `lib/ties.dart` what a voucher stands on (invoices, bills, stock), `lib/drafts.dart` those of a draft, of the sale made from it and of its returns, `lib/transfers.dart` those of stock shipped between locations, and `lib/masters.dart` those of a party and an item. The invoice PDFs are drawn by `static/js/sale_invoice_pdf.js` and `purchase_invoice_pdf.js` from the data the website gives them. The PDF of a return stands inside `sale_return_script.js` and `purchase_return_script.js`; `mobile_app/web/return_pdf.js` draws it again and `node tests/test_phone_app.js` compares the two line by line, so a change to one must be made in the other. The slip of a stock transfer is the same case: `drawSlip` in `stock_location_transfers.js` and `mobile_app/web/transfer_pdf.js`, whose words the app gives it, because the website keeps them in the page and not in the catalogue of its scripts. The PDFs and lists of drafts come from `static/js/draft_reports.js` as it stands. A page that changes something about an open document outside a save (the location of an opening stock load) opens it again, because the version of the document has changed with it.
- **Its attached files.** The seven documents that take a picture and a PDF (`files=True` in `mobile/saving.py`, `Doc.files` in the app) are sent as a form with their files, in the same one save. The attached files are part of the document's version, so replacing one elsewhere counts as a change. The app makes a picture over 2 MB smaller before it sends it (`lighter` in `web/phone.js`), sends no more than 24 MB (nginx takes 25), and never keeps a file on the phone: after the app was closed it names the files to choose again.
- **The rare jobs.** Opening cash, owner equity, month-end close and the invoice PDF settings are saved like documents, with a key and a version (`OPENING_CASH`, `OWNER_EQUITY`, `MONTH_CLOSE`, `INVOICE_PDF` in `mobile/saving.py`).
- **Its Team Activity.** `mobile_app/lib/activity.dart` holds what `static/js/team_activity.js` makes of the four answers of `/activity/api/`; `mobile_app/tool/website_cases.js` runs that script on a pretend page, and the app's tests are held to it. A new kind of record or action must be made in both.
- **Signing a person out of every device.** A button on the person's page in the admin panel (`mobile/sessions.py`, shown by `financee/admin_site.py`) ends every session of that person, on the website and in the app.
- **Its reports.** `mobile_app/lib/reports.dart` asks the website's own report addresses and holds what their tables show; `lib/invoices.dart` and `lib/linked_list.dart` do the same for the tabs of Invoices & Bills. The website makes the PDF and the CSV of a report out of the table on its page (`accounts_reports.js`, `stock_reports.js`, `invoice_lists.js`, `landed_cost_reports.js`), so `mobile_app/web/report_table.js` makes the same files out of the rows, and `web/ledger_files.js` lets `detailed_ledger2.js` draw its own two without its page. The stock reports are in `lib/stock_reports.dart` (with the locations and the final cost of `stock_location_reports.js` and `landed_cost_reports.js`), the stock transfers in `lib/transfers_report.dart`, the sales reports in `lib/sales_reports.dart` and the monthly ones in `lib/monthly_reports.dart`; `web/figure_files.js` draws the PDFs of the last two as `sales_reports.js` and `monthly_reports.js` do. `mobile_app/tool/report_page.js` runs the website's scripts on a pretend page; `node tests/test_phone_app.js` and `mobile_app/test/{reports,stock_reports,sales_reports}_test.dart` hold the app's files to theirs. A PDF of the app names the company where the website's says "Financee" or nothing (`financeeCompany` in `web/phone.js`), and its files translate the column names the website leaves in English. A new column, title or total in one of those scripts must be made in the app as well.
- **Tests.** `scripts/run_mobile_tests.sh` (no server; opens the built app in Chrome), `tests/suite/test_mobile_app.py`, `tests/suite/test_mobile_offline_http.py` for the PIN and the reading ahead, and `tests/suite/test_mobile_sale_http.py`, `test_mobile_purchase_http.py`, `test_mobile_returns_http.py`, `test_mobile_opening_stock_http.py`, `test_mobile_vouchers_http.py`, `test_mobile_links_http.py`, `test_mobile_drafts_http.py`, `test_mobile_transfers_http.py` and `test_mobile_masters_http.py`, which save the same document in the app and on the website and compare every table (`_mobile_twins.py`), with `test_mobile_rare_jobs_http.py` and `test_mobile_files_http.py` for the rare jobs and the attached files, and `test_mobile_reports_http.py` and `test_mobile_stock_reports_http.py`, which ask both the same reports and lists as the same person. `test_mobile_apart_http.py` asks every address of the website, from the app, for the names and numbers of another company; a new address is asked by itself, and one with a word of a new kind in it needs that word in `WORDS`. `test_mobile_doors_http.py` asks them all as people with other rights and switches, on the website and in the app.

## Tenant Schema Drift (fully healed)

The `tests/suite/` run surfaced idempotent `tenancy/sql/` patches applied to one tenant but not the other. Most were healed by `tenancy/sql/fix_tenant_drift.sql` (tenant schema version 4); the final deferred item — the cash-party feature — was ported by `tenancy/sql/fix_cash_party_port.sql` (tenant schema version 5, 2026-07-03). See `FIXED_ISSUES.md` and `tests/suite/RESULTS.md`.

- Fixed (v4): `create_purchase_return` in-stock guard added on all tenants; redundant ambiguous `item_transaction_history(text)` 1-arg overload dropped; `get_item_names_like` ambiguous column qualified.
- Fixed (v5): cash-party feature (`parties.is_cash`, `get_cash_party_id`, cash-aware `rebuild_*` journal builders, cash-aware `detailed_ledger`/`detailed_ledger2`) and its invoice-description prerequisite (`description` columns + `get_current_*` fetchers) are now on **every** tenant; the "Cash Sale"/"Cash Purchase" sentinel parties are seeded eagerly. The suite asserts the cash-sale path unconditionally.
- Not a report: `item_history_view` (present only on `tenant_company_1`) is a hardcoded debug artifact, excluded from the suite.

Always roll out tenant SQL to **all** tenants via `apply_sql_all_tenants` to prevent widening drift.

## Current Tenant SQL Hardening

- `tenancy/sql/production_hardening.sql` is applied at Docker startup and includes sale-return lifecycle guards plus the transaction integrity guards below.
- `tenancy/sql/fix_sale_return_lifecycle_guards.sql` contains the standalone idempotent patch for active-sale return lookup and sale invoice mutation blocking after return history.
- `tenancy/sql/fix_transaction_integrity_guards.sql` (standalone idempotent patch, folded into template/hardening/bootstrap; tenant schema version 3) fixes three data-integrity defects: `delete_purchase` now blocks when serials have sale/purchase-return history; `create_sale`/`update_sale_invoice` reject a `qty` that does not match the serial count; `update_purchase_invoice` rebuilds the journals of sales that consumed the edited units so COGS stays in sync. See `FIXED_ISSUES.md`.
- `tenancy/sql/fix_tenant_drift.sql` (standalone idempotent patch, folded into template/hardening/bootstrap; tenant schema version 4) heals tenant drift found by `tests/suite/`: adds the `create_purchase_return` in-stock guard, drops the redundant ambiguous `item_transaction_history(text)` overload, and qualifies the ambiguous column in `get_item_names_like`.
- `tenancy/sql/fix_cash_party_port.sql` (standalone idempotent patch, folded into template/hardening/bootstrap; tenant schema version 5) ports the cash-party feature and its invoice-description prerequisite to every tenant: `parties.is_cash`, `get_cash_party_id`, the four cash-aware `rebuild_*` journal builders, cash-aware `detailed_ledger`/`detailed_ledger2`, the four invoice `description` columns, the description-aware `get_current_*` fetchers, and eager seeding of the "Cash Sale"/"Cash Purchase" parties. The journal-builder bodies are the ones proven live on `tenant_company_2` alongside the integrity guards (no integrity patch redefines them, so no regression risk). It also **backfills pre-flag journals**: cash-party documents posted before the party carried `is_cash` had AR/AP party lines instead of Cash lines (invisible to the cash-party ledger, residual party balance); the patch rebuilds any cash-party document journal that still carries a party-tagged line (balance-sheet neutral, no-op on reruns).
- `tenancy/sql/add_document_attachments.sql` (standalone idempotent patch, folded into template/hardening/bootstrap; tenant schema version 6) adds the generic `document_attachments` metadata table for sale, purchase, sale return, purchase return, payment, receipt, and contra files. Files are stored outside invoice JSON and served through authenticated Django endpoints so previous/next navigation remains lightweight.
- `tenancy/sql/fix_dashboard_expense_receivables.sql` (standalone idempotent patch, folded into template/hardening/bootstrap; no version bump) stops Expense parties being reported as receivables on the dashboard. `add_party_from_json` gives an Expense party both `ar_account_id` (shared AR) and `ap_account_id` (its own Expense account), and `vw_dash_party_ar_balance` summed every party-tagged journal line regardless of account — so paying rent or salaries surfaced that expense head as a customer owing money, and raised "Stale Receivable" / "Risky Customer" alerts. Fixes `fn_dash_smart_alerts` and `fn_dash_receivables_aging` with no edit to either. `get_accounts_receivable_json_excluding` was never affected (it filters expense types over `vw_trial_balance`). Until 2026-12-17 the view counted only the lines on the receivables account; it now counts all of a party's lines, so a `Both` party is set against what we owe it (see What the reports and the dashboard count). See `FIXED_ISSUES.md`.
- `tenancy/sql/add_draft_invoices.sql` (standalone idempotent patch, appended byte-identically to the end of template and hardening; **not** folded into the bootstrap — see Draft Sale Invoices below; no version bump) adds draft sale invoices: the four draft tables, the reservation guard triggers and the draft/return/report functions.
- Corrections of 2026-12-15, in `tenant_template.sql` and `production_hardening.sql` only (the bootstrap stays as it was and is healed at every start): `update_purchase_invoice` rewrites a bill through a temporary line of that bill's own item, not item number 1; `update_payment`, `update_receipt` and `update_contra` clear a note that is sent empty and keep one that is not sent; `vw_dash_expenses` leaves out the cost of goods sold, as the Income Statement does; `fn_dash_sales_last7days` and `fn_dash_sales_range` add revenue up per invoice, not per piece. See `FIXED_ISSUES.md`; checked by `tests/suite/test_corrections.py`.
- Keep `tenancy/sql/tenant_template.sql`, `build_multitenant_db.sql`, and `production_hardening.sql` aligned when tenant SQL behavior changes.

## Known Documentation Caveats

- The generated header comment in `financee/settings.py` says Django 5.2.6, but dependency files currently pin Django 6.0.6. Treat dependency files as source of truth unless code compatibility work says otherwise.
- Some view files retain older commented-out implementations. Active functions are the uncommented definitions later in the files.
- `tests/suite/RESULTS.md` is the 2026-07-06 matrix (12 modules). The newest full-run evidence is in `FIXED_ISSUES.md` (2026-09-16, 21 modules).
- `build_multitenant_db.sql` seeds `tenant_company_1` at tenant schema version 4; it reaches 6 only because the entrypoint applies `production_hardening.sql`. Its header still says 15 `authentication` migrations are left unseeded (there is now one).
- Stale comments inside CI byte-pinned SQL (editing them means re-pinning): `production_hardening.sql` labels the dashboard receivables fix "schema version 7" (the bump was dropped), and `tenant_template.sql` says `add_document_attachments.sql` and the bootstrap carry the v6 bump (neither does).
- Other stale comments: the re-pin note in `tests/phase2_serial_runtime_removal_contracts.py` also mentions version 7; `deploy/docker-compose.yml` says the bootstrap builds the tenancy tables; `deploy/entrypoint.sh`'s header lists only three steps; `tenancy/apps.py` calls cross-tenant activity "on by default".
- Several runbooks carry stale status lines: `PHASE30_PRODUCTION_FOUNDATION_RUNBOOK.md` still says approved production execution is required, and `PHASE3B_MAINTENANCE_RUNBOOK.md` says production remains on the 3A image.

## Retired Quantity-Company Family (design retired 2026-09)

The quantity/FIFO company family was designed and built across historical
phases 5–23 but was **never used by a production customer**. It has been
retired end to end under `SERIAL_ONLY_REMOVAL_PLAN.md`.

What was removed, and where the record lives:

- **Runtime (Phase 2):** quantity HTTP routes, view adapters, dispatchers,
  templates, static assets, dashboard branches and startup SQL maintenance.
- **Database (Phase 3):** the `inventory_mode` column and its check
  constraint, 14 retired permissions with their direct grants, and the retired
  feature keys — removed in one guarded, reversible transaction with a private
  archive retained in state `applied`.
- **Repository (Phase 4A):** 18 quantity SQL templates/patches, 20 quantity
  suite modules, the quantity phase result and design documents
  (`ARCHITECTURE_QUANTITY_COMPANY.md`, `SRS_QUANTITY_BASED_COMPANY.md`,
  `IMPLEMENTATION_ROLLOUT_PLAN_QUANTITY_COMPANY.md`,
  `REQUIREMENTS_TRACEABILITY_QUANTITY_COMPANY.md`), the quantity schema-family
  registry, the temporary inventory-mode compatibility API, the T7 quantity
  benchmark harness and the one-shot static-retirement code.

What is deliberately **retained**:

- The Phase 3B archive, its restore command, controller, workflow, tests and
  `PHASE3B_MAINTENANCE_RUNBOOK.md` — these are the reversal path.
- Phase 0–3 operational evidence under `tests/PHASE*_RESULTS.md`.
- The 34 replaced `django_migrations` rows in production. The files themselves
  were deleted in checkpoint 4B and `replaces` was removed; the row prune was
  deliberately skipped (see the prune section above).
- `todo.md` and `tests/PHASE26_PERFORMANCE_CAPACITY_RESULTS.md` as historical
  execution records. They describe a system that no longer exists — read them
  as history, not as current behavior.

**Important for future work:** the ordinary word "quantity" is not by itself
evidence that something belongs to the retired family. Serial purchases,
sales, returns and stock reports legitimately store and display counts named
`qty`/`quantity`. Those are serial business fields and must be preserved.

## Maintenance Checklist

When changing the project, update this file if any answer changes:

- Did a route, app, or endpoint move?
- Did a permission, rate limit, or tenant guard rule change?
- Did a tenant table/function/view/trigger change?
- Did provisioning or existing-tenant rollout change?
- Did Docker, environment variables, or static handling change?
- Did test setup, commands, or expected coverage change?
- Did the alert conventions change, or was `Swal.fire` used directly instead of the `Alerts` helper?

### Company Report Email (Phase 2 implementation)

`reportmailer` seeds `auth.send_reports` idempotently through `post_migrate`,
without changing public migration history or granting anyone access. The
company `report_email` switch defaults off for new plans; existing companies
have no configured mailbox or schedule until an authorized member saves one.
`tenancy/sql/add_report_email.sql` is registered and folded verbatim into the
tenant template and hardening file. It adds only settings, recipients and
attempt history. Tenant version remains 6; financial SQL is unchanged.
The settings read function returns only a password-present boolean; stored
SMTP app passwords are in tenant backups, just as billing passwords are.
Protect those backups. There is no global report-email password override.

The Report Email screen and every JSON endpoint require both `send_reports`
and `can_view_sale_wise_profit`, the report/email company switches, active
membership and a usable subscription. The member who last saved the mailbox
is its schedule authorizer; delivery rechecks their current active membership
and both permissions (including group grants). Server-side SMTP providers are
allowlisted with `REPORT_EMAIL_SMTP_HOSTS`; port 587 requires STARTTLS and 465
uses implicit TLS. Local review always overrides transport to Mailpit, never
billing SMTP or the entered external host. A tenant session advisory lock spans
report preparation, a committed pre-SMTP reservation, delivery and result
recording. Crash recovery distinguishes preparation failure from an unknown
SMTP result; unknown/partial delivery blocks automatic retry. Only yesterday
is automatically scheduled; older days use explicit manual sends. Retryable
failures wait 30 minutes and stop after 12 attempts. Re-arming preserves prior
attempts, records its actor and still obeys the current schedule/timezone.

The production `report_worker` Compose service uses exactly `WEB_IMAGE`, starts
only after web is healthy, and bypasses the migrating web entrypoint. Its
management-command heartbeat is checked in deployment and Phase 30. The pull
deployer stops the worker before replacing web, then starts/checks the matching
worker. `report_worker_control.sh restore` detects older images without the
command and leaves their worker stopped. Phase 30 rollback handles both web
and worker; restore drills explicitly mute report delivery. Isolated review
includes internal-only Mailpit SMTP, served to localhost through Nginx's edge
network. A separate localhost inbox port is assigned by `review_stack.py`;
regression workers are delivery-disabled while tests invoke controlled ticks.

Report Email operation, setup, provider policy, schedule semantics, SMTP
ambiguity and worker rollback/recovery commands are in `REPORT_EMAIL_RUNBOOK.md`.
Review handoffs use project-specific `.localhost` hosts to isolate browser cookies.

### Spotlight Search (Phase 3 local implementation)

The `spotlight` app exposes read-only `/spotlight/search/` and `/spotlight/resolve/`.
Only the authenticated membership activates the tenant; request company/schema
parameters never select it. Its per-company `spotlight` switch defaults off in
new-company plans. There is no new permission, model, public migration, tenant
SQL patch, version bump or posting-function change. Existing tenant primary keys
handle numeric document lookups; bounded substring searches use parameterized,
escaped text, six-row pages and a 1.5-second per-statement timeout. A 10,000-item
all-group query is measured in the integration suite, rather than adding an
unnecessary index/extension or changing tenant recovery contracts.

`spotlight/policy.py` is the target-screen capability list, including both
report permissions and company feature flags. Draft pages also follow the
runtime switch and read-only-group guard. Report Email follows its runtime
switch and both Phase 2 permissions. Serial summaries project purchase, sale
and reservation details only to eligible callers. Party balances and item stock
reuse `get_party_balance_by_name` and `stock_summary()` only after checking the
source screen permissions/features; duplicate names suppress balance-by-name
facts. Reservation counts need eligible draft/sale access. No broad search permission
can bypass source-screen access. Every recent or clicked result is resolved
again; browser storage contains only record identifiers, namespaced by company
and user. API responses are private/no-store and a session-bound scope token
refuses a stale tab after account changes. A cross-tab storage signal
invalidates old palettes immediately on logout or a new session. Canceled/out-of-order responses are
discarded; hidden tabs close and clear the palette.

Cmd/Ctrl+K, `/` outside an editable field and desktop/mobile buttons open the
palette. `record_link.js` consumes parameters once and selects permitted report
tabs. `?open=` uses existing document read endpoints/renderers; master links
use strict IDs instead of name matching. Quick actions prefill existing forms
only, validate customer/vendor/cash scope, and refuse ambiguous or wildcard
names because those forms still save by name. Existing entry pickers and
business posting logic remain unchanged. Missing targets leave the form stable.

### Team Activity foundation (Phase 4)

`activity_events` is an append-only table in each company schema, installed by
the registered `add_team_activity.sql` patch and verbatim template/hardening
appendices. No public activity table, migration or financial SQL changes.
Tenant version remains 6. `auth.view_team_activity` is seeded idempotently
without grants via `post_migrate`; the company `team_activity` UI switch is
default-off in new plans. Event collection and manager access are independent
(`TEAM_ACTIVITY_RECORDING_ENABLED` and `TEAM_ACTIVITY_ENABLED`). Analytics
uses the explicitly labeled `ACTIVITY_TIMEZONE`, default Asia/Karachi.
Historical imports require an explicit cutoff and are never run on startup.

Live JSON document/master/draft recording observes only explicit successful
write responses, before tenant scope is reset. A created ID omitted by an old
view is resolved with currval of that exact tenant table's sequence on the
same thread-local connection, never max(id). Labels contain operation/record
numbers, not amounts, contact information or arbitrary submitted descriptions.
Recording uses a nested savepoint and schema-qualified insert, validates fresh
membership and keeps any audit failure from aborting the business transaction.

Payment/receipt/contra events are recorded directly after their successful SQL
and attachment saves, because these forms return redirects rather than JSON.
Their failed/denied submissions produce no work event. JSON opening stock,
opening cash, owner equity and month-close outcomes are classified separately;
nested SQL error payloads do not count as successful activity. Legacy standalone
master-form HTML success paths are observed alongside the primary JSON hubs.

Session signals resolve membership independently of request activation; unknown
failed-login names are not assigned to any company's team. Report runs require
an explicit successful JSON source response and deduplicate identical filters
for 60 seconds. Browser PDF/CSV/Excel notifications carry a ten-minute signed
source/session receipt, recheck source permissions and export switches, ignore
client actor/label claims, and deduplicate repeated sends for five seconds.
Browser events remain explicitly marked self-reported. Per-company manager
analytics switches never stop ordinary staff business/session recording.

`backfill_team_activity --company <id> --cutoff <aware ISO>` previews one active
company; execution additionally requires the exact `--confirm` schema. It is
never called by startup/migrations. Imports use approximate local-noon legacy
business dates, verified current membership names, stable unique source keys,
and skip records already observed live plus unknown/nonmember attribution.
Confirmed returns are not imported twice through their linked SalesReturns row.
Dry-run, execution/rerun, unchanged journal lines and restored search_path passed
against disposable PostgreSQL. No production import has been authorized/run.

The company manager dashboard ports Accounting's contribution scale, year/day
views, work mix, hours, comparisons, watch list and PDF/CSV presentation. All
rosters select current memberships plus legitimate local historical snapshots;
foreign current profiles are never joined. Day/watch output is bounded, APIs
are no-store and session-scoped, and cross-account tabs clear stale analytics.
Record links reuse Spotlight's current source permission/feature resolvers.
The review fixture grants manager analytics only to managers and adds clearly
synthetic local history/watch examples only for the new activity review project.
All 18 targeted PostgreSQL/HTTP scenarios passed; JS grid/export checks passed.
Full regression and browser/release validation passed; owner review is pending.

Activity day/watch links are resolved in batches by kind, with existing source
permissions and tenant-local existence checks. Successful updates retain the
pre-edit document date so changing an old document's date does not hide it from
the watch list. Eighteen real integration scenarios cover these cases, including
1,000-event day bounds over 12,000 generated history rows.

The first full regression passed 24 modules; the feature-plan module still
expected the pre-activity group/default set. Its exact expected plan now
explicitly includes Team Activity only in builds that install the app, retaining
old-image compatibility and adding independent read-versus-record path checks.
The browser pass also corrected Accounting's different user-link helper API;
Financee's shared record-link implementation itself remains unchanged.

The clean rerun passed all 25 modules, including the exact feature plan.
Activity CSV/PDF exports explicitly name the current company and timezone.
At a 390px viewport the activity page stays inside the screen; wide calendar,
hours and table sections retain internal scrolling. Review evidence and
release limitations are recorded in `tests/PHASE4_TEAM_ACTIVITY_REVIEW.md`.
