# Financee sale and refund defect repair plan

## Baseline and scope

The audit of release `be04bcd` reproduced four defects on a separate local PostgreSQL database. All 27 existing suite modules passed, so the new regressions must prove that each reproduced failure is covered. Browser checks must use the real Sale and Sale Return screens. Use synthetic companies and transactions for local and staging tests.

| Defect | Reproduced behavior | Expected behavior |
| --- | --- | --- |
| Duplicate serial in a return | Entering one PKR 150 serial twice displayed a PKR 300 refund. Posting failed after the confirmation popup opened. | Reject duplicate serials before calculating or displaying any refund amount. Tell the cashier which serial is duplicated. |
| Invalid date reaches refund confirmation | A date before the sale, a future date, and a date in a closed accounting period all opened the popup. Posting rejected them later. | Validate the selected date before offering bank refund confirmation. Apply the same rules again when posting. |
| Sale before stock acquisition | Split and ordinary cash sales could post a day before the phone was purchased. | The sale date must be on or after the stock acquisition date for every serial on the invoice. |
| Recent documents missing from history | The default 20-row Sale History and Return History lists could omit the newest invoice when many documents shared a date. Date-filtered history found it. | Sort deterministically by document date, then document ID. Include the true latest 20 eligible documents in each default list. |

The repair covers prospective validation and report ordering. Existing invoices, journals, stock movements, refunds, balances, and company payment settings are the comparison baseline for the upgrade. Any historical date anomalies discovered during testing or a rollout audit should be recorded separately for review.

## Phase 1 · Reproduce and capture the baseline

1. Start the exact previous release on disposable PostgreSQL. Prepare a fresh tenant and a populated tenant with legacy cash and credit documents, bank-only and split sales, posted full and partial refunds, reserved stock, and a closed period. Seed more than 20 ordinary sales and returns on the same date, plus documents on adjacent dates.
2. Reproduce each defect through the SQL or HTTP entry point and the affected browser workflow. Capture the wrong preview, rejected posting, accepted backdated sale, and newest documents omitted from the default lists.
3. Add focused automated cases before the fix. Require them to fail for the expected reason on the baseline. Snapshot document links, journal lines and totals, settlement and refund allocations, serial states and movements, and account and ledger totals before the upgrade. Use equivalent report queries or a fixed date range for comparisons.

**Exit criteria.** All four failures have reproducible fixtures and expected assertions. The existing 27-module suite remains the baseline for unrelated behavior.

**Baseline evidence, 8 December 2026.** The exact `be04bcd` image passed all 27 suite modules. The preserved audit database reproduced the PKR 150 → PKR 300 duplicate preview, an invoice dated 6 December for a unit acquired on 7 December, and a newer return omitted from the default list. The original browser audit reproduced the premature confirmation for invalid dates. The missing sale was observed in the original audit. An immediate replay against the later, populated fixture did not reproduce that specific sale omission, so Phase 4 uses a controlled same-day dataset. A PostgreSQL dump of the synthetic audit fixture was captured before applying candidate SQL for the upgrade and rollback checks. Each repair phase adds a self-contained regression for its defect.

## Phase 2 · Reject duplicate serials and invalid dates before refund confirmation

1. Detect duplicate entries as the cashier scans or pastes serials. Resolve the underlying unit using Financee's existing serial rules, including the same whitespace or case handling used by lookup. Reject duplicates with an actionable message and identify the repeated serial. Enforce uniqueness in the server preview and again in the posting transaction. Calculate the return total only from distinct, validated sold units on the eligible original invoice.
2. Send the selected return date in the preview request and validate it using the same business-date rules as posting. Resolve the latest eligible sold record for every selected serial. Reject malformed or missing dates, future dates, closed periods, and dates earlier than the latest original sale among the selected units. Keep the existing rules for unknown and already-returned serials, mixed invoices, draft-originated returns, and user permissions.
3. Reuse the database validation between preview and commit where it has the same inputs. Preview is read-only. At commit, keep the existing locks and recheck the serial state, period, dates, available amounts, and bank confirmation before creating a refund. Return a clear refresh or rejection message if another transaction changes the refund after preview. Retain the existing read-only refund amounts, exact-cent allocation, and bank confirmation controls.
4. Treat the selected date and serials as part of the preview. Discard a delayed preview when either changes. Version the browser asset if the preview contract changes and keep the page cache protections. Check every caller of `walk_in_refund_preview` and rehearse compatibility with the older split-aware application image before release.

