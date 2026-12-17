# Financee landed cost plan: attach expenses to purchase invoices and serials

Created 2026-12-13 and revised the same day with shipping on the purchase bill, the owner's five decisions and a review of returns and edits. Baseline: `main` at `d1aaaa3`. Status: the owner approved the start on 2026-12-13. Work is on the local branch `feature/landed-cost`, built phase by phase in local commits, and nothing is pushed until the owner says so. Phase 1 is complete.

## The request

A company buys phones, then pays shipping for the lot, or pays a repair for one or two pieces. Today that expense reaches the books correctly but is not tied to any stock, so the Serial Ledger and stock reports show only the purchase price.

The owner wants two ways to tie an expense to stock, and wants reports to show three figures for a piece: its purchase cost, the expenses on it, and its final cost.

| Option | When it is used |
| --- | --- |
| **A. Attach a paid expense** | The expense is paid later or concerns only some pieces. The user records the expense payment as today, then attaches it to a purchase bill or to particular serials. |
| **B. Shipping on the purchase bill** | The shipping per piece is known when the bill is entered. The user types it on the item line; the system applies it to every serial on the line and posts the total to the default shipping expense account. |

Existing behavior and production data must stay safe, and the complete system must be tested before anything reaches production.

## How it works today

These points were read from the code on the baseline commit.

- **An expense is a voucher to an Expense party.** A cash expense is a Payment; a bank-paid expense is a Contra from the bank party to the Expense party. Each Expense party has its own expense account, and the voucher's trigger debits it (`trg_payment_journal`, `trg_contra_journal`). `make_payment` always credits Cash.
- **Bank accounts are parties marked as bank.** Split payments on sales already list them (`walk_in_payment_banks`). Paying an expense from one is a Contra from that party; paying from Cash is a Payment.
- **An ordinary vendor cannot be the paying side of a Contra.** A Contra credits the paying party's receivable account, and a party of type Vendor has none, so the posting is refused. No existing voucher can record "the vendor paid this expense and we owe them".
- **A party's balance is the sum of every journal line tagged with it.** The party ledgers and the Trial Balance read it that way, so a new journal line that credits a party is picked up everywhere without changing a report.
- **One column holds every piece's cost:** `purchaseitems.unit_price`. Cost of goods sold, profit reports, the dashboard and stock valuation all read it. Nothing links an expense to a purchase or a serial.
- **Cost is visible today on:** Stock Worth, Serial Ledger and its purchase-only and sold-flag variants, Item History, the purchase screen, the Detailed Ledger's purchase detail, the profit reports, and the "selling below cost" warning on the Sale and Confirm Draft screens. Stock Serial Wise and Stock Report show no cost.
- **Purchase edits keep the serial's row.** `update_purchase_invoice` recreates every purchase line, keeps `purchaseunits.unit_id` for serials that stay, and deletes serials that are removed. A link must therefore point at the bill or the unit, never at a purchase line.
- **Returns never delete a serial row.** Purchase returns and sale returns, and editing or deleting them, only switch the serial's in-stock flag. Serial rows are deleted in three places only: a purchase edit that removes a serial, a purchase delete, and an opening stock delete. An existing serial cannot be purchased again, so a serial stays on one bill.
- **A purchase edit refuses to remove a sold, returned or reserved serial,** but lets it move to another line of the same bill. A purchase return credits the vendor at the purchase price only.
- **Payment and Contra edits change the row in place,** so a voucher keeps its id. Their triggers rebuild the journal entry, so a link must point at the voucher, never at its journal.
- **The purchase save runs in one transaction.** The view calls `create_purchase` or `update_purchase_invoice`, which read only the item name, quantity, unit price and serials from each line. A further step can run in the same transaction without changing either function.
- **The payment screen forgets the voucher after saving.** It redirects to a blank form and never learns the party type, so an attach step has to reopen the saved voucher.

## Proposed design

### Accounting rule

- **A link never posts.** Attaching, changing or removing a link creates zero journal entries and changes zero posted accounting or stock rows. The links are a reporting layer that explains which stock an expense was spent on.
- **Shipping on a bill posts one voucher, chosen by who pays.** Paid from Cash or a bank account, it is the same Payment or Contra a user would enter by hand, created through the existing functions. Owed to a party, it is a new shipping charge with its own balanced journal entry: shipping expense against that party's account. The system then links the voucher to the bill's serials.
- **The purchase itself does not change.** The bill total, the purchase journal, the Inventory account and cost of goods sold are the same with or without shipping. What is owed to the vendor changes only when the user charges the shipping to that vendor.

This follows the owner's statement that posting expenses to the expense account is correct for profit.

### Acceptance example A: attach a paid expense

Purchase bill 101 holds 10 phones at PKR 100,000 each. The company pays PKR 5,000 cash to the Expense party SHIPPING and attaches it to bill 101. Later it pays PKR 3,000 to REPAIR and attaches it to one serial.

| Figure for the repaired serial | PKR |
| --- | ---: |
| Purchase cost | 100,000.00 |
| Shipping (share of bill 101, 1 of 10) | 500.00 |
| Repair (attached to this serial) | 3,000.00 |
| **Final cost** | **103,500.00** |

The other nine serials show a final cost of PKR 100,500.00. The journal holds only what the two payments posted themselves. Inventory stays at PKR 1,000,000. If the repaired phone sells for PKR 110,000, cost of goods sold is still 100,000 and Sale-wise Profit still shows 10,000; the Serial Ledger additionally shows a margin after linked expenses of 6,500.

### Acceptance example B: shipping on the purchase bill

A bill has one line: iPhone 18 Pro, unit price 1,000, shipping per piece 100, five serials.

