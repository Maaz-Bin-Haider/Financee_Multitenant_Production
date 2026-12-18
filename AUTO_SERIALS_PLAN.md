# Financee automatic serials plan: enter stock by item, quantity and price, with serial numbers made and kept out of sight

Created 2026-12-14. Baseline: `main` at `809deae`. Status: **the owner approved this plan, its recommended answers and the start of Phase 1 on 2026-12-14.** Work is on the local branch `feature/auto-serials` in small commits, and nothing is pushed, deployed or switched on for a company until the owner says so.

## The request

A client company (company 4 in production, `tenant_company_4`) was shown a demo and wants:

1. **Linked expenses,** which already exist. Attaching expenses is switched on for the company today.
2. **Purchases by item, quantity and price,** with no serial numbers.
3. **Sales by item, quantity and price.** A serial box on the sale is optional.
4. Only this company works this way. **No other company may be disturbed.**

The owner decided on 2026-12-14:

- The system makes a serial number for each piece bought and **keeps it hidden** from the company's users everywhere.
- A sale takes the **oldest pieces first** (first in, first out).
- After implementation, a **complete system test of every function** is required.
- Only the options switched on for the company need this treatment. Options that are off for it need no change.

### What the company has switched on (production, read-only, 2026-12-14)

- **On:** Dashboard (all widgets), Sales, Sale Returns, Purchases, Purchase Returns, Payments, Receipts, Contra Entry, Items, Parties, Opening Stock, Opening Cash, Owner Equity, Month-End Close, Spotlight, document and report PDFs, CSV export. Accounts Reports: all seven. Stock Reports: Stock Report, Stock Serial Wise, Serial Ledger, Item History, Stock Worth, Item Last Purchase, Items Last Sale. Monthly Reports: Income Statement. Sales Reports: Sales Summary, Sale-wise Profit, Sales Trend Dashboard, Invoice Register. Linked expenses: attaching on, shipping on purchase bills off.
- **Off:** Draft Invoices, Team Activity, Report Email, Attachments, Item Detail, the three Serial Ledger variants, Company Position, Product and Customer Profitability, Sales by Product and by Customer, shipping on purchase bills, invoice allocation, walk-in payments, stock locations.
- The company was reset to a new company's state on 2026-12-14 and holds no documents.

## How it works today

These points were read from the code on the baseline commit.

- **Every piece of stock is one row in `purchaseunits`,** and its serial number is unique within the company (`purchaseunits_serial_number_key`). Stock, cost, returns and most reports count these rows.
- **A purchase** (`create_purchase`) receives lines of item name, quantity, price and a list of serials, and writes one piece and one IN stock movement per serial. Opening stock (`create_opening_stock`) does the same under the opening stock vendor, dated on its as-of date, and refuses a line without serials.
- **A sale** (`create_sale` → `create_sale_records`) takes each listed serial out of stock into `soldunits` and writes an OUT movement. It checks quantity against the serials only when serials are sent: **a sale line with a quantity and no serials is accepted but takes nothing out of stock and records no cost.** Serials cannot simply be made optional.
- **Cost of goods sold** (`rebuild_sales_journal`) is the sum of the purchase prices of the pieces sold. Choosing the oldest pieces makes the cost first in, first out, with no change to the journal builders.
- **A purchase edit** (`update_purchase_invoice`) compares the bill's serials with the submitted ones by their text: it keeps, adds and removes, and `validate_purchase_update2` refuses removing a piece that was sold or returned.
- **A sale edit** (`update_sale_invoice`) releases all the invoice's pieces and sells the submitted list again. A sale with return history cannot be changed.
- **A customer return** (`create_sale_return` → `sale_return_core`) takes serials. Each must have been sold to that customer; it returns at the sold price and the piece's cost, dated today.
- **A return to a vendor** (`create_purchase_return`) takes serials. Each must be in stock and bought from that vendor; it is dated today.
- **Linked expenses** attach a paid expense to a purchase bill, an opening stock load or a single serial. A bill-level link is shared over the bill's pieces equally or by purchase value. The sale screen's below-cost warning compares the price with the final cost of the entered serials.
- **The screens are built around the serial.** On the purchase and opening stock screens the quantity is read-only and equals the serials typed; the opening stock request has no quantity field at all. On the sale screen the serial is typed first and fills in the item. Both return screens are entered by serial only.
- **Database refusals often name the serial,** and the views pass them to the user as worded.
- **Every document view passes through `tenancy/capabilities.py`,** which refuses a request carrying any key of the retired family (`variant_id`, `warehouse_id`, `source_sale_line_id`, `source_purchase_line_id`, `counted_quantity` and their siblings). New requests must not use those names.
- **Per-company options** (invoice allocation, linked expenses, stock locations) keep their setting in the company schema, are off until switched on, have a switch on the admin company page (`tenancy/company_modules.py`), and change pages only through template tags that render nothing for a company without the option, so those pages stay byte-identical.
- **The retired quantity family's names are refused by the serial-only audits:** the tables `fifo_layers`, `fifo_allocations`, `stock_movements`, `stock_balances`, `warehouses`, `products` and others, the functions `quantity_create_sale` and its siblings, `/quantity-*` routes, and 14 permission codenames. Matching is by exact name.

## Relation to the serial-only rule

`CLAUDE.md` says Financee is serial-only and that no inventory-mode concept may be reintroduced. This design keeps the serial engine whole: every piece still has a serial, every existing function still does the work, and nothing of the retired quantity family returns. What changes is how this company enters and sees stock. The owner decides that this is acceptable (decision 0). If approved, `CLAUDE.md`, `README.md` and `PROJECT_CONTEXT.md` gain a paragraph saying so, and no feature key or object name uses the reserved `quantity` prefix.

## Proposed design

### Rule

- **The serial engine stays; the numbers are made by the system and hidden.** Every purchase, sale, return and edit of a company with the option on is turned into today's serial request by new database functions, which then call the existing functions unchanged.
- **Accounting is unchanged.** The same posting functions write the same journals. The only effect on figures is that the cost of a sale is that of the oldest pieces in stock.

### Acceptance example

1. Opening stock: 5 phones of item "A10" at 30,000 on 1 December.
2. Purchase bill: 10 more "A10" at 32,000 on 10 December.
3. Sale: 7 "A10" at 40,000, with the optional serial box filled for one line. The sale takes the 5 opening pieces and 2 of the bill's pieces. Cost of goods sold is 5 × 30,000 + 2 × 32,000 = 214,000. The invoice PDF shows item, quantity, price and the typed note, never a generated number.
4. Customer return: 2 "A10" from that invoice. The 2 pieces taken last (from the 10 December bill) come back at 32,000 each.
5. Return to vendor: 3 "A10" from the 10 December bill.
6. Stock Report shows 7 "A10" (5 + 10 − 7 + 2 − 3). Stock Worth shows them at 32,000 each.

### Rules

