# Automatic serials: review checkpoint

Date: 2026-12-15. Branch: `feature/auto-serials`, based on `main` at `809deae`.
Release candidate: `2ed26eb`. The last commit that changes application code is `1a67442`;
`2ed26eb` adds a test module. The commit that records this file changes documentation only.
Nothing is pushed. No real company is switched on.

`AUTO_SERIALS_PLAN.md` holds the rules, the owner's decisions and the per-phase log. This
file records what the complete system test showed and what the owner is asked to check by
hand.

## What was built

- **Entry by item, quantity and price.** For a company with the option, the purchase and
  opening stock screens take item, quantity and price per line. The system gives every
  piece its own serial number (`AS-` and ten digits) and never shows it.
- **Sales take the oldest pieces first.** The sale screen takes item, quantity, price and
  an optional serial for each piece, one box per piece of the quantity. A serial is a
  note: printed on the invoice and found by Spotlight, never matched to stock, and never
  typed twice on one sale. The sale takes the item's oldest pieces in stock, so
  cost of goods sold is first in, first out.
- **Returns by quantity.** A customer return names the invoice, item and quantity and
  brings back the pieces that invoice took last. A return to the vendor names the bill and
  returns that bill's pieces still in stock.
- **Edits keep their pieces.** A changed bill, sale or return keeps the pieces it already
  has; only the difference is added or given back.
- **Refusals in quantities.** Every refusal is worded in items and quantities and never
  names a serial.
- **Reports.** Stock Serial Wise, the four Serial Ledgers and Item Detail are hidden for
  the company. Stock Worth reads by bill line, Item History by document line and Sale-wise
  Profit by sale line. The Detailed Ledger shows documents by item and quantity. Every
  other report is unchanged.
- **Linked expenses** attach to a bill or an opening stock load, and show by line.
- **The switch.** The option is per company and off for every existing and new company.
  It can be switched on or off only while the company has no stock documents, from the
  admin company page or `manage.py auto_serials`. While it is on, Draft Invoices, stock
  locations, shipping on purchase bills and invoice allocation are refused.
- The books are those of any serial company. The existing purchase, sale, return and
  journal functions are called unchanged. No existing table, function, view or trigger
  was altered or replaced, and no trigger was added.

Two things work as designed and are worth knowing before the review:

- A customer return whose pieces were sold again can be neither changed nor deleted, as a
  serial company's cannot.
- Both return screens date a new return on the day it is entered, as the serial screens
  do (owner decision 10).

## Verification

Mutating tests ran only on disposable local stacks: `financee_review_regression_asp2`, a
copy of the Phase 1 database with five company schemas, and the throwaway stacks that the
CI gate scripts build and remove.

