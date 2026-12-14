# Stock locations: review checkpoint

Date: 2026-12-14. Branch: `feature/stock-locations`, based on `main` at `deec19b`.
Application candidate: `bbd2728`, the last commit that changes application code.
Later commits change tests, one CI gate script and documentation only.
Nothing is pushed. No real company is switched on.

`STOCK_LOCATIONS_PLAN.md` holds the rules, the owner's decisions and the per-phase log.
This file records what the complete system test showed and what the owner is asked to
check by hand.

## What was built

- **Locations.** A company keeps a list of locations. The starting location is named when
  the option is switched on, and stock bought before counts there.
- **Location on the bill.** The purchase screen and the opening stock screen have one
  Location box for the whole bill.
- **Transfers.** The Stock Locations screen ships serials from one location to another,
  receives the ones that arrived, undoes a receipt, cancels pieces still in shipping and
  prints a transfer slip without prices.
- **Reports.** Inside the Stock Reports page, Stock Report gains one column per location
  and an In shipping column, Stock Serial Wise gains a Location column, and Item Detail
  and the serial ledgers show where each piece is. Stock Transfers is a new report there.
- **Sale screens.** The Sale, Draft Invoice and Confirm Draft screens show where each
  entered serial is and warn when one is in shipping. The warning never stops a save.
- The option is per company and off for every existing and new company. A location never
  posts: no journal entry, no stock movement, and no change to a purchase, sale, return,
  cost or stock quantity.

Two things work as designed and are worth knowing before the review:

- A sale, a return and a bill edit are never stopped by a location. A piece can be sold
  while it is in shipping; the sale screen warns, and the transfer shows it as sold.
- A piece that was received stays "Received" on its transfer if it is later taken off its
  bill or returned to the vendor. A piece still in shipping reads "Removed from its bill"
  or "Returned to vendor" instead, and the transfer no longer waits for it.

## Verification

Mutating tests ran only on disposable local stacks: `financee_review_regression_stockloc`,
a copy of the Phase 1 database with five synthetic company schemas, and the throwaway
stacks that the CI gate scripts build and remove.

