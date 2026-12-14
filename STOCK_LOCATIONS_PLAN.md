# Financee stock locations plan: track where each serial is and ship stock between locations

Created 2026-12-13. Baseline: `main` at `deec19b`. Status: the owner approved this plan and the start on 2026-12-13, under the working agreement used for landed cost. Work is on the local branch `feature/stock-locations`, built phase by phase in local commits, and nothing is pushed until the owner says so.

## The request

A client company has two locations. It buys stock into one of them and later ships part of it to the other. Today a purchase goes straight into the company's stock, and nothing records where a piece is.

The client wants to:

1. choose the location when entering a purchase;
2. see the current location of each stock item in the stock reports;
3. ship stock from one location to the other, and see those pieces as "in shipping" in the reports;
4. receive the stock at the destination, after which the reports show the new location.

This is for reporting only: it tracks where stock is. Existing behavior must not be disturbed.

## How it works today

These points were read from the code on the baseline commit.

- **Every piece of stock is one row in `purchaseunits`,** including opening stock. Its `unit_id` stays the same through purchase edits, and a serial number exists once per company.
- **"In stock" is one test used by every stock report:** the unit's in-stock flag is set, no sale of it is in force, and it has no purchase return. No table records a place.
- **Sales and returns never delete a serial row.** They only switch the in-stock flag. Rows are deleted in three places: a purchase edit that removes a serial, a purchase delete and an opening stock delete.
- **`stockmovements` records stock entering and leaving the company.** It allows only IN and OUT. A move between two locations of the same company is neither.
- **The stock reports page draws its table from the columns the server returns.** A report that returns one more column shows it, and the PDF and CSV buttons export it, without a change to the page's script.
- **The purchase save runs in one transaction,** and the view can run a further step in it without changing `create_purchase` or `update_purchase_invoice`. Shipping on purchase bills already works this way. The opening stock save is a single statement with no transaction around it.
- **Per-company options added since walk-in payments are tenant-local settings** changed by a management command. They are off for every company until switched on, and installing them writes no row.
- **New permissions are seeded by the app after every migrate,** as the draft invoice permissions are, because a new migration would fail the migration-history audit.
- **The retired quantity family had warehouses and transfers of its own.** The serial-only audits still refuse its names: the tables `warehouses`, `warehouse_transfers`, `stock_movements` and `stock_balances`, the routes `/transfers/` and `/warehouses/quantity/`, and the permission `view_warehouse`. This feature uses none of them and shares nothing with that family: it labels serials and keeps no quantities and no second stock ledger.

## Proposed design

### Tracking rule

- **A location never posts.** Shipping, receiving or changing a location creates no journal entry and no stock movement, and changes no purchase, sale, return, cost or in-stock flag.
- **Where a serial is, is read from three facts in this order:**
  1. it is on a transfer that has been shipped and not yet received: it is **in shipping** from one location to another;
  2. otherwise, it has been received on a transfer: it is at the destination of the latest one;
  3. otherwise, it is at the location recorded on its purchase bill, or at the company's starting location when the bill has none.
- **A sale or a return needs no step.** A sold piece keeps its last location, so a customer return puts it back where it was sold from without anyone choosing.
- **Company stock does not change.** For every item, the quantity at all locations plus the quantity in shipping equals today's stock quantity.

### Acceptance example

A company has the locations Main warehouse and Shop. Purchase bill 201 holds 10 phones bought into Main warehouse.

| Step | Main warehouse | In shipping | Shop | Company stock |
| --- | ---: | ---: | ---: | ---: |
| Bill 201 is saved with location Main warehouse | 10 | 0 | 0 | 10 |
| Transfer TR-1 ships 6 phones to Shop | 4 | 6 | 0 | 10 |
| 5 of the 6 are received at Shop | 4 | 1 | 5 | 10 |
| One phone is sold from Shop | 4 | 1 | 4 | 9 |
| The customer returns it | 4 | 1 | 5 | 10 |
| The last phone of TR-1 is received | 4 | 0 | 6 | 10 |

At every step the Trial Balance, the Inventory account, Stock Worth, cost of goods sold and the vendor's balance are the same as they would be without the feature.

### Rules

**Locations**

- A company keeps a list of locations by name. Names are unique within the company. Any number is allowed, and stock can be shipped in either direction.
- One location is the **starting location**, named when the option is switched on. Stock that was bought before, and any bill saved without a location, counts there. It cannot be changed afterwards or deactivated.
- One location is the **default for new bills**. The company can change it at any time; that never moves existing stock.
- A location is never deleted. It can be deactivated when no stock is there and no open transfer leaves it or heads to it.

**On the purchase bill**

- The bill gets one Location box for the whole bill, pre-filled with the default. An opening stock load gets the same box.
- The location is saved in the same transaction as the bill, so a bill is never saved without the location the user chose. Serials added to the bill later take the bill's location.
- The bill's location can be corrected until one of its serials has been shipped. After that the box is read-only and stock is moved with a transfer.