| Result after saving | Amount |
| --- | ---: |
| Bill total, owed to the vendor | 5,000.00 |
| Shipping posted to the default shipping account | 500.00 |
| Taken from the account chosen in "Paid from" | 500.00 |
| Purchase cost of each serial | 1,000.00 |
| Shipping on each serial | 100.00 |
| **Final cost of each serial** | **1,100.00** |

The user leaves "Paid from" on the company's default, a bank account in this example, and the screen says that 500.00 will be taken from that account. The books hold the unchanged purchase journal (Inventory 5,000 against the vendor) and one voucher (Shipping expense 500 against the bank account), dated the bill date and described as shipping on that bill. Editing the bill keeps the two in step: removing one serial makes the voucher 400, changing the rate to 120 then makes it 480, and deleting the bill deletes the voucher.

If the user instead picks the vendor on the bill, the screen says that 500.00 will be added to what the company owes that vendor. The vendor's ledger then shows the bill for 5,000 and a separate shipping line for 500, a balance of 5,500. Paying the vendor later is an ordinary payment and posts no second expense.

### Rules for both options

- **Eligible vouchers:** a posted Payment to an Expense party, and a posted Contra whose receiving party is an Expense party. Vendor payments stay with invoice allocations; the two features never share a voucher.
- **Limit:** the total attached from a voucher cannot exceed the amount it actually posted to the expense account.
- **Old data:** nothing is inferred or backfilled. Any existing expense voucher can be attached by hand after the feature is switched on.
- **Cost visibility:** final cost appears only where purchase cost already appears, under the same permissions. Reports that hide cost today keep hiding it.
- **Returns and sales:** selling, returning or purchase-returning a serial never changes its expenses and never changes a voucher. The system cannot know whether a carrier or vendor gives the money back, so any reduction is a deliberate step by the user.

### Rules for option A

- **Targets:** a purchase bill (including an opening stock load) or individual serials. One voucher can be spread over several bills and serials, attached in part, or left unattached. Several vouchers can sit on one serial.
- **Sharing a bill-level expense:** the share of each serial is worked out when a report is read, across every serial currently on the bill, sold and returned ones included. The default is an equal share per piece; the user can choose a share by purchase value instead. Shares are rounded to paisa and always add up exactly to the attached amount (PKR 1,000 over 3 serials gives 333.34, 333.33, 333.33). For a bill of one 200,000 phone and two 50,000 phones, PKR 6,000 gives 2,000 each when shared equally, and 4,000, 1,000 and 1,000 when shared by purchase value.
- **Correcting a bill:** replacing a mistyped serial keeps the bill-level expense and the corrected serial takes the share. A serial with an expense attached by hand cannot be removed from the bill until that link is removed.
- **Permissions:** attaching needs the existing update permission for the voucher type plus `view_purchase`, and is refused for the view-only group. No new permission is added.

### Rules for option B

- **The field:** an optional "Shipping per piece" amount on each item line, zero or more with at most two decimals. Blank means no shipping. The line shows its shipping total, and the bill shows a shipping total separate from the bill total.
- **Where it posts:** to one default shipping account per company, which is an Expense party chosen when the option is enabled. The form names the account before saving. A bill keeps the account its shipping was first posted to, even if the default changes later.
- **Who pays:** a "Paid from" choice on the bill. It starts on the company's default and offers Cash, the company's bank accounts, the vendor on the bill, and any other party through the usual party search. Expense parties and the Cash Purchase party are not offered.

| Choice | What is posted on the bill date | Effect |
| --- | --- | --- |
| Cash | A Payment to the shipping account, as on the Payment screen | Cash goes down |
| A bank account | A Contra from the bank to the shipping account, as on the Contra screen | The bank balance goes down |
| The vendor or any other party | A shipping charge: shipping expense against that party's account | The company owes that party more, and pays it later with an ordinary payment |

- **Telling the user:** a notice beside the shipping total always names the amount and the account, for example "Shipping 500.00 will be taken from Meezan Bank", or for a party "Shipping 500.00 will be added to what you owe Ali Traders". It updates as the rates, serials or account change. Saving a bill whose shipping amount or account is new or changed asks for one confirmation with the same sentence, and the success message repeats it with the voucher number.
- **One voucher per bill:** the bill owns its shipping voucher. Every rupee of it is linked, one link per serial at that line's rate, so there is no rounding.
- **Saved together:** the bill and its shipping are saved in one database transaction. If the shipping cannot post, the bill is not saved, and an amount is never dropped silently.
- **Edits follow the bill:** saving the bill again resets the voucher's amount and date and the per-serial links to match the bill. Choosing a different account replaces the voucher in the same transaction. Where the vendor is charged, changing the vendor on the bill moves the charge to the new vendor and asks for the confirmation again. The voucher cannot be changed or deleted from the Payment or Contra screen; the message points to the bill.
- **Kept apart from option A:** expenses attached by hand to the same bill or serials are untouched by a bill save.
- **Permissions:** entering or changing shipping needs the purchase permission for the action plus the existing permission to create the voucher it posts: a payment for Cash, a contra entry for a bank account. Charging a party needs only the purchase permission, because it creates a payable in the same way the bill does. Without the permission the shipping is read-only.
- **With invoice allocations:** shipping owed to a vendor is a separate line on the vendor's ledger and is not part of the bill's amount. A later payment can be allocated to the bill up to the bill total; the part that pays the shipping stays unallocated on the payment. The vendor's balance is correct either way.
- **Not covered:** opening stock loads have no shipping field; an expense can be attached to them by hand.

### Per-company switches