| Check | Result |
| --- | --- |
| Existing behavior unchanged | A control capture of five company schemas was taken the same day from the previous build (`deec19b`) on the Phase 1 database: 51 tables, 1,228 to 1,235 definitions, 17 or 18 views and up to 722 recorded page and request responses per company. Against it, the release build after its upgrade showed 1 difference. So did the release build after the option had been switched on for every company, a second location added, a transfer left in progress and the option switched off again; and so did the previous build started on that database. The one difference is the four new rows in the shared permissions table |
| What a company that uses the option reads differently | With the option on, 18 pages changed in each of the two companies whose pages the capture's member can open: Purchase, Opening Stock, Sale, Draft Invoice, Confirm Draft and the 13 addresses of the Stock Reports page. No table, definition or view changed, and no report request returned different data |
| Whole-system regression, two ways | With the option off for every company, and with it on for every company with a second location and a transfer in progress: all 42 suite modules passed, `test_system.py` reported 0 failures, `test_http.py` 66 of 66 requests, and the deep lifecycle harness passed. After the run with the option on, every company's Trial Balance difference was 0, no stock was without a location, no piece was on two open transfers, the pieces at a location or in shipping equalled the stock quantity (487, 481, 455, 6 and 288), and the transfers left in progress still had their four pieces in shipping |
| Feature modules | Six `test_stock_locations*.py` modules in four companies: rules 111 checks per company, screens 61, transfers 72, reports and sale screens 39, the matrix of document actions 50, and the switch and isolation module |
| Accounting and stock unchanged | Every location action in the rules, transfer and matrix modules is followed by a comparison with the state before it: journal entries and lines, party balances, cost of goods sold, Trial Balance, stock movements, serial states, bills, sold and returned units, Stock Summary, Stock Report, Stock Worth and six dashboard figures. The matrix also runs its 32 document actions once with the option off and compares what they posted |
| With landed cost and drafts | A piece carrying a linked expense, and a bill with shipping per piece, cost the same whether their pieces were moved or not, through a changed shipping rate, a changed price and a removed serial. A serial reserved on a draft can be shipped and received, and the draft is confirmed, returned and cancelled as on the baseline |
| Two people at once | Two transfers sent at the same moment for one serial end as one saved transfer and one refusal that names the other. A cancellation sent while the same piece is being received waits for the receipt and is then refused in words; the receipt is held open until the cancellation is seen waiting, so the check does not depend on timing, and it fails when both locks are removed from the patch. A repeated request does nothing twice, and a request key reused for another change is refused |
| Switch and isolation | Off for existing companies and for a company provisioned with `--all-features`; switching two companies on leaves a third off; a location of one company cannot be read, renamed or shipped to from another; switched off with records, the screens are today's screens and the records stay; the patch applied a second time changes no setting |
| Restart and backup | With the option on in every company and transfers in progress: after a restart, and after an encrypted dump was restored into a new database and the build started on it, a new capture matched the one taken before with 0 differences, and every company's location records had the same fingerprint |
| Rollback rehearsal | The previous build (`deec19b`) started without a refusal on the database with the option on in five companies. It applied its own 13 patches and not this one, left the eight tables and four views in place, answered 404 for the Stock Locations address, and its own 36 suite modules passed there. Through its purchase and sale screens, on pieces that were on a transfer: the bill was repriced, a piece in shipping was taken off the bill, one in shipping and one received were sold, one in shipping was returned to the vendor, the sold one was returned by the customer, and two more pieces were bought. Nothing was refused. Back on the release build, the company's books, stock and location records read the same as under the previous build; the transfer showed the sold piece as received and sold, the removed one as removed from its bill and the returned one as returned to vendor; 5 pieces at a location plus 4 in shipping equalled 9 in stock; and the transfer was then received in full. No other company's location records changed |
| Fresh install and upgrade | The additive upgrade check (`phase30_additive_upgrade.py`) passed and `release_preflight` reported every company schema at version 6 |
| The deployment's own audit | As `deploy/phase30_foundation_deploy.sh` runs it: on the database as the previous build left it, the new image ran `production_foundation_audit --before-upgrade` with its entrypoint disabled and created nothing. The new build then started and added the 8 tables and 4 views to each of the five company schemas, `release_preflight --require-family serial` passed, and the audit's comparison reported no changed schema, continuity unchanged and the same set of companies |
| CI gates rehearsed locally | CI itself needs a push. Each stack gate was run locally on its own throwaway stack from an empty database, with the published images it names and without contacting the registry: serial, creation freeze, runtime removal, metadata inventory, compatibility, isolation, the complete suite (42 modules in two companies), both cleanup rehearsals, the encrypted recovery gate (which starts the older published image on a database that holds the new tables and views), the staging acceptance gate and the migration-transition gate. The last one failed until the fix described under "Found and fixed in this phase". Not rehearsed: the arm64 smoke job |
| Load | On a company with about 5,200 serials in stock: 1,000 serials were checked in 0.02 s and shipped in one transfer in 0.04 s; 500 were received in 0.18 s and the other 500 in 0.03 s; the transfer with its 1,000 lines opened in 0.01 s. The existing Stock Report took 0.040 s with the option off and 0.038 s with it on, Stock Summary 0.004 s both ways, Stock Worth 0.055 s and 0.054 s. The added requests: locations for every serial of the Stock Report 0.013 s, Stock Summary by location 0.006 s, the sale panel for 1,000 serials 0.02 s, the Stock Transfers report with 1,000 rows 0.016 s. Shipping and receiving changed no journal line, stock movement or stock count. Best of three on one laptop |
| Every screen in the browser | Headless Chrome loaded 49 screens and report addresses. With the option on: 980 loads in English, Urdu, Arabic, Hindi and Persian, light and dark, at 1,280 and 375 px wide. With the option off and the records kept: 392 loads in English and Urdu. No script error and no failed request in either run. One layout point, described under "Found along the way": the Location column widens the Stock Serial Wise table, which was already wider than the window |
| Repository checks | On the working tree: the ten Node tests, the translation catalogue test, the review stack test, 13 contract scripts, the four remote-tool unit tests, the rollback and worker lifecycle simulations and the three backup tests all passed. In the stack: `manage.py check`, `makemigrations --check --dry-run` (no changes), `test_user_settings.py`, `test_report_email_rendering.py` and `pip check` |
| Translations | 156 strings are marked in the feature's Python files and templates; none is missing, empty or fuzzy in the Urdu, Arabic, Hindi and Persian catalogues |
| Final commit | The build of `f3862cf` was started on the restored Phase 1 database: 1 difference from the Phase 1 capture, the four permissions, and all 42 suite modules passed. Pages that print the date compare as notes in that comparison, because the Phase 1 capture is a day old; the same-day comparison in the first row is the strict one. The commit that records this row differs from `f3862cf` only in this file and the plan's log |

