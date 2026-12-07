# Financee split payments for walk-in sales

## Scope and acceptance example

Add **Cash**, **Bank Transfer**, and **Split Payment** to the existing **Cash Sale** checkout. Cash stays selected by default. A cashier can record an already-received bank transfer, combine it with cash, save one paid sales invoice, and print the payment breakdown. A walk-in sale must be fully paid. A sale with a balance due uses the existing named-customer credit workflow. The existing walk-in party remains the counterparty.

A shop sells a phone for **PKR 150,000** with an inventory cost of **PKR 120,000**. The customer pays **PKR 50,000 cash** and transfers **PKR 100,000 to Meezan Bank**. This produces one sales invoice, one sales journal entry, and one sold IMEI. Financee records these journal lines for the example before any applicable tax. The sale retains the tenant's existing tax treatment.

| Journal line | Debit (PKR) | Credit (PKR) |
| --- | ---: | ---: |
| Cash | 50,000.00 | |
| Meezan Bank posting account | 100,000.00 | |
| Sales Revenue | | 150,000.00 |
| Cost of Goods Sold | 120,000.00 | |
| Inventory | | 120,000.00 |
| **Total** | **270,000.00** | **270,000.00** |

The paid invoice shows **PKR 0.00 due**. The bank amount appears in the existing bank ledger and Bank Accounts report, while only the cash portion appears in the Cash Ledger. Revenue, cost, profit, and stock match an equivalent fully cash-paid sale. The walk-in sale adds nothing to trade receivables or payables.

## Phase 1 · Map the existing posting rules and establish a baseline

1. In a disposable local stack, follow one existing cash sale and one credit sale through checkout, invoice lookup and PDF, update, delete or reversal, full and partial return, journal rebuild, and period close. Include the serial history, Cash Ledger, Trial Balance, dashboard, and Accounts Reports.
2. Trace how a bank party receives a debit today. The **Bank** reporting category identifies candidates for the checkout picker. Choose the posting target through the existing tenant accounting mapping and verify that the journal line carries the bank party attribution used by its ledger and Bank Accounts report. Record the account and party requirements in the implementation notes. Preserve the primary party types and shared account protections.
3. Create reproducible fixtures for an established tenant with existing transactions and a freshly provisioned tenant. Include two banks, a bank with a credit balance, two serialised items with known costs, and existing cash and credit sales and returns. Record the journal, account balance, sales, profit, and serial-state baseline before applying any change.
4. Identify every active definition of the sales and return journal functions, including startup hardening and fresh provisioning. The update must survive both paths and a later restart. Review every caller that can change or rebuild a posted sale or return, including admin and repair routines.

**Exit criteria.** The team can identify the exact journal and reporting paths for Cash and Bank, and reproduce the legacy baseline using only disposable tenant data.

Relevant code is in [Sale views](sale/views.py), [Sale Return views](saleReturn/views.py), [tenant SQL hardening](tenancy/sql/production_hardening.sql), and [bank balance reporting](accountsReports/balances.py).

### Phase 1 validation

- Ran the existing Sales, Returns, Cash Movement, Reports, and Month Close suites on the bootstrap tenant and a newly provisioned tenant in an isolated PostgreSQL 16 stack. Both passed 170 of 170 checks, including the fixtures that establish the legacy transaction history for the upgrade.
- Bank party debits use the party's payable-side account and party ID, matching Contra's destination posting. Credits that reverse a split payment will use the original debit account and party ID so the bank's net movement reconciles in Trial Balance. Checkout eligibility also requires the Bank reporting category and a validated posting account.
- Use a tenant-local opt-in that defaults to disabled. This lets the production rollout enable each company independently of its subscription feature settings.

## Phase 2 · Add tenant storage and rollout controls