| Action | What the user enters | What the system does |
| --- | --- | --- |
| Purchase | Vendor, date, item, quantity, price per line | Makes one hidden serial per piece and calls `create_purchase` |
| Opening stock | Item, quantity, price, as-of date | Makes the serials and calls `create_opening_stock` |
| Sale | Customer, date, item, quantity, price, optional serial note per line | Under a company lock, picks the item's oldest pieces in stock (bill date, then bill number, then bill line, then piece; within a bill line a piece a customer returned goes last) and calls `create_sale`; stores the note |
| Purchase edit | New quantities and prices | Keeps the bill's pieces; adds new ones, or removes pieces still in stock, newest first; refuses in quantities ("3 of "A10" on this bill are already sold, returned or held on a draft, so its quantity cannot go below 3.") and calls `update_purchase_invoice` |
| Sale edit | New quantities and prices | Keeps the pieces already on the invoice (same cost); adds oldest pieces, or gives back the last picked; calls `update_sale_invoice` |
| Customer return | Customer, invoice, item, quantity | Returns that invoice's pieces, last picked first, up to what is still returnable; calls `create_sale_return` |
| Return to vendor | Vendor, bill, item, quantity | Returns that bill's pieces still in stock; calls `create_purchase_return` |
| Return edits | New quantity | Works out the pieces and calls `update_sale_return` or `update_purchase_return` |
| Deletes | As today | Unchanged; they work by document number |

Every refusal is worded in items and quantities. A generated serial never appears in a message.

### What the company's users see

Generated serials are never shown on a screen, popup, PDF, CSV, error message or search result. The screen-by-screen list of what changes is in **Screens and outputs** below.

### Reports for the company

| | Reports |
| --- | --- |
| **Unchanged** | Cash Ledger, Trial Balance, Accounts Receivable, Accounts Payable, Bank Accounts, Income Statement, Stock Report, Item Last Purchase, Items Last Sale, Sales Summary, Sales Trend Dashboard, Invoice Register, dashboard |
| **Same figures, serial details taken out** | Party Ledger and Detailed Ledger (a linked expense's description names the bill and item instead of serials; the Detailed Ledger's invoice panel and PDF list item and quantity instead of serial chips), Linked Expenses (no serial filter or serial targets) |
| **One row per item or line instead of per piece** | Stock Worth (quantity, cost and linked expenses per item and bill price), Item History (per document line), Sale-wise Profit (per invoice line) |
| **Hidden for the company** | Stock Serial Wise and Serial Ledger. They are switched on for the company today but have nothing to show without serials; they are hidden while the option is on, whatever their switch says |

Every reshaped report keeps its PDF and CSV. The existing report functions are not changed; the reshaped forms come from new `auto_serial_*` readers, as linked expenses did for Stock Worth.

### Per-company switch

- Off for every existing and new company.
- **Switched on only for an active company that has no purchase, opening stock, sale or return yet,** so generated and real serials never mix. **Switched off only while that is still true** (decision 6).
- While it is on, the admin and the terminal commands refuse to switch on the options that work on specific pieces: Draft Invoices, stock locations, shipping on purchase bills and invoice allocation. While any of them is on, the option itself is refused. Linked expenses can be on with it. Options that are off today need no other change.
- A switch on the admin company page, in the "Features — Invoice allocation, linked expenses, stock locations, automatic serials" section, through `tenancy/company_modules.py`. A management command `auto_serials status|enable|disable --company-id <id> --actor --reason` gives the same from a terminal.

### Storage

New patch `tenancy/sql/add_auto_serials.sql`, registered for rollout and provisioning and applied at container start after the stock locations patch. Tenant schema version stays 6.

- `auto_serial_settings` (one row: on or off) and `auto_serial_settings_history` (who changed it, when and why).
- `auto_serial_sale_notes`: the optional serial note of a sale line, keyed by the sale line.
- `auto_serial_number_seq`: the sequence behind generated serials. A generated serial is `AS-` and ten digits; the generator skips any number already present.
- Functions `auto_serial_*` for each row of the Rules table, the previews the screens need (stock available, cost of the pieces a sale would take, returnable quantities), and the report readers.

### What does not change

- No existing table is altered. No existing function, view or trigger body is replaced, and no trigger is added.
- For a company without the option, every page, request and response stays byte-identical; the new screen parts are template tags that render nothing.
- `create_purchase`, `create_sale`, the edit and return functions, the journal builders and every existing report function keep their definitions.

## Screens and outputs

Every place where a serial is entered or shown on what the company uses, mapped from the code on the baseline commit, and what it becomes for a company with the option. For any other company each stays exactly as it is.

| Screen or output | Today | With the option |
| --- | --- | --- |
| Purchase entry (`static/js/purchasing_script.js`, `purchase/views.py`) | Serial and comment pairs, bulk paste and a live "already in stock" check; quantity read-only, equal to the serials | Item, editable quantity, price; no serial controls and no live check |
| Purchase reopen and edit (`get_purchase`) | Returns each line's serials, rebuilt as inputs | Returns item, quantity and price only; generated serials never leave the server |
| Purchase refusals | Lists of sold, returned or reserved serials | "N of these pieces are already sold or returned" per item |
| Purchase PDF | Serials two per line with comments | Item, quantity, price |
| Linked expenses on the bill | Per-serial cost table | Per line: quantity, purchase price, linked expenses, final cost |
| Opening stock entry and details (`static/js/opening_stock_page.js`) | Serial pairs and bulk paste; details show serial chips and a sold flag | Item, quantity, price; details show quantity and quantity sold |
| Sale entry (`static/js/sales_script.js`, `sale/views.py`) | Serial typed first, item filled from it; single and bulk serial lookups; messages name the serial | Item chosen from the item list, quantity with the available stock shown, price and an optional serial note; serial lookups refused for the company |
| Below-cost warning (`landed_cost/selling.py`) | Final cost of each entered serial | Final cost of the pieces the sale would take, per line |
| Sale reopen, edit and PDF | Serials as inputs; PDF prints them four per line | Item, quantity, price and the note |
| Sale Return (`static/js/sale_return_script.js`) | Entered by serial; item and price filled from it; PDF has a Serial column | Customer, invoice, item, returnable quantity; PDF by item and quantity |
| Purchase Return (`static/js/purchase_return_script.js`) | Entered by serial; PDF has a Serial column | Vendor, bill, item, quantity in stock; PDF by item and quantity |
| Linked expenses attach screen (`landed_cost/`) | Bill found by number, vendor, date or any serial; bill preview with a Serial column; a "particular serials" target; history names serial targets | Bill or opening stock load found by number, vendor or date; preview by line; no serial target |
| Stock Reports page | Stock Serial Wise, Serial Ledger, Item History and Stock Worth show serials; Linked Expenses has a serial filter | As in the reports table above |
| Sale-wise Profit | Serial column, also in PDF and CSV | One row per invoice line |
| Party Ledger, Detailed Ledger | Linked-expense descriptions name serials; Detailed Ledger shows serial chips in the invoice panel and PDF | Bill and item named; item and quantity instead of chips |
| Spotlight | A "Serials" result group and serial report links | No serial group or links; sale notes searchable |
| Dashboard, Items, Parties, Cash Ledger, Sales Summary, Trend, Invoice Register | No serial shown | Unchanged |

Two safeguards apply across all of them:

- The `auto_serial_*` functions check stock and returnable quantities first, so the existing functions' serial-naming refusals are not reached. As a last line, a company with the option never receives a message containing a generated serial: the views replace it with a general sentence and log the original.
- New request fields use none of the names refused by `tenancy/capabilities.py`.

## Owner decisions

