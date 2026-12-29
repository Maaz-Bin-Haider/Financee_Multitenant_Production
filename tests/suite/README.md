# Full-System Test Suite (`tests/suite/`)

A fresh, comprehensive test suite covering **every** functionality and **every**
report of the Financee system. It was written from a first-principles reading of
the live tenant schema (functions, triggers, chart of accounts) and the Django
routes — independent of the older ad-hoc scripts in `tests/`.

Each module runs against **every active tenant schema** and asserts on real
state, real money (trial balance, party balances, COGS), and real reports —
not just that a call "did not error".

## Running

Inside the `web` container (the whole suite):

```bash
docker compose -f deploy/docker-compose.yml exec web python tests/suite/run_all.py
```

A single domain:

```bash
docker compose -f deploy/docker-compose.yml exec web python tests/suite/test_sales.py
docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web python tests/suite/test_http.py
```

`run_all.py` runs each module as its own process and prints a per-module
PASS/FAIL summary. Exit code is non-zero if any real check fails.

## Layout

| File | Covers |
|---|---|
| `_harness.py` | Shared harness: connection, per-tenant discovery, unique naming, business builders (party/item/purchase/sale/return/payment/receipt/contra), accounting assertions (trial balance, party balance, stock/serial state), and result recording (incl. `XFAIL`/`XPASS`). |
| `test_parties.py` | All party types, opening-balance accounting, expense-account creation, updates, lookups, balances. |
| `test_items.py` | Item create/update, lookups, stock-by-name, autocomplete. |
| `test_purchases.py` | Purchase create, Inventory/AP accounting, stock, fetch/navigation/summary, validated updates, delete guard. |
| `test_sales.py` | Credit + cash sales, AR/Revenue/COGS, updates, qty/serial guard, post-return mutation guards. |
| `test_returns.py` | Sale + purchase returns: create/update/delete, accounting reversal, stock restoration, every lifecycle guard. |
| `test_return_dates.py` | Both return screens save the date that is typed, journal included; a future date, or one before the sale or purchase of any piece, is refused and leaves nothing behind. |
| `test_corrections.py` | A purchase bill edited in a company without item number 1, the note of a saved receipt, payment or contra entry emptied, and the dashboard's expense and revenue figures against the invoices. |
| `test_undo_order.py` | What a later movement of a piece locks: customer returns, opening stock and sales changed or deleted only in order, every refusal naming the document to undo and writing nothing, notes left free, and a corrected purchase price reaching the returns of its pieces. |
| `test_split_payments.py` | Walk-in cash and bank allocations, exact journals and cash ledger, request retries, concurrent IMEI checkout and refunds, closed months, and immutable posted settlement destinations. |
| `test_split_payments_http.py` | Checkout permission and tenant isolation, invoice and refund payment detail, feature disable behavior, and reconciliation of Bank Accounts and trade balances. |
| `test_cash_movement.py` | Payments, receipts, contra: accounting, balances, navigation, history, guards. |
| `test_entry_groups.py` | Several amounts for one party: entries made, corrected and deleted together or not at all, journals and balances, which entries belong together, old screens refused, allocated and attached entries named in the refusal, and two people saving the same entries at once. |
| `test_entry_groups_http.py` | The Receipt, Payment and Contra screens saving several amounts: what each posts and answers, the permission each part of a correction needs, a refused form coming back as it was filled in, files on the first entry, the activity log and a refusal in Urdu. |
| `test_saving_screens_http.py` | One press of Save makes one entry on every screen that saves money or stock, two alike are still two, a refused save can be sent again, and a refused correction of a receipt, payment or contra entry stays on that entry. |
| `test_invoice_pdf_http.py` | What prints on the PDF of a sale invoice: the company's details and ready texts on the Settings page with their right, limits and old-page check; the note and texts of a sale saved, changed, kept through a changed or deleted text, refused with the sale, on a paid walk-in sale, on a sale with a returned piece and on a confirmed draft; the books the same with and without them; the switches off. The sale tests of the companies that sell by quantity check the note through `_invoice_notes.py`. How the PDF is drawn is in `tests/test_sale_invoice_pdf.js`. |
| `test_mobile_app.py` | The phone app's own addresses and its three locks (the server's switch, the company's tick, the person's right): what the start answer says in every state and that it gives nothing else away; that no other address passes the company and subscription checks; an app request without a session, with somebody else's or an old one refused in words the app can read; the website the same with and without the app; the tick on the admin's company page. The app itself is tested by `scripts/run_mobile_tests.sh`. |
| `test_mobile_sale_http.py` | A sale saved in the phone app and the same sale saved on the website, in two companies made alike, for each way of keeping stock (serial, quantity, mixed): the same answers, and afterwards the same content in every table. One press of Save makes one entry (sent twice, four times at once, after a lost answer, after a worker that died, a late copy); a sale changed or deleted meanwhile is not written over; one person's keys and documents are out of reach of everybody else; the lists the app's Sale screen is given are those of the website's page. Shared code in `_mobile_twins.py`. |
| `test_mobile_purchase_http.py` | The same for a purchase, with comments, the shipping on a bill and its location where a company has them. |
| `test_mobile_returns_http.py` | The same for customer returns and returns to a vendor: on credit, for cash, with a refund through the bank, by serial and by quantity, on the date typed. |
| `test_mobile_opening_stock_http.py` | The same for opening stock, and for moving the opening balance to the owner's capital, which happens once also from three phones at once. |
| `test_mobile_vouchers_http.py` | The same for receipts, payments and contra entries, which the website saves by a form and answers with a page: the app is told the same words. One amount and several in one save, corrected, partly taken out, deleted together, and refused from an old screen. |
| `test_mobile_links_http.py` | The same for allocations and linked expenses, which post nothing: the same links, history and refusals, each counted once, still removable after the switch is off; and the two pages given to the app as data hold what the website's pages hold, for the same people. |
| `test_mobile_drafts_http.py` | The same for draft bills: held, changed, released, cancelled, confirmed in parts, and a confirmed draft return; two phones that confirm one draft make one sale. The two other kinds of company are refused them in the app as on the website. |
| `test_mobile_transfers_http.py` | The same for stock locations: the list of locations, a transfer shipped, received in parts, undone, taken back; what each right may do; the page's data in the app; and that nothing is posted. |
| `test_mobile_masters_http.py` | The same for parties and items: added and changed with every field, names with the signs of a pattern, how an item's stock is kept; one save once, and nobody's change written over. |
| `test_mobile_reports_http.py` | The accounts reports, the lists of Invoices & Bills, the allocations and the linked expenses: the app gets the website's figures, for the same people, and none of another company's. |
| `test_mobile_stock_reports_http.py` | The stock, sales and monthly reports, where each piece is and what it cost: the app gets the website's figures, for the same people, and none of another company's. |
| `test_mobile_rare_jobs_http.py` | Opening cash, the owner's withdrawals and capital, closing a day and a month and opening the month again, and what the PDF of a sale prints: the same answers, books and records of activity as on the website, each counted once, nobody's change written over, for the same people. Team Activity itself is given to the same people with the same figures. |
| `test_mobile_files_http.py` | A picture and a PDF attached to each of the seven documents that can have them: the same files, answers and refusals as on the website, one save once, a file attached meanwhile not written over, the same people may open them, and none of another company's. |
| `test_mobile_apart_http.py` | Two companies with the same names, serials and numbers: somebody who may do everything in one asks all the website's addresses from the app for what is the other's. No answer holds a word of it, each is the answer about what nobody has, and nothing of it is changed. |
| `test_mobile_doors_http.py` | Every address of the website, asked by people with other rights in a company with other switches, chosen by chance but the same in every run: the app opens what the website opens for the same person, refuses the rest, reads the same and shows no generated serial. Nothing for somebody without a right, and nothing for anybody while the company, its tick, the right or the main switch is off. |
| `test_mobile_offline_http.py` | The phone app without a password and without internet: a PIN signs its own person in on its own phone only, five wrong ones end it, and so do another password, an account switched off and the admin's button for a lost phone; the website in the same browser still asks for the password; what a phone reads ahead is word for word what the website answers to the same person, never a save, never another company's; a ledger from any day on is the whole ledger cut there; how long a phone may do without the server. |
| `test_invoice_lists_http.py` | The Sales Invoices and Purchase Bills tabs of Invoices & Bills: the lists against the books, by date, party and number; one document with its serials, returns (a piece sold twice too), payments applied, linked expenses, cost and profit; who sees each; the company's switches; a company with and without Invoice Allocations. The report modules of the companies that sell by quantity check their lists through `_invoice_lists.py`. How the page works in the browser is in `tests/test_invoice_lists.js`. |
| `test_landed_cost.py` | Landed cost links: attaching whole and in part, equal and by-value shares with rounding, limits, stale-screen refusals, the safeguards on vouchers, bills and serials, the settings and their history, the cost readers and the Linked Expenses report, a books snapshot proving a link never posts, and two requests for a voucher's last amount. |
| `test_landed_cost_switch.py` | Both options off for a new company, independent switches across companies, a refused group changing nothing, and settings kept across a reinstall. |
| `test_landed_cost_http.py` | The attach screen and its lookups: searching, previewing, attaching, changing and removing with reasons, permissions and per-company screen switches, the offer on the Payment and Contra screens, and those pages staying as they were with attaching off. |
| `test_landed_cost_reports_http.py` | Cost breakdowns on the Serial Ledger, Stock Worth, the purchase bill and the Linked Expenses report (a tab of Invoices & Bills), who may see each, and the below-cost warning against final cost. |
| `test_landed_cost_purchase_shipping.py` | Shipping entered on a purchase bill: the three "Paid from" postings with exact journals and balances, edits, removal and deletion, the switched-off state, and the purchase requests with their permissions and refusals. |
| `test_landed_cost_lifecycle.py` | Returns, sales, resales, drafts, a closed month, invoice allocations and simultaneous saves on bills that carry both shipping and attached expenses; refused edits must leave links, vouchers and books as they were. |
| `test_stock_locations.py` | Stock location rules: the switch, the tracking rule, locations and the bill's location, shipping, receiving, undoing and cancelling with every refusal, sale and both returns, a serial removed from its bill, a reserved serial, and the books, party balances, cost of goods sold, stock, Stock Worth, stock reports and dashboard figures compared before and after every location action. |
| `test_stock_locations_switch.py` | The option off and empty for a new company, independent switches across companies, a refused group changing nothing, a location of one company out of reach of another, records kept when switched off, and settings kept across a reinstall. |
| `test_stock_locations_http.py` | The stock locations screen, the list of locations and the Location box on the purchase and opening stock screens: permissions, the view-only group, refusals, and those pages staying as they were with the option off. |
| `test_stock_locations_transfer_http.py` | Transfers through the real views: who is shown and allowed what, the serial check, every step with its refusals, a repeated request, a reused request key, two transfers sent at the same moment for one serial, and a cancellation that meets a receipt of the same piece. |
| `test_stock_locations_reports_http.py` | Locations on the stock reports and the serial ledgers, the Stock Transfers report, the panel on the Sale, Draft Invoice and Confirm Draft screens, who may see each, and the existing report responses compared byte for byte; follows the acceptance example step by step. |
| `test_stock_party_rules.py` | Two people returning one piece to the vendor, an item in other letters, the item of a piece that is sold, returned or reserved, a bill's shipping and location saved together, party types, opening entries and built-in cash parties, credit sales to customers only, a draft whose sale is deleted, a saved sale taking its own serials back, and one date for the server, the database and the screens. |
| `test_plain_refusals_http.py` | Every refusal a person can get, in plain words and with nothing saved: refunds to a customer and money back from a vendor, opening balances in both directions with decimals, texts and prices that are too long, emptied item boxes, the locked party of a return, dates before 2000 or in the future, the month close, the view-only group, the party and item lists, older history entries, recent transactions by kind, and badly written links. |
| `test_stock_locations_matrix.py` | Thirty-two document actions on a piece at its bill's location, in shipping and received elsewhere, against a model of where each piece must be; the posted figures compared with a run that has the option off; transfer corrections, refusals, a renamed location, and landed cost on moved pieces. |
| `test_auto_serials.py` | Automatic serials rules on a company of its own: numbering, oldest pieces first, sale notes, edits, both returns and their edits, the returns read back as lines, a customer return whose piece was sold again, every refusal worded in items and quantities, a piece held on a draft, two connections racing for the last pieces, the books and stock afterwards, a reinstall and the plan's acceptance example. |
| `test_auto_serials_switch.py` | The automatic serials command and admin switch: off for a new company, refused once the company has documents, refused alongside Draft Invoices, stock locations, shipping on purchase bills or invoice allocation, all-or-nothing groups and isolation between companies. |
| `test_auto_serials_http.py` | The purchase and opening stock screens of a company with automatic serials: entering, reopening, changing and deleting by item, quantity and price, every refusal, permissions and the view-only group, translated refusals, no generated serial in any response, and another company's serial screens unchanged. |
| `test_auto_serials_sale_http.py` | The sale screen of a company with automatic serials: the acceptance example's sale and its cost of goods sold, the below-cost questions against buying price and final cost, every refusal, permissions, reopening, changes that keep the pieces already sold, deletion, the serial lookups refused, two users selling the last pieces at once, a refusal in Urdu, no generated serial in any response, and another company still selling by serial. |
| `test_auto_serials_returns_http.py` | The two return screens of a company with automatic serials: the acceptance example's customer return of 2 A10 at 32,000 each and vendor return of 3, leaving 7 in the Stock Report, what each customer and vendor can return, every refusal with over-returning refused in quantities, permissions, reopening as lines, changes that keep the pieces already returned, deletion, a customer return whose piece was sold again kept as it is, a cash sale's return, the serial lookups refused, a refusal in Urdu, no generated serial in any response, and another company still returning by serial. |
| `test_auto_serials_reports_http.py` | The reports, dashboard, Spotlight and linked expenses of a company with automatic serials: the six serial reports hidden and their requests refused, Stock Worth by bill line, the final cost of one piece on the bill, in Stock Worth and in Item History, Item History by document line and Sale-wise Profit by sale line with the reports' own totals, the Detailed Ledger by item and quantity, Spotlight finding a sale by the serial typed on it and listing no serial, linked expenses attached to bills only and shown by bill line, a refusal in Urdu, no generated serial in any response, and another company's serial reports unchanged. |
| `test_auto_serials_company_http.py` | The rest of what the client company uses, on a company with the client's switches, the option and linked expenses on: items and parties added and edited, opening cash, payments, receipts, a contra entry, owner equity and a month-end close around the acceptance example, with the customer, vendor, cash, bank and freight balances, cost of goods sold and the Trial Balance checked; every switched-on screen and report opening, every switched-off feature refused, no generated serial in any response, and another company unchanged. |
| `test_auto_serial_items.py` | Items kept by quantity beside items kept by serial number, on a company of its own: the choice on an item and when it is fixed, typed serials that look generated refused, a bill, an opening stock load, a sale and both returns with both kinds of line, oldest pieces first, every refusal worded in items and quantities, and the books afterwards. |
| `test_auto_serial_items_http.py` | The item pages, the purchase screen and opening stock of such a company: the choice, lines of both kinds entered, reopened, changed and deleted, shipping per piece, permissions, and no generated serial in any answer. |
| `test_auto_serial_items_sale_http.py` | The sale screen of such a company: a sale with both kinds of line and its cost of goods sold, the stock shown on a line, walk-in bank and split payments, refusals, reopening and changes. |
| `test_auto_serial_items_returns_http.py` | Both return screens of such a company: scanned serials and quantity lines on one return, what can still be returned, refunds to the payment they came from, invoice allocation released, a return whose piece was sold again. |
| `test_auto_serial_items_reports_http.py` | The reports of such a company against the serial reports' own totals, the Income Statement by cost of goods sold, Spotlight, linked expenses, the report email, the draft screens hidden, every page and report swept for a generated serial, and the last check at the door. |
| `test_auto_serial_items_switch.py` | The command and the admin switch: off for a new company, refused once the company has documents, never with automatic serials, stock locations or Draft Invoices (asked either way round), with shipping on bills, linked expenses and invoice allocation, all-or-nothing groups and isolation. |
| `test_auto_serial_items_company_http.py` | The rest of what such a company uses, on a company with the option, shipping on bills, linked expenses, invoice allocation and walk-in payments: items and parties, opening cash, payments, a receipt, a contra entry, owner equity and month close around documents that each hold both kinds of line; the party balances, cash, cost of goods sold and the stock account worked out by hand, every piece in one state, every screen and report opened, a quantity refusal in four more languages, and no generated serial in any answer. |
| `test_opening.py` | Opening cash (singleton), opening stock loads, Opening-Balance→Capital reclassification. |
| `test_owner_equity.py` | Capital injections/withdrawals, Cash/Capital effect, listing, deletion, guards. |
| `test_month_close.py` | Period preview / close / duplicate-close guard / listing / reverse (self-restoring). |
| `test_daily_closing.py` | One day of a company: its cash against the Cash Ledger, its sales, cost, expenses and profit against the Income Statement, its end against the Company Position; counting, counting again, every kind of entry saved, changed or deleted after the closing, and that a closing posts nothing. Left out on builds before 2026-12-29. |
| `test_daily_closing_http.py` | The Daily Closing on the website: who opens it, who closes, which part each person is told, one press, plain refusals, the company's switch and Team Activity. |
| `test_reports.py` | **Every** report: accounts, stock, serial, sales analytics, monthly, and all dashboard functions + views. |
| `test_report_figures.py` | Company Position of a day against the entries and pieces up to that day, a piece returned and sold again on one day counted once, and the Cash Ledger keeping an opening cash that was saved more than once, also by the old rules. |
| `test_report_rows.py` | What the reports and the dashboard count: opening stock sent back, refunds from expense parties, the Trial Balance after a month close, what a party of type Both owes, pieces that came back, the cash warning, View Items, the balance brought forward in all four ledgers, and the returns in Item History. Left out on builds before 2026-12-17. |
| `test_expense_report.py` | Accounts Reports → Expenses: the current balances are those of the Trial Balance; a range or one day shows what was spent and the balance at its end, also in a closed month |
| `test_attachments.py` | Document attachment upload/update/replacement, metadata/preview/download endpoints, validation, cleanup, and attachment-only update behavior for sale, purchase, returns, payment, receipt, and contra documents. |
| `test_document_files_http.py` | A disk without room: a sale, cash sale, purchase, return, payment, receipt or contra entry sent with a file is not saved and the person is told so, a correction changes nothing and keeps the first file, two files are kept together or not at all, and with room everything is saved as before; by serial and with automatic serials. Left out on builds before 2026-12-17. |
| `test_drafts.py` | Draft sale invoices (proforma): the reservation guard (no sale, purchase return, purchase delete or sale return of a reserved serial), draft lifecycle, a books snapshot proving draft operations move nothing, tranche conversion into a credit sale, the Confirmed Draft Return (booked date, segregation, re-dated edits), reports, a two-connection row-lock race, and the HTTP layer as a non-superuser (per-endpoint permissions, deployment switch, company flag, read-only group, Sale/return lookups). Prints SKIP and exits 0 on builds without the feature. |
| `test_admin_module_switches.py` | The admin's company page for the modules kept in a company's own records (invoice allocation, linked expenses, shipping on purchase bills, stock locations): shown for an existing company only, a change reaches the module's own function under the admin's name with the reason, a refusal is the module's own sentence under the right field and saves nothing, a switched-off module keeps its records, a partial post changes no module, only an active company is switched on, nothing reaches another company and the search path is put back. |
| `test_admin_panel.py` | The admin panel's own pages, read and sent back the way a browser does it: only an administrator opens them; every permission is on the person's page once and a page nobody touched changes nothing; the plain names cover every permission and the ready-made sets hold what their names say; a person added with a company and a set in one step; a payment does what was said before it, once, and is refused when wrong; suspending asks first; the chips, Home and the search agree with `subscription_state()`; names are escaped; and a longer list asks the database no more questions. |
| `test_feature_flags.py` | Per-company feature flags: registry/model semantics, admin form + change-view round-trip, middleware URL enforcement (group/sub blocking, GET redirects vs 403 JSON), UI hiding (sidebar, report buttons, CSV buttons, attachment widget), upload guard. On builds with the new-company default plan it also checks the plan itself, the admin add view and its actions, `provision_tenant`, the module/dashboard/PDF/draft switches and the shared pickers; older images (the Phase 3B rehearsal) skip those. |
| `test_company_metadata.py` | Serial-only company registry: physical serial-family verification of every provisioned schema, absence of any inventory-mode concept on the model, construction-time rejection of the retired keyword, database rejection of a retired-mode write, certified column contraction, and admin add/change behavior. |
| `test_company_setup.py` | Phase 4 ISO 4217 catalogue, idempotent seed, PKR/non-tax compatibility backfill, company setup validation/locking, constraints, protected currency references, and admin selection behavior. |
| `../phase24_serial_matrix.py` | Phase 24 two-fresh-serial-tenant unchanged regression, schema/report compatibility, and certification that no retired quantity table, function or route exists. |
| `../phase25_four_company_isolation.py` | Phase 25 simultaneous four-serial posting, report/export, attachment, logout, cache, exception, non-serial schema-shape rejection, and persistent-connection isolation. |
| `test_http.py` | Real Django endpoints via the test client: pages render, JSON APIs return no 5xx, auth works, a master-data write flow succeeds. |