**Shipping**

- A transfer has a number, a From and a To location, a ship date and an optional note.
- A serial can be shipped when it is in stock, at the From location and not already in shipping. A serial reserved on a draft invoice can be shipped and stays reserved.
- Until the first piece is received, serials can be added to the transfer or taken off it.

**Receiving**

- The receiver ticks the serials that arrived, or all of them, and gives the date, which cannot be before the ship date. Pieces that did not arrive stay in shipping on the same transfer.
- A transfer shows as In shipping while any piece is still on the way, as Received when none is, and as Cancelled when it was cancelled before anything arrived.

**Corrections**

- A transfer's pieces that are still in shipping can be cancelled with a reason. They are back at the From location.
- A receipt can be undone with a reason, as long as the piece has not been shipped again.
- Every change is kept in a history with the user, the time and the reason.

**Selling**

- Location never restricts a sale. The Sale and Draft Invoice screens show where each entered serial is, and warn when a serial is in shipping, naming the transfer. The warning does not stop the save.
- A piece sold while in shipping stays on its transfer and can still be received there.

**Transfer slip**

- A transfer can be printed as a PDF slip: company, transfer number, date, From, To, note, the items with their serials and counts, and lines for the sender's and the receiver's signature. It shows no prices.

**Permissions**

| New permission | Allows |
| --- | --- |
| `view_stock_transfer` | Open the transfer screen and the Stock Transfers report |
| `create_stock_transfer` | Ship stock, change a transfer before its first receipt, cancel pieces in shipping |
| `receive_stock_transfer` | Receive pieces and undo a receipt |
| `manage_stock_locations` | Add, rename and deactivate locations and choose the default for new bills |

The Location column appears for anyone who can open the stock report it is on. Choosing the location on a bill needs the purchase permission for that action. The view-only group is refused every change. Users are not tied to a location.

### Per-company switch

The option is off for every existing and new company. One tenant-local setting turns it on per company through a management command that also names the starting location. A missing settings row means off, and the install seeds no row, so a first deployment leaves every new table empty.

| Company state | Behavior |
| --- | --- |
| Off, never used | Every screen, report, request and response is identical to today. |
| On | The bill has the Location box, authorized users ship and receive, and the stock reports show locations. |
| Switched off, records exist | Screens and reports return to today's form. Nothing is deleted. Bills saved meanwhile count at the starting location, and switching on again continues from the recorded state. |

### Storage

One new registered tenant patch, `tenancy/sql/add_stock_locations.sql`, applied at provisioning and at container start like `add_landed_cost.sql`. It adds only new objects, and every name begins with `stock_location`:

- `stock_location_settings` (the switch and the starting location) and its append-only change history.
- `stock_locations`: name, active flag, default for new bills.
- `stock_location_bills`: the location of a purchase bill or opening stock load. It is removed with its bill by the database.
- `stock_location_transfers`: number, From, To, ship date, note, user.
- `stock_location_transfer_units`: one row per serial on a transfer, with its state (in shipping, received, cancelled), receive date and receiver. It keeps the serial number as text; when a serial row is deleted, the database clears the row's pointer and the text stays. An index allows a serial to be in shipping on one transfer only.
- `stock_location_history`: append-only record of every shipment, receipt, undo, cancellation, location change and rename.
- `stock_location_requests`: request keys so a repeated submission cannot ship or receive twice.
- A read view that gives every serial's place by the tracking rule, and read functions for each report and screen.
- Write functions that validate and lock in a fixed order: manage locations, set a bill's location, ship, change, receive, undo a receipt and cancel.

No trigger is added to any existing table. Tenant schema version stays 6. There is no public migration, no change to `build_multitenant_db.sql`, and no write to any company row.

### Returns and edits

"Nothing changes" means no location record is touched.

| Event | Effect on location |
| --- | --- |
| Sale, sale edit, sale delete | Nothing changes. A sold piece leaves the stock reports as today and keeps its last location. |
| Sale return, then resale | The piece is back in stock where it was sold from. If it was sold while in shipping and not yet received, it is in shipping again. |
| Purchase return of a serial, and editing or deleting that return | Nothing changes. A returned piece is not in stock, so no location counts it. If it was in shipping, the transfer shows it as returned to the vendor and no longer waits for it. Deleting the return puts it back where it was. |
| Bill edited, all serials kept (price, item, date, vendor) | Nothing changes. |
| Serials added to a bill | They take the bill's location. |
| Serial removed from a bill | Allowed exactly as today. A transfer that carried it keeps the serial number, marked as removed from its bill. |
| Serial corrected for a typo | The system has no rename: this is a removal and an addition. The corrected serial starts at the bill's location without the old serial's moves, so a piece that had been moved must be shipped again. |
| Bill's location changed | Allowed until one of its serials has been shipped. |
| Purchase bill or opening stock load deleted | Allowed exactly as today. The bill's location record goes with it. |
| Draft reservation and conversion | Nothing changes. |
| Expenses linked to a serial (landed cost) | Independent. Expenses stay on the serial wherever it is. The cost of shipping between locations can be attached to the shipped serials as an ordinary expense. |
| Month close | No effect, because a location never posts. |
| Location renamed | Every screen shows the new name. The history keeps the old one. |