Both options are off for every existing and new company. Two tenant-local settings turn them on per company through a management command, following the walk-in payment and invoice allocation pattern. Option B needs option A on, a default shipping account and a default "Paid from" choice. A missing settings row means off, and the install seeds no row, so a first deployment leaves every new table empty.

| Company state | Behavior |
| --- | --- |
| Both off, no links | Every screen, report, request and response is identical to today. |
| Attach on | Authorized users can attach, change and remove links. Cost reports show the three figures. |
| Attach and bill shipping on | The purchase screen also shows the shipping field and posts shipping with the bill. |
| Switched off, links exist | Links and breakdowns stay readable. Attaching and changing shipping are paused, and the safeguards stay in force. A bill that has shipping can still be opened, and edited where its shipping voucher would not be left behind: a price change saves, while removing a serial, or changing its date (or its vendor, where the vendor is charged) is refused with a message that says to switch the option on. Since 2026-12-17 the bill can be deleted with its shipping, and an attached expense can be removed with a reason, while the option is off. |

### Storage

One new registered tenant patch, `tenancy/sql/add_landed_cost.sql`, applied at provisioning and at container start like `add_invoice_allocations.sql`. It adds only new objects:

- `landed_cost_settings` (both switches, the default shipping account, the default "Paid from" choice) and its append-only change history.
- `landed_cost_links`: voucher kind and id, target (purchase bill or unit), amount, sharing method, source (attached by hand or entered on a bill), actor.
- `landed_cost_charges`: a bill's shipping owed to a party, with its own reference number and journal entry, written by a new trigger in the way the payment and contra triggers write theirs.
- `landed_cost_bill_shipping`: one row per bill that has shipping, naming the account it posts to, who pays, and the one voucher that carries it.
- `landed_cost_link_history`: append-only record of every create, change and removal with actor, reason, old and new amount, and the serial or bill reference as text.
- `landed_cost_requests`: request keys so a repeated submission cannot attach twice.
- Read views and functions for eligible vouchers, per-serial shares and breakdowns, and a bill's saved shipping.
- Write functions that validate and lock the voucher and target in a fixed order: one for attaching by hand, and one each to save and to release a bill's shipping.

Tenant schema version stays 6. There is no public migration, no change to `build_multitenant_db.sql`, and no write to any company row.

### Safeguards on existing records

New triggers on `payments`, `contra_entries`, `purchaseinvoices` and `purchaseunits` refuse an action that would orphan a link:

- deleting a linked voucher, lowering its amount below what is attached, or changing its expense party;
- changing a bill's shipping voucher from anywhere but the bill;
- committing a change that leaves a bill's shipping voucher out of step with the bill. This is checked when the transaction commits: the voucher must have posted exactly what the bill's serials carry, to the bill's shipping account, on the bill's date, and a charge to the vendor must be a charge to the bill's vendor;
- deleting a purchase bill that has attached expenses;
- deleting a serial that has an expense attached to it.

The purchase screen releases a bill's own shipping inside the save transaction before it removes a serial or deletes the bill, so those edits work normally. Expenses attached by hand still have to be removed by hand first. A page that was loaded before the option was switched on sends no shipping at all; it can still save a bill that has none, and is asked to reload before it can rewrite a bill that has shipping. A party that a company's settings name as a default, or that is owed a shipping charge, cannot be deleted.

The triggers raise the curated error code the Payment, Contra and Purchase screens already display. After a rollback, an image that already carries invoice allocations shows the same message, and an older image still refuses the action with its generic error. On a rolled-back image a bill with shipping can be opened and edited, but removing a serial that carries an expense, or deleting such a bill, is refused until the new build is restored. Shipping charges keep their journal entries and show in the ledgers as ordinary journal lines. Nothing drifts in the meantime.

### Returns and edits

Each row was checked against the current posting functions. "Nothing changes" means no link, voucher or journal entry is touched.

| Event | Expense attached by hand | Shipping entered on the bill |
| --- | --- | --- |
| Purchase return of a serial, and editing or deleting that return | Nothing changes. The serial keeps its expenses, and reports show them as sitting on returned stock. | Nothing changes. The vendor is credited the purchase price only, as today. |
| Sale, sale edit, sale delete | Nothing changes. | Nothing changes. |
| Sale return, then resale | The serial comes back into stock with its expenses and final cost. Expenses count once: the margin after linked expenses shows on the sale in force. | Same. |
| Bill edited, all serials kept (price, item, date, vendor) | Links stay. Shares by purchase value follow the new prices. | The voucher's date follows the bill. Where the vendor is charged, a vendor change moves the charge to the new vendor and asks for confirmation. |
| Serials added to a bill | A bill-level expense is shared again over all serials. | New serials take their line's rate and the voucher grows. |
| Serial removed from a bill | Allowed when nothing is attached to that serial directly; a bill-level expense is shared again. Refused when something is, until that link is removed. | The serial's shipping is released and the voucher shrinks. |
| Serial corrected for a typo | The system has no rename: this is a removal and an addition, as above. | The corrected serial takes the line's rate. |
| Only the shipping or "Paid from" changed | Not applicable. | Only the shipping step runs. The bill's lines and journals are not rewritten. |
| Purchase bill deleted | Refused until its attached expenses are removed. | The shipping voucher is deleted with the bill in one transaction. |
| Opening stock load deleted | Refused until its attached expenses are removed. | Not applicable. |
| Payment or Contra edited | Date and description can change, and the amount can rise or fall down to the attached total. Going below it, or changing the expense party, is refused. | Refused on those screens. The change is made on the bill. |
| Payment or Contra deleted | Refused until its links are removed. | Refused. Clearing the shipping on the bill removes it. |
| Draft reservation and conversion | Nothing changes. | Nothing changes. |
| Month close | No effect, because links never post. | Editing a bill's shipping changes that month's expense, exactly as editing a payment does today. |