| # | Decision | Outcome |
| --- | --- | --- |
| 0 | This keeps the serial engine and is not the retired inventory mode | **Accepted with the plan, 2026-12-14.** |
| 1 | Serials made by the system, and hidden | **Decided by the owner, 2026-12-14: hidden everywhere.** |
| 2 | Which pieces a sale takes | **Decided by the owner, 2026-12-14: oldest first.** |
| 3 | The optional serial on a sale | **Accepted with the plan, 2026-12-14:** a note per line, printed on the invoice and found by Spotlight, not matched to stock. |
| 4 | Which pieces a customer return brings back | **Accepted with the plan, 2026-12-14:** from the chosen invoice, the last picked first. |
| 5 | Return to vendor | **Accepted with the plan, 2026-12-14:** the user picks the bill, so the return is at that bill's price. |
| 6 | When the option can be switched | **Accepted with the plan, 2026-12-14:** on and off only while the company has no stock documents. |
| 7 | Stock Serial Wise and Serial Ledger | **Accepted with the plan, 2026-12-14:** hidden automatically while the option is on. |
| 8 | Linked expense on a single piece | **Accepted with the plan, 2026-12-14:** not offered; a purchase bill or an opening stock load as today. |
| 9 | Options that work on specific pieces (Draft Invoices, stock locations, shipping on bills) | **Accepted with the plan, 2026-12-14:** refused while the option is on. Invoice allocation was added in Phase 2: its return step works by serial. |
| 10 | Return dates | **Accepted with the plan, 2026-12-14:** as today, the day of entry. |

## Phase 1 · Design and baseline

1. Record the owner's decisions.
2. Check every new name against the serial-only audits, the retired-schema detection and the historical permission catalogue.
3. Build the continuity fixture on the baseline commit with `tests/auto_serials_baseline.py`, wrapping the stock locations tool: two active companies, a suspended company, a company without members and a fresh company, with every document type, linked expenses and stock locations data.
4. Capture the baseline: table fingerprints, definitions and the response of every report, purchase, opening stock, sale and return request for each company. Run the complete suite on the baseline commit.

**Exit criteria.** Decisions recorded, no name collides with a retired one, and the baseline can be reproduced.

### Local implementation baseline (2026-12-14)

- **Baseline commit:** `ee78775`. It is `main` at `809deae` plus the production notes, this plan and the continuity tool. It changes no application code and no tenant SQL. The tool's two later fixes (the transfer's id key and the per-request values below) touch only the tool.
- **Environment:** an isolated review stack built from a clean checkout of that commit, with PostgreSQL 16 on 127.0.0.1: `python3 deploy/review_stack.py start --project financee_review_regression_asbase --port 8211 --mail-port 8212`.
- **Suite on the baseline:** `python3 deploy/review_stack.py test --project financee_review_regression_asbase` passed all 43 modules: the 39 suite modules, the four serial-only phase checks run by the same runner, and 109 of 109 HTTP checks.
- **Fixture:** the data the suite leaves behind, plus `python tests/auto_serials_baseline.py seed`. That is the landed cost and stock locations fixtures and, in each of the two active review companies, a new item bought on two bills at two prices, a bill and a sale with two lines, an edited bill (new price, one piece added, one unsold piece removed), an edited sale (one piece swapped, new price), an edited customer return and an edited return to a vendor. The first active company also has stock locations switched on, with two locations and a transfer of two pieces, one of them received.
- **Capture:** `python tests/auto_serials_baseline.py capture` records, for each of the five company schemas, a row fingerprint of all 59 tables, about 1,380 definitions, the rows of every view, the serial ledgers of every serial and up to 1,044 responses, 3,225 in all. Besides the landed cost and stock locations sets these are the screens the work will change for a company with the option: both returns (summary, reopen, next and previous, serial lookups), opening stock, the linked expense attach page with its bill search, preview and serial check, Spotlight search, the item and party pickers and lists, and every stock location read. In the company with stock locations on these answer with data; with locations off the location reads are refused; the suspended company is refused everywhere; the fresh company is redirected; the company without members has no capture user.
- **Per-request values:** Spotlight's search answer carries a per-session `scope` and the linked expense page a fresh `request_key` on every load. The tool blanks both before hashing. With that, two captures taken one after the other compare with zero differences.
- **Comparison basis:** restoring the dump and restarting the unchanged baseline build shows 10 differences and nothing else: PostgreSQL writes the two draft status checks of each schema in a different but equivalent form, as it did for stock locations. Later phases are compared with that control capture, so the expected result is zero.
- **Kept outside the repository:** the three captures, a `pg_dump` of the fixture database and the suite log, in the session's working folder and in the Docker volume `financee_as_baseline`.

**How each later phase is checked.** Restore the dump, start the new build so that its startup applies the tenant SQL, capture again and compare with the control capture. The comparison must report nothing except new `auto_serial` objects, and every new table must be empty. Then the complete suite runs on the new build.

### Names checked (2026-12-14)

- **What the audits refuse.** The serial-only audits refuse 14 permission codenames (`view_warehouse`, `create_warehouse_transfer`, `view_physical_count` and their siblings), 15 table names (`fifo_layers`, `fifo_allocations`, `stock_movements`, `stock_balances`, `warehouses`, `products` and others), the `quantity_` functions, 5 routes, any feature key that starts with `quantity` or `purchase_reports.`, and the tenant SQL files `quantity_platform_controls.sql` and `quantity_reports_dashboards.sql`. The production audit treats a schema holding `tenant_schema_metadata` as the retired family. Every match is by exact name, except the feature key prefixes.
- **What the document views refuse.** `tenancy/capabilities.py` refuses a request carrying `variant_id`, `warehouse_id`, `source_warehouse_id`, `destination_warehouse_id`, `source_sale_line_id`, `source_purchase_line_id` or `counted_quantity`.
- **This feature's names.** Every table, sequence, view, function and index begins with `auto_serial`; the patch is `tenancy/sql/add_auto_serials.sql`; the app and management command are `auto_serials`; its read requests sit under `/auto-serials/`; generated serials begin with `AS-`. The option is a company setting kept in the company schema, like linked expenses, so it adds **no feature key**. The screens use the permissions they use today, so it adds **no permission codename**. No request field uses a refused name; sale lines go on carrying `item_name`, `qty` and `unit_price`.
- **Free.** On the baseline commit no file in the repository contains `auto_serial`, `auto-serials` or `add_auto_serials`.

## Phase 2 · Tenant storage, rules and switch

1. Write `add_auto_serials.sql`: tables, sequence, the `auto_serial_*` write functions for every row of the Rules table, the previews and the readers. Register it in `rollout_files` and `bootstrap_paths` and add its step to `deploy/entrypoint.sh`.
2. Add the `auto_serials` app with the management command and the admin company-page switch through `tenancy/company_modules.py`, including the refusals in the Per-company switch section.
3. Add `tests/suite/test_auto_serials.py` (every rule, cost of goods sold, refusals, concurrency of two sales of the last pieces) and `tests/suite/test_auto_serials_switch.py`.
4. Re-pin `tests/phase2_serial_runtime_removal_contracts.py`, and add the new tables to `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`.

**Exit criteria.** Fresh and upgraded companies hold the same objects with the option off. Installing twice changes nothing. With the option off, every fingerprint and response matches the baseline. With it on, the acceptance example gives the listed figures through SQL alone.

### Phase 2 record (2026-12-14)