### What does not change

- No existing table is altered. No existing database function, view or trigger body is replaced, and no trigger is added to an existing table.
- `create_purchase`, `update_purchase_invoice`, `create_sale`, the return functions, the journal builders and every existing report function keep their current definitions.
- The purchase and opening stock save views each gain one gated step. With the option off they run exactly today's statements.
- Nothing is written to `stockmovements`, the journal, or any sale, return or purchase row.
- Stock quantities, Stock Worth, profit reports, the dashboard, the daily report email and month close keep their current figures and definitions.

## Owner decisions

| # | Decision | Outcome |
| --- | --- | --- |
| 1 | Location chosen once per purchase bill, or for each line | **Decided by the owner, 2026-12-13: once per bill.** |
| 2 | May a serial be sold while in shipping, or from any location | **Decided by the owner, 2026-12-13: yes,** with a warning on the sale screen, because this is for tracking only. |
| 3 | Receive a shipment all at once, or only the serials that arrived | **Decided by the owner, 2026-12-13: tick what arrived;** the rest stays in shipping. |
| 4 | Where a customer return goes | **Decided by the owner, 2026-12-13: the location it was sold from.** |
| 5 | Printable transfer slip | **Decided by the owner, 2026-12-13: yes, a simple PDF.** |
| 6 | Number of locations and direction of transfers | **Accepted with the plan, 2026-12-13:** any number, either direction. |
| 7 | Cancelling a transfer | **Accepted with the plan, 2026-12-13:** allowed for pieces not yet received; they return to the From location. |
| 8 | Should a location ever block a purchase return or a bill edit | **Accepted with the plan, 2026-12-13:** never. The transfer shows what happened to the piece. |
| 9 | Who may ship, receive and manage locations | **Accepted with the plan, 2026-12-13:** the four new permissions above, given by the company's owner. Users are not tied to a location. |
| 10 | Cost of shipping between locations | **Accepted with the plan, 2026-12-13:** not part of this feature. It is recorded and attached with landed cost. |

## Phase 1 · Design and baseline

1. Record the owner's five decisions and the five points accepted with the plan.
2. Check every new name (tables, functions, routes, permission codenames, menu and report labels) against the serial-only audits, the retired-schema detection and the historical permission catalogue.
3. Rebuild the disposable PostgreSQL 16 fixture used for landed cost on the baseline commit: two active companies, a suspended company, a company without members and a fresh company. Include opening stock, sold, returned, resold and purchase-returned serials, draft reservations, linked expenses and bills with shipping.
4. Capture the baseline with the continuity tool, `tests/stock_locations_baseline.py`: row fingerprints of every business table, every existing definition, and the response of every report, purchase, opening stock and sale request for each company.
5. Run the complete suite on the baseline commit and keep the result.

**Exit criteria.** The decisions are recorded, no chosen name collides with a retired one, and the baseline can be reproduced for comparison after each later phase.

### Local implementation baseline (2026-12-13)

- **Baseline commit:** `5d06c73`. It is `main` at `deec19b` plus this plan and the continuity tool. It changes no application code and no tenant SQL.
- **Environment:** an isolated review stack built from a clean checkout of that commit, with PostgreSQL 16 on 127.0.0.1: `python3 deploy/review_stack.py start --project financee_review_regression_stockloc --port 8191`.
- **Suite on the baseline:** `python3 deploy/review_stack.py test --project financee_review_regression_stockloc` passed all 36 modules.
- **Fixture:** the data the suite leaves behind, plus `python tests/stock_locations_baseline.py seed`. That is the landed cost fixture and, in each of the two active review companies, two more bills with 10 serials, one more opening stock load, attaching and shipping on bills switched on, an expense linked to a bill and one to a serial, a bill with shipping, a sale, a customer return, a purchase return and a draft reservation.
- **Capture:** `python tests/stock_locations_baseline.py capture` records, for each of the five company schemas, a row fingerprint of all 51 tables, about 1,230 definitions, the rows of every view, the serial ledgers of every serial and up to 722 responses. Besides the landed cost set these are the opening stock, sale, draft and linked expense requests, which are the screens that will show a location. Two captures taken one after the other compare with zero differences.
- **Comparison basis:** restoring the dump and restarting the unchanged baseline build shows 10 differences and nothing else: PostgreSQL writes the two draft status checks of each schema in a different but equivalent form. Later phases are compared with that control capture, so the expected result is zero.
- **Kept outside the repository:** the captures, a `pg_dump` of the fixture database and the suite log, in the session's working folder and in the Docker volume `financee_sl_baseline`.