**When money does come back.** If shipping on a returned piece is refunded or no longer owed, the user moves that serial to its own line on the bill and clears its shipping. The voucher shrinks by that amount, and with it the cash paid or the amount owed. For an expense attached by hand, the user reduces the link and then the payment.

**Saving twice is safe.** A bill save sets the shipping to match the bill, so saving the same bill again changes nothing.

### What does not change

- No existing table is altered. No existing database function, view or trigger body is replaced.
- `create_purchase`, `update_purchase_invoice`, `create_sale`, the return functions, the journal builders and every existing report function keep their current definitions.
- The purchase save view gains one gated step. With bill shipping off it runs exactly today's statements.
- One posting is new: shipping owed to a party. It writes a balanced journal entry from a new table and trigger, as owner equity entries already do, and runs only when a user picks a party in "Paid from". Cash and bank choices use the existing vouchers.
- Profit reports, the dashboard, the daily report email and month close keep their current definitions. Shipping entered on a bill reaches them as an ordinary expense, exactly as a hand-entered payment does.

## Owner decisions

| # | Decision | Recommendation or outcome |
| --- | --- | --- |
| 1 | Keep expenses in the books as today and show final cost as a reporting figure, or move them into stock value | **Decided by the owner, 2026-12-13: reporting figure.** Expenses keep posting to the expense account, and stock value in the books stays at purchase price. |
| 2 | How a bill-level expense attached by hand is shared | **Decided by the owner, 2026-12-13: equal per piece by default**, with share by purchase value as an option per attachment. |
| 3 | Should the "selling below cost" warning compare against final cost in companies that have the feature on | **Decided by the owner, 2026-12-13: yes.** Built as a separate small commit. It changes only the warning, never the posting. |
| 4 | Should Sale-wise Profit and the other profit reports gain a "profit after linked expenses" column | **Decided by the owner, 2026-12-13: not in the first release.** Company profit already deducts these expenses, so a second deduction per sale invites double counting. |
| 5 | Shipping entered on a bill: who pays it | **Decided by the owner, 2026-12-13.** The bill has a "Paid from" choice: Cash, a bank account, the vendor on the bill or any other party. The company sets its own default. The screen always states which account the shipping is taken from or charged to. |

The choice in "Paid from" must match what really happened. Shipping that is still owed is charged to the party owed, never to Cash or a bank account: otherwise that ledger shows money leaving too early, and recording the real payment later would count the expense twice.

## Phase 1 · Design and baseline

1. Confirm with the owner that the five decisions recorded above still stand.
2. Build a disposable PostgreSQL 16 fixture with two active companies and one fresh company. Include cash and bank-paid expenses, a bank account, vendors of type Vendor and of type Both, credit and cash purchases, opening stock, sold, returned, resold and purchase-returned serials, draft reservations, split sales, invoice allocations and a closed month.
3. Capture the baseline: row fingerprints of every business table, the definition of every existing function, view and trigger, the JSON of every report endpoint, and the purchase page's HTML, request payload and responses for each company.
4. Run the complete suite on the baseline commit and keep the result.

**Exit criteria.** The decisions are recorded and the baseline can be reproduced for comparison after each later phase.

### Local implementation baseline (2026-12-13)

- **Baseline commit:** `f4d4bba`. It is `main` at `d1aaaa3` plus this plan, the continuity tool and two fixes to test tooling. It changes no application code and no tenant SQL.
- **Environment:** an isolated review stack built from a clean checkout of that commit, with PostgreSQL 16 on 127.0.0.1: `python3 deploy/review_stack.py start --project financee_review_regression_landed --port 8190`.
- **Suite on the baseline:** `python3 deploy/review_stack.py test --project financee_review_regression_landed` passed all 30 modules.
- **Fixture:** the data the suite leaves behind, plus `python tests/landed_cost_baseline.py seed`. The two active review companies each hold 4 opening stock loads, about 47 purchase bills and 188 serials, sold, sale-returned, resold and purchase-returned serials, cash and bank-paid expenses, bank accounts, vendors of type Vendor and Both, a cash purchase, draft reservations, split sales, invoice allocations and a closed month. The suspended review company, a company without members and a fresh company on the default feature plan are captured as well.
- **Capture:** `python tests/landed_cost_baseline.py capture` records, for each of the five company schemas, a row fingerprint of all 44 tables, about 1,030 definitions (functions, views, triggers, indexes, constraints and columns), the rows of every view, the serial ledgers of every serial and up to 460 report, purchase, payment and contra responses. Two captures taken one after the other compare with zero differences, and a deliberately altered copy is reported.
- **Kept outside the repository:** the capture, a `pg_dump` of the fixture database and the suite log, in the session's working folder and in the Docker volume `financee_lc_baseline`.

**How each later phase is checked.** Restore the dump, start the new build so that its startup applies the tenant SQL, capture again and compare. The comparison must report nothing except new `landed_cost` objects, and every new table must be empty. Then the complete suite runs on the new build.

**Found while building the baseline.**

- The review stack could no longer be seeded since walk-in payments were added, because the seed left the company schema before its commit-time checks ran. Fixed in the seed; logged in `FIXED_ISSUES.md`.
- The invoice allocation HTTP suite crashed on the review stack's suspended company. It now lifts the suspension for its own run, as the Spotlight and report email suites do.
- `update_purchase_invoice` writes a placeholder line with item number 1, so editing a purchase fails in a company that has no item numbered 1. This is an existing defect, it is not changed here, and it needs its own fix.

## Phase 2 · Tenant storage, rules, safeguards and switches