- **Commits:** `588e769` (patch, registration, command, admin switch, SQL re-pin), `7428326` (tests and table sets) and `cf130fa` (the acceptance example, and the switch test on any fixture).
- **The patch** adds three tables, the number sequence and 32 `auto_serial_*` functions. It replaces nothing that exists and adds no trigger, and a contract in `tests/phase2_serial_runtime_removal_contracts.py` now holds it to that.
  - **Switch.** `set_auto_serial_settings` writes the setting and its history. It refuses while the company has a purchase, opening stock, sale, return or draft. Switching on is refused while stock locations, shipping on purchase bills or invoice allocation is on.
  - **Requests.** Each request is checked as lines of item, quantity and price (or invoice or bill, item and quantity), and turned into the serials the existing functions take: `auto_serial_create_purchase`, `auto_serial_update_purchase`, `auto_serial_create_opening_stock`, `auto_serial_create_sale`, `auto_serial_update_sale`, the two returns and their edits.
  - **Previews** give stock, the cost of the pieces a sale would take and what can be returned.
  - **Concurrency.** Every request takes one lock per company until it commits, so two sales cannot pick the same last pieces.
- **Changed from the plan:**
  - The `auto_serials` command sits with its sibling commands in `tenancy/management/commands/`. The `auto_serials` app arrives in Phase 3 with the first screen.
  - The report readers move to Phase 6, where their reports are built.
  - Invoice allocation joins the options that stay off (decision 9): its return step works by serial.
  - Draft Invoices is a feature switch kept on the company row, not in the company schema. So the admin form and the command refuse it, not the database.
- **Found while tracing.** The existing guard `assert_sale_invoice_has_no_returns` refuses to change or delete a sale that holds a piece a customer ever returned, in words that mention serials.
  - Within a bill line, where every piece costs the same, a sale takes a returned piece last. The cost stays first in, first out, and fewer sales get locked.
  - The guard's refusal is given again in items: "Sale invoice #N cannot be changed or deleted: a piece on it has been through a customer return."
- **Tests:**
  - `test_auto_serials.py` provisions its own company and drops it at the end. It covers numbering, oldest-first sales, notes, edits, both returns and their edits, every refusal, a piece held on a draft, two connections racing for the last pieces, the books and stock afterwards, a reinstall and the acceptance example. Every check passes, and no refusal names a serial.
  - `test_auto_serials_switch.py` covers the command, the admin company page and every refusal between options. It passes, as do the admin module switch, feature flag, company setup and the three other switch tests.
- **Against the baseline:**
  - A clean stack at `7428326` (`financee_review_regression_asp2`, ports 8231/8232) had the Phase 1 dump restored and was restarted. Startup applied the patch to all five company schemas.
  - Compared with the control capture, there are **0 differences**. Each schema has the three new tables, all empty, and nothing else changed.
  - All ten repository contract scripts pass.
- **Suite** (`python3 deploy/review_stack.py test` on that stack, over the restored fixture): 43 of 45 modules passed, including the four serial-only phase checks and 109 of 109 HTTP checks.
  - `test_auto_serials_switch.py` failed because it named a starting location for the fixture's first company, which already has one. That is fixed in `cf130fa`, and the module passes on the same stack. `cf130fa` also adds the acceptance example to `test_auto_serials.py`, which then passed 81 of 81 checks there.
  - `test_stock_locations.py` failed one check in the first company: "setting and correcting a bill's location changes no book, no stock and no stock report". The **unchanged baseline build fails the same check in the same way** over the same restored fixture, and the module passes twice when run again. It comes from running the module for the first time over this fixture, not from this work. It is left as it is and noted for the owner.

## Phase 3 · Purchase and opening stock screens

1. Quantity-only lines on the purchase screen (new, reopen, edit, delete) and the opening stock screen, through inline template tags.
2. The views send the company's requests to the `auto_serial_*` functions in the same transaction as today, including the linked expenses step.
3. Purchase and opening stock PDFs without serials.
4. Interface text in all five languages, `Alerts` helper, semantic theme tokens. HTTP tests; re-pin UI and view hashes.

**Exit criteria.** In Chrome, a bill and an opening stock load are entered, reopened, changed and deleted with no serial on screen or PDF; a reduction below the sold quantity is refused in quantities. Other companies' pages and requests match the baseline.

### Phase 3 record (2026-12-14)

- **Commits:** `9f56ab4` (the `auto_serials` app, the screens, translations and the re-pin) and `4ce56e3` (tests and CI).
- **The `auto_serials` app** holds the screen side and has no models.
  - `state.py` decides per request whether the option is on, translates the refusals that carry figures and drops any message that names a generated serial.
  - `purchase.py` and `opening_stock.py` turn lines of item, quantity and price into the Phase 2 requests, in one transaction with the bill's description and attachments.
  - `purchase/views.py` and `opening_stock/views.py` hand over to them only when the option is on. Other companies keep their code path unchanged.
  - The inline tag `{% auto_serials_lines %}` renders nothing unless the option is on. Otherwise it loads `auto_serial_lines.js` and `auto_serials.css`, which reshape the existing rows into item, price and quantity. No route was added.
- **What the company sees.**
  - The purchase screen takes item, price and quantity per line. Reopening, Previous and Next show quantities, and the PDF lists items and quantities.
  - Raising a quantity adds pieces and lowering it removes pieces still in stock. A reduction below what is sold, returned or held is refused in quantities, for example "2 of "A10" on this bill are already sold, returned or held on a draft, so its quantity cannot go below 2."
  - A bill with sold pieces cannot be deleted, and the refusal counts the pieces instead of listing them.
  - The opening stock screen takes item, cost and quantity. Its details show "5 in stock, 0 sold". The opening stock screen has no PDF.
  - The serial checks of both screens refuse such a company.
- **Changed from the plan:**
  - Item and party names typed in another case now match the existing item and party. Without this, `create_purchase` would have made a new item.
  - Refusals with figures are translated through `worded()` in `state.py`, which matches each one and fills in its figures. Urdu was checked in the browser.
  - The linked expenses panel on the purchase screen is left as it is until Phase 6, where linked expenses are reshaped. Shipping on purchase bills and stock locations stay off for such a company, so the bill's shipping and location steps never run.
- **Found while testing.** The purchase delete refusal of the existing engine lists the serials it blocks on. The new test caught it; the company now gets a count instead.
- **Tests:**
  - `tests/suite/test_auto_serials_http.py` provisions a company of its own. It covers bills (credit and cash), edits, deletes, opening stock loads, every line and header refusal, permissions and the view-only group, the serial checks, an Urdu refusal, more than thirty responses with no generated serial, and another company buying and reopening by serial. 49 of 49 checks pass.
  - `node tests/test_auto_serials.js`, added to CI, checks the line rules, the hooks and that the script holds no serial pattern. It passes, as do the ten other `node tests/test_*.js` scripts and the translation catalogue test.
  - `tests/phase2_serial_runtime_removal_contracts.py` is re-pinned for `purchase/views.py` and the 272 serial UI files. All ten repository contract scripts pass.
