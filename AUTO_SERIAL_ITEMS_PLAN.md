# Financee automatic serials for chosen items plan: one company with items kept by serial number and items kept by quantity

Created 2026-12-20. Baseline: `origin/main` at `7c3a3b4`. Status: **all eight phases are built. The owner looked at the local review copy on 2026-12-21 and said to push to `main`; the full CI workflow runs on that push, and the production deploy waits for the owner's approval.** The option is off for every company, and no company is switched on until the owner does so from the admin's company page.

## The request

The owner, 2026-12-20: "currently there are two company types one is serial based and the other is auto serial based, but we have to made a company with both, like normal serial wise system for mobile phone type items and auto serial option for accessories type items."

One company must hold both:

1. **Items kept by serial number** (a phone): serials typed or scanned and shown everywhere, as in any serial company today.
2. **Items kept by quantity** (a cover, a charger): entered by item, quantity and price. The database gives each piece a hidden serial and a sale takes the oldest pieces first, as an automatic serials company works today.
3. Both kinds on the same purchase bill, sale invoice and return.

The owner decided on 2026-12-20:

- The choice is kept **on each item**, worded **"By serial number"** and **"By quantity"**. It can be set on the add item page and changed on the update item page, and it is **locked after the item's first purchase**.
- **A new company only, for now.** No existing company is changed.
- The company will use **shipping on purchase bills, linked expenses, invoice allocation, bank and split payments on a cash sale, and report email.** All of them must work with both kinds of item.
- **Draft Invoices and stock locations are skipped.** They stay off for such a company.
- The **Income Statement subtracts the cost of goods sold**, as an automatic serials company's does.
- A quantity line on a sale has **no optional serial boxes**.

In this plan "the option" means automatic serials for chosen items, a "serial item" is an item kept by serial number and a "quantity item" is an item kept by quantity.

## How it works today

These points were read from the code on the baseline commit.

- **Automatic serials is one setting for the whole company** (`auto_serial_settings.enabled`, read by `auto_serial_enabled()`). The server asks it in about 45 places, the page templates in 9, the screen scripts in about 40 and the database in 5. Wherever the answer is yes, every line of every document is a quantity line.
- **The `auto_serial_*` request functions only translate.** Lines of item, quantity and price become the serial lines the engine takes, and `create_purchase`, `update_purchase_invoice`, `create_opening_stock`, `create_sale`, `update_sale_invoice`, `create_sale_return`, `update_sale_return`, `create_purchase_return` and `update_purchase_return` then run unchanged. The return functions take one flat list of serials.
- **So a document with both kinds of line is natural underneath.** A serial item's line can pass through with its typed serials, a quantity item's line gets its serials made or picked, and one engine call saves the whole document.
- **What stops it today:**
  - `auto_serial_require_on()` opens each of the five translators and asks the company-wide setting.
  - `auto_serial_check_lines` refuses any line that carries `serials`.
  - `set_auto_serial_settings` refuses any change while the company has a stock document.
  - The screens reshape every row of a page (`window.AutoSerials`, `window.AutoSerialReturns`), not row by row.
- **The serial screens.** A purchase and an opening stock row take an item name, a price and serial boxes, and the quantity is the count of serials. A sale row starts from a scanned serial, which fills in the item. Both return screens are entered by serial. The serial purchase view refuses an item name it does not know.
- **`items` has no column for a kind.** `category` and `brand` are optional free text, and there is no category table.
- **The options the owner chose all work on serials:**
  - *Shipping on purchase bills* (`save_landed_cost_bill_shipping`, `release_landed_cost_bill_shipping`) takes the bill's lines with their serials and writes one link per serial at its line's rate.
  - *Linked expenses* attach to a bill, an opening stock load or one serial. An automatic serials company already sees them by bill line (`auto_serial_bill_cost_json`, `auto_serial_preview_json`).
  - *Invoice allocation* links vouchers to documents and holds no serial. Its return step asks, by serial, what a return would release (`invoice_allocations/returning.py`), and its triggers find a return line's bill or sale by `serial_number`.
  - *Bank and split payments on a cash sale* (`create_walk_in_bank_sale`) take the lines with one serial for each piece and check that each serial belongs to its item. A refund (`walk_in_refund_preview`, `create_walk_in_sale_return`) takes serials that all come from one invoice.
  - *Report email* (`reportmailer/reports.py`) sends `sale_wise_profit_json(day, day)`, one row per serial, with "Serial #" and "Comment" columns.
- **Serials are hidden today by two means.** The company's readers never send a serial to the browser, and `auto_serials.state.safe_message` drops any message that holds the look of a generated serial, `AS-` and ten digits. Nothing stops a typed serial from having that look, because a company has only ever held one kind.
- **Reports that list serials** read the engine's own functions: Stock Serial Wise, the four Serial Ledgers, Item Detail, Stock Worth, Item History, Sale-wise Profit, the Detailed Ledger's document panel, the linked expense bill panel and report, and Spotlight's serial group (`spotlight/queries.py`). An automatic serials company has the first six hidden (`HIDDEN_FEATURES`) and reads `auto_serial_*` readers for the others.
- **Team Activity** records a document's kind, number, date and action (`activity/work.py`) and no serial.
- **The retired quantity family's names are refused by the serial-only audits,** by exact name, and any feature key that starts with `quantity`. The ordinary word "quantity" on a screen is allowed.
- **`tests/phase30_additive_upgrade.py` removes every object named `auto_serial…`** to rehearse an upgrade, so new objects with that prefix are covered by it.

## Relation to the serial-only rule