### Found and fixed in this phase

- **The migration-transition gate did not know the new permissions.**
  `tests/phase4b_migration_transition.sh` requires every permission to be retained across
  an upgrade, apart from the ones an app seeds through `post_migrate`. This feature seeds
  four that way, and the unchanged gate failed 2 of its 38 checks on this branch
  ("permissions are retained across the 4B upgrade (got 142, want 138)", and the same
  after the prune). It would have shown as a failed job in CI after a push. The gate now
  leaves the four out of that count and asserts them separately, as it already does for
  the draft, report email and Team Activity permissions: a fresh install and an upgrade
  each seed exactly four and grant them to no user or group. 42 of 42 checks pass.
  Commit `0449bc8`; no application code changed.

### Not covered here

- CI has not run: it needs a push, which the owner has not authorized. The local
  rehearsal above used the same scripts and images, on one laptop, and left out the arm64
  smoke job.
- No production data was read or changed, and no production deployment was rehearsed
  beyond the local upgrade, restart, backup and previous-build checks above.
- The browser pass loads every screen and reports script errors, failed requests and
  layout faults. The entry flows (the Location box, shipping, receiving, undoing,
  cancelling, the transfer slip, the reports with their PDF and CSV, the sale panel) were
  exercised by hand during phases 3 to 6 on desktop and phone width, in English and Urdu
  and in both themes, not in every combination.
- The timings are from one laptop.
- The previous build was started on a database that holds locations and open transfers,
  and its own suite passed there. The deploy script's own rollback of a failed deployment
  was run only as the repository's simulation, not on a server.

### Found along the way

None of these was changed on this branch:

- **Wide report tables.** Twelve addresses of the Stock Reports page are wider than a
  1,280 px window with the option off, because the page grows with its table instead of
  scrolling the table. Stock Serial Wise is one of them: 1,991 px wide in a 1,280 px
  window on the previous build. With the option on, its Location column adds 33 to 128 px
  to that, depending on language and width. With the option off the page is unchanged.
- **Comparing captures from different days.** The comparison tool treats a changed HTML
  page as a note, not a difference, when the two captures are from different days, since
  pages print today's date. The Phase 7 comparison therefore used a control capture taken
  the same day, and shows 0 such notes.
- **Pages recorded for two companies.** In the Phase 1 database the capture's member can
  open pages in two of the five companies; one company answers 403, one redirects and one
  has no member. Tables, definitions and views were compared in all five.
- `/report-email/` answers 403 for the browser pass's user: a permission, not a fault.

## Review stack

Project `financee_review_regression_slreview`, started with `deploy/review_stack.py` from
the branch head on a fresh database with the standard synthetic review companies.

- Address: `http://financee-review-regression-slreview.localhost:8198`
- Sign-in names: `alpha_manager`, `alpha_staff`, `alpha_reader`, `beta_manager`,
  `beta_staff`. The shared password is in the stack's private `handoff.txt`, whose
  location the start command prints. It is not in Git.
- Added on top of the standard review seed, for Review Alpha only: the option switched on
  with the starting location **Main warehouse**, a second location **Shop**, and the item
  TRACK PHONE without stock. `alpha_staff` keeps the permission to receive and loses the
  ones to ship and to manage locations. Review Beta is left as seeded, with the option off.
- Stop it with `python3 deploy/review_stack.py stop --project financee_review_regression_slreview`.

## Manual checklist

Sign in as `alpha_manager`. Review Alpha has the option on with the locations
**Main warehouse** (its starting location) and **Shop**. Review Beta has the option off.
Keep **Trial Balance** open in a second tab: no step in sections A to D may change it
except the purchase, the sale and the returns, which post exactly what they post today.

### A. The acceptance example

1. Open **Stock Reports → Stock Report**. It has a column for each location and an
   **In shipping** column. REVIEW PHONE, bought before the option was switched on, shows
   all its stock under Main warehouse. TRACK PHONE has no stock yet.
2. Open **Purchases**: vendor REVIEW VENDOR, item TRACK PHONE, price 200, ten serials
   `TRK-01` to `TRK-10`. The **Location** box is pre-filled with Main warehouse. Save.
   Stock Report shows TRACK PHONE as 10 under Main warehouse.
3. Open **Stock Locations → New transfer**. From location Main warehouse, To location
   Shop, paste `TRK-01` to `TRK-06` into **Serials**, one per line, and choose
   **Ship (6)**. The transfer gets a number such as TR-1.
   Stock Report: 4 under Main warehouse, 0 under Shop, 6 in shipping, 10 in stock.