- **In the browser** (the review company on `financee_review_regression_asp2`):
  - A bill of 10 × A10 and 3 × COVER was entered, reopened and printed with no serial on screen, in the reopen response or in the PDF.
  - An opening stock load of 5 × A10 was entered and its details opened.
  - A sale of 7 × A10 through `auto_serial_create_sale` took the 5 opening pieces and 2 from the bill.
  - Lowering A10 to 1 was refused in quantities, and lowering it to 4 kept the 2 sold pieces. The books balanced afterwards.
  - Deleting the bill was refused with a count.
  - Both screens were checked in dark and light themes and at phone width, and the purchase screen in Urdu, right to left.
- **Against the baseline:** the Phase 1 dump was restored into the same stack and captured. Compared with the control capture there are **0 differences** across the five company schemas, including every recorded response.
- **Suite:** on the same stack, over the restored fixture, all 46 modules pass, including the four serial-only phase checks, the three automatic serial modules and 109 of 109 HTTP checks. `test_stock_locations.py`, which failed one check on its first run over this fixture in Phase 2 (on the baseline build too), passes.

## Phase 4 · Sale screen

1. Quantity-only lines with the available quantity, the optional serial note and the below-cost warning against the cost of the pieces the sale would take.
2. New, reopen, edit and delete; the sale PDF with notes and without generated serials.
3. HTTP and Node tests; re-pins.

**Exit criteria.** The acceptance example's sale gives its cost of goods sold; selling more than is in stock is refused in quantities; two users selling the last pieces at once give one success.

### Phase 4 record (2026-12-14)

- **Commits:** `127a3a8` (the sale screen, translations and the re-pins) and `b037988` (tests).
- **`auto_serials/sale.py`** holds the sale screen's side, and `sale/views.py` hands over to it only when the option is on.
  - A line is item, quantity, price and an optional serial note. The note is trimmed, kept to 200 characters and saved in line order.
  - Item and customer names typed in another case match the existing item and customer. A change passes the customer's stored name, because `update_sale_invoice` matches it exactly.
  - Before saving, each line's price is compared with what the pieces it would take cost (`auto_serial_sale_preview_json`). The comparison uses final cost when linked expenses are shown and raise it. A line at or below that cost asks, by item name, before saving, as the screen already did.
  - Bank payments on a cash sale are refused, because they belong to the walk-in payments option, which is off for such a company.
  - A sale reopens, and Previous and Next show, as item, quantity, price and note.
  - A sale whose pieces have been through a customer return cannot be changed or deleted, and the refusal names no serial.
  - The serial lookup and bulk lookup refuse such a company.
- **The screen.** The inline tag `{% auto_serials_lines "sale" %}` sends every item and its pieces in stock with the labels.
  - Each row gets an item search, which lists the items with their count in stock (those in stock first, the others marked "0 in stock" since 2026-12-18), and price, quantity and a "Serial (optional)" box.
  - Under the item the row shows "15 in stock". On a reopened sale it shows "8 more in stock", and when the lines ask for more than there is, "Only 3 available" in red.
  - The bulk serial paste is gone. The sale PDF prints the note under its item, broken into lines, where serials were.
- **Changed from the plan:**
  - A Phase 3 bug was found by reading and fixed: a bill changed with its vendor typed in another case failed, because `update_purchase_invoice` matches the vendor's name exactly. `purchase.py` now passes the stored name, and `test_auto_serials_http.py` checks it.
  - What a reopened sale holds is counted per sale, not per line. A removed line typed again is still told its pieces are available, and an item the sale holds is offered even when none are left in stock. Found in the browser.
  - A name still being typed, with no quantity, shows no stock line. Found in the browser.
  - The stock locations Node test pins the sale template line, so it was updated for the new tag.
- **Tests:**
  - `tests/suite/test_auto_serials_sale_http.py` provisions a company of its own and enters the acceptance example's stock on its screens. The sale of 7 takes the 5 opening pieces and 2 from the bill, and its cost of goods sold is **214,000** in the pieces and in the journal.
  - It also covers the below-cost questions against buying price and final cost, fourteen refusals before anything is saved, rights and the view-only group, a cash sale, reopening, raising and lowering a quantity and the pieces kept, deletion, the return guard, the lookups, two users selling the last 3 pieces at once (**one sale saved, the other refused in quantities**), an Urdu refusal, more than forty responses with no generated serial, and another company still buying, selling and reopening by serial. 45 of 45 checks pass. A copy of `sale.py` with the cost question and reopening broken fails 10 of them.
  - `test_auto_serials_http.py` passes 50 of 50. `node tests/test_auto_serials.js` passes, and so do the ten other Node tests, the translation catalogue test and the ten repository contract scripts.
  - `tests/phase2_serial_runtime_removal_contracts.py` is re-pinned for `sale/views.py` and the 272 serial UI files.