## Invariants asserted throughout

- **Double-entry**: trial balance (`SUM(debit) = SUM(credit)`) after every posting.
- **Party balances** move by the exact expected amount (AR/AP, payments, receipts).
- **COGS / revenue** match the underlying cost and price.
- **Stock/serial** state (`in_stock`, active `Sold`) stays coherent.
- **No empty journal entries** are ever left behind.

## `XFAIL` / `XPASS` and tenant drift

Confirmed-but-unfixed defects are marked as known bugs: reported as `XFAIL`
(documented) or `XPASS` (may now be fixed) and **excluded from the pass/fail exit
code**, so the suite stays green while tracking real issues.

This suite surfaced genuine **schema drift between tenants** (some idempotent
patches were applied to one tenant but not the other). Findings, all reproduced
by the suite:

1. **`create_purchase_return` missing in-stock guard on `tenant_company_1`.**
   A sold serial can be purchase-returned and a serial can be double-returned;
   `tenant_company_2` correctly blocks both. The return-serial-integrity patch
   was never applied to `tenant_company_1`. (`test_returns` XFAIL)
2. **Cash-party feature absent on `tenant_company_1`** (`is_cash` column and
   `get_cash_party_id` missing). Healed 2026-07-03 by
   `tenancy/sql/fix_cash_party_port.sql` (tenant schema version 5); the
   cash-sale path is now asserted on every tenant. (`test_sales`)
3. **`item_history_view` missing on `tenant_company_2`** (present on
   `tenant_company_1`). (`test_reports` XFAIL)
4. **`item_transaction_history(text)` 1-arg overload is ambiguous on
   `tenant_company_1`** (a 3-arg-with-defaults variant collides). (`test_reports`)
5. **`get_item_names_like` is broken on PostgreSQL 16** (ambiguous `item_name`
   column) on both tenants. It is unused by the active item autocomplete view
   (which runs an inline query), so it is dead-but-broken. (`test_items` XFAIL)

Healing the drift = applying the existing idempotent patches under
`tenancy/sql/` to the lagging tenant (e.g. `fix_return_serial_integrity*.sql`),
after which the corresponding `XFAIL`s become `XPASS`.

## Notes

- Names are tagged per run and per process, so repeated runs never collide.
- Expected-failure and destructive-guard probes run inside a rolled-back
  transaction, so a wrongly-successful call never persists.
- The suite intentionally leaves its (valid, uniquely-named) accounting trail in
  place, exactly like the deep lifecycle test.