1. Add tenant-local records tied to the sales invoice for the amount, payment method, bank destination where applicable, and optional bank reference. Preserve the identity of the bank party and resolved posting account used at posting time so a later rename or classification change cannot silently redirect historical journal lines.
2. Store refund allocations against the return and their original payment lines. Use exact decimal amounts at Financee's supported ledger precision. Enforce positive amounts, valid methods, valid invoice and return links, and a bank destination on bank rows. Apply sale and refund total checks inside the posting transaction.
3. Register an additive, repeatable schema change through Financee's normal tenant rollout and provisioning. Existing sales and returns keep their current storage and posting behavior. Leave historical payment records empty and have the read paths interpret legacy invoices using their existing behavior. Verify the same database capabilities on fresh installs and upgrades, including a second application of the patch.
4. Add a per-company flag that defaults to disabled for new and existing companies. Enforce it on the server for new bank and split sales as well as in the UI. Turning the flag off keeps previously posted invoices readable, printable, and refundable.

**Exit criteria.** Fresh and upgraded tenants have the same schema. Startup succeeds with the feature disabled. Existing journal rows, account balances, and IMEI history match the baseline after the upgrade and a second startup.

Relevant code is in the [tenant schema registry](tenancy/schema_families.py) and [company feature registry](tenancy/features.py).

## Phase 3 · Implement atomic sale posting and journal rebuilds

1. Recalculate the final invoice total on the server using the current pricing and tax rules. For a bank-only sale the bank amount covers the total. For a split sale both amounts are positive and together match the total exactly. Reject missing, ineligible, or cross-company bank destinations. A cash amount represents the amount applied to the sale after any change.
2. Save the invoice, payment allocations, journal, and serial stock movement in one database transaction. Use the existing sale and serial-locking rules. A posting failure must roll back all of these records, including any journal lines or stock movement already written in the transaction.
3. Give each new checkout a tenant-scoped request identifier. A retry of the same submitted checkout returns the original invoice. Reuse of the same identifier with different sale details is rejected. Test simultaneous submissions as well as a retry after the server committed the original sale but the browser missed the response.
4. Teach the journal builder to use stored payment allocations for bank and split invoices. Keep the existing branch for historical cash-only and credit invoices. Apply revenue, tax where applicable, COGS, and inventory posting once. Bank payments must update the bank party's existing ledger and must reconcile with the Bank Accounts report through the current trial-balance logic.
5. Apply the existing sale, write, return, and closed-period permissions at the correct entry points. Protect posted settlement destinations and amounts from generic sale updates, deletes, and maintenance routines that could discard the split.

**Exit criteria.** The example invoice posts the expected journal lines and IMEI movement. Retries return one invoice, competing sales cannot sell the same IMEI twice, and failed requests leave the disposable tenant unchanged.

## Phase 4 · Finish checkout, invoice output, and refunds

1. Add the payment method choices under Cash Sale. For a split payment, show cash received, the remaining amount, and the selected bank. Prefill the remaining amount when useful and let the cashier verify it. Record confirmation of receipt and an optional reference before saving the bank portion. This records the transfer in Financee. The transfer itself happens outside the app.
2. Display the paid status and saved payment breakdown when reopening the invoice and printing the PDF. Verify the bank and cash movements can each be traced back to the same invoice from the relevant ledger. Historical invoice views and PDFs keep their existing behavior.
3. Display the refund amounts as read-only. A full return uses the remaining amounts from the original destinations. A partial return follows their remaining proportions. Round the cash share to two decimal places and assign the difference to the bank share within the available balances. Recalculate under the sale lock when posting and ask staff to review a fresh breakdown if a concurrent return changes the split. Preserve the existing IMEI restock, Revenue, COGS, and Inventory reversal rules.
4. For a posted sale, retain safe non-financial edits such as notes where existing permissions allow them. Route corrections that change the invoice total, date, or settlement through an authorized reversal and re-entry workflow. Test the existing rules for invoices with returns and for closed accounting periods. Rebuilding a return journal must use the persisted refund destinations even when new split sales are disabled.

**Exit criteria.** A cashier can save and print the example sale, reopen it, and process a full or partial refund in the local app. The cash and bank ledgers reflect exactly what was received and refunded.

## Phase 5 · Add mandatory coverage to the full suite