| Check | Result |
| --- | --- |
| Existing behavior unchanged | The Phase 1 control capture was taken from the previous build (`ee78775`) on the Phase 1 database: five company schemas, 59 tables, about 1,380 definitions each, the rows of every view and up to 1,044 recorded responses per company. The release build started on that database, applied the patch and was captured again: **0 differences** across the five schemas |
| The deployment's own audit | As `deploy/phase30_foundation_deploy.sh` runs it: on the database as the previous build left it, the release image ran `production_foundation_audit --serial-only --before-upgrade` with its entrypoint disabled and created nothing (no `auto_serial` object afterwards). The release build then started, `release_preflight --require-family serial` passed for all five schemas at version 6, and the audit's comparison reported no changed schema, continuity unchanged and the same set of companies |
| Whole-system regression, two ways | On the final build, over the restored Phase 1 database. With the option off for every company: 49 of the 50 suite modules passed, `test_system.py` reported 0 failures, `test_http.py` 66 requests with no problem, and the deep lifecycle harness passed. With a company that has the option, the client's switches and the acceptance example (Client Replica): the same results. The serial harnesses left that company to its own modules and said so on 27 lines, and its 62 tables were byte-identical before and after the whole run. The one failure both ways is the stock locations check described under "Found along the way", which the previous build and `main` fail in the same place |
| Feature modules | Seven modules, each on a company of its own: the rules 122 checks, the switch and isolation module, the purchase and opening stock screens 50, the sale screen 45, the return screens 65, the reports 38, and the rest of what the client uses 20 (items and parties, opening cash, payments, receipts, contra, owner equity and month close). The serial matrix (`phase24_serial_matrix.py`) and `tests/test_auto_serials.js` also pass |
| Accounting | On the screens: the acceptance example's sale costs 214,000 for the seven A10 (5 × 30,000 + 2 × 32,000); the customer return brings back the two taken last at 32,000 each; 7 A10 are left at 32,000 each. With 1,300 of freight, two payments, a receipt, a contra entry, owner equity and a month-end close around it, the customer owes 100,900, the vendor is owed 125,500, cash is 543,700, cost of goods sold is 150,500 and the Trial Balance difference is 0. Stock Worth equals the cost of the pieces left, and linked expenses reach their final cost |
| Hidden serials | No generated serial in more than 90 responses of the reports module, more than 60 of the company module, every response of the screen modules, or any of the 2,700 browser states below |
| Switch and isolation | Off for existing companies and for a company provisioned with `--all-features`. Refused once a company has stock documents, and refused alongside Draft Invoices, stock locations, shipping on purchase bills or invoice allocation. A company with the option and one without work side by side, and the patch applied again changes no setting |
| Restart, reinstall and backup | With Client Replica holding the acceptance example: after a restart a new capture matched the one before with 0 differences. After the patch was applied twice more, and after an encrypted dump (as `deploy/backup_database_encrypted.sh` encrypts it, checksum checked) was restored into a new database and the build started on it, the capture showed 2 differences. Both are the replica's two draft status checks, which PostgreSQL rewrites in a dump into the equivalent form that every restored company already has. The replica's other 61 tables were identical at every step; its Team Activity log grew only with the checks' own report runs and sign-ins |
| Rollback rehearsal | The previous build (`ee78775`) started without a refusal on the upgraded database holding the replica, and left the new objects in place. Its own suite passed 42 of its 43 modules there, the stock locations check again being the one. With the current capture tool, its capture of the upgraded Phase 1 database matched the control with 0 differences. The previous build's own copy of the tool showed 50 differences, all from the two per-request values the tool learned to blank in Phase 1. The replica's 13 unchanged reports answered identically under both builds. As the plan expects, the previous build's purchase and sale screens show the generated serials when a document is reopened. Back on the release build the replica's tables read as before |
| Fresh install and upgrade | A company provisioned with `--all-features` has the option off. The additive upgrade check (`phase30_additive_upgrade.py`) passed, and `release_preflight` reported every company schema at version 6 |
| CI gates rehearsed locally | CI itself needs a push. On an export of `2ed26eb`, each stack gate ran on its own throwaway stack with the images it names: serial, creation freeze, runtime removal, metadata inventory, compatibility, isolation, the complete suite (50 modules, all passed), both cleanup rehearsals, the migration-transition gate (42 of 42, with the image built from the export), the encrypted recovery gate (which starts the older published image on the new database) and the staging acceptance gate. All passed. Not rehearsed: the arm64 smoke job |
| Repository checks | The CI static-checks job, all 31 steps, on an export of `2ed26eb` in a container without network: translations, `compileall`, `manage.py check`, `makemigrations --check`, the review stack, settings, catalogue and report email tests, the worker lifecycle, the eight phase contracts (with the re-pinned tenant SQL and 275 UI files), the four remote-tool unit tests, the phase 27 to 30 gates, the rollback simulation, the four backup tests and `pip check`. The eleven Node tests pass on the working tree |
| Load | 20,000 pieces bought, 15,000 in stock, by serial and with the option. A bill of 2,000 pieces took 43 ms by serial and 49 ms with the option, each further bill 47 and 57 ms, a sale of 500 pieces 319 and 309 ms, each further sale 443 and 497 ms. The reports were as fast or faster with the option: Stock Worth 140 and 48 ms, Item History for all items 94 and 9 ms, Sale-wise Profit 106 and 17 ms, Stock Report 15 and 10 ms, Trial Balance 3 ms both ways. The bill's cost panel took 123 and 169 ms, the sale's preview of 500 pieces 12 ms. One laptop, after the two fixes below |
| Every screen in the browser | Headless Chrome, signed in as the replica's manager: the 33 screens and report addresses of the client's side panel, 660 loads in English, Urdu, Arabic, Hindi and Persian, light and dark, at 1,280 and 375 px, with every report button pressed: 2,700 states with no script error, no failed request, no wrong language, direction or theme, and no generated serial. A hidden report's address opens the Stock Report. The same 33 addresses for Review Alpha, without the option, in English and Urdu: 264 loads with no fault except the client's own payment address, which Review Alpha does not have. The main screens were also looked at by eye in both themes, and in Urdu at phone width |
| Final commit | Everything above ran on `2ed26eb` or on a build of a tree identical to it, except the load test, which ran on `1a67442` with the same application code |