`CLAUDE.md` says Financee is serial-only and that no inventory-mode concept may be reintroduced. This design adds no kind of company and no second stock system. Every piece of every item still has a serial number in `purchaseunits`, every document is still saved by the existing serial functions, and nothing of the retired quantity family returns. What is new is only where the choice "the system makes and hides this serial" is kept: on the item, not on the whole company.

The owner confirmed on 2026-12-20 that this is acceptable (decision 0), as for automatic serials on 2026-12-14. `CLAUDE.md`, `README.md` and `PROJECT_CONTEXT.md` gain a paragraph saying so when the feature is complete. No feature key, permission or object name uses the reserved `quantity` prefix.

## Proposed design

### Rule

- **One engine.** A company with the option is a serial company. For its quantity items the database makes the serial of each piece bought and picks the pieces a sale or a return means; for its serial items nothing changes.
- **A document is saved once, by the serial path.** Before the save the database turns each quantity line into a serial line. The serial screens' own server code then runs on the whole document, so shipping, allocation, bank and split payments and every guard see the document they have always seen.
- **Accounting is unchanged.** The same posting functions write the same journals. A serial item's cost is its own piece's price; a quantity item's cost is that of its oldest pieces.

### Acceptance example

Items: "A10" kept by serial number, "COVER" kept by quantity.

1. Opening stock, 1 December: 2 A10 at 30,000 (IM-1, IM-2) and 10 COVER at 400.
2. Purchase bill, 10 December: 3 A10 at 32,000 (IM-3, IM-4, IM-5) and 20 COVER at 500. The bill comes to 106,000.
3. Sale, 12 December: A10 IM-4 at 40,000 and 15 COVER at 900. The covers are the 10 opening pieces and 5 of the bill's. Cost of goods sold is 32,000 + 10 × 400 + 5 × 500 = 38,500, and the sale comes to 53,500.
4. Customer return: IM-4 and 3 COVER from that invoice. The 3 covers taken last come back, at 500 each. The return comes to 42,700 and brings back 33,500 of cost.
5. Return to vendor from the 10 December bill: IM-5 and 4 COVER, 34,000.
6. Stock: 4 A10 (IM-1, IM-2, IM-3, IM-4) and 14 COVER, all from the bill. Stock Worth is 2 × 30,000 + 2 × 32,000 + 14 × 500 = 131,000, which is the stock account's balance: 64,000 + 106,000 − 38,500 + 33,500 − 34,000.
7. Income Statement for December: sales 53,500 less returns 42,700 is 10,800; cost of goods sold 38,500 less 33,500 is 5,000; gross profit 5,800.

Every screen, PDF and CSV shows IM-1 to IM-5 where a serial company would, and never a serial of a cover.

### Rules

| Action | A serial item's line | A quantity item's line |
| --- | --- | --- |
| Item | Kept "By serial number". The choice is free until the item is on a purchase bill or an opening stock load, then locked | Kept "By quantity". The same lock |
| Purchase, opening stock | Item, price and typed serials, as today. A serial with the look of a generated one is refused | Item, quantity, price. The database makes one hidden serial per piece |
| Sale | Scanned serial, as today | Item, quantity, price. The oldest pieces in stock are taken, in the order automatic serials uses |
| Purchase edit | As today | Keeps the bill's pieces; adds new ones, or removes pieces still in stock, newest first; a quantity below what is sold or returned is refused in quantities |
| Sale edit | As today | Keeps the pieces already on the invoice; adds oldest pieces, or gives back the last picked |
| Customer return | Scanned serial, as today | Invoice, item, quantity. That invoice's pieces come back, the last picked first |
| Return to vendor | Scanned serial, as today | Bill, item, quantity. That bill's pieces still in stock go back |
| Deletes | As today | As today: they work by document number. A refusal counts the pieces instead of listing them |

One document may hold any number of lines of each kind. A refusal about a quantity line is worded in items and quantities. A refusal about a serial line names the serial, as today.

### How a document with both kinds is saved

Each document view (purchase, opening stock, sale, both returns) gets a short hand-over, taken only when the option is on:

1. It opens one transaction and asks the database for the document's lines with every quantity line filled in. That call takes the company lock (`auto_serial_lock`), so two sales cannot pick the same last pieces, and it checks stock, returnable quantities and bill quantities first, in quantities.
2. The serial path runs on those lines unchanged, inside the same transaction.
3. The answer is shaped on the way out: a quantity line goes back as item, quantity and price, and any message is checked for a generated serial.

The alternative, a separate handler like `auto_serials/sale.py`, would have to repeat what the serial views do for shipping, allocation, bank and split payments and their refunds. That is several hundred lines that would drift from the serial path. Phase 3 proves the hand-over on the purchase screen before the other screens follow.

For any other company the views run the statements they ran before.

### What the company's users see

- **Item pages.** A "Stock kept" choice, "By serial number" or "By quantity", on the add and update pages. Once the item has been bought the choice is shown but cannot be changed, with a sentence saying why. The item list shows which kind each item is.
- **Purchase and opening stock.** One list of lines. When the chosen item is a quantity item its row takes a typed quantity and has no serial boxes; a serial item's row is today's.
- **Sale.** Two ways to add a line: scan a serial, as today, or "Add item by quantity", which offers the quantity items with their stock and takes a quantity and a price. The below-cost question is asked of a serial line by its serial and of a quantity line by the pieces it would take.
- **Returns.** Serials are scanned as today. "Add item by quantity" offers what the customer (or vendor) can still return of quantity items, by invoice (or bill) and item, with the quantity that can come back.
- **PDFs and CSVs.** A serial line prints its serials; a quantity line prints item, quantity and price.