- **In the browser** (the review company on `financee_review_regression_asp2`, with the acceptance example's stock):
  - 7 × A10 at 40,000 with the note "IMEI 356712" and 5 covers were entered. The covers were refused: "Only 3 of "COVER" are in stock; this sale needs 5."
  - At 2 covers priced 400, below their cost of 500, the screen asked by item name, then saved. Cost of goods sold is 215,000: the 5 opening pieces, 2 from the bill and the 2 covers.
  - Reopened, the sale showed its lines and note, "8 more in stock", and no serial anywhere on the page. Raised to 3 covers, it saved.
  - The PDF printed both items and the note, with no serial.
  - Checked in dark and light themes, at phone width, and in Urdu, right to left, where a refusal came with its item and quantities.
- **Against the baseline:** the Phase 1 dump was restored into the same stack and captured. Compared with the control capture there are **0 differences** across the five company schemas, including every recorded response.
- **Suite:** on the same stack, over the restored fixture, 46 of the 47 modules pass, including the four automatic serial modules and 109 of 109 HTTP checks.
  - `test_stock_locations.py` failed one check on company 1: "setting and correcting a bill's location changes no book, no stock and no stock report".
  - That check also failed on the first run over this fixture in Phase 2, on the baseline build, which has no automatic serials code. Company 1 does not have the option.
  - Run again alone, the module passes 111 of 111 on all four companies. The cause of that first-run failure is not yet known.

## Phase 5 · Returns

1. Customer return: customer, invoice, item, returnable quantity. Return to vendor: vendor, bill, item, quantity in stock.
2. History, reopen, edit and delete for both; return PDFs.
3. HTTP tests; re-pins.

**Exit criteria.** Steps 4 and 5 of the acceptance example give the listed stock and cost; over-returning is refused in quantities.

### Phase 5 record (2026-12-14)

- **Commits:** `469d1b2` (the return screens, translations and the re-pins) and `dae34c7` (tests).
- **`auto_serials/returns.py`** serves both return screens. `saleReturn/views.py` and `purchaseReturn/views.py` hand every post to it, right after reading the request, only when the option is on.
  - `returnable` answers what the chosen customer can still return, by sale invoice and item, or what can still go back to the vendor, by bill and item. The party may be typed in any case. On a return being changed, its own pieces count as returnable.
  - A save takes lines of invoice (or bill), item and quantity and calls the create or update function in one transaction with the description, then the attachments.
  - A saved return keeps its customer or vendor. Walk-in refunds are refused, because they belong to the walk-in payments option, which is off for such a company.
  - A customer return is deleted only after the guard below. A return reopens, and Previous and Next show, as lines with price and amount. The serial lookups of both screens refuse such a company.
- **In the patch:**
  - `auto_serial_assert_sale_return_changeable` holds a customer return whose pieces were sold again, or came back again on a later return, from being changed or deleted. The engine undoes a return through each piece's latest sale, which by then is another sale. The latest return of a piece returned twice can still be changed. The refusal is a count: "1 of this return's pieces has been sold again, so the return cannot be changed or deleted."
  - `auto_serial_sale_return_lines_json` and `auto_serial_purchase_return_lines_json` give a saved return as invoice or bill, item, quantity, amount, and price when every piece came back at one price. A piece returned twice is matched with its sales in turn.
  - Both returnable readers now carry that one price.
  - Over-returning is refused in quantities, counting every line of one invoice (or bill) and item together: "Invoice #1 has only 5 of "A10" left to return."
- **The screen.** The inline tags `{% auto_serials_lines "sale_return" %}` and `"purchase_return"` load `static/js/auto_serial_returns.js`.
  - Each row becomes a search over the party's returnable lines, such as "Invoice #1 · 2025-12-12 · A10" with "7 can be returned". Then come the quantity and the price, which is read-only.
  - Under the line it shows "7 can be returned", or "Only 2 can be returned" in red when the rows ask for more.
  - The totals read "Total Quantity" and the amount. The PDFs print invoice or bill, item, quantity and amount.
  - The history lists already showed only number, date, party and amount, so they are unchanged.
- **Changed from the plan:**
  - Two lines of one invoice and item were refused with what was left after the first line ("only 2"). The refusal now counts both ("only 5"). Found by the HTTP suite.
  - Typing "#12" in the search also found a bill dated 2025-12-10. "#" now matches the number. A chosen line's text, edited, still finds its line. Found by the Node test.
- **Tests:**
  - `tests/suite/test_auto_serials_returns_http.py` provisions a company of its own. It enters the acceptance example on its screens and finishes it:
    - the customer returns 2 A10, which come back at **32,000** each from the 10 December bill at the sale price of 40,000;
    - 3 go back to the vendor from that bill;
    - the Stock Report shows **7**.
  - It also covers:
    - over-returning refused in quantities on both screens;
    - eighteen customer and six vendor refusals before anything is saved;
    - rights and the view-only group;
    - reopening as lines, and raising, lowering and resaving a return with its pieces kept;
    - a changed party refused;
    - a cash sale's return to the cash account;
    - the sold-again guard on change and delete;
    - deletion of both kinds, the lookups and an Urdu refusal;
    - more than forty responses with no generated serial;
    - another company still returning and reopening returns by serial.
  - 65 of 65 checks pass. A copy of `returns.py` without the guard, the party check and the rights check fails 13 of them.
  - `test_auto_serials.py` adds the readers, the prices, lines counted together and the guard, and passes 93 of 93.
  - `node tests/test_auto_serials.js` adds the return line rules and hooks, and passes with the ten other Node tests. The translation catalogue test and the ten repository contract scripts pass.
  - `tests/phase2_serial_runtime_removal_contracts.py` is re-pinned for the tenant SQL, both return views and the 273 serial UI files.
- **In the browser** (a new review company on `financee_review_regression_asp2`, with the acceptance example's stock and a sale of 7 A10 and 2 covers):
  - The customer's lines were offered as "Invoice #1 · 2025-12-12 · A10, 7 can be returned" and the 2 covers.
  - 3 covers showed "Only 2 can be returned" in red. Saving was refused: "Invoice #1 has only 2 of "COVER" left to return."
  - 2 A10 saved. In the database they came back from the 10 December bill at cost 32,000 and price 40,000.
  - Reopened, the return showed its line and description, "7 can be returned" and no serial on the page. Raised to 3 and lowered to 2, it saved each time.
  - The PDF printed "Total Quantity: 2" and the line "#1 · A10 · 2 · 80000.00", with no serial.
  - 3 A10 went back to the vendor from "Bill #2 · 2025-12-10", which offered 10. The stock is **7 A10**, every journal balances, and the return reopens as its line.
  - Checked in dark and light themes, at phone width with no sideways scrolling, and in Urdu, right to left, where an over-return was refused with its invoice, item and count.
- **Against the baseline:** the Phase 1 dump was restored into the same stack and captured. Compared with the control capture there are **0 differences** across the five company schemas, including the recorded responses of both return screens.
- **Suite:** on the same stack, over the restored fixture, 47 of the 48 modules pass, including the five automatic serial modules and 109 of 109 HTTP checks.
  - `test_stock_locations.py` failed the same check as in Phases 2 and 4 on its first run over this fixture: "setting and correcting a bill's location changes no book, no stock and no stock report".
  - Run again alone, it passes 111 of 111 on all four companies. The cause is still not known.

## Phase 6 · Reports, dashboard, Spotlight and linked expenses

1. Stock Worth, Item History and Sale-wise Profit by item or line for the company, inside the existing Stock Reports and Sales Reports pages, with PDF and CSV.
2. Stock Serial Wise and Serial Ledger hidden, and their requests refused, for the company.
3. Party Ledger and Detailed Ledger: linked-expense descriptions by bill and item, and the Detailed Ledger's invoice panel and PDF by item and quantity, for the company. The Linked Expenses report without serial filter or targets.
4. Every other report, the dashboard widgets and CSV exports checked again for serials.
5. Spotlight: no serial results for the company; sale notes searchable.
6. Linked expenses attach screen: bill and opening stock load only for the company.

**Exit criteria.** No generated serial appears anywhere for the company, checked by screen, PDF, CSV and a database search of every response; other companies' reports match the baseline byte for byte.

### Phase 6 record (2026-12-14)

- **Commits:** `ebc748c` (the reports, Spotlight and linked expenses, translations and the re-pins) and `ac91c8d` (tests).
- **Hidden reports.** Stock Serial Wise, the four Serial Ledgers and Item Detail list serial numbers, so they are hidden for the company whatever their switches say.
  - `auto_serials.state.HIDDEN_FEATURES` reaches the page's feature map through the context processor, so their buttons are not drawn.
  - The middleware refuses their requests: a data request gets 403, and opening the page goes to the first report left (the Stock Report).
  - Spotlight leaves them out of its pages and has no serial results at all.
- **Reports by item and line.** The views read new functions of the patch only when the option is on. No existing report function changed.
  - `auto_serial_stock_worth`: Stock Worth with one row for each bill line in stock, oldest first: bill, bill date, pieces, purchase price, purchase value and the running totals, with linked expenses and final cost when they are shown.
  - `auto_serial_item_history`: Item History with one row for each document line: document, counterparty, quantity, price and the serial typed on a sale line.
  - `auto_serial_sale_wise_json`: Sale-wise Profit with one row for each sale line, returned pieces left out, with the report's own totals.
  - `auto_serial_detailed_ledger2`: the Detailed Ledger with each bill, sale and return by item and quantity (`auto_serial_ledger_details`), on screen and in its PDF, a sale line with its typed serial. The ledger rows themselves are unchanged.
  - The Party Ledger needed no change: once a piece cannot be a target, its linked-expense descriptions name bills only.
- **Spotlight** finds a sale by a serial typed on one of its lines (`auto_serial_noted_sales`), as well as by number, party and date.
- **Linked expenses.**
  - An expense attaches to a bill or an opening stock load only. `auto_serial_save_landed_cost_links` refuses a piece with "With automatic serials, an expense is attached to a purchase bill or an opening stock load.", and the serial lookup refuses too.
  - Bills are found by number, vendor or date, never by a serial on them (`auto_serial_find_bills_json`).
  - Added 2026-12-16 on the company's request: the final cost of one piece on the bill panel, Stock Worth and Item History (`auto_serial_piece_cost`, `auto_serial_stock_worth_costs`, `auto_serial_item_history_costs`).
  - Added 2026-12-18 on the owner's request: Item History names each linked expense of a purchase line with its voucher and the amount the line carries (`auto_serial_item_history_expenses`, from `auto_serial_item_history_lines`). Stock Worth leaves out the item number, market price and running totals and gets a totals row at the end; Stock Summary leaves out the item number and the drafts column.
  - Added 2026-12-18 on the owner's request: the bill panel reads as a sum. The bill's purchase cost + linked expenses = final cost first, the expenses with their total, then each line's purchase price + expense per piece = final cost per piece, always open, as small cards on a phone, with a shorter note. Only the screen changed.
  - Added 2026-12-18 on the owner's request: Linked Expenses in seven columns, each voucher and bill linked to its own screen, an "Items" row under a voucher with its bills' items, "Attach the rest" for what is left, one set of PDF and CSV buttons, and cards on a phone (`auto_serial_linked_expense_bills_json`).
  - The attach preview and a bill's costs come by line: `auto_serial_preview_json` and `auto_serial_bill_cost_json`. The bill panel shows each line's quantity, purchase price and cost, linked expenses, final cost, and where its pieces are now ("7 In stock · 3 Returned to vendor").
  - The Linked Expenses report has no serial filter, and the cost of one piece is refused.
- **On the pages.**
  - `{% auto_serials_reports "stock" %}` and `"sales"` follow each page's own script and load `static/js/auto_serial_reports.js`. It names the new columns and gives Sale-wise Profit its columns by line, escaping the typed text.
  - The attach screen, the stock reports subtitle ("Item history, stock worth & more") and the sales summary's subtitle ("returned pieces excluded") are worded for pieces.
  - Other companies' pages render as before.
- **Changed from the plan:**
  - The attach preview showed a line's purchase price under "Purchase cost", beside its quantity. It now shows the line's cost, as the bill panel does. Found in the browser.
  - The Sale-wise Profit invoice column had no heading, because the script read a label the server did not send. Found by the Node test.
  - The stock reports subtitle and the sales summary still named serials. Found in the browser.
  - The stock page's tag sits after `stock_reports.js`, not beside the linked-expense and location tags, because two existing tests pin that line.
- **Not changed:** report emails still send `sale_wise_profit_json`, by serial. They are outside this release and off for the company.
- **Tests:**
  - `tests/suite/test_auto_serials_reports_http.py` provisions a company of its own and enters the acceptance example on its screens, with a serial typed on the sale line and 1,300 of freight attached to the bill. It then checks:
    - the six reports hidden, their requests refused and their page sent on;
    - Stock Worth: 7 A10 at 32,000 with 700 of freight and 2 covers;
    - Item History and Sale-wise Profit by line, with the reports' own totals;
    - the Detailed Ledger by item;
    - Spotlight finding the sale by its typed serial and listing no serial;
    - the attach screen, preview, bill costs and report by line, a piece refused, and the refusal in Urdu;
    - more than ninety responses with no generated serial;
    - another company still listing and reading its serial reports.
  - 38 of 38 checks pass. A copy without the middleware's refusal and Spotlight's serial guard fails 4 of them.
  - `test_auto_serials.py` compares each new reader with the report it stands in for, for four parties, with and without linked expenses. It passes 120 of 120.
  - `node tests/test_auto_serials.js` covers the reports script and the Detailed Ledger hooks, and `tests/test_landed_cost.js` covers the bill lines. All eleven Node tests pass, as do the translation catalogue test and the repository contract scripts.
  - `tests/phase2_serial_runtime_removal_contracts.py` is re-pinned for the tenant SQL and 275 serial UI files.
  - A probe of 97 responses for one such company found a generated serial in 18 before this phase and in none after it.
- **In the browser** (a review company on `financee_review_regression_asp2`, with the acceptance example, a serial typed on the sale and both returns):
  - The stock reports listed Stock Report, Item History, Stock Worth, Item Last Purchase, Items Last Sale and Linked Expenses.
  - Stock Worth showed 7 A10 from bill 2 at 32,000 and 2 covers.
  - Item History showed the opening load, the bill and the sale of 7 with "IMEI 356789012345678".
  - The freight was found by date, previewed by line (A10 10 · 320,000 · 1,000; COVER 3 · 1,500 · 300) and attached. The bill panel showed the lines and their states.
  - Sale-wise Profit showed A10 5 · 200,000 · 150,000 with the typed serial, and COVER 1 · 900 · 500, totalling 6 pieces and 50,400 profit.
  - The Detailed Ledger and its PDF showed the sale and the return by item and quantity.
  - Checked in dark and light themes, and at phone width in Urdu, right to left: the translated subtitles, Sale-wise Profit, Spotlight finding the sale by "IMEI 3567", and the Linked Expenses report with no serial filter.
  - No page held a generated serial.
- **Found, not changed (before this work):**
  - At phone width the sales reports page is wider than the screen for every company: the Sales Summary is 397 px and the Invoice Register 460 px on a 375 px screen, because the table's wrapper grows instead of scrolling. Sale-wise Profit by line is 921 px.
  - The page's text cells are not escaped for other companies.
  - Both return screens date a new return today whatever date is sent, as the serial screens do.
- **Against the baseline:** the Phase 1 dump was restored into the same stack and captured. Compared with the control capture there are **0 differences** across the five company schemas.
- **Suite:** on the same stack, over the restored fixture, 48 of the 49 modules pass, including the six automatic serial modules and 109 of 109 HTTP checks.
  - `test_stock_locations.py` failed one check on company 1 on its first run over the fixture: "setting and correcting a bill's location changes no book, no stock and no stock report". Run again alone, it passes 111 of 111 on all four companies.
  - The Phase 1 baseline run of `main`, before any of this work, fails the same check on the same company over the same fixture, so the flake predates automatic serials.

## Phase 7 · Complete system test: local, CI and isolated staging

The owner requires a full test of every function. No production deployment is requested until every item has passed on the exact release commit.

| Test area | Required coverage |
| --- | --- |
| Every function switched on for the company | Purchase, opening stock, sale, both returns, every edit and delete, payments, receipts, contra, opening cash, owner equity, month close, items, parties, every switched-on report with PDF and CSV, dashboard, Spotlight, linked expenses |
| Rules | Every row of the Rules table, oldest-first order across opening stock and several bills, keep-the-same-pieces on edits, refusals in quantities |
| Accounting | Journal balance, Trial Balance, party balances, cost of goods sold equal to oldest-first by hand, Stock Worth equal to the remaining pieces' cost, linked expenses in final cost |
| Hidden serials | No generated serial in any screen, PDF, CSV, message or search result |
| Switch and isolation | Off for existing and new companies; refused on a company with documents; refusals of draft invoices, stock locations and shipping on bills; two companies with different settings side by side |
| Whole-system regression | Every module of `tests/suite/run_all.py` (43 at Phase 1 and 50 now, with the four serial-only phase checks), `test_system.py`, `test_http.py`, `test_transaction_lifecycle_deep.py`, every Node test and every repository contract, with the option off and on |
| Every screen by hand | A Chrome pass over every screen the company uses, in five languages, both themes, phone and desktop widths |
| Load | A bill of 2,000 pieces, a sale of 500 and the reports over 20,000 pieces, compared with baseline timings |
| Upgrade and recovery | Upgrade of a populated database, restart, fresh provisioning, encrypted backup restore, and the previous image started on the upgraded database |

1. Run the focused tests and the whole-system regression with the option off and on.
2. Compare the Phase 1 fingerprints for companies without the option.
3. Start an isolated local review stack on the exact commit with a synthetic company that has the option and the same switches as the client, and hand it to the owner with a checklist. Stop for the owner's review.
4. After the owner authorizes a push, require the full CI workflow on the exact release commit.

**Exit criteria.** Everything above is green; the owner has checked the acceptance example by hand.

### Phase 7 record (2026-12-15)

- **Release candidate:** `2ed26eb`. Commits in this phase: `198fe5d` and `a69c94f` (the serial harnesses leave a company with the option to its own modules), `257c3ba` and `1a67442` (two load fixes), `2ed26eb` (the company module). `tests/AUTO_SERIALS_REVIEW.md` holds the full verification table, what was found, what is not covered and the owner's checklist.
- **Load fixes.**
  - Bills after the first, in one connection, slowed to 680 ms against 45 ms by serial: the check for numbers already taken kept a plan made when the table was small. `auto_serial_new_serials(count)` now makes a bill's or a load's numbers in one query planned on every call; `auto_serial_next()` asks it for one. Bills now take 49 to 59 ms in order, against 43 to 50 ms by serial.
  - The bill's cost panel read each piece twice: 260 ms for 2,000 pieces against 113 ms by serial, now 114 ms with the same answer.
  - The patch now defines 45 `auto_serial` functions; the Phase 2 record lists 32, before the screens, returns and reports added theirs.
- **Harnesses.** `test_system.py`, the deep lifecycle harness and the suite's serial modules found the company with the option and entered serials on it, which its screens refuse. They now skip it with a line that says why (`_harness.uses_automatic_serials`, `serial_tenants`, `discover_tenants(serial_only=...)`), and the suite's `test_http.py` picks a company without the option.
- **New module.** `tests/suite/test_auto_serials_company_http.py`: on a company with the client's switches, items and parties added and edited, opening cash, payments, receipts, a contra entry, owner equity and a month-end close around the acceptance example, with the balances, cost of goods sold and the Trial Balance, every switched-on screen and report opening and every switched-off feature refused. 20 checks.
- **Results** (each in the review file):
  - Against the Phase 1 control capture, the release build after its upgrade: 0 differences. The previous build on the upgraded database: 0 differences with the current capture tool.
  - Whole regression on the final build with the option off and on: 49 of 50 suite modules, `test_system.py` 0 failures, `test_http.py` 66 of 66, the deep harness passed. The client-like company was byte-identical before and after.
  - The deployment's own audit, restart, reinstall, encrypted backup restore, fresh provisioning, the additive upgrade check, every CI gate but arm64, the 31 static checks and the eleven Node tests: passed.
  - Browser: 660 loads and 2,700 states with the option on, 264 loads without it; no fault and no generated serial.
- **Found, not changed:**
  - `test_stock_locations.py` fails "setting and correcting a bill's location changes no book, no stock and no stock report" on company 1 on the first run over the Phase 1 fixture, under the previous build too, and passes when run again.
  - The creator badge on the purchase and sale screens cannot be read in the dark theme, for every company.
  - Closing a month with no activity leaves a journal entry without lines, for every company.
  - `test_feature_flags.py` leaves its companies behind.
- **Review stack:** `financee_review_regression_asreview` on port 8240, from a clean checkout of `2ed26eb`, with an empty Client Replica (company 4) for the owner's checklist. **Stopped here for the owner's review.** Nothing is pushed, deployed or switched on.

### Owner review record (2026-12-15)

The owner checked the review stack against the checklist and asked for three fixes, made
on the branch and recorded in `tests/AUTO_SERIALS_REVIEW.md` → Owner review:

- **A serial box for each piece on the sale.** `auto_serial_sale_notes` keeps one row per
  sale line and box (`piece`, 1 to the line's quantity). A request line sends `notes`, the
  boxes in order; a serial typed twice on one sale, in any case, is refused in its own
  words. The screen shows a numbered box for each piece of the typed quantity, stacked and
  scrolling, keeps what was typed when the quantity goes down and back up, moves to the
  next box on Enter and fills the boxes from a pasted column. The readers join a line's
  serials in box order (`auto_serial_line_notes`).
- **Column headings.** On the purchase, opening stock and sale screens the headings share
  the lines' grid, with a Remove column of fixed width.
- **Income Statement.** For a company with the option, `auto_serial_income_statement`
  answers the Monthly Reports Income Statement with the cost of goods sold in place of
  purchases, as the sales and customer returns posted it, and leaves month-end close
  entries out of cost and expenses. The page draws it through `auto_serial_reports.js`
  (`{% auto_serials_reports "monthly" %}`). `monthly_income_statement` is unchanged, so
  other companies' report is as before.
- The patch now defines 47 `auto_serial` functions.
- New text is translated for Urdu, Arabic, Hindi and Persian.

## Phase 8 · Production

1. Obtain production approval for the exact tested commit. Confirm a current backup and the rollback image.
2. Deploy with the option off for every company and check continuity through the deployment's own audit.
3. Switch the option on for company 4 from the admin page while it still has no documents. Check its first real purchase and sale against the client's own figures.
4. **Rollback.** An image without the feature ignores the new objects; the company's documents stay correct, but its screens would show the generated serials until the feature returns. Prefer fixing forward; the option cannot be switched off once the company has documents.

**Exit criteria.** The build is healthy, other companies' books match their pre-deployment state, and the client confirms the first documents.

### Production record (2026-12-15)

- On the owner's word `main` was fast-forwarded to `f78985d` and pushed. CI run 49391465014 passed every gate,
  and the owner approved the deploy: production runs `f78985d` with the option off for every company.
- The owner switched the option on for company 4 (Global Mobile Enterprise) from the admin page while it had no
  documents. Read-only check afterwards: `enabled: true`, no stock documents, no generated pieces. Linked expenses
  are on; Draft Invoices, stock locations, shipping on purchase bills and invoice allocation are off.
- Still open: the client's first real purchase and sale, checked against the client's own figures.

## Working agreement

- Local branch `feature/auto-serials` from `main`, small commits with tests and re-pins in the same commit.
- Each phase is checked the way landed cost and stock locations were: restore the Phase 1 database, start the new build, compare a capture with the baseline, run the complete suite.
- Synthetic data only in local and staging tests. Production checks are read-only.
- No push, deployment or company switch without the owner's explicit instruction.
- Update `PROJECT_CONTEXT.md`, `README.md` and `CLAUDE.md` when the feature is complete.

## Outside this release

- Draft Invoices, stock locations, shipping on purchase bills and report email for a company with the option.
- Choosing by hand which bill a sale takes from.
- Average cost instead of oldest first.
- Fractional quantities or units of measure: pieces stay whole numbers.