Add a focused posting module, `tests/suite/test_split_payments.py`, to the normal [suite runner](tests/suite/run_all.py). Extend existing tests through their business entry points and reuse the [suite harness](tests/suite/_harness.py) for tenant fixtures, journals, balances, and IMEI assertions. On current builds, missing schema or safeguards must fail the tests. The historical-image rehearsal should still run its legacy regression coverage, with split-specific cases gated on whether the tested application image ships the feature.

| Coverage | Required cases and assertions |
| --- | --- |
| **Posting and compatibility** | Cash, bank, and split walk-in sales, plus the existing credit sale and receipt flow. Assert the exact invoice total, payment records, debit and credit lines, bank party attribution, inventory cost, and one serial movement. Repeat with a bank that starts in credit and verify the correct net balance. Cover exact decimal amounts and the configured tax calculation where supported. |
| **Input and permission failures** | Reject underpayment, overpayment, zero or negative amounts, invalid precision, missing or ineligible bank, a bank ID from another company, and an unconfirmed transfer. Exercise server requests with the flag disabled and from staff without posting permissions. Failed requests leave no invoices, payment lines, journals, receipts, or stock changes. |
| **Retries, concurrency, and rebuilds** | Double-click, retry after commit, same request ID with different data, two checkouts for one IMEI, and forced failure after a partial write. Rebuild a posted sale and verify the same amounts and destinations. Verify protected edits and deletion paths. |
| **Returns and corrections** | Full split refund, repeated partial refunds, wrong destination, refund beyond the remaining amount, two concurrent refunds, closed periods, and attempted edits after a return. Assert Cash and Bank credits, serial restock, COGS and inventory restoration, and a balanced journal. Keep existing cash and credit return cases green. |
| **Reports, HTTP, and PDFs** | Assert exact cash and bank balance changes in the underlying ledgers, dashboard, and Accounts Reports. Verify the Trial Balance, trade receivable and payable exclusion, sales totals, profit, and stock. Exercise the real checkout and invoice endpoints, printed breakdown, feature flag, and company isolation. |
| **Schema and older releases** | Fresh install, upgrade with existing sales and returns, patch reapplication, restart, and provisioning another company. Compare pre-upgrade records. Prove the pinned older CI rehearsal still passes and test the supported rollback image against a database that already contains split sales and returns. |

Use [sales](tests/suite/test_sales.py), [returns](tests/suite/test_returns.py), [cash movements](tests/suite/test_cash_movement.py), [reports](tests/suite/test_reports.py), [period close](tests/suite/test_month_close.py), [HTTP](tests/suite/test_http.py), and [feature flags](tests/suite/test_feature_flags.py) for adjacent regression checks. Run the complete suite against PostgreSQL in isolated Docker, then require the full [CI workflow](.github/workflows/ci.yml), including the full-stack, ARM64, migration, recovery, and staging gates.

**Exit criteria.** Every new assertion passes on the candidate build and the full existing suite passes. Both tenants pass the posting and isolation cases, and the recovery rehearsal provides evidence that rollback preserves settled payments.

## Phase 6 · Validate the release candidate in isolated staging

1. Use the same immutable image and deployment path intended for production, with synthetic fixtures representing existing stock, account balances, and a history of sales and returns. Run the deploy with the feature disabled and compare pre-upgrade and post-upgrade historical journals, party mappings, Trial Balance, Cash and Bank balances, and IMEI history. Repeat the startup to prove it does not alter them.
2. Enable the feature for one staging tenant and leave the second disabled. Manually record and print cash, bank, and split sales, then check the example against the invoice, cash ledger, bank ledger, Trial Balance, profit, and serial history. Return a whole sale and part of a separate sale. Check that switching to the disabled tenant rejects new split sales.
3. Rehearse the encrypted backup restore and the rollback procedure with representative split transactions already present. Retain an immutable split-aware fallback image with new checkout disabled. Verify that the fallback reads the invoice and return history, posts a valid refund, and retains the correct settlement when a journal is rebuilt. If the previous production version only supports cash, configure the rehearsed fallback as the rollback target before any company is enabled.
4. Record the candidate SHA, CI results, reconciliation evidence, backup restore result, and the outcome of the user's manual review. Use this evidence to approve the build for production.