1. Write `add_landed_cost.sql` with the tables, the attach function, the read functions and the safeguards. Register it in `rollout_files` and `bootstrap_paths`, and add its apply step to `deploy/entrypoint.sh` after the invoice allocation step.
2. Add the `landed_cost` management command: `status`, `enable` and `disable` for each switch and for one or several companies, and setting the default shipping account and the default "Paid from" choice. Actor and reason are recorded.
3. Add `tests/suite/test_landed_cost.py` and `tests/suite/test_landed_cost_switch.py` to the suite runner.
4. Re-pin the tenant SQL count and hash and the entrypoint order in `tests/phase2_serial_runtime_removal_contracts.py`, the table set in `tests/phase24_serial_matrix.py`, and extend `tests/phase30_additive_upgrade.py` to prove the tables are absent before the upgrade and empty after it.

**Exit criteria.** Fresh and upgraded tenants hold the same objects and start with both switches off. Installing the patch twice changes nothing. Every pre-existing function, view and trigger definition matches the Phase 1 capture. With the switches off, every table fingerprint matches the baseline.

## Phase 3 · Attach screen on Payment and Contra

1. Add a `landed_cost` app with a voucher workspace at `/landed-cost/<kind>/<id>/`. It shows the voucher's amount, attached total and remaining amount, and the current links with their history.
2. Let the user pick a purchase bill by number, vendor and date, or by scanning any serial on it, then choose the amount and sharing method and preview each serial's share before saving. Let the user scan or paste serials for a direct attachment, with one amount split equally or an amount per serial.
3. Show an **Attach to stock** button on a saved Payment or Contra to an Expense party. After saving such a voucher in an enabled company, reopen it and offer the attach step; skipping leaves the voucher unattached.
4. Changing or removing a link requires a reason. A form opened before another user changed the voucher shows a refresh message instead of saving.
5. Add the interface text to all four language catalogues, translated locally. Use the `Alerts` helper and semantic theme tokens.
6. Add `tests/suite/test_landed_cost_http.py` and a Node test for the share preview. Re-pin the UI file count and hash.

**Exit criteria.** In Chrome, a user saves a cash expense and a bank-paid expense, attaches one to a bill and one to two serials, changes an amount and removes a link. Users without permission, the view-only group and a disabled company are refused through the screen and through direct requests. With the switches off, the Payment and Contra pages match the baseline.

## Phase 4 · Show the cost breakdown

1. **Serial Ledger** and its purchase-only and sold-flag variants: add one row per expense with its name, voucher reference, source and amount, and a summary of purchase cost, each expense, final cost and, for a sold piece, the margin after linked expenses. Expenses count once per serial: the margin shows for the sale currently in force, and a returned sale shows none.
2. **Stock Worth:** add linked expenses and final cost per serial, with a running total. Label the total as a management figure, because the Inventory account stays at purchase cost.
3. **Purchase screen:** add a read-only panel listing the bill's expenses and each serial's final cost, with a link to the vouchers.
4. **Expense party ledger:** show on each payment row what it was attached to.
5. **Linked Expenses report**, one of the stock reports, chosen in that page's side panel: every expense voucher in a date range with its attached and unattached amounts, source and targets, filterable by expense party, status, bill and serial, with PDF and CSV. It shows how much of each expense sits on stock in hand, on sold stock, and on stock returned to the vendor.
6. Switch the "selling below cost" warning on the Sale and Confirm Draft screens to final cost for enabled companies, in its own commit.

Each report reads the breakdown from a new function, and only when the company has the feature on or holds links. The existing report functions stay untouched, and the new figures inherit the existing PDF, CSV and feature-switch behavior.

**Exit criteria.** Acceptance example A shows the exact figures on every listed screen, PDF and CSV, in light and dark themes and in a right-to-left language. For a company with the switches off, every report response matches the baseline byte for byte.

## Phase 5 · Shipping on the purchase bill

1. Add the save, release and read functions for a bill's shipping to `add_landed_cost.sql`. Add the shipping charge table and its journal trigger. The save function creates, updates, replaces or deletes the bill's voucher, through the existing payment and contra functions for Cash and bank accounts and through the shipping charge for a party, and sets one link per serial.
2. Extend the purchase save view inside its existing transaction: release before `update_purchase_invoice` and `delete_purchase`, save after `create_purchase` and `update_purchase_invoice`. Put the delete path, which runs without a transaction today, into one. Include shipping in the view's "nothing changed" comparison; as it stands, a shipping-only change sent together with an attachment would be saved as attachments only and the shipping dropped. When only the shipping or "Paid from" changed, run the shipping step alone and leave the bill's lines and journals unwritten. Refuse a shipping amount when the option is off, when no default account is set, or when the chosen account is an expense party, the Cash Purchase party, or a bank account that cannot be the paying side of a Contra. Re-pin the view's source hash in the same commit.
3. Add the "Shipping per piece" field to the item line, the line and bill shipping totals, and the "Paid from" choice: Cash, the same list of bank accounts as split payments, the vendor on the bill, and the usual party search.
4. Add the notice naming the amount, the account it is taken from or charged to, and the account it posts to, and the confirmation on saving new or changed shipping. Both go through the `Alerts` helper and the language catalogues.
5. A reopened bill shows each line's saved rate, its "Paid from" choice and a link to its voucher. The printed bill shows shipping on a separate labelled line below the vendor total.
6. Show on the Payment and Contra screens which bill a shipping voucher belongs to.
7. Add `tests/suite/test_landed_cost_purchase_shipping.py` covering the database functions and the purchase requests, and a Node test for the line totals and the notice text. Re-pin the UI and SQL hashes.