### Found and fixed in this phase

- **Further bills slowed down within one connection.** In the load test, each bill after
  the first took up to 680 ms, against 45 ms by serial. The generator's check for numbers
  already taken kept a query plan made when the table was small. The serials of a bill
  are now made in one query, planned on every call (`auto_serial_new_serials`). Bills now
  take 49 to 59 ms in order, against 43 to 50 ms by serial. Commit `257c3ba`, with checks
  that a number already taken is passed over and that the generator gives exactly what
  it is asked for.
- **The bill's cost panel read every piece twice.** It took 260 ms for a bill of 2,000
  pieces, against 113 ms by serial; it now takes 114 ms with the same answer. Commit
  `1a67442`.
- **The serial test harnesses treated the company with the option as a serial company.**
  `test_system.py`, the deep lifecycle harness and the suite's serial modules found it on
  their own and entered serials on it, which its screens refuse. They now leave it to the
  automatic serial modules and say so (`_harness.uses_automatic_serials`). The suite's
  `test_http.py` picks a company without the option. Commits `198fe5d` and `a69c94f`; no
  application code changed.
- **No module used payments, receipts, contra, opening cash, owner equity, month close,
  or item and party edits on a company with the option.** `test_auto_serials_company_http.py`
  now does, through the real views. Commit `2ed26eb`.

### Not covered here

- CI has not run: it needs a push, which the owner has not authorized. The local
  rehearsal used the same scripts and images on one laptop, without the arm64 smoke job.
- No production data was read or changed in this phase.
- The browser pass loads every screen and records script errors, failed requests and
  layout faults. The entry flows were exercised by hand during phases 3 to 6, and their
  screens were looked at again here in both themes, in Urdu at phone width, not in every
  combination.
- The timings are from one laptop.
- Report emails still send Sale-wise Profit by serial. They are outside this release and
  off for the client company.
- The existing SQL functions themselves (`create_purchase` and the rest) still accept a
  serial for a company with the option, when called directly. Its screens never call them
  that way. The plan allows no trigger and no replaced function to stop it.

### Found along the way

None of these was changed on this branch:

- **The creator badge in dark mode.** On the purchase and sale screens, the badge beside
  the document number is a white pill whose name cannot be read in the dark theme. It is
  the same for a company without the option.
- **Wide report tables.** On the Stock Reports page, Stock Worth is wider than a 1,280 px
  window for every company, because the page grows with its table instead of scrolling
  it: 876 px past a 1,280 px window for the client company in English, and 1,175 px for
  Review Alpha without the option. At 375 px it is 144 px past the screen with the option
  and 443 px without it.
- **The sales reports page at phone width** is wider than the screen for every company
  (recorded in Phase 6).
- **Text cells of the sales reports page are not escaped** for companies without the
  option (recorded in Phase 6).
- **One stock locations check fails on the first run over the Phase 1 fixture.** On
  company 1, "setting and correcting a bill's location changes no book, no stock and no
  stock report" failed in every whole run of this phase: with the option off, with it on,
  and under the previous build. Run again on the same database, the module passes 111 of
  111. The Phase 1 run of `main` fails the same check on the same company over the same
  fixture, so it predates this work.
- `test_feature_flags.py` leaves its "FF Defaults" companies behind in the database it
  runs on.
- Closing a month with no activity leaves a journal entry without lines, for any company.
  The company module closes a month that has activity.

## Owner review (2026-12-15)

The owner went through the checklist and found everything as described except three
points, fixed on the branch:

| Found | Fix |
| --- | --- |
| A sale line had one serial box whatever its quantity. | One optional box for each piece of the typed quantity, numbered, stacked and scrolling as other companies' serial boxes do. `auto_serial_sale_notes` keeps one row per line and box (`piece`); a serial typed twice on one sale is refused (`ALC01`, translated) and marked on the screen. Enter moves to the next box and a pasted column fills the boxes. Item History, Sale-wise Profit, the Detailed Ledger, Spotlight and the PDF read every box. |
| The purchase screen's Unit Price and Qty headings sat right of their boxes. | The headings share the lines' grid: a Remove column of fixed width and the line's inline padding. Opening stock and the sale were off in the same way and are fixed with it. |
| The Income Statement subtracted every purchase of the period. | For a company with the option only, `auto_serial_income_statement` puts the cost of goods sold in place of purchases: the purchase price of the pieces sold, less that of the pieces customers returned, as posted to Cost of Goods Sold, with the gross profit. The report's page draws it through `auto_serial_reports.js`. Other companies keep `monthly_income_statement` unchanged. |

Found along the way, not changed: the report's own Income Statement counts the month-end
close entry, which cancels the month's expenses, so a closed month shows no expenses, for
every company. The client's version leaves close entries out, as the close itself does.
The report's own statement also right-aligns its amounts in every language, so in Urdu,
Arabic or Persian they do not form one column; the client's statement keeps them to the
line's end.

## Review stack

Project `financee_review_regression_asreview`, started with `deploy/review_stack.py` from
a clean checkout of `2ed26eb` on a fresh database with the standard synthetic review
companies.

- Address: `http://financee-review-regression-asreview.localhost:8240`
- Sign-in names: `client_manager` for the client company; `review_operator` (the admin),
  `alpha_manager`, `alpha_staff`, `alpha_reader`, `beta_manager`, `beta_staff`. The shared
  password is in the stack's private `handoff.txt`, whose location the start command
  prints. It is not in Git.
- Added on top of the standard review seed: **Client Replica** (company 4), with the
  client's switches as read from production on 2026-12-14, the option on, linked expenses
  on, and no documents. It has the parties CLIENT VENDOR, CLIENT CUSTOMER and FREIGHT
  (an expense) and the items A10 (sale price 41,000) and COVER (800). `client_manager` has
  every permission and is not an administrator. Review Alpha and Review Beta keep the
  option off.
- Stop it with `python3 deploy/review_stack.py stop --project financee_review_regression_asreview`.

## Manual checklist

Sign in as `client_manager`. **Client Replica** has the option on, linked expenses on and
the client's switches, and no documents yet. Review Alpha and Review Beta keep the option
off and work by serial as today. Keep **Trial Balance** open in a second tab.

### A. The acceptance example

1. The side panel lists the client's screens: no Draft Invoices, Team Activity or report
   email, and no Attachments box on the purchase screen.
2. **Opening Stock**: date 1 December 2025, item A10, quantity 5, price 30,000. There is no
   serial box and no paste area. Save. **Stock Reports → Stock Report** shows 5 A10.
3. **Purchases**: vendor CLIENT VENDOR, 10 December 2025, A10 quantity 10 at 32,000 and
   COVER quantity 3 at 500. The quantity box can be typed in. Save, then open the bill
   again with **Previous**: two lines and no serial anywhere. Try **Download PDF**.
4. **Sales**: customer CLIENT CUSTOMER, 12 December 2025. Choose A10 from the item list;
   the line shows "15 in stock". Quantity 7, price 40,000: the line shows seven
   **Serial (optional)** boxes, numbered. Type `IMEI 356789012345678` in the first. Add
   COVER 1 at 900.
   No below-cost question appears. Save.
   Trial Balance: cost of goods sold is 5 × 30,000 + 2 × 32,000 + 500 = 214,500.
   Open the sale again: A10 7 with the typed serial, COVER 1. The invoice PDF prints the
   typed serial and no generated number.
5. **Sale Return**: customer CLIENT CUSTOMER. Choose the line "Invoice #1 · A10"; it shows
   "7 can be returned". Return 2. Stock Report: 10 A10. Cost of goods sold falls by the
   two pieces taken last, 2 × 32,000, to 150,500.
6. **Purchase Return**: vendor CLIENT VENDOR. Choose the 10 December bill's A10 line; it
   shows the 10 in stock on that bill. Return 3. Stock Report: **7 A10** and 2 COVER.
7. **Stock Reports → Stock Worth Report**: 7 A10 from bill 2 at 32,000, and 2 COVER at 500.

### B. Linked expenses and the other reports

1. **Payments**: pay FREIGHT 1,300.
2. On that payment, choose **Attach to stock** and attach it to the 10 December bill. The
   bill is found by number, vendor or date; there is no serial search and no "particular
   serials" target. The preview is by line.
