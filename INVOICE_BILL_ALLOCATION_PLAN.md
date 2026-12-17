# Financee invoice and bill allocation plan

## Approved scope

Financee will let users apply a posted Receipt, Payment, or eligible Contra voucher to one or more credit sales invoices or purchase bills. Cash collections and payments keep their existing screens. Bank settlements keep using eligible Contra entries. Allocation is optional and is managed from a saved voucher.

**Accounting acceptance rule.** Applying, changing, or removing an allocation creates zero journal entries and changes zero posted accounting or stock records. Existing vouchers, sales, purchases, and returns continue to own their accounting and stock effects. The allocation records explain how much of each voucher settles each document.

The first release covers invoice and bill settlement. Bank statement import and reconciliation, new payment methods, changes to the chart of accounts, and automated historical allocation are outside this release.

## Per-company feature switch

Invoice and bill allocation is **off by default for every existing and newly provisioned company**. Each company has its own explicit opt-in. Financee operators can enable or disable it for one company or a selected list of companies. Several companies can use it at the same time while others stay off. Changing a company’s setting has no effect on any other company.

| Company state | What users can do |
| --- | --- |
| **Off, with no saved allocations** | Use Receipts, Payments, Contra, invoices, and bills through their existing workflows. Allocation actions and the new report stay hidden. |
| **On** | Users with the relevant permissions can view, create, correct, and unapply allocations. The switch enables the feature for the company. User permissions still control who may use each action. |
| **Off, with saved allocations** | Authorized users can still read prior allocations, document balances, and audit history. Manual creation, correction, and unapplication are paused. Existing allocations continue to count toward document balances and retain their edit, delete, and return safeguards. |
| **Re-enabled** | Authorized users resume allocation from the balances and history already saved. Financee recalculates available amounts from the current vouchers, invoices, and returns. |

Disabling the feature changes access and never deletes or reverses an allocation. If an ordinary return requires releasing an excess from an existing allocation while the switch is off, the system still performs the approved release and records it in the audit history. The original voucher and the existing return posting retain their normal accounting behavior.

## Phase 1 · Product design and baseline

### Confirm the user workflow

- Save a Receipt, Payment, or Contra through its existing workflow. From the saved voucher, select **Allocate** to open the list of eligible documents. The voucher stays available on account when the user skips allocation.
- Let the user apply a voucher in full, apply part of it, spread it across several documents, or leave an unapplied amount for later. Accept multiple vouchers against one document, including a mix of cash Receipts and bank Contra entries.
- On the voucher, show the original amount, the total applied, and the amount still available. On the invoice or bill, show the original total, verified linked returns, applied amount, and outstanding amount. Link both views to the saved records.
- Distinguish **Open**, **Partially settled**, **Settled**, and fully **Returned** documents. Show older documents with unresolved settlement or return history as **Unverified**, outside the amount presented as verified outstanding.

### Define eligibility

| Posted voucher | Eligible documents |
| --- | --- |
| Customer Receipt | Credit sales invoices for the same customer |
| Supplier Payment | Credit purchase bills for the same supplier |
| Customer to Bank Contra | Credit sales invoices for the customer on the outgoing side of the Contra entry |
| Bank to Supplier Contra | Credit purchase bills for the supplier on the incoming side of the Contra entry |

Evaluate company, party, posting direction, and trading purpose on the server. A finalized credit sale converted from a draft is eligible. Exclude unconfirmed drafts, already-settled walk-in sales including split and bank-only checkout, cash purchases, opening stock, standalone expenses, and other Contra entries.

### Capture the baseline

- Prepare disposable companies with representative receipts, payments, bank Contra entries, opening balances, credits and advances, closed periods, sales and purchase returns, draft conversions, and split sales with refunds.
- Capture the posted document and journal rows, Cash and Bank ledgers, party balances, Trial Balance, sales and profit figures, cost of goods sold, stock movements, serial states, and feature settings. Record how existing screens, reports, and PDFs behave.
- Define the pilot cutover. Begin with new credit documents and a reviewed list of older open documents. Keep opening balances in the party ledger. Allow manual allocation of verified historical vouchers without rewriting their posting dates or inferring which documents they paid.
- Include companies with different switch states in the baseline fixtures. Prepare a newly provisioned company, companies explicitly enabled for the pilot, and a company with saved allocations that can exercise the disabled state.

**Exit criteria.** The screen flow, voucher eligibility, sample cases, and cutover rules are documented. The baseline is reproducible for comparison after later phases.

### Local implementation baseline