**Exit criteria.** Acceptance example B shows the exact figures on the bill, the voucher, the ledger of the account chosen in "Paid from", the shipping account's ledger and the reports from Phase 4, once paid from a bank account, once from Cash and once charged to the vendor. Charged to the vendor, the vendor's balance is the bill total plus the shipping, every journal entry balances, and a later payment to the vendor posts no second expense. The notice and the confirmation name the right amount and account every time. The purchase journal is identical with and without shipping, and so is the vendor balance unless the shipping is charged to that vendor. A shipping post that fails leaves no bill behind. With the option off, the purchase page HTML, request payload and responses match the baseline.

## Phase 6 · Edits, deletions and returns

1. Exercise every row of the "Returns and edits" table, on every path that can touch a linked record: payment and contra edit and delete, purchase edit that keeps, adds, replaces or removes serials, purchase delete, opening stock delete, purchase return, sale, sale return, resale, draft reservation and conversion.
2. For a bill with shipping, also exercise: changing or clearing a rate, changing the bill date or vendor, adding a second line with a different rate, editing after some serials are sold or returned, purchase-returning a piece and then moving it to its own line to clear its shipping, a shipping-only change with and without an attachment, saving the same bill twice, deleting the bill, switching "Paid from" between Cash, a bank account and a party, changing the vendor on a bill whose shipping is charged to the vendor, paying a party what is owed for shipping, changing the default shipping account or the default "Paid from" choice between two saves, and trying to edit the shipping voucher from the Payment or Contra screen.
3. Confirm that each refused action shows a clear message naming the voucher, bill or serial. Give the opening stock delete screen the specific message; it currently reports every database refusal as stock already consumed.
4. Confirm that each allowed action posts the same journal and stock movement as the baseline, apart from the shipping voucher itself.

**Exit criteria.** No path leaves a link pointing at a missing voucher, bill or serial. No voucher has more attached than it posted, and every bill's shipping voucher equals the shipping on its bill. A refused action changes nothing. Two users attaching the last remaining amount at the same moment result in exactly one success.

## Phase 7 · Complete system test: local, CI and isolated staging

No production deployment is requested until every item in this phase has passed on the exact release commit.

| Test area | Required coverage |
| --- | --- |
| Amounts and eligibility | Whole and partial attachment, one voucher over several bills and serials, several vouchers on one serial, cash and bank-paid expenses, vendor payments and trade contras refused, cross-company ids refused |
| Sharing and rounding | Equal and by-value shares, amounts that do not divide evenly, a bill with zero-priced lines, shares always summing to the attached amount |
| Shipping on the bill | Create, edit and delete with one and several lines, blank and zero rates, cash purchases, paid from Cash, a bank account, a vendor of type Vendor, a vendor of type Both and another party, switching between them on an edit, the notice and confirmation wording in the five languages, a failed post rolling back the bill, a stale page after the option is switched off, a user without the payment or contra permission |
| Accounting and stock unchanged | Journal entries and lines, Trial Balance, Cash and Bank ledgers, party balances, cost of goods sold, Sale-wise Profit, dashboard figures, month close preview, stock movements and serial states identical before and after every link action; for bill shipping, identical apart from the one shipping voucher, with debits equal to credits and the Trial Balance in balance |
| With invoice allocations | A bill with shipping owed to its vendor keeps its bill amount in the allocation workspace; allocating, unallocating and returns behave as on the baseline |
| Lifecycle | Every row of the "Returns and edits" table for both options, plus duplicate submissions and concurrent writes |
| Switches and isolation | Both switches off for existing and new companies including `--all-features`, independent switches across three companies, read-only behavior when off with links, opt-ins kept after reinstall and restart |
| Whole-system regression | Every module in `tests/suite/run_all.py`, `test_system.py`, `test_http.py` and `test_transaction_lifecycle_deep.py`, each run with both switches off, with attach on, and with both on; every Node test; translation catalogues; all repository contract scripts |
| Every screen by hand | A Chrome pass over purchase, sale, both returns, payments, receipts, contra, drafts, opening stock, parties, items, month close, every report, the dashboard, Spotlight, Team Activity, attachments and settings, in the five languages, both themes, phone and desktop widths |
| Load | A bill with several hundred serials and shipping, and the cost reports over a large stock, compared with the baseline timings |
| Upgrade and recovery | Upgrade of a populated database, a restart with linked data present that applies every startup script without a refusal, fresh provisioning, encrypted backup restore, and the previous production image started on an upgraded database that already holds links, bill shipping and shipping charges, whose ledgers must still read correctly |

1. Run the focused tests and the whole-system regression in the three switch configurations.
2. Compare the Phase 1 fingerprints before the upgrade, after startup, after a restart, after restoring an encrypted backup, and after starting the previous image.
3. Start an isolated local review stack on the exact commit with synthetic companies and hand it to the owner with a manual checklist covering both acceptance examples. Stop for the owner's review.
4. After the owner authorizes a push, require the full CI workflow on the exact release commit, including isolation, ARM64, migration, recovery and exact-image staging.

**Exit criteria.** The whole-system regression, the browser pass and CI are green in all three configurations. Link-only actions leave every accounting and stock comparison identical. The rollback rehearsal shows the previous image reading existing data, refusing to delete a linked voucher or bill, and passing its own regression suite. The owner has checked both acceptance examples by hand.

## Phase 8 · Production