**Exit criteria.** An invalid selection or date produces a clear error and opens no bank confirmation popup. Every rejected request leaves the posted journal, allocations, and stock as they were. A valid full, partial, or bank-only refund still previews and posts correctly.

**Implementation and evidence.** Preview now sends the selected date and discards its response if the selection changes. The versioned browser script flags duplicates during entry and on Save. PostgreSQL checks duplicate serials and the posting date for both preview and commit. Posting still locks the original settlement and recalculates the refund before accepting it. The previous one-argument SQL function remains callable by the rollback image. The two disposable companies each passed 71 SQL checks and 26 HTTP checks, including cent-exact full and partial refunds and no writes on invalid preview or posting. The 31 serial-runtime contract checks also passed.

Relevant entry points are the [Sale Return view](saleReturn/views.py), [Sale Return JavaScript](static/js/sale_return_script.js), and [walk-in payment SQL](tenancy/sql/add_walk_in_sale_payments.sql).

## Phase 3 · Enforce stock acquisition chronology at sale posting

1. Resolve the actual acquisition date from each selected unit's originating purchase or opening-stock transaction. In the shared sale posting path, check it against the effective invoice date while validating and locking the units. Allow an invoice on the acquisition date. Reject an invoice earlier than any selected unit's acquisition, with the serial and valid date in the error message.
2. Apply the rule to split, bank-only, ordinary cash, and credit sales. Cover confirmed-draft conversion because it shares sale posting. Validate the effective date and units when editing financial fields on an invoice that is already editable. Keep the existing split-invoice locks and the behavior of valid note or attachment edits. Return a useful error through the Sale screen as well as through direct posting calls.
3. Check whether purchase-date edits can move the originating receipt of a sold serial after its linked sale. If that path permits the same inconsistency, block that specific date change and cover it with a purchase regression. Preserve valid purchase corrections and existing sold-stock safeguards. Keep historical records readable and avoid changing existing posted dates or journal rows during installation.
4. Keep the tenant templates, hardening, and rollout definitions aligned. Validate the effective database routines on a fresh tenant and an upgraded tenant so startup and provisioning both install the same rule.

**Exit criteria.** Every intended sale path rejects invalid chronology atomically. Valid same-day and later sales still post with the correct payment lines, inventory movement, cost of goods sold, and profit. A rejected draft conversion preserves its reservations.

**Implementation and evidence.** The serial-sale trigger uses the originating purchase invoice date, including the as-of date for opening stock. It applies independently of the checkout feature switch. The purchase date guard checks linked sales when a date moves forward and allows corrections toward an earlier date. Both guards install without rewriting posted records. The two disposable companies each passed 88 focused checks covering split, bank-only, cash and credit sales, mixed acquisition dates, opening stock, draft reservations, and sale and purchase edits. Rejected transactions preserved the accounting totals, stock and reservations. Same-day posting, valid purchase date corrections, the Cost of Goods Sold entry, and the serial-runtime contracts passed.

Relevant entry points are the [Sale view](sale/views.py), [tenant hardening SQL](tenancy/sql/production_hardening.sql), [tenant template](tenancy/sql/tenant_template.sql), and [draft lifecycle SQL](tenancy/sql/add_draft_invoices.sql).

## Phase 4 · Make both history lists deterministic