4. Open the transfer, tick five serials and choose **Receive ticked (5)**.
   Expect 4 at Main warehouse, 5 at Shop, 1 in shipping, 10 in stock. The transfer still
   reads In shipping.
5. Open **Sales**, customer REVIEW CUSTOMER, and enter one of the five serials at Shop.
   The panel under the serials shows it at Shop. Save.
   Expect 4 at Main warehouse, 4 at Shop, 1 in shipping, 9 in stock.
6. Open **Sale Return** and return that serial. It is back at Shop without anyone
   choosing. Expect 4, 5 and 1 in shipping again, 10 in stock.
7. Open the transfer and choose **Receive all in shipping (1)**.
   Expect 4 at Main warehouse, 6 at Shop, 0 in shipping, 10 in stock. The transfer reads
   Received.
8. Compare **Trial Balance** before step 3 and after step 4, and before and after step 7.
   Expect no change: shipping and receiving post nothing.

### B. Reports and the slip

1. **Stock Reports → Stock Serial Wise** has a **Location** column; a piece in shipping
   reads "In shipping to Shop" with its transfer number. **Serial Ledger** for `TRK-01`
   shows the piece's location and its moves under the ledger.
2. **Stock Reports → Stock Transfers** lists one row per shipped piece, with filters for
   dates, location, status and serial. Try **PDF** and **CSV**.
3. On the transfer, choose **Transfer slip (PDF)**. It shows the company, the number, the
   date, From, To, the items with their serials and the two signature lines, and no price.
4. Enter a serial that is in shipping on the **Sale** screen. Expect a warning that names
   the transfer, and the sale still saves.

### C. Corrections and refusals

1. Ship `TRK-07` and `TRK-08` to Shop on a new transfer. Before anything is received,
   open it, enter `TRK-09` under **Add serials** and choose **Add to transfer**. Then tick
   `TRK-09`, give a reason and choose **Cancel ticked (1)**. It is back at Main warehouse.
2. Receive `TRK-07`, then tick it, give a reason and choose **Undo receipt (1)**. It is
   in shipping again.
3. Try to ship `TRK-08` on another transfer. Expect a refusal that names the transfer it
   is already on.
4. Open the bill of the TRACK phones. Its Location box is read-only and says which serial
   fixed it. The bill's price can still be changed.
5. Under **Locations** on the Stock Locations screen, try **Deactivate** on Shop while
   it holds stock. Expect a refusal. Add a third location with **Add location**, rename it,
   then deactivate it.
6. Return `TRK-08` to the vendor on **Purchase Return** while it is in shipping. The
   transfer shows it as **Returned to vendor** and no longer waits for it.

### D. Who may do what

1. Sign in as `alpha_staff`, who may receive but not ship or manage locations. The
   transfer can be received; **New transfer**, cancelling and the Locations buttons are
   not offered.
2. Sign in as `alpha_reader` (view only). Transfers and locations can be read and nothing
   can be changed.
3. Sign in as `beta_manager`. Review Beta has no Stock Locations entry in the menu, no
   Location box on Purchase or Opening Stock, no Location column and no Stock Transfers
   report: its screens are today's screens.

### E. Languages, themes and phone width

1. Switch the language to Urdu or Arabic in **Settings** and reopen Stock Locations, the
   purchase bill and Stock Transfers. Expect translated labels and a right-to-left layout.
2. Switch to the dark theme and look at the transfer, the Stock Transfers report and the
   sale panel.
3. Narrow the window to phone width and repeat step 4 of section A on a new transfer.

### F. Switching off and on again

Run these from the repository on the machine that runs the stack.

```bash
docker exec financee_review_regression_slreview-web-1 python manage.py stock_locations status --company-id 1
docker exec financee_review_regression_slreview-web-1 python manage.py stock_locations disable --company-id 1 --actor owner --reason "Review: switch off"
docker exec financee_review_regression_slreview-web-1 python manage.py stock_locations enable --company-id 1 --actor owner --reason "Review: switch on again"
```

Review Alpha is company 1. `status` changes nothing and prints the locations, the open
transfers and two counts that must stay 0: stock without a location and pieces on two
transfers.

After switching off: the Location box, the Location columns, the Stock Transfers report
and the sale panel are gone for Review Alpha, the Stock Locations screen shows what is
recorded and offers nothing, and stock quantities and the Trial Balance are as they were.
After switching on again: every transfer and location is where it was.