### Reports for the company

| | Reports |
| --- | --- |
| **Unchanged** | Cash Ledger, Trial Balance, Accounts Receivable, Accounts Payable, Bank Accounts, Party Ledger, Stock Report (counts per item), Item Last Purchase, Items Last Sale, Sales Summary, Sales Trend Dashboard, Invoice Register, dashboard |
| **Serial items only** | Stock Serial Wise, the four Serial Ledgers, Item Detail's serial list, Spotlight's serial results, the "particular serial" target of a linked expense. A serial of a quantity item is answered as not found |
| **Both kinds in one table** | Stock Worth, Item History, Sale-wise Profit, the Detailed Ledger's document panel, the linked expense bill panel and the Linked Expenses report: one row per serial for a serial item, one row per bill or invoice line, with its quantity, for a quantity item. The totals are the report's own |
| **By cost of goods sold** | Income Statement, read from `auto_serial_income_statement`, which is unchanged |
| **Report email** | Sale-wise Profit for the day from the same reader as the screen: a serial item by serial, a quantity item by line with its quantity. Other companies' emails are unchanged |

Every reshaped report keeps its PDF and CSV. No existing report function changes; the new forms come from new readers of the patch.

### The options beside it

| Option | With the option on |
| --- | --- |
| Shipping on purchase bills | Allowed. A quantity line takes a shipping amount per piece like any line. The save writes one link per piece, as today; the bill's panel shows a quantity line as one row |
| Linked expenses | Allowed. A bill or an opening stock load carries an expense over all its pieces of both kinds. One serial can be a target only for a serial item |
| Invoice allocation | Allowed. The return step's preview is asked with the return's serials and quantity lines, and the server fills in the pieces |
| Bank and split payments on a cash sale | Allowed. The sale and its refund are posted with the filled lines. A refund's quantity lines name the invoice they come from |
| Report email | Allowed, as in the table above |
| Draft Invoices | **Refused while the option is on** (owner's decision) |
| Stock locations | **Refused while the option is on** (owner's decision) |
| Automatic serials for every item | Refused together with the option: a company has one or the other |

### Per-company switch

- Off for every existing and new company.
- **Switched on only for an active company that has no purchase, opening stock, sale, return or draft, and switched off only while that is still true.** This is the rule automatic serials has, and it is what "a new company only" needs.
- With the option on and no item kept by quantity, the company behaves as any serial company.
- A tick on the admin's company page, in the section that holds automatic serials, through `tenancy/company_modules.py`, with the refusals of the table above. From a terminal, the `auto_serials` command gains the same choice.
- No feature key and no permission is added. The item pages use the item permissions and every screen uses the permissions it uses today.

### Storage

New patch `tenancy/sql/add_auto_serial_items.sql`, registered for rollout and provisioning and applied at container start after `add_auto_serials.sql`. Tenant schema version stays 6. Names are proposals until Phase 1 has checked them.

- `auto_serial_items_settings` (one row: on or off) and `auto_serial_items_settings_history` (who changed it, when and why).
- `auto_serial_items`: the items kept by quantity, each with who chose it and when. An item without a row is kept by serial number.
- Functions `auto_serial_items_*`: the switch, the item's choice and its lock, the lines of each document with the quantity lines filled in (for a save, under the lock, and for a preview, read only), what can be sold and returned of quantity items, and the report readers.
- They use the helpers automatic serials already has where those fit unchanged: `auto_serial_lock`, `auto_serial_new_serials`, `auto_serial_in_stock`, `auto_serial_sale_picks`, `auto_serial_bill_places`, `auto_serial_piece_cost`.

### Keeping a generated serial hidden

1. **The readers.** Every reader a company with the option uses gives a quantity item as quantities. Its serial is not sent to the browser.
2. **The look is reserved.** In such a company a typed serial with the look `AS-` and ten digits is refused on a bill and an opening stock load, so that look always means a generated serial.
3. **Lookups.** Every lookup by serial (sale, both returns, Serial Ledger, Spotlight, a linked expense's serial target, the purchase screen's "already in stock" check) answers a quantity item's piece as not found.
4. **Refusals.** Stock, returnable quantities and bill quantities of quantity lines are checked first, in quantities, so the engine's serial-naming refusals are not reached. Those that can still be reached are reworded as automatic serials rewords them (`database_refusal`).
5. **At the door.** Every text answer to such a company (page, JSON, CSV) is checked for the look before it leaves. A hit is blanked and logged, and the tests fail on any hit.

### What does not change

- No existing table is altered. No existing function, view or trigger body is replaced, including the `auto_serial_*` functions the automatic serials companies run on, and no trigger is added.
- For a company without the option, every page, request and response stays byte-identical; the new screen parts are template tags that render nothing.
- An automatic serials company keeps every screen and report it has.
- No Django migration, no change to `build_multitenant_db.sql`, no new permission, no feature key.

## Screens and outputs

Every place that changes for a company with the option. For any other company each stays exactly as it is.

| Screen or output | A serial company today | With the option |
| --- | --- | --- |
| Add item, update item, item list (`items/views.py`, `templates/items_templates/`) | No kind | The "Stock kept" choice, locked after the first purchase; the list names the kind |
| Purchase entry (`static/js/purchasing_script.js`, `purchase/views.py`) | Item, price, serial and comment pairs, bulk paste, live "already in stock" check | The same for a serial item; item, price and typed quantity for a quantity item. Shipping per piece on either |
| Purchase reopen, edit, PDF | Each line with its serials | A serial line with its serials; a quantity line as item, quantity, price |
| Purchase refusals | Lists of sold, returned or reserved serials | The same for serial items; a count for quantity items |
| Opening stock (`static/js/opening_stock_page.js`) | Serial pairs; details show serial chips and a sold flag | The same for a serial item; quantity, and "in stock, sold" counts, for a quantity item |
| Sale entry (`static/js/sales_script.js`, `sale/views.py`) | Serial typed first, item filled from it; bulk serial paste | The same, and "Add item by quantity" with the stock shown. No optional serial boxes |
| Below-cost warning | Each serial against its cost, or its final cost | The same for a serial line; a quantity line against the pieces it would take |
| Cash sale with bank or split payment | Posted with the serial lines | The same, with the filled lines |
| Sale reopen, edit and PDF | Serials | A serial line with its serials; a quantity line as item, quantity, price |
| Sale Return (`static/js/sale_return_script.js`) | Entered by serial | The same, and lines of invoice, item and quantity for quantity items. The refund and allocation previews count both |
| Purchase Return (`static/js/purchase_return_script.js`) | Entered by serial | The same, and lines of bill, item and quantity for quantity items |
| Linked expenses attach screen and bill panel (`landed_cost/`) | Bill found by number, vendor, date or a serial; a table per serial; a "particular serials" target | The same for serial items; a quantity item as one row per line, never as a target and never found by its serial |
| Stock Reports page | Serial reports, Item History and Stock Worth by serial | As in the reports table above |
| Sale-wise Profit, and the report email | One row per serial | A serial item by serial; a quantity item by line |
| Detailed Ledger | Serial chips in the document panel and PDF | Chips for a serial line; quantity for a quantity line |
| Income Statement | Purchases of the period subtracted | Cost of goods sold subtracted |
| Spotlight | A "Serials" group | The group holds serial items' serials only |
| Team Activity, dashboard, Parties, ledgers, Sales Summary, Trend, Invoice Register | No serial shown | Unchanged |

## Owner decisions

| # | Decision | Outcome |
| --- | --- | --- |
| 0 | This keeps the one serial engine and is not a new kind of company or the retired inventory mode | **Confirmed by the owner, 2026-12-20,** after it was explained in plain words. |
| 1 | Where the choice is kept | **Decided by the owner, 2026-12-20: on each item.** By category and by document line were set aside. |
| 2 | Wording and when it can change | **Decided by the owner, 2026-12-20:** "By serial number" and "By quantity"; editable on the update item page, locked after the first purchase. |
| 3 | Who can have the option | **Decided by the owner, 2026-12-20: a new company only, for now.** |
| 4 | Options that must work with it | **Decided by the owner, 2026-12-20:** shipping on purchase bills, linked expenses, invoice allocation, bank and split payments on a cash sale, report email. |
| 5 | Draft Invoices and stock locations | **Decided by the owner, 2026-12-20: skipped.** They are refused while the option is on. |
| 6 | Income Statement | **Decided by the owner, 2026-12-20:** by cost of goods sold. |
| 7 | Optional serial boxes on a quantity line of a sale | **Decided by the owner, 2026-12-20: left out.** |
| 8 | Which pieces a quantity line takes or brings back | **Carried over from automatic serials (2026-12-14):** a sale takes the oldest first; a customer return brings back the chosen invoice's pieces, last picked first; a return to a vendor names the bill. |
| 9 | A new item's kind when nothing is chosen | **Proposed 2026-12-20 and not objected to:** "By serial number", which is what every item is today. The owner can change it at the review. |
| 10 | Report email for such a company | **Follows from decision 4:** built from the same reader as its Sale-wise Profit screen. `CLAUDE.md`'s sentence on report emails is widened to say so. |
| 11 | Linked expense on one piece | **Proposed 2026-12-20 and not objected to:** offered for a serial item only. The owner can change it at the review. |

## Phase 1 · Decisions, names and baseline

1. Record decision 0 and the two proposals (9 and 11).
2. Check every new name against the serial-only audits, the retired-schema detection and the historical permission catalogue. On the baseline commit no file holds `auto_serial_items`, `add_auto_serial_items` or `AutoSerialItems`.
3. Build the continuity fixture on the baseline commit with `tests/auto_serials_baseline.py`: serial companies with every document type, linked expenses, shipping on bills, allocation and split payments, an automatic serials company with documents, a suspended company and a fresh company.
4. Capture the baseline: table fingerprints, definitions and the response of every report, purchase, opening stock, sale, return and item request for each company. Run the complete suite on the baseline commit.

**Exit criteria.** Decisions recorded, no name collides with a retired one, and the baseline can be reproduced.

**Record, 2026-12-20.** Done.

- Decision 0 is confirmed and proposals 9 and 11 stand (see the table above).
- Names: `auto_serial_items`, `add_auto_serial_items` and `AutoSerialItems` appear nowhere on the baseline. The retired family is detected by its `tenant_schema_metadata` table, its `quantity_*.sql` and `test_quantity_*.py` files, its permission codenames and its `quantity_controls` feature keys; none of the new names is among them, and no feature key or permission is added.
- Fixture: `tests/auto_serial_items_baseline.py seed`, on a disposable review stack built from the baseline. It is the automatic serials fixture (two serial companies with every document type, edits, linked expenses, shipping on a bill and stock locations, a suspended company and a fresh one) and a fifth company with automatic serials for every item, holding opening stock, two bills, a sale and both returns, each also edited.
- Baseline: `capture` gives 62 tables, about 1,490 definitions and 22 views per company and 1,979 responses in all (669, 669, 113, 113 and 415). A second capture of the same database differs in nothing. The database is kept as a dump to restore before each later comparison.
- The complete suite on the baseline: every module passes (`ALL MODULES PASSED`).

## Phase 2 · Tenant storage and rules

1. Write `add_auto_serial_items.sql`: the tables, the switch function with its refusals, the item's choice and lock, the lines of each document for a save and for a preview, and what can be sold and returned. Register it in `rollout_files` and `bootstrap_paths` and add its step to `deploy/entrypoint.sh`. Like `add_auto_serials.sql` it stays a file of its own, applied to every company at each start and to a new company when it is made, so the template and the hardening file do not change.
2. Add `tests/suite/test_auto_serial_items.py`, which provisions a company of its own: every row of the Rules table, the acceptance example through SQL alone, every refusal, the lock on a bought item, a typed serial with the generated look refused, and two connections racing for the last pieces.
3. Re-pin `tests/phase2_serial_runtime_removal_contracts.py` with a contract that holds the new patch to no trigger and no `ALTER` or `DROP`, and add the new tables to `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`.

**Exit criteria.** Fresh and upgraded companies hold the same objects with the option off. Installing twice changes nothing. With the option off every fingerprint and response matches the baseline. With it on, the acceptance example gives the listed figures and the books balance.

**Record, 2026-12-20.** Done.

- `tenancy/sql/add_auto_serial_items.sql`: three tables (`auto_serial_items_settings`, its history, and `auto_serial_items`, the items kept by quantity) and 26 functions. No trigger, no `ALTER`, no `DROP`, and nothing that exists is replaced. Every name begins with `auto_serial_items`, or `set_auto_serial_items` for the two that change a setting.
- How a document is saved: its lines go through one function of the patch, which leaves a line with typed serials as it is and gives a line by quantity its serials (new ones for a bill or a load, the oldest pieces for a sale, the pieces of the named invoice or bill for a return). The existing `create_purchase`, `update_purchase_invoice`, `create_opening_stock`, `create_sale`, `update_sale_invoice` and the four return functions then save the whole document, unchanged.
- The switch: on or off only while the company has no stock document; refused while automatic serials for every item or stock locations are on; every change recorded with who and why. An item's choice is refused once the item is on a bill or a load.
- A typed serial that looks generated (AS- and ten digits, in any case) is refused everywhere, so that look always means a piece of an item kept by quantity.
- One save at a time per company: `auto_serial_items_hold()` and `auto_serial_items_release()` hold the same lock the automatic serials functions take, for the whole of one save.
- `tests/suite/test_auto_serial_items.py`, in the complete suite: 99 checks on a company of its own. The acceptance example gives 106,000, 38,500, 42,700, 34,000, 131,000 in stock and in the stock account, and December sales 10,800, cost of goods sold 5,000, gross profit 5,800. Two sales racing for the last pieces: the second waits and is refused in quantities.
- Contracts: `tests/phase2_serial_runtime_removal_contracts.py` holds the patch to its place at start-up and provisioning, no trigger, no `ALTER` or `DROP` and its names (37 of 37 pass; 29 tenant SQL files pinned). The three tables are in `tests/phase24_serial_matrix.py` (51 of 51) and `tests/phase30_additive_upgrade.py` (passes; the audit also refuses the option being switched on during an upgrade).
- Fresh and upgraded companies hold identical objects, and installing the patch again changes nothing (one fingerprint over definitions, columns and constraints for all seven companies of the check).
- Continuity: the Phase 1 database restored and started on this build differs in nothing from the baseline build on the same restored database: 0 differences across 5 companies, 1,979 responses. (Against the capture taken before the backup, two `CHECK` constraints of the draft tables read differently in every company. Restoring a backup rewrites their text; the baseline build shows the same on a restored database, so later comparisons use that capture.)
- The complete suite on this build: every module passes.

## Phase 3 · Item pages, purchase and opening stock

1. The "Stock kept" choice on the add and update item pages and the item list, through an inline template tag.
2. The hand-over on the purchase view, proved first: a bill with both kinds of line saved by the unchanged serial path in one transaction. Then new, reopen, edit and delete, shipping per piece on both kinds of line, and the opening stock screen.
3. Purchase PDF and CSV with both kinds of line. The bill's linked expense panel with a quantity line as one row.
4. Interface text in all five languages, `Alerts` helper, semantic theme tokens. HTTP and Node tests; re-pin UI and view hashes.

**Exit criteria.** In Chrome, a bill with phones and covers is entered, reopened, changed and deleted, with every phone serial shown and no cover serial on screen, PDF or CSV. A cover quantity below what is sold is refused in quantities. Other companies' pages and requests match the baseline.

**Record, 2026-12-20.** Done.

- New app `auto_serial_items` (no model, no migration, no route of its own): `state.py` (is the option on, the items kept by quantity, the words of a refusal), `documents.py` (what a document's lines are on the way in and on the way out), `items.py` (the choice on an item) and the tags of `auto_serial_items_ui`.
- The item pages: "Stock kept" with "By serial number" (the default) and "By quantity" on Add Item and Update Item, on the page and in the pop-up, and a "By quantity" mark in the list of items. The choice is saved in one transaction with the item and is refused once the item has been bought. One new address, `items/stock-kept/`, tells the update form what an item's choice is and whether it can still change.
- The purchase screen: a row whose item is kept by quantity takes a typed quantity and shows no serial boxes; the view checks such lines right after it reads the request, gives them their serials only after all its own checks, and saves through the unchanged `create_purchase` and `update_purchase_invoice`. A bill reopens such a line as item, quantity and price. A quantity typed for an item kept by serial number is refused ("... is kept by serial number: enter its serial numbers."). A refused delete counts the pieces by quantity that are in the way and lists typed serials as before.
- Opening stock: the same row, the same two steps, and a saved load shows how many pieces of a line by quantity are still in stock.
- Shipping per piece on a bill works on both kinds of row and reads back by line for a line by quantity. The bill's linked expenses panel shows such a line as one row ("Each of 50", its purchase cost, expenses and final cost for a piece, and how many are in stock, sold or returned), read by one new function of the patch, `auto_serial_items_bill_cost_json`.
- A typed serial with the generated look is marked on the screen as not allowed and is never looked up. Every answer of these views passes one last check that removes and logs a generated serial, should one ever be on its way out.
- The printed bill lists a phone's serials and prints a line by quantity as item, quantity, price and subtotal. The purchase screen has no CSV.
- Interface text in English, Urdu, Arabic, Hindi and Persian (24 new sentences, catalogue test passes). Alerts go through the `Alerts` helper; styles use the theme's tokens. Looked at by eye in the new look, dark and light.
- Tests: `tests/suite/test_auto_serial_items_http.py` (66 checks through the real views: item pages, bills with both kinds, every refusal, shipping, the panel, opening stock, no generated serial in any answer, another company's pages unchanged), `tests/suite/test_auto_serial_items.py` (now 106 checks), `tests/test_auto_serial_items.js` in CI. Every other Node test passes.
- Contracts: 37 of 37, re-pinned for one new SQL file's new text, five new UI files (286 to 291) and `purchase/views.py`. Phase 0, 1, 3, 3A, 3B, 4, 27 to 30 contract scripts pass.
- Continuity: the first comparison found the three item pages of every other company changed (a tag on a line of its own and two lines of script). The hooks moved into tags that write nothing for a company without the option, and the comparison then gave 0 differences across 5 companies.
- Found on the way, not part of this work: the purchase view of any serial company saves a line sent with a quantity and no serials as stock without pieces. The screen never sends one; a hand-made request can. Refused for a company with this option; for every other company it is as it was.

## Phase 4 · Sale screen

1. "Add item by quantity" beside the scanned serial lines, with the stock shown and the below-cost question for both kinds.
2. New, reopen, edit and delete; credit and cash sales; a cash sale paid by bank and by split payment; the sale PDF.
3. HTTP and Node tests; re-pins.

**Exit criteria.** The acceptance example's sale gives its cost of goods sold. Selling more covers than are in stock is refused in quantities. Two users selling the last covers at once give one success. A split payment on a sale with both kinds posts one balanced journal.

**Record, 2026-12-20.** Done.

- The sale screen has a second button, "Add Item by Quantity", beside "Add Item Row". Its row chooses an item kept by quantity from a list that shows each item's stock, then takes a price and a quantity; the stock left stands under the item and turns red when the rows ask for more than there is. Rows that wait for a scanned serial are untouched.
- The sale view checks such lines right after it reads the request and gives them their pieces only after all its own checks: the oldest in stock first, and on a changed invoice the pieces it already holds. It saves through the unchanged `create_sale`, `update_sale_invoice` and the cash sale with a bank payment, so cost of goods sold is first in, first out.
- Before a line by quantity is sold at or below what its pieces cost (their final cost where linked expenses raise it), the screen asks first, in items; a phone below cost still asks in the screen's own words.
- A cash sale paid by bank or by split payment works with both kinds of line. Sending the same checkout again answers with the same invoice; the same checkout with other lines is refused.
- A reopened invoice shows a line by quantity as item, quantity and price with what is in stock now, and prints the same way. A refused delete counts the returned pieces by quantity. A typed number with the generated look is never looked up, on its own or in a pasted list.
- New in the patch: `auto_serial_items_sale_prices` (a sale's line by quantity needs a price above zero) and `auto_serial_items_sale_preview_json` (what the lines by quantity would take and what that costs). 29 functions now.
- Tests: `tests/suite/test_auto_serial_items_sale_http.py`, 44 checks through the real views: the acceptance figures for a sale, every refusal, the question below cost, a change up and down, credit and cash sales, bank and split payment with a repeat of the same checkout, two users selling the last pieces at once (one saved, one refused in quantities), lookups, delete, permissions, balanced journals, Stock Worth equal to the stock account, no generated serial in any answer. The database test has 110 checks; the Node test covers the screen's four hooks.
- Contracts 37 of 37 after the re-pin (`sale/views.py`, the UI files, the patch); every other contract script passes; five-language catalogues pass with two new sentences.
- Continuity: 0 differences across 5 companies against the starting state.
- Looked at by eye: a credit sale and a cash sale paid part by bank with a phone and accessories, their reopened screens and their printed invoices.

## Phase 5 · Returns

1. Customer return and return to a vendor with scanned serials and quantity lines on one document.
2. History, reopen, edit and delete for both; refunds of a bank or split payment; invoice allocation's release with its preview; return PDFs.
3. HTTP and Node tests; re-pins.

**Exit criteria.** Steps 4 and 5 of the acceptance example give the listed stock and cost. Over-returning is refused in quantities. A refund goes back to the payment destinations it came from, and an allocated invoice releases what the return takes off it.

**Record (2026-12-20).** Built: `auto_serial_items/returns.py`, `static/js/auto_serial_items_returns.js`, `templates/auto_serial_items/return_lines.html`, the guard `auto_serial_items_sale_return_guard` in the patch, and hooks in both return views, both return screens' scripts and the allocation release preview. A return holds typed serials and lines of invoice (or bill), item and quantity; a return whose piece was sold again keeps only a changed note. Checked: `tests/suite/test_auto_serial_items_returns_http.py` 67 of 67, `test_auto_serial_items.py` 115 of 115, the item and sale modules, every Node test, the catalogue test and every contract script. By eye, light and dark: a customer return and a return to a vendor with both kinds, their printouts, and the bank refund of a returned accessory. The comparison of other companies' pages with the baseline, finished after the commit: 0 differences across 5 company schemas. The full suite: all modules passed.

## Phase 6 · Reports, Income Statement, Spotlight, linked expenses and report email

1. Stock Worth, Item History, Sale-wise Profit and the Detailed Ledger's panel with both kinds, inside the existing report pages, with PDF and CSV.
2. Stock Serial Wise, the Serial Ledgers and Item Detail for serial items only.
3. The Income Statement by cost of goods sold.
4. Spotlight's serial results for serial items only.
5. The linked expense attach screen, serial target and Linked Expenses report.
6. The report email from the same reader as the screen.
7. The check at the door, and every other report, dashboard read and CSV export swept for a generated serial.

**Exit criteria.** No generated serial appears anywhere for the company, checked by screen, PDF, CSV, email and a search of every response. Every report's totals equal the serial report's own totals over the same data. Other companies' reports and emails match the baseline byte for byte.

**Record (2026-12-21).** Built, all in the patch as readers that only read: `auto_serial_items_stock_report`, `auto_serial_items_item_stock`, `auto_serial_items_stock_worth`, `auto_serial_items_item_history`, `auto_serial_items_sale_wise_json`, `auto_serial_items_ledger_details` with `auto_serial_items_detailed_ledger2`, `auto_serial_items_preview_json` and `auto_serial_items_save_landed_cost_links`. A piece of an item kept by serial number is a row with its serial; the pieces of an item kept by quantity are one row for each document line. The views of the stock, sales and ledger reports, the linked expense screens, Spotlight and the report email choose those readers for such a company (`auto_serial_items/reports.py`); the Income Statement is `auto_serial_income_statement`, by cost of goods sold. A report asked for by one serial, Spotlight and the bill search answer a generated number as a serial nobody has, and an expense is attached to one piece only for an item kept by serial number. The three report pages load `auto_serial_items_reports`, which draws with the script of the reports by item and line. The check at the door now stands in `TenantSchemaMiddleware.process_response` for every answer (`auto_serial_items.state.at_the_door`): an answer without the look is not even asked about, and whatever it has to take out is logged and recorded, which the tests read. The serial harnesses leave a company with the option to its own modules.

Checked: `tests/suite/test_auto_serial_items_reports_http.py` 37 of 37 (every report's totals against the serial report's own, the email, every page and report of the company swept, the door), the other four modules of the option (115, 66, 44 and 67), every Node test, the catalogue test and every contract script; the comparison with the baseline, 0 differences across 5 company schemas; the full suite, all modules passed. By eye, light and dark: Stock Worth, Stock Serial Wise, Item History, Item Detail, the Serial Ledger with a phone's serial and with a generated number, Sale-wise Profit, the Income Statement, the Detailed Ledger's panels, the attach screen's bill search and preview, and Spotlight. Found by eye and fixed: Item History listed shipping typed on a bill once for each piece of a quantity line; it is one amount for each voucher now.

## Phase 7 · The admin switch and the command

1. The tick on the admin's company page through `tenancy/company_modules.py`, validated by a trial run that is rolled back, and the same choice from a terminal command.
2. The refusals between options: Draft Invoices, stock locations and automatic serials for every item, in both directions, from the admin page and from each terminal command.
3. `tests/suite/test_auto_serial_items_switch.py`.

**Exit criteria.** The option is switched on for a new company from the admin page, refused for a company with documents, and every refusal between options is worded in the owner's terms.

**Record (2026-12-21).** Built. The admin's company page has one more tick in the module section, "Serial items and quantity items" (`tenancy/company_modules.py`, `tenancy/admin.py`), saved through `set_auto_serial_items_settings` with the admin's user name and the page's reason, after a trial run that is rolled back. The option has a command of its own, `python manage.py auto_serial_items status|enable|disable --company-id <id> --actor <name> --reason <text>`, since the choice is not the one the `auto_serials` command makes. The refusals between options, each from the admin page under its own switch and from each command: the option is refused while automatic serials or stock locations are on (the database's own sentences) or while Draft Invoices are ticked; automatic serials, stock locations and Draft Invoices are refused while the option is on ("... cannot be switched on while items kept by quantity are on. Switch items kept by quantity off first."). When two modules are changed in one save, the form now also asks for all of them together, so two ticks that are each accepted alone and cannot go together are refused on the page instead of after the company row is saved. Shipping on purchase bills, linked expenses and invoice allocation are switched as on any company. Two safeguards behind the switches: `auto_serial_items_require_on` refuses all quantity work should stock locations ever be on beside the option, as it already did for automatic serials; and the draft screens, the pending drafts report and the dashboard's reservations card are hidden for such a company whatever its own ticks say (`auto_serial_items.state.HIDDEN_FEATURES`, used by the route guard, the side panel and Spotlight), because only the "Draft Invoices" tick is refused and the other four draft ticks are ordinary feature switches.

Checked: `tests/suite/test_auto_serial_items_switch.py` (new: the command, the admin page, each refusal in both directions and under its own field, both ticks in one save, a company with documents, all-or-nothing groups, the two safeguards, history, isolation, reinstall), the switch tests of the other options and `test_admin_module_switches.py`, the reports module with the draft screens (40 of 40), Spotlight's module, every Node test, the catalogue test and every contract script; the comparison with the baseline, 0 differences across 5 company schemas; the full suite, all modules passed. By eye: the tick and its words on the company page, and the refusal under "Automatic serials" when it is ticked for a company with the option.

## Phase 8 · Complete system test and the owner's review

| Test area | Required coverage |
| --- | --- |
| Every function the company uses | Items, purchase, opening stock, sale, both returns, every edit and delete, shipping on bills, linked expenses, invoice allocation, bank and split payments and their refunds, payments, receipts, contra, opening cash, owner equity, month close, every report with PDF and CSV, dashboard, Spotlight, Team Activity, report email |
| Rules | Every row of the Rules table; the item's lock; oldest-first order across opening stock and several bills; documents with both kinds of line end to end |
| Accounting | Journal balance, Trial Balance, party balances, cost of goods sold equal to oldest-first by hand for quantity items and to the piece's own price for serial items, Stock Worth equal to the stock account, linked expenses in final cost |
| Stock | Serial and stock coherence: every piece in one state, the Stock Report's counts equal to the pieces, no piece of a quantity item with a typed serial |
| Hidden serials | No generated serial in any screen, PDF, CSV, email, message or search result; every serial item's serial shown where a serial company shows it |
| Refusals | Every refusal worded correctly: quantities for a quantity line, the serial for a serial line, in five languages |
| Switch and isolation | Off for existing and new companies; refused on a company with documents; the refusals between options; a serial company, an automatic serials company and a company with the option side by side |
| The serial harnesses | `test_system.py`, `test_transaction_lifecycle_deep.py` and the suite's serial modules pass unchanged on a company with the option on and no quantity item |
| Whole-system regression | Every module of `tests/suite/run_all.py`, `test_http.py`, every Node test and every repository contract, with the option off and on |
| Every screen by hand | A Chrome pass over every screen the company uses, in five languages, both themes, phone and desktop widths |
| Load | A bill of 2,000 covers and 200 phones, a sale of 500 covers, and the reports over 20,000 pieces, compared with baseline timings |
| Upgrade and recovery | Upgrade of a populated database, restart, fresh provisioning, encrypted backup restore, and the previous image started on the upgraded database |

1. Run the focused tests and the whole-system regression with the option off and on.
2. Compare the Phase 1 fingerprints for companies without the option, the automatic serials company included.
3. Start an isolated local review stack on the exact commit, with a new company that has the option and the owner's chosen options, and hand it to the owner with a checklist. Stop for the owner's review.
4. After the owner authorizes a push, require the full CI workflow on the exact release commit.

**Exit criteria.** Everything above is green; the owner has checked the acceptance example by hand.

**Record (2026-12-21).** Steps 1 to 3 are done; `tests/AUTO_SERIAL_ITEMS_REVIEW.md` holds the results, what was not covered, and the owner's checklist. One more module was written for it, `tests/suite/test_auto_serial_items_company_http.py`: the rest of what the company uses (items and parties, opening cash, payments, a receipt, a contra entry, owner equity and month close) around documents that each hold both kinds of line, with the party balances, cash, cost of goods sold and the stock account worked out by hand. Also checked for this phase: the two serial harnesses unchanged on a company with the option and no item kept by quantity; a bill of 2,000 covers and 200 phones, a sale of 500 covers and the reports over 20,000 pieces, timed beside a plain serial company; the build before the feature started again on the upgraded database, and the final code put back; a `pg_dump` and `pg_restore` round trip; and CI's serial gate, full regression gate and Phase 3B rehearsal run locally. Step 4: on 2026-12-21 the owner, with the local review copy before them, asked whether companies that are only serial and only automatic serials can still be made (they can: the option is a third choice, and the two ticks refuse each other) and then said to push to `main`. The branch went to `main` as a fast-forward from `7c3a3b4`; the full CI workflow runs on the pushed commit. The production deploy needs the owner's approval on GitHub and a quiet hour, since it turns back if any company records anything during its one-minute check.

## Phase 9 · Production

1. Obtain production approval for the exact tested commit. Confirm a current backup and the rollback image. Deploy at a quiet hour, with the option off for every company.
2. The owner creates the new company and switches the option on from the admin page before its first document.
3. **Rollback.** An image without the feature treats such a company as a serial company: its books stay correct, but its screens would show the generated serials of quantity items and ask for a serial to sell one. Prefer fixing forward; the option cannot be switched off once the company has documents.

**Exit criteria.** The build is healthy, other companies' books match their pre-deployment state, and the first documents of the new company are checked.

## Working agreement

- Local branch `feature/auto-serial-items` from `origin/main`, small commits with tests and re-pins in the same commit.
- Each phase is checked the way automatic serials was: restore the Phase 1 database, start the new build, compare a capture with the baseline, run the complete suite.
- After each finished phase a local review copy is started from a clean worktree (`deploy/review_stack.py`) and the owner is told, in plain words, what to try.
- Synthetic data only in local tests. Production checks are read-only.
- No push, deployment or company switch without the owner's explicit instruction.
- Update `PROJECT_CONTEXT.md`, `README.md` and `CLAUDE.md` when the feature is complete.

## Outside this release

- Draft Invoices and stock locations for a company with the option.
- Switching the option on for a company that already has stock, and for an automatic serials company.
- Changing an item's kind after its first purchase.
- The choice by category, and optional serial boxes on a quantity line of a sale.
- Moving quantity items between locations, average cost, fractional quantities and units of measure.