1. In `get_sales_summary`, sort by `invoice_date DESC, sales_invoice_id DESC`. In `get_sales_return_summary`, sort by `return_date DESC, sales_return_id DESC`. Use the same order when selecting the default top 20 and when aggregating them to JSON. Apply the tie-breaker in date-range mode as well.
2. Preserve the default 20-row limit, the date-range behavior, response fields, and the existing separation of regular and confirmed draft returns. Update the effective Sale and Return summary definitions for both upgraded and newly provisioned tenants. Keep the shared draft SQL definitions in sync.
3. Test default and date-range results with 19, 20, and more than 20 results, ties spanning several dates, and a newly saved document. Assert exact IDs and order, including that the newest eligible record appears first among documents on its date. Open the saved rows in Chrome and verify that their payment or refund breakdown still appears.

**Exit criteria.** Both lists consistently show the right records and open the expected invoices. Date-filtered history retains all eligible records for the selected range.

**Implementation and evidence.** Both histories select and display document date descending, then document ID descending, including when both date filters are supplied. The default still caps results at 20 and the ordinary Return History still excludes confirmed draft returns. Upgraded and newly provisioned tenants receive the same definitions. Both synthetic companies passed 36 HTTP checks each. The history cases used 19, 20, and 21 same-day fixtures with higher IDs on an older date, asserted exact ID order in both modes, and reopened the first document using its ID. The serial-runtime contracts passed with the updated template and hardening definitions.

## Phase 5 · Add regressions and recheck the whole system

Extend the existing test modules where each behavior lives. Register any new module in the [full suite runner](tests/suite/run_all.py). Assertions should compare the user-visible response and the stored accounting or inventory state when applicable.

| Coverage | Required assertions |
| --- | --- |
| Refund preview and posting | Duplicate serials in one request, duplicate browser rows, a valid multi-serial return, unknown and already-returned serials, and mixed invoices. Exercise same-day, earlier, future, closed, malformed, and missing dates. Assert clear errors, popup eligibility, and absence of writes on rejection. |
| Payment and refund integrity | Cash, bank-only, and split sales. Cover full and repeated partial refunds, rounding to cents, mismatched submitted amounts, canceled confirmation, bank confirmation required for a bank leg, and replay or concurrent posting. Verify actual Cash and Bank journal lines, refund caps per destination, invoice linkage, COGS, and exactly one stock movement per accepted operation. |
| Sale chronology and edits | Purchased stock and opening stock, same-day and later invoices, an earlier date, and a mixed invoice with units acquired on different dates. Cover split, bank-only, ordinary cash, credit, draft conversion, and the relevant editable invoices. Verify that rejection preserves the original invoice, inventory, journals, and reservations. |
| Document history | Both defaults and date-range searches with more than 20 same-day records, multiple dates, and draft-return exclusions. Assert deterministic IDs and that the selected record opens with its saved details. |
| Workflow and isolation | Real HTTP permissions and company boundaries. In Chrome verify scan, save, cancel, bank confirmation, stale preview handling, and reopening from history. Verify invoice and return PDFs, Cash Ledger party labels, Bank Accounts, trade balances, Trial Balance, serial stock, sales totals, profit, and month-close behavior. |

1. Run the focused tests after each fix, then rerun all four original reproductions on the combined build. Keep the test result for each defect alongside its original reproduction.
2. Run the entire standard suite from the normal runner against PostgreSQL. Recheck ordinary sales and returns, purchases and purchase returns, payments, receipts, contra, parties and balances, opening stock and cash, drafts, accounts and stock reports, sales and profit reports, PDFs, attachments, permissions, and company isolation. Investigate every unexpected output or changed baseline before proceeding.
3. Recheck the combined build in Chrome with the current asset and with the old asset URL still cached. A cashier must see the correct amount at the first popup, be able to cancel without posting, confirm a valid bank refund, and reopen the saved document from the correct History list.

Start with [Sales tests](tests/suite/test_sales.py), [Returns tests](tests/suite/test_returns.py), [Split Payments tests](tests/suite/test_split_payments.py), [Split Payments HTTP tests](tests/suite/test_split_payments_http.py), [draft tests](tests/suite/test_drafts.py), and [report tests](tests/suite/test_reports.py).