1. Obtain production approval for the exact tested commit. Confirm a current backup and the rehearsed rollback image.
2. Deploy through the protected workflow with both switches off for every company. Check the running commit, service health, each company's switch state, and accounting and stock continuity through the deployment's own before-and-after audit.
3. Enable attaching for one agreed pilot company. Check its first real shipping and repair attachments against the vouchers and against its Trial Balance, which must be unchanged by attaching.
4. After the pilot confirms attaching, set its default shipping account and default "Paid from" choice and enable shipping on bills for it. Check its first real bills against the ledger of the account chosen in "Paid from", the shipping account's ledger and the vendor balance.
5. Enable further companies one at a time after the pilot is confirmed.
6. If a problem appears, disable the affected switch for the affected company. Its links stay readable and protected, and other companies keep their settings.

**Exit criteria.** The build is healthy in production, every company's books and stock match their pre-deployment state, and the pilot company confirms that the three cost figures and the posted shipping agree with its own records.

## Implementation log

Each phase is checked the same way before its last commit: the Phase 1 database is restored, the new build is started on it so that its own startup applies the tenant SQL, a new capture is compared with the baseline, and the complete suite runs on the new build.

- **Comparison basis.** Restoring a dump and restarting a build changes two things by itself, with or without this feature: PostgreSQL writes two draft status checks in a different but equivalent form, and every start re-stamps the time on the schema version row. A control run of the unchanged baseline build on the restored database showed exactly these and nothing else. Later phases are therefore compared with that control capture, and the comparison reads the schema version without its time stamp.
- **Phase 2 (2026-12-13, commit `2f3e9ac`).** Comparison with the control capture: 0 differences in 5 company schemas. Each schema gained 5 empty `landed_cost` tables and only `landed_cost` functions, views and triggers; every existing table fingerprint, definition and all recorded report, purchase, payment and contra responses are identical. Complete suite: all 32 modules passed, including the two new ones. Applying the patch a second time changed nothing, and with the four safeguard triggers disabled the foreign keys still refused to delete a linked voucher, bill or serial.
- **Phase 3 (2026-12-13, commit `c9c17b9`).** Comparison with the control capture: 0 differences in 5 company schemas, including the recorded Payment and Contra pages and responses, so a company that never switched the feature on sees exactly what it saw before. Complete suite: all 33 modules passed, including the new HTTP module (52 checks per company). In the browser, on a synthetic company with attaching switched on: a cash payment to an expense party was saved and the offer attached it to a ten-phone bill (500.00 per serial previewed and stored); a bank-paid contra was saved, the offer declined, and the header button then attached it to two scanned serials; an unknown serial, a change without a reason and a full voucher were each stopped with a plain message; an amount was changed and a link removed with reasons, and the history showed who and when. The screen was also checked in the light theme and in Urdu (right to left). One correction came out of the browser check: a missing voucher now answers with a not-found page instead of a server error.
- **Phase 4 (2026-12-13, commit `f7bca0f`).** Comparison with the control capture: 0 differences in 5 company schemas. The first comparison of this phase found 24, all of one kind: the stock report pages and the purchase page of a company that does not use the feature had gained one whitespace-only line, because a template tag on a line of its own leaves that line behind when it shows nothing. The tags were moved onto a neighbouring line, a test keeps them there, and the comparison was run again. Complete suite: all 34 modules passed, including the new report module (49 checks per company) and the database module (151 checks per company). In the browser, on a synthetic company with attaching switched on: the Serial Ledger and both purchase-only variants showed purchase cost, each linked expense with its voucher, and final cost (100,000 + 500 share of a bill + 1,000 on the serial = 101,500), in English and in Urdu, with the breakdown repeated in the CSV and PDF; the sale-only ledger showed none; Stock Worth showed linked expenses and final cost per serial; the purchase bill showed its expenses and each serial's final cost; the Linked Expenses report showed attached, not attached, and the split over stock in hand, sold and returned, with its filters, CSV and PDF, in the light and dark themes and right to left; the party ledger named what each voucher is attached to; and selling a piece above its purchase price but below its final cost asked for confirmation and sold nothing when declined. Two corrections came out of the browser check: the Linked Expenses PDF stopped on a missing page-number helper, and the amount columns on the bill panel did not line up.
- **Phase 5 (2026-12-13, commit `e10992d`).** Comparison with the control capture: 0 differences in 5 company schemas. Each schema gained two more empty tables, `landed_cost_charges` and `landed_cost_bill_shipping`; the purchase page, request and responses of a company that does not use the option are the recorded ones. Complete suite: 34 of 35 modules passed on this commit. The one failure was the serial matrix's own count of a new company's tables, which had not been told about the two new tables; it was corrected in `b22f055` and has passed since. The new module runs 99 checks per company. In the browser, on a synthetic company with both options on: acceptance example B (five phones at 1,000 with 100 shipping per piece) showed a line shipping total of 500.00, a bill total still 5,000.00 and the notice naming the bank account; saving asked once with the same sentence and answered with the voucher number; the same bill was then moved to Cash and to the vendor, each with its own notice, confirmation and voucher (a contra entry, a payment, a shipping charge); the vendor's ledger showed the bill and the shipping as two lines and the shipping account's ledger showed the 500.00; the Payment screen named the bill and refused to edit the voucher; the reopened bill showed its rates, payer and voucher; the printed bill carried the shipping on its own line below the total; and the block was checked in the dark theme and in Urdu (right to left). Corrections from the browser check: the saved-shipping lookup address was wrong and is now tested, the success message ran two sentences together, a reopened bill described saved shipping in the future tense, the bill's expense panel showed a sharing method for bill shipping, and the test module's cleanup released shipping on bills it had not created.
- **Phase 6 (2026-12-13, commit `288f2cc`).** Comparison with the control capture: 0 differences in 5 company schemas. Complete suite: all 36 modules passed, including the serial matrix and the new lifecycle module (36 checks per company with the allocation checks added in the next commit). One rule was added: a bill's shipping is in step only when its voucher also carries the bill's date and, where the vendor is charged, the bill's vendor, and a change of either on the bill queues the commit-time check. Before this, a company that had switched the option off could move such a bill to another date and leave the voucher on the old one. The lifecycle module walks the "Returns and edits" table on bills that carry both kinds of expense: a purchase return with its edit and delete, a returned piece moved to its own line to clear its shipping, a sale with its edit and delete, a sale return and resale, edits after pieces were sold, returned or reserved, a typo, a draft and its conversion, a closed month, the option switched off, two saves at the same moment, and a bill with shipping in the allocation workspace. The patch applied twice changed nothing, and the additive upgrade check passed on a schema from before landed cost existed. In the browser: the opening stock screen now says "Opening stock 254 has expenses attached. Remove those links before deleting it." where it used to say the stock was consumed, and with the option off the purchase screen refused a new date on a bill with shipping and said to switch the option on.
- **Phase 7 (2026-12-13, commit `79afc1c` under test).** Comparison with the control capture: 0 differences in 5 company schemas after startup, after a restart, after an encrypted backup was restored, with the previous build (`d1aaaa3`) started on the upgraded database, and on the release build again. The whole-system regression ran three times on that database, with both options off, with attaching on and with both on for every company: each time all 36 suite modules passed, `test_system.py` reported 0 failures, `test_http.py` answered 66 of 66 requests and the deep lifecycle harness passed, and afterwards every company's Trial Balance difference was 0 with no bill's shipping out of step. The rollback rehearsal used a database holding 168 links and bills with shipping charged to the vendor, paid from Cash and paid from a bank: the previous build started without a refusal, read every journal, ledger, Trial Balance and stock figure identically, kept the shipping line on the vendor's ledger, and refused with the feature's own messages to delete a linked payment, contra entry or bill, to remove a serial that carries shipping, or to move such a bill's date. Its own suite passed 29 of 30 modules; the other is its allocation HTTP test, which fails on any review database with a suspended company and passes with this branch's corrected file. An encrypted backup of the same database restored into a scratch database with every landed cost table, trigger and the charge sequence matching, the commit-time check still deferred and the refusals still in force. Load, on about 4,700 serials in stock: a bill of 2,000 serials saved in 0.24 s with shipping against 0.31 s without, a change of rate alone took 0.04 s, and Stock Worth with final cost 0.026 s against 0.017 s for the existing view. A headless Chrome pass loaded all 44 screens, a bill with shipping, an attached payment and the attach screens in the five languages, both themes and at 1280 and 375 pixels with both options on (980 page loads), and in English and Urdu with both options off and links kept (352 loads): no script error, no failed request, no wrong language, direction or theme, and no landed cost element outside the screen. The attach screen and the purchase screen's shipping block were also looked at on a phone-sized window. One check was added for a vendor of type Both charged the shipping (100 checks per company in the shipping module). All 16 contract scripts, the backup tests, nine Node test files, the catalogue test, `manage.py check`, `makemigrations --check --dry-run` and `release_preflight` passed. `tests/LANDED_COST_REVIEW.md` records the evidence, what was not covered, and the owner's manual checklist. Steps 3 and 4 remain: the owner's review, and CI after the owner authorizes a push.
- **Owner review, first round (2026-12-13, commit `e78a29c`).** The owner reviewed the feature by hand on the review stack and accepted it apart from three points on the Linked Expenses report: its side panel entry looked selected in dark mode, opening it left the stock reports page so the side panel was gone, and its filter box looked uneven. All three had one cause, a report built as a page of its own and entered through a link, which dark mode colours blue. The report is now one of the stock reports: a report button in the side panel, drawn in that page's form card, table, toolbar and search box, with the filters on a four-column grid in the page's own field style. PDF and CSV are the page's own; `stock_reports.js` exports a totals row from the table's footer while no row is filtered out and writes a cell's plain number to a CSV. The report now needs the stock reports page (`auth.view_stock_reports_page` and the company's `stock_reports` switch) as well as a voucher screen; before, a user with only a voucher screen could reach it by typing its address. `/landed-cost/report/` and its template are gone, and `?report=linked-expenses` on the stock reports page opens the report. One fault of the earlier work was found and corrected on the way: a Serial Ledger's cost breakdown stayed on screen under the next report's form. Comparison with the control capture: 0 differences in 5 company schemas. Complete suite: all 36 modules passed, with the reports module at 51 checks per company; `test_system.py` 0 failures, `test_http.py` 66 of 66 requests, and the deep lifecycle harness passed. A headless Chrome pass loaded all 43 screens and the report in five languages, both themes and two widths (880 page loads) with no findings, and the report no longer makes the page wider than the window. By eye in the browser: light and dark, 1440 and 375 pixels, English and Urdu, the empty state, a refused filter, switching between reports, the search box hiding the totals, and the contents of the PDF and the CSV.

## Working agreement

- Work on a local branch in small commits, one concern each, with tests and required contract re-pins in the same commit.
- Use only synthetic data in local and staging tests. Production checks are read-only.
- Do not push, deploy or enable a company without the owner's explicit instruction at each gate.
- Update `PROJECT_CONTEXT.md`, `README.md` and `CLAUDE.md` with the new patch, command, routes and tests when the feature is complete.

## Outside this release

- Moving expenses into stock value and cost of goods sold.
- Profit after linked expenses in the profit reports, dashboard and daily report email.
- Allocating a later payment against shipping owed to a vendor in the invoice allocation workspace.
- More than one kind of charge per bill line, and a shipping field on opening stock.
- Automatic matching of old expenses to bills.
- Spotlight search results and Team Activity events for links.