3. Open the 10 December bill on **Purchases**. Under it, the cost panel shows each line's
   quantity, purchase price, linked expenses and final cost, and where its pieces are
   ("7 In stock · 3 Returned to vendor"). Stock Worth now shows linked expenses and final
   cost per line.
4. **Stock Reports** lists Stock Report, Item History, Stock Worth Report, Item Last
   Purchase, Items Last Sale and Linked Expenses, and no Stock Serial Wise, Serial Ledger
   or Item Detail. **Item History** for A10 has one row per document line, with the typed
   serial on the sale.
5. **Sales Reports → Sale-wise Profit** for December 2025: one row per sale line, the
   returned pieces left out. Try its **PDF** and **CSV**.
6. **Accounts Reports → Detailed Ledger** for CLIENT CUSTOMER: the sale and the return by
   item and quantity, on screen and in its PDF.
7. **Search everything** (Ctrl K): type `IMEI 3567`. It finds the sale. Nothing lists a
   serial number.
8. Receipts, Contra Entry, opening cash, owner equity and month close work as for any
   company, and the Trial Balance difference stays 0.

### C. Changes and refusals

1. Open the 10 December bill and lower A10 below 3. It is refused in quantities, and no
   serial is named.
2. Open the sale of section A and try to change it. It is refused, because pieces of it
   came back on a customer return. Then make a new sale of 1 A10 at 40,000, open it and
   raise it to 2: the piece already sold keeps its cost and the next oldest is added.
   Lower it back to 1.
3. On a new customer return, try to return 6 A10 from the sale (5 are left to return). It
   is refused in quantities.
4. Try to sell more A10 than the Stock Report shows. It is refused in quantities.
5. Delete the return to the vendor and enter it again: as today.

### D. The other companies and the admin

1. Sign in as `alpha_manager`. Review Alpha's purchase, sale and return screens still
   work by serial, and its stock reports still list Stock Serial Wise and the ledgers.
2. Sign in as `review_operator` and open `/admin/` → Companies → Client Replica. In the
   module section, "Automatic serials" is on, and switching it off is refused now that
   the company has documents. On Review Alpha it is off, and Draft Invoices, stock locations
   and shipping on bills switch as before.

### E. Languages, themes and phone width

1. Switch the language to Urdu or Arabic in **Settings** and reopen the sale, a return and
   Stock Worth. Expect translated labels, refusals in that language and a right-to-left
   layout.
2. Switch to the dark theme and look at the purchase, the sale, both returns, the bill's
   cost panel and Sale-wise Profit.
3. Narrow the window to phone width and enter a small sale.

### G. The three fixes from the owner's review

1. **Sales**: type quantity 5 on a line. Five numbered serial boxes appear, stacked, and
   scroll after a few. Lower it to 2 and back to 5: what was typed in boxes 3 to 5
   comes back. Press Enter in a box to move to the next; paste five serials copied from a
   spreadsheet column into the first box. Type one serial in two boxes: both turn red and
   the save is refused with that serial named. Leave every box empty: the sale saves.
   Reopen it: each serial is in its own box. Item History, Sale-wise Profit, the Detailed
   Ledger and the invoice PDF show the line's serials joined.
2. **Purchases**: the Unit Price and Qty headings sit over their boxes. The same on
   Opening Stock and on the sale, in English and Urdu.
3. **Accounts Reports → Monthly Reports → Income Statement** for December 2025 after
   section A: Sales, then **Cost of Goods Sold** (the purchase price of the pieces sold
   and of those customers returned, not the bills), the gross profit, the expenses and
   the net profit. Its PDF and Print show the same. Close December on **Month Close** and
   run it again: the expenses stay. Review Alpha's Income Statement is unchanged.

### F. The switch from a terminal

Run these from the repository on the machine that runs the stack.

```bash
docker exec financee_review_regression_asreview-web-1 python manage.py auto_serials status --company-id 4
docker exec financee_review_regression_asreview-web-1 python manage.py auto_serials disable --company-id 4 --actor owner --reason "Review: switch off"
```

`status` changes nothing. Before section A it shows the option on with no stock documents;
after it, the documents and generated pieces counted. Once the company has documents,
`disable` is refused and changes nothing.