- The comparison build is `b3de2d2`. The baseline runs on an isolated PostgreSQL 16 copy of the synthetic split-payment audit fixture, with two active companies, existing walk-in settlements and refunds, and no production connection.
- The screen flow starts from a saved voucher. Use **Allocate** for eligible vouchers, a linked read-only summary on each invoice or bill, and a separate outstanding report. Keep the original Save buttons and their posting paths.
- On first activation, capture the latest existing sales invoice and purchase bill IDs for that company. New documents beyond that point can qualify automatically. Earlier documents require explicit review before they appear as verified outstanding. Re-enabling retains the original cutover.
- Baseline checks use the standard PostgreSQL and Django suite. The before-and-after data comparison fingerprints existing business tables for the synthetic fixture, excluding schema maintenance timestamps. Focused tests additionally compare posted accounting and stock rows before and after allocation-only actions.

## Phase 2 · Tenant storage and allocation rules

- Add tenant-local allocation records referencing the posted voucher and the target document. Store positive applied amounts with exact decimal arithmetic. Use the actual posted settlement amount when determining voucher availability, including when older stored values have a different precision.
- Keep an immutable history of allocation creation, corrections, removals, and releases caused by returns. Record the actor, effective date, old and new amounts, reason, and source and target references so the history remains readable if a document is later deleted through an authorized workflow.
- Enforce same-company and same-party rules, eligible voucher and document types, and open-period allocation dates on the server. Corrections to allocations from earlier closed periods take effect in an open period and preserve the earlier history.
- Validate both limits in the same transaction. The total applied cannot exceed the voucher’s available amount or the invoice or bill’s outstanding amount. Lock the affected voucher and target documents in a consistent order, recalculate after locking, and make retries safe so duplicate submissions cannot consume the balance twice.
- Install the schema through the normal startup and tenant-provisioning paths. Use an additive, repeatable rollout and store an explicit default-off setting per tenant, following the existing [walk-in payment switch pattern](tenancy/management/commands/walk_in_payments.py). Missing settings mean off. Startup, upgrades, provisioning, and broad feature presets such as `--all-features` preserve the requirement for a separate allocation opt-in. Reapplying the schema preserves existing opt-ins.
- Provide a restricted operations command to list each requested company’s state and enable or disable one company or an explicit list. Validate the selected companies before applying changes, report the result per company, and audit the actor, time, reason, and previous and resulting states. Repeating the same request is safe. Each company’s setting change takes effect atomically.
- Resolve the switch from the active company on every allocation request. Enforce it in the server and database write paths, including stale forms, direct API requests, and retries. Serialize switch changes with manual allocation writes so requests arriving after disablement cannot create or change a link. Separate permissions for viewing from permissions to create, change, or remove allocations.

**Exit criteria.** Fresh and upgraded tenants receive the same schema and start off unless explicitly enabled before an upgrade. Operators can change one or several selected company states independently and see the result of each change. Tests pass for full, partial, multi-document and multi-voucher allocations, advances, overpayments, precision, invalid targets, permissions, concurrent submissions, and retry safety. Installing with the feature disabled leaves all baseline accounting and stock records identical.

**Local evidence.** The additive schema applied to four disposable schemas. Fingerprints of all pre-existing business tables in the comparison were identical. The two active fixture companies each passed 22 PostgreSQL checks covering cutoff, both bank Contra directions, receipts and payments, allocation limits, repeat submissions, disabling, corrections, closed periods, and unchanged journal and stock rows. The operations command reported both companies separately with the feature off. Browser, permission, and concurrency coverage continue in later phases.

## Phase 3 · Voucher screens, invoice details, and outstanding report

- Add **Allocate** to saved Receipts, Payments, and eligible Contra entries. Leave the existing Save action and voucher posting workflow intact. A failed allocation leaves the saved voucher available for correction or on-account use.
- In the Allocate panel, show one row per eligible document with its reference, date, original total, amount already applied, and amount due. Show the voucher’s available amount and the proposed total applied before confirmation. Allow users to review and adjust each amount.
- Add allocation history and related voucher links to invoices and bills, and related document links to saved vouchers. Allow authorized users to unapply or correct a link with a recorded reason. Show a clear refresh message when another user has changed an available amount.
- Use the company switch to control which actions appear. In a disabled company with saved allocations, show the existing details as read-only to authorized users. Since 2026-12-17 a saved allocation can still be removed there, with a reason, so that its receipt, payment or invoice can be deleted; nothing can be added or changed. A form opened before disablement should show that allocation has been disabled for the company if the user attempts to submit it.
- Add a separate **Outstanding Invoices & Bills** report. Distinguish verified document balances from historical items still under review. Explain differences between document totals and the existing party balance through unapplied vouchers, opening balances, and other account adjustments. Keep the current party-level and accounting reports as the baseline.