**Exit criteria.** The four original reproductions now pass, the full system suite is green, and the browser and accounting checks agree on the results for both tenants.

**Implementation and evidence.** The confirmed-draft screen now relays the chronology error, including the serial and its acquisition date. The full PostgreSQL and Django suite passed all 27 modules. This covered the existing accounting, stock and profit reports, company isolation, ordinary document lifecycles, month close, and the new sale and refund regressions. The draft HTTP module passed 37 checks. Chrome verified a backdated split sale rejection, a valid split sale, duplicate scanned rows, an early return date, a delayed preview discarded after a date change, cancel without posting, and bank confirmation with fixed refund amounts. Both new documents opened from the first History row. Their downloaded PDFs each contained PKR 50.00 Cash and PKR 100.00 Bank. The new asset URL and the no-store page headers are also checked by the HTTP suite.

## Phase 6 · Rehearse upgrade, rollback, and release verification

1. Deploy the exact candidate to isolated staging. Start from the populated baseline, compare the historical snapshots before and after the upgrade, restart and reapply the SQL, and provision a fresh tenant. Reconcile the journals, settlement balances, Trial Balance, Cash and Bank ledgers, serial inventory, and per-company feature flags. History ordering is an intentional report change.
2. Rehearse restoring the backup and running the supported split-aware rollback image against an upgraded database that already contains split sales and refunds. Confirm that existing invoices and refunds still open and that a rollback cannot silently move a bank settlement to Cash. Keep the historical-image CI checks active and the new regressions mandatory on the candidate.
3. Run the [CI pipeline](.github/workflows/ci.yml) for the exact release commit, including standard regression, multi-tenant isolation, ARM64, migrations, backup and restore, and exact-image staging. Record the tested commit, fixture results, and remaining differences before requesting release approval.
4. If production deployment is authorized, use the existing [protected deployment procedure](deploy/phase30_foundation_deploy.sh). Verify the deployed SHA, service health, and each existing company's accounting and inventory continuity through read-only checks. Confirm the corrected routines and existing feature switches. Keep synthetic sales and refunds in local or staging databases.

**Exit criteria.** The upgraded and fresh staging tenants agree, historical accounting and inventory match the baseline, the rollback rehearsal succeeds, and the exact release candidate passes CI. Production verification applies only after an authorized release.

**Staging and rollback evidence, 8 December 2026.** The production Dockerfile built the application commit `e21fbb0` as an ARM64 image. The same 110 table fingerprints matched before upgrade, after startup, after the candidate restart, after restoring an encrypted copy of the upgraded database, and after starting the `be04bcd` rollback image. The comparison covered existing journals, posted documents, inventory, refund and payment allocations, and tenant settings. The exact candidate passed 88 SQL and 36 HTTP checks in each of two upgraded tenants and one newly provisioned tenant. The rollback image passed its 56 SQL and 21 HTTP checks in each of two restored tenants. Chrome also loaded the new return script with the genuine previous script already cached. All of these rehearsals used disposable synthetic databases.

GitHub Actions runs the ARM64, migration, compatibility, isolation, recovery and staging gates for the branch. The staging verification commit records evidence and changes documentation only. [Application commit CI](https://github.com/Maaz-Bin-Haider/Financee_Multitenant_Production/actions/runs/48058968850) · [Repair branch CI](https://github.com/Maaz-Bin-Haider/Financee_Multitenant_Production/actions?query=branch%3Acodex%2Fsplit-payment-defect-repair)

## Commit sequence

1. `bbfa190` Captured the last release baseline and the known failures.
2. `e78f732` Validated split refunds before confirmation and posting.
3. `d64cec7` Enforced acquisition dates across serial-based sales and purchase edits.
4. `692af82` Corrected the order and selection of both histories.
5. `e21fbb0` Verified the complete suite and Chrome workflows and exposed the chronology error on the draft conversion screen.
6. Recorded exact-image staging, restart and encrypted rollback evidence.