**Exit criteria.** The exact release candidate passes the staging reconciliation and restore rehearsal, and the user approves the cashier and refund flow.

### Staging evidence

- The local 27-module regression suite passed, including the split posting, refund, and HTTP suites. The immutable `376dac0` image preserved 24 historical table and Trial Balance fingerprints across upgrade and restart on two restored synthetic tenants.
- Chromium exercised the compiled checkout assets, saved a split sale, verified the generated PDF, and posted a refund using the original Cash and Bank destinations. The second staging tenant stayed disabled.
- An AES-256 encrypted synthetic database backup was verified and restored into a separate PostgreSQL instance. The split-aware `ab0de8d` image reopened the restored database, rebuilt a recorded sale, and posted a bank refund with checkout disabled. Cash and bank payment allocations remained reconciled.
- The production release must use a pinned SHA that passes the same CI checks. From the first activation onward, keep the first split-aware production image available and use `walk_in_payments disable` when suspending checkout. The preceding cash-only release is suitable as the pre-activation rollback target.

## Phase 7 · Deploy disabled, reconcile, then enable by company

1. Through the existing [production deploy workflow](deploy/phase30_foundation_deploy.sh), capture the encrypted pre-release backup, verify its integrity and restore evidence, and record the candidate and rollback image SHAs. Deploy with new bank and split sales disabled for every company.
2. Verify the deployed image and app health. Run read-only checks for both production tenants. Reconcile existing journals, Trial Balance, Cash and Bank balances, trade balances, and IMEI inventory against the release baseline. Compare a fixed historical cutoff or use the deployment window so legitimate new transactions can be accounted for. Keep synthetic postings in staging.
3. After approval, enable the feature for one company. Reconcile its first real split sales against the saved invoices, cash received, and confirmed bank transfers. Check the Cash Ledger and Bank Accounts report for the same amounts and look for duplicate invoices, journal lines, or IMEI movements. Enable the second company only after the first company's reconciliation passes.
4. If a discrepancy appears, disable new bank and split sales for the affected company, preserve the audit trail, and reconcile the posted invoices and actual funds received. Use an approved correction or a tested split-aware rollback image. Once a real split sale exists, older cash-only binaries may rebuild or refund its journal incorrectly. Preserve payment records and use the tested rollback version or a forward fix. A database restore is a disaster recovery decision because it can discard later legitimate company transactions.

**Exit criteria.** Both companies reconcile after deployment. Each company is enabled only after its rollout check passes, and its first real split sales match the cash and bank records without manual balancing entries.

### Per-company rollout controls

From the approved application image, run `python manage.py walk_in_payments status --company-id <id>` for a read-only report. It checks the feature switch, eligible bank count, Trial Balance, installed journal guards, and unreconciled allocations. Use `enable` for the approved pilot company after those checks pass. Use `disable` to stop new bank and split sales immediately for that company while keeping posted invoices and refunds accessible.

### Production release record

- Release `78beff0` passed all 16 jobs and the protected EC2 deployment. The live web image reported healthy, and the deployment continuity audit matched both production tenants. [Release workflow](https://github.com/Maaz-Bin-Haider/Financee_Multitenant_Production/actions/runs/47663253712)
- Both tenants initially had checkout disabled and passed the Trial Balance and journal-guard checks. Only the eligible pilot tenant was then enabled. The other tenant remains disabled pending a confirmed bank destination and pilot reconciliation.
- At the post-activation check, the pilot had no real bank-paid sales recorded yet. Close the pilot after its first real split invoice is reconciled with the cash received and confirmed bank transfer. The deployed SHA is the first split-aware production rollback target.

## Commit sequence

Keep the implementation in small reviewable commits. Keep the feature disabled until the complete flow, tests, and production review are ready.

1. Add tenant storage, rollout registration, and disabled-by-default capability.
2. Add atomic sale posting, retry handling, journal rebuild support, and posting tests.
3. Add checkout, invoice display, PDF breakdown, and HTTP tests.
4. Add return allocations, correction guards, and lifecycle tests.
5. Add report reconciliation, tenant isolation, and release rehearsal coverage.