**How each later phase is checked.** Restore the dump, start the new build so that its startup applies the tenant SQL, capture again and compare. The comparison must report nothing except new `stock_location` objects, and every new table must be empty. Then the complete suite runs on the new build.

**Names checked.** The serial-only audits refuse 13 permission codenames (`view_warehouse`, `create_warehouse_transfer`, `view_physical_count` and their siblings), 15 table names, 8 `quantity_` functions, 5 routes and any feature key that starts with `quantity`; the production audit treats a `tenant_schema_metadata` table as the retired schema. None of them matches by pattern. This feature adds no feature key, names every table, view, function, index and sequence with `stock_location`, puts its routes under `/stock-locations/`, and uses the codenames `view_stock_transfer`, `create_stock_transfer`, `receive_stock_transfer` and `manage_stock_locations`, none of which exists today.

**Where a new tenant patch is registered.** `rollout_files` and `bootstrap_paths` in `tenancy/schema_families.py`, an apply step in `deploy/entrypoint.sh`, the app in `INSTALLED_APPS` and `financee/urls.py`, the suite runner, the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`, the pins in `tests/phase2_serial_runtime_removal_contracts.py`, and the Node test list in the CI workflow.

**Decided while tracing the code.**

- The location step of a bill edit runs before `update_purchase_invoice`, not after it. Location changes take one lock per company first, so a bill edit that removes a serial and a transfer that ships the same serial at that moment wait for each other in one order and cannot block each other.
- "Taking a serial off a transfer" and "cancelling a piece" are one action: a piece in shipping is cancelled with a reason and is back at the From location.

## Phase 2 · Tenant storage, rules and switch

1. Write `add_stock_locations.sql` with the tables, the read view and functions, and the write functions. Register it in `rollout_files` and `bootstrap_paths`, and add its apply step to `deploy/entrypoint.sh` after the landed cost step.
2. Add the `stock_locations` management command: `status`, `enable` with the starting location, and `disable`, for one or several companies. Actor and reason are recorded.
3. Add `tests/suite/test_stock_locations.py` and `tests/suite/test_stock_locations_switch.py` to the suite runner.
4. Re-pin the tenant SQL count and hash and the entrypoint order in `tests/phase2_serial_runtime_removal_contracts.py`, add the new tables to the table sets in `tests/phase24_serial_matrix.py`, and extend `tests/phase30_additive_upgrade.py` to prove the tables are absent before the upgrade and empty after it.

**Exit criteria.** Fresh and upgraded tenants hold the same objects and start with the option off. Installing the patch twice changes nothing. Every pre-existing function, view and trigger definition matches the Phase 1 capture, and no existing table has a new trigger. With the option off, every table fingerprint matches the baseline.

## Phase 3 · Locations and the purchase bill

1. Add a `stock_locations` app. Seed the four permissions after migrate, as the draft app does.
2. Add the locations panel: add, rename, deactivate and choose the default for new bills.
3. Add the Location box to the purchase bill and the opening stock load through an inline template tag, so the pages of a company that does not use the option stay byte-identical. Save the location in one gated step in the same transaction as the bill: the purchase view already has one, and the opening stock view gets one around its single statement and the new step. Re-pin the two views' source hashes in the same commit.
4. A reopened bill shows its location, read-only once one of its serials has been shipped. A page loaded before the option was switched on sends no location, and its bill counts at the starting location.
5. Add the interface text to all four language catalogues. Use the `Alerts` helper and semantic theme tokens.
6. Add `tests/suite/test_stock_locations_http.py`. Re-pin the UI file count and hash.

**Exit criteria.** In Chrome, a user adds a second location, saves a bill into each, corrects a bill's location and is refused after a shipment. Users without permission, the view-only group and a company with the option off are refused through the screen and through direct requests. With the option off, the purchase and opening stock pages, requests and responses match the baseline.

## Phase 4 · Ship, receive and the transfer slip

1. Add the transfer screen under `/stock-locations/`: a list of transfers by state, and a new transfer with From, To, date, note and serials entered by scanning or pasting. Each serial is checked as it is entered, and the screen shows the item names and counts before saving.
2. Add receiving: open a transfer, tick the serials that arrived or all of them, give the date.
3. Add the corrections: add or take off serials before the first receipt, cancel pieces in shipping, undo a receipt. Cancelling and undoing ask for a reason.
4. Add the PDF transfer slip.
5. Add the menu entry, shown only in a company with the option on to users who may open the screen.
6. Add `tests/suite/test_stock_locations_transfer_http.py` and a Node test for the screen's serial list and counts. Re-pin the UI hash.

**Exit criteria.** The acceptance example can be followed step by step in Chrome and shows the listed quantities. Two users shipping the same serial at the same moment result in exactly one success, and a repeated submission ships or receives once.

## Phase 5 · Reports and the sale screen

All of these are inside the existing Stock Reports page.

1. **Stock Serial Wise** and **Item Detail:** add a Location column. A piece in shipping shows "In shipping to" and the destination. The page's search box then filters by location.
2. **Stock Report:** add one quantity column per location and one for In shipping. The existing total stays and equals their sum.
3. **Serial Ledger** and its variants: add a panel under the ledger listing the serial's location history: the bill's location, each shipment and each receipt with its transfer number and date.
4. **Stock Transfers,** a new report chosen in the side panel like its neighbours: one row per shipped serial with the transfer number, ship date, From, To, item, state, receive date and days in shipping, filterable by date range, location, state and serial, with the page's own PDF and CSV.
5. **Sale and Draft Invoice screens:** show where each entered serial is, and the in-shipping warning.

Each report reads locations from a new function, and only when the company has the option on. The existing report functions stay untouched.

**Exit criteria.** The acceptance example shows the exact quantities on every listed report, PDF and CSV, in light and dark themes and in a right-to-left language. For a company with the option off, every report and sale response matches the baseline byte for byte.

## Phase 6 · Edits, deletions and returns

1. Exercise every row of the "Returns and edits" table on every path that can touch a tracked serial: purchase edit that keeps, adds, replaces or removes serials, purchase delete, opening stock delete, purchase return and its edit and delete, sale, sale return, resale, draft reservation and conversion, each of them for a serial at its first location, in shipping and received.
2. Exercise the transfer corrections: adding and taking off serials, partial receipt, receiving the rest, undoing a receipt, cancelling, shipping a piece back, and deactivating a location with and without stock.
3. Confirm that each refused action shows a clear message naming the transfer, location or serial, and changes nothing.
4. Confirm that each purchase, sale and return posts the same journal and stock movement as the baseline.

**Exit criteria.** Every serial in stock is at exactly one location or in shipping on exactly one transfer. For every item, the quantities by location and in shipping add up to the stock quantity. No transfer row points at a missing serial, and no existing action is refused because of a location.

## Phase 7 · Complete system test: local, CI and isolated staging

No production deployment is requested until every item in this phase has passed on the exact release commit.

| Test area | Required coverage |
| --- | --- |
| Tracking rule | Bill location, starting location for old stock and for bills without one, shipment, partial and complete receipt, shipping back, several transfers of one serial |
| Refusals | Shipping a serial that is sold, returned, at another location or already in shipping; same From and To; an inactive location; a receipt dated before the shipment; cross-company ids |
| Accounting and stock unchanged | Journal entries and lines, Trial Balance, party balances, cost of goods sold, Stock Worth, dashboard figures, stock movements and serial states identical before and after every location action |
| Totals | Quantities by location plus in shipping equal the stock quantity for every item after every step |
| Lifecycle | Every row of the "Returns and edits" table, plus duplicate submissions and concurrent writes |
| With landed cost and drafts | Linked expenses, bills with shipping and draft reservations behave as on the baseline for serials that are moved |
| Switch and isolation | Off for existing and new companies including `--all-features`, independent switches across three companies, today's screens when switched off with records, the opt-in kept after reinstall and restart |
| Whole-system regression | Every module in `tests/suite/run_all.py`, `test_system.py`, `test_http.py` and `test_transaction_lifecycle_deep.py`, each run with the option off and on; every Node test; translation catalogues; all repository contract scripts |
| Every screen by hand | A Chrome pass over every screen and report in the five languages, both themes, phone and desktop widths |
| Load | A transfer of several hundred serials, and the stock reports over a large stock, compared with the baseline timings |
| Upgrade and recovery | Upgrade of a populated database, a restart with transfers present, fresh provisioning, encrypted backup restore, and the previous production image started on an upgraded database that holds locations and open transfers |

1. Run the focused tests and the whole-system regression with the option off and on.
2. Compare the Phase 1 fingerprints before the upgrade, after startup, after a restart, after restoring an encrypted backup, and after starting the previous image.
3. Start an isolated local review stack on the exact commit with synthetic companies and hand it to the owner with a manual checklist covering the acceptance example. Stop for the owner's review.
4. After the owner authorizes a push, require the full CI workflow on the exact release commit.

**Exit criteria.** The whole-system regression, the browser pass and CI are green with the option off and on. Location actions leave every accounting and stock comparison identical. The rollback rehearsal shows the previous image working on the upgraded database and passing its own regression suite. The owner has checked the acceptance example by hand.

## Phase 8 · Production

1. Obtain production approval for the exact tested commit. Confirm a current backup and the rehearsed rollback image.
2. Deploy through the protected workflow with the option off for every company. Check the running commit, service health, each company's switch state, and accounting and stock continuity through the deployment's own before-and-after audit.
3. Enable the option for the client company with its starting location and add its second location. Check its first real bill, shipment and receipt against the client's own records, and its Trial Balance and stock quantities, which must be unchanged.
4. Enable further companies one at a time on request.
5. If a problem appears, disable the option for the affected company. Its records are kept, its screens return to today's form, and other companies keep their settings.

**Exit criteria.** The build is healthy in production, every company's books and stock match their pre-deployment state, and the client confirms that the reports show each piece where it really is.

## Working agreement

- Work on the local branch `feature/stock-locations` in small commits, one concern each, with tests and required contract re-pins in the same commit.
- Check each phase the way landed cost was checked: restore the Phase 1 database, start the new build on it, compare a new capture with the baseline, and run the complete suite.
- Use only synthetic data in local and staging tests. Production checks are read-only.
- Do not push, deploy or enable a company without the owner's explicit instruction at each gate.
- Update `PROJECT_CONTEXT.md`, `README.md` and `CLAUDE.md` with the new patch, command, routes, permissions and tests when the feature is complete.

## Outside this release

- A Location column on Stock Worth. That report already has two forms, with and without linked expenses, and worth by location can follow once the quantities are proven.
- Restricting a sale to the stock of one location, and tying users to a location.
- Sales reports by the location a piece was sold from.
- Transfers on the dashboard, in Spotlight and in Team Activity.
- Entering the cost of a shipment on the transfer itself.

## Implementation log

Each phase is checked the same way before its last commit: the Phase 1 database is restored, the new build is started on it so that its own startup applies the tenant SQL, a new capture is compared with the control capture, and the complete suite runs on the new build.

- **Phase 2 (2026-12-13, commit `c7bc092`).** Comparison with the control capture: 0 differences in 5 company schemas. Each schema gained 8 empty `stock_location` tables, 4 views and only `stock_location` functions, indexes and one sequence; every existing table fingerprint, definition, view, serial ledger and recorded response is unchanged, and no table has a new trigger. Complete suite: all 38 modules passed, with the two new ones: `test_stock_locations.py` (111 checks per company: the switch, the tracking rule, locations, the bill's location, shipping, receiving, undoing, cancelling, sale and both returns, a serial removed from its bill, a deleted bill, a reserved serial, and the books, the stock and the stock reports compared before and after every location action) and `test_stock_locations_switch.py` (a new company starts off and empty, companies switch independently, a refused group changes nothing, reinstalling keeps every setting). The additive upgrade check passed on the same database: the tables are absent before the upgrade, empty after it, and the production audit refuses a comparison once the option is switched on. Two things were settled while writing the rules: the "in stock" test lives in one view that both the serial view and the transfer lines read, so a long stock list does not call a function for each serial; and taking a serial off a transfer and cancelling it are the same action.
- **Phase 3 (2026-12-13, commit `bae43e8`).** Comparison with the control capture: 1 difference in 5 company schemas, the expected one. The shared `auth_permission` table went from 137 to 141 rows: the four stock location permissions, seeded after migrate. The other 137 rows have the fingerprint they had before. Every company table, definition, view, serial ledger and recorded response is unchanged (722, 721, 721 and 89 recorded responses in the four companies that have a member), so the pages of a company that does not use the option are byte for byte the pages they were, the menu included. Complete suite: all 39 modules passed, with the new `test_stock_locations_http.py` (61 checks per company through the real views). Also run on the working tree: every static check of the CI job that needs no database, among them the four language catalogues, the re-pinned contracts (264 UI files, `_serial_purchasing`) and the new `node tests/test_stock_locations.js`; `manage.py check` and `makemigrations --check` in the stack. By hand in the browser, in company "Review Beta" of the development stack with the option switched on: a location added, deactivated after a confirmation that names it, a purchase bill saved at the second location and reopened there, its location corrected, the box fixed with its sentence after the serial was shipped, an opening stock load's location corrected where the load is viewed, both themes, Urdu right to left, and a 375-pixel-wide screen. That last look found and fixed one fault: the hidden heading of the buttons column widened a right-to-left page on a narrow screen. A company with the option off shows nothing on either screen and has no Stock Locations screen. Phase 2's tenant SQL pin recorded an earlier draft of the patch; commit `94fccdc` corrects the pin, and the patch itself did not change.
- **Phase 4 (2026-12-13, commit `58ac0a3`).** Comparison with the control capture: the same single difference as Phase 3 (the four permissions in `auth_permission`); every company table, definition, view, serial ledger and recorded response is unchanged, because the phase adds no tenant SQL and no file that a company without the option loads. Complete suite: all 40 modules passed, with the new `test_stock_locations_transfer_http.py` (71 checks per company through the real views: who is shown and allowed what, the serial check, every step with its refusals, a repeated request and a request key reused for another change, the books before and after, what stays readable once the option is off). Two transfers sent at the same moment for one serial, each on its own database connection, ended as one saved transfer and one refusal that names the other. Also run on the working tree: every static check of the CI job that needs no database, among them the four catalogues (74 new sentences each), the re-pinned UI baseline (265 files) and the Node test, which now covers the serial list and counts, what a transfer offers, the request key and the slip on a stand-in document, and was shown to fail when the script is broken in four ways. By hand in the browser, in company "Review Beta" of the development stack: the acceptance example. A bill of 10 phones at Main warehouse, saved through the purchase view; 6 shipped to Shop on the screen (4 / 6 / 0); 5 received by ticking them (4 / 1 / 5); one sold and then returned with the sale and sale return functions, since the Sale screen is Phase 5's (4 / 1 / 4, then 4 / 1 / 5, and the transfer marks the piece Sold in between); the last received (4 / 0 / 6, the transfer now Received). Also by hand: a serial that is sold, unknown or already in shipping named in words before saving; serials added before the first receipt; a receipt undone and a piece cancelled, each with a reason and a confirmation; the slip in English and Urdu, looked at without saving a file; both themes; Urdu right to left; a 375-pixel-wide screen. Faults that this found and fixed: a count of one read "1 pieces", so counts are now written after a colon; in Urdu the words "date by user" were shown out of order and the slip printed the date's digits reversed; a long serial widened the page on a narrow screen; the list of transfers pushed its Open button out of view when a transfer's pieces were in several states. The catalogue's "From", "To" and "Note" mean a date range and an optional note, so a transfer's labels have their own wording.
- **Phase 5 (2026-12-13, commit `bc97f6e`).** Comparison with the control capture: the same single difference (the four permissions in `auth_permission`). Every company table, definition, view, serial ledger and recorded response is unchanged: the three new functions are `stock_location` functions, no existing report function was replaced, and the stock reports, sale, draft and confirm draft pages of a company without the option are byte for byte the pages they were. Complete suite: all 41 modules passed, with the new `test_stock_locations_reports_http.py` (39 checks per company through the real views: the acceptance example step by step as 10 / 0 / 0, 4 / 6 in shipping, 4 / 1 / 5, one sold while in shipping, returned by the customer, the last one received; the existing report responses compared byte for byte before and after shipping and receiving; a piece's moves; the Stock Transfers rows, totals, filters and limit; who is shown each part, for each company switch and each permission; the sale screens' lookup). The module was shown to fail when any one of five access rules is removed and when the report functions are broken in nine ways; the Node test, which now covers both new scripts and the seven guarded hooks in the stock reports script, was shown to fail in ten. How it is built: the existing reports and their requests are untouched. The page asks a second, new endpoint where the pieces are and adds the columns to its own table, so the search box, the PDF and the CSV pick them up without a change; if that second answer fails the report is still shown, with a line saying the locations could not be loaded. Each new endpoint asks for the same company switch and the same permissions as the report or screen it sits on. By hand in the browser, in company "Review Beta" of the development stack (4 at Main warehouse, 1 in shipping, 5 at Shop): Stock Report with a quantity per location and In shipping; the Location column on Stock Serial Wise and Item Detail and the search box filtering by it; a Serial Ledger with where the piece was bought into, where it is and its moves; the Stock Transfers report with its filters and totals; the PDF and CSV of each, read on screen without saving a file; the panel under the item lines of the Sale, Draft Invoice and Confirm Draft screens, with the warning for the piece in shipping, and a draft saved with it; dark theme, Urdu right to left and a 375-pixel-wide screen; and a company with the option off, whose pages carry none of it and whose requests to the new endpoints are refused. That look changed three things: the Location cell no longer wraps onto four lines in a narrow column, a short group on the sale panel opens by itself, and the label column of the PDF's location table is narrower. One thing seen and left alone because it is not from this work: at 375 pixels the Serial Ledger's own table is wider than the screen, with or without the option. The landed cost Node test's check that its tag sits inline on the stock reports page now accepts another inline tag after it.
- **Phase 6 (2026-12-13, commit `9fd587f`).** No application code changed: the phase is a test, and it found nothing to fix. Comparison with the control capture: the same single difference (the four permissions in `auth_permission`). Complete suite: all 42 modules passed, with the new `test_stock_locations_matrix.py` (49 checks per company). It runs 32 document actions on a piece at the location it was bought into, on a piece in shipping and on a piece received at another location: a bill edited with every serial kept (price, date, vendor, then another item and back), a serial added, corrected and removed, a bill and an opening stock load deleted, a sale with its edit, a swapped serial and its delete, a customer return with its edit and delete, a resale, a return to the vendor with its edit and delete, and a draft reserved, edited, released, confirmed, returned and cancelled. The same 32 actions run with the option off on the same parties and items. In each of the three places every action posted exactly the journal lines, stock movements, stock quantities and sold units it posts with the option off, none was refused, and after every one each piece in stock was at exactly one location or in shipping on exactly one transfer, the quantities by location and in shipping added up to each item's stock quantity, and no transfer line or bill location pointed at something that no longer exists. Then the transfer corrections one after another (a serial added and taken off, a partial receipt, an undone receipt, the rest received, a piece shipped back, a transfer cancelled, a sold piece taken off its transfer and returned by the customer, an empty location deactivated), fourteen refusals, a renamed location, and a piece carrying a linked expense shipped and received with its cost reading the same throughout. The matrix was shown to fail when the tracking rules are broken in five ways; a sixth change made no difference because a return to the vendor already clears the piece's own in-stock flag. The sale, return and draft screens carry no stock location code, which the module checks, so those screens run the functions the matrix drives and nothing else. About the refusals: one that is about a single piece or location names it (the serial, with its transfer or the location it is at; the location that still has stock). One that is about the whole transfer says "this transfer" and does not print its number, because it is shown on that transfer's own card; the starting location is likewise called "the starting location". The wording was left as it is. By hand in the browser, in company "Review Beta" of the development stack: a second transfer of six pieces, one of them then sold, one returned to the vendor and one removed from its bill. The transfer list, the transfer's card and the Stock Transfers report show them as "In shipping · Sold", "Returned to vendor" and "Removed from its bill", and the Stock Report shows 10 in stock as 1 + 5 + 4 in shipping. Receiving all received the four that were on their way, the sold one included; after the return to the vendor was deleted that piece waited on the transfer again, and the piece the customer returned was in stock at the location where it had been received. Deactivating a location that holds stock was refused on screen in words that name it.
- **Phase 7 (2026-12-14, commit `f3862cf`).** No application code changed since `bbd2728`; the phase added tests, one fix to a CI gate, and the documents. Details and the owner's checklist are in `tests/STOCK_LOCATIONS_REVIEW.md`. **Tests widened first.** The before-and-after comparison that follows every location action now also covers Stock Worth, party balances, cost of goods sold and six dashboard figures; a location of one company is shown to be out of reach of another by id; a bill with shipping per piece costs the same whether its pieces were moved or not; and a cancellation that meets a receipt of the same piece is held until the receipt commits and then refused, a check that fails when both locks are removed from the patch. **Existing behavior.** Against a control capture taken the same day from `deec19b` on the Phase 1 database, the release build showed 1 difference after its upgrade (the four permissions), the same after the option had been switched on everywhere with transfers in progress and off again, and the same under the previous build started on that database; with the option on, 18 pages changed in each of the two companies whose pages are recorded and no table, definition, view or report request did. **Whole-system regression** with the option off and with it on for every company with a transfer in progress: 42 suite modules, `test_system.py` with 0 failures, `test_http.py` 66 of 66 and the deep lifecycle harness passed both ways; afterwards every Trial Balance difference was 0, no stock was without a location and no piece was on two transfers. **Recovery.** A restart and an encrypted backup restored into a new database each left every location record identical. The previous build started on the upgraded database, passed its own 36 suite modules there, and through its own screens repriced a bill, removed, sold and returned pieces that were on a transfer and bought more; back on the release build every piece read as expected and the transfer was received in full. **The deployment's own audit**, run as the deploy script runs it (the new image's read-only audit before the upgrade, the upgrade, the comparison): no changed schema and continuity unchanged in five companies. **Load.** 1,000 serials shipped in one transfer in 0.04 s and received in 0.18 s and 0.03 s on a company with about 5,200 serials in stock; the existing stock reports took the same time with the option off and on. **Browser.** 980 page loads with the option on in five languages, two themes and two widths, and 392 with it off: no script error and no failed request; the Location column adds 33 to 128 px to the Stock Serial Wise table, which was already wider than the window. **CI rehearsed locally**, since CI needs a push: every step of the checks job and every stack gate except the arm64 smoke job. One failed: the migration-transition gate requires every permission to be retained across an upgrade apart from those seeded through `post_migrate`, and it did not know this feature's four ("got 142, want 138"). Commit `0449bc8` names them there and asserts them separately, as for the draft, report email and Team Activity permissions; the gate then passed 42 of 42 checks. **Final check of this commit:** the build of `f3862cf` was started on the restored Phase 1 database and compared with the Phase 1 capture: 1 difference in 5 company schemas, the four permissions (pages that print the date compare as notes there, because that capture is a day old; the same-day comparison above is the strict one). Complete suite on that build: all 42 modules passed, with the stock location modules at 111, 61, 72, 39 and 50 checks per company. The owner's review stack `financee_review_regression_slreview` runs the commit that records this entry, which differs from `f3862cf` only in this log and the review file. Nothing is pushed and no real company is switched on.