**Exit criteria.** Chrome verification covers the normal save flow, cash and bank voucher allocation, partial amounts, opening the related documents, correcting an allocation, and the outstanding report. Unauthorized users cannot change allocations through the UI or direct requests. Feature-off behavior matches the baseline.

**Local evidence.** Both active fixture tenants passed nine Django checks each. These cover permissions, failure of a multi-row save leaving no partial allocations, invoice and report links, stale forms, and read-only history after disablement. Chrome opened a saved Receipt from its original screen, applied a bank Contra to two invoices, displayed PKR 50,000 due on the partially settled invoice, and reopened the original invoice from its allocation details.

## Phase 4 · Protect financial edits, deletions, and returns

### Edits and deletions

- Preserve note and attachment changes under existing permissions. Permit financial edits that keep the active allocations valid. When a change would reduce a voucher below its applied amount, change a linked party, or delete a linked document, identify the affected allocations and require the user to unapply them first.
- Keep allocation protections in force for existing links even when new allocation entry is disabled. Test old and new application combinations involved in any rollback.

### Sales and purchase returns

- Capture the original invoice or bill for each new return line when the existing return code resolves the source. Handle returns that span several documents and serials that were returned and later sold again. Do not infer an ambiguous historical source solely from its serial number.
- Reduce the eligible document amount by its verified returns. If that would leave more applied than is needed, preview the excess to release from the affected vouchers and record that release as part of the return transaction. Release the newest affected allocations first, using a stable tie-breaker for simultaneous allocations. The released amount is available on its original voucher.
- Preserve the existing accounting, refund, and stock posting for the return. Releasing an allocation changes the application of an existing voucher. Where an existing return can be edited or reversed, recalculate the document balance and leave previously released money available for manual reallocation.
- Exercise the existing split refund and draft conversion paths. Already-settled walk-in invoices remain outside allocation. Confirmed draft returns follow their existing workflow and affect allocation only when linked to an eligible credit invoice.

**Exit criteria.** Valid edits and returns still post with their expected journals and stock movements. Any release or allocation guard is applied atomically with the related operation. A failed or concurrent mutation cannot leave an invoice overapplied, a voucher overused, or its accounting out of sync with stock.

**Local evidence.** Both active fixture companies passed 38 PostgreSQL checks and 12 Django checks each, including receipt and invoice edit protections, newest-first releases, purchase-return edits, read-only release previews and concurrent allocation to the same invoice. Chrome confirmed that a user can cancel an allocation release preview, reopen it, and confirm the actual return. The original Contra then showed PKR 60,000 available and displayed the release in its history. Historical returns can be recorded only as part of explicit pre-cutover review. The reviewer records supporting return references in the reason.

## Phase 5 · Verify locally, in CI, and on isolated staging

| Test area | Required coverage |
| --- | --- |
| Amounts and eligibility | Exact and partial settlement, multiple invoices or bills on one voucher, multiple vouchers on one document, both eligible Contra directions, advances, overpayments, historical precision, invalid parties and types, and cross-company access |
| Dates and data integrity | Closed periods, allocation of a verified older voucher in an open period, duplicate submissions, simultaneous allocation of the remaining balance, and a return posted during allocation |
| Corrections and lifecycle | Unapply and reapply, safe edits, blocked deletes and invalid changes, full and partial returns, returns spanning documents, reopened stock and resale of the same serial, and ambiguous historical returns |
| Real screens and permissions | Save a voucher without allocating, allocate from a saved voucher, cancel without changes, reopen both records, review outstanding totals, verify denied actions, and confirm current screens and PDFs still work |
| Feature switch and tenant isolation | Verify default-off for existing and new companies, including `--all-features` provisioning. Enable two selected tenants while another stays off. Disable only one of the enabled tenants and verify the other remains enabled. Check invalid targets, repeat requests, unauthorized switch changes, stale forms, direct writes against a disabled tenant, concurrent disable and save, audit entries, and persistent settings after restart and upgrade. In the disabled tenant, verify read-only history, return-triggered releases and safeguards, then re-enable and confirm balances resume from the retained links |
| Accounting and stock | Compare journal entries and lines, Cash and Bank ledgers, party balances, Trial Balance, profit, cost of goods sold, stock movements, and serial states before and after allocation-only actions. Reconcile each expected change when a real sale, purchase, payment, or return is posted |
| Upgrade and recovery | Upgrade a populated synthetic company database, restart and reapply the schema, provision a fresh company, rehearse disabling allocations on a company with saved links, and restore an encrypted backup. Verify that a rollback image preserves existing links and their integrity or use the tested allocation-aware rollback build |

Run the focused tests and the [full regression suite](tests/suite/run_all.py) with allocation off and on. Use synthetic data for transaction testing. The exact release commit must pass the [CI workflow](.github/workflows/ci.yml), including tenant isolation, ARM64, migration, recovery, and exact-image staging. Record the tested commit, results, and before-and-after evidence in the release notes.

### Manual acceptance cases

1. **Cash allocation.** Record a cash Receipt, apply it partly to an invoice, and verify the voucher and invoice totals in both screens. Compare accounting before and after the allocation step.
2. **Bank Contra allocation.** Apply a PKR 100,000 customer-to-Meezan Contra to Invoice A for PKR 60,000 and Invoice B for PKR 40,000. Invoice B originally totals PKR 90,000 and should show PKR 50,000 due. The bank ledger should show the original transfer exactly once. Repeat the direction test with a bank-to-supplier Contra and two purchase bills.
3. **Return against a settled invoice.** Against a fully settled PKR 100,000 credit invoice, post a verified PKR 20,000 return. Confirm PKR 80,000 stays applied and PKR 20,000 becomes available on its original voucher. Compare the accounting and stock movement with the normal return flow.

**Exit criteria.** The full suite, browser acceptance cases, and CI are green. Allocation-only actions leave all accounting and stock comparisons identical. The isolated upgrade and rollback results are documented, and the user has manually verified the cash, bank Contra, and return workflows on sample data.

### Verification completed locally

- All 30 modules in the complete Financee suite passed. Focused checks covered 39 PostgreSQL cases and 13 Django cases per active fixture company. The tenant-switch test provisioned a fresh company with `--all-features`, confirmed that allocation started off, exercised independent switches across three companies, and verified that reinstalling the schema retained explicit opt-ins.
- Chrome verified opening a saved Receipt, allocating a bank Contra across two invoices, viewing the remaining due amount, and reopening the original invoice. It also verified cancelling and confirming the return preview and finding the released amount in the original Contra’s audit history.
- The ARM64 production-container build passed isolated staging checks. All 110 existing table fingerprints matched before upgrade, after startup, and after restart. Both upgraded companies started with allocation off. An encrypted backup of the upgraded fixture restored with matching fingerprints. The previous split-aware build started on the restored copy, the database protected an allocated sale from a return that lacked allocation tracking, and both companies passed the earlier split-payment regression tests.
- The outstanding report defaults to verified documents with a balance due. Separate filters expose unverified legacy documents and other statuses. The voucher panel also supports searching by exact invoice or bill number.

### Local operator commands

Use the commands on a disposable or explicitly authorized environment. Repeat `--company-id` to select several companies. The command reports the result for each company and records switch changes with the operator and reason.

The company page of the admin panel has the same switch, under "Features — Invoice allocation, linked expenses, stock locations"; it records the admin's user name and the reason entered there.

```sh
python manage.py invoice_allocations status --company-id 1 --company-id 2
python manage.py invoice_allocations enable --company-id 1 --actor 'operator name' --reason 'pilot approval'
python manage.py invoice_allocations disable --company-id 1 --company-id 2 --actor 'operator name' --reason 'pause pilot'
```

Operators can review a verified historical document using `review`, `--document-kind sale` or `--document-kind purchase`, and `--document-id`. Supply the supporting return references in `--reason` and their verified pre-tracking total in `--historical-returns` where applicable.

The manual review uses the local build and synthetic data. Remote CI and the production release follow the user’s manual approval.

## Phase 6 · Production approval, pilot, and recovery

1. Review the test evidence and exact tested commit. Obtain production approval before pushing the release to production. Use the protected deployment workflow and verify that a current backup and the tested rollback option are available.
2. Deploy with the feature disabled for existing companies and the default still off for new companies. Check the running commit and service health, verify switch states by company, and verify accounting and stock continuity through read-only production checks.
3. Enable allocations for one agreed pilot company. Use the reviewed cutover list, leaving ambiguous historical records for review. Check the first live cash and Contra allocations and reconcile the document report with the pilot company’s party ledgers. After verification, expand to explicitly selected companies and confirm each resulting switch state.
4. If an issue appears, disable manual allocation changes for the affected companies while retaining existing links, read access, and protections. Verify that other companies retain their settings. Use the tested rollback procedure if needed, and verify the existing accounting and stock state again before re-enabling.

**Exit criteria.** The reviewed build is healthy in production, existing company reports and balances reconcile, and the pilot company confirms that document-level balances and the original voucher totals agree. Expand only after pilot verification.
