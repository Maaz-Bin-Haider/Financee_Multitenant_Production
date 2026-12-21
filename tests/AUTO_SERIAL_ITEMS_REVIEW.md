# Serial items and quantity items in one company: review checkpoint

Date: 2026-12-21. Branch: `feature/auto-serial-items`, based on `origin/main` at `7c3a3b4`.
Phases 1 to 7 are the commits `3f99e92` to `fe06a3d`; the commit that records this file adds
the whole-company test and the documentation. The checks below were all run before any
push. On 2026-12-21 the owner, with the local review copy before them, said to push to
`main`. No real company is switched on.

`AUTO_SERIAL_ITEMS_PLAN.md` holds the rules, the owner's decisions and the record of each
phase. This file records what the complete system test showed and what the owner is asked to
check by hand.

## What was built

- **Each item says how its stock is kept.** With the option on, an item is kept "By serial
  number" (the default, as in every company today) or "By quantity". The choice is made on
  the item pages and is fixed from the item's first purchase or opening stock load.
- **One document holds both kinds.** On a bill, an opening stock load, a sale and both
  returns, a phone's line takes its serials as always, and an accessory's line takes item,
  quantity and price. The system gives every piece of a quantity line a serial number of its
  own (`AS-` and ten digits) and never shows it.
- **Sales take the oldest pieces first** for an item kept by quantity, so its cost of goods
  sold is first in, first out. A phone is sold at its own purchase price, by its serial.
- **Returns.** A customer return can hold scanned serials and lines of "invoice, item,
  quantity"; a return to the vendor, scanned serials and lines of "bill, item, quantity".
- **Refusals** about a quantity line are worded in items and quantities, in five languages.
- **Reports.** Stock Worth, Item History, Sale-wise Profit and the Detailed Ledger show a
  phone as a row with its serial and an accessory as one row for each document line, with its
  quantity. Stock Serial Wise, the Serial Ledgers, Item Detail and Spotlight show serials of
  phones only. The Income Statement is by cost of goods sold. The report email reads what the
  screen reads.
- **The options beside it.** Shipping on purchase bills, linked expenses, invoice allocation,
  walk-in bank payments, split payments and the report email work with it. Draft Invoices,
  stock locations and automatic serials for every item are refused while it is on.
- **The switch.** Per company, off for every existing and new company, switched only while
  the company has no stock documents: the tick "Serial items and quantity items" on the
  admin's company page, or `manage.py auto_serial_items`.
- **One serial engine.** The existing purchase, sale, return and journal functions are called
  unchanged. No existing table, function, view or trigger was altered or replaced, no trigger
  was added, the tenant schema version stays 6, and there is no new Django migration.
- **The last check at the door.** Every answer to such a company passes one check as it
  leaves; a generated number found there is taken out and recorded. The tests fail if it
  ever has to take one out.

## Verification

Mutating tests ran only on disposable local stacks of this work
(`financee_review_regression_asi`, `financee_review_regression_asib`) and on the throwaway
stacks that the CI gate scripts build and remove.

| Check | Result |
| --- | --- |
| Other companies unchanged | The Phase 1 control capture was taken from the build before the feature (`4801556`): five company schemas, the automatic serials company included, with 65 tables, about 1,550 definitions, the rows of 22 views and 400 to 600 recorded responses each. With the final code on that database and the patch applied: **0 differences** across the five schemas |
| The option's own modules | Seven, each on a company of its own that is dropped afterwards: the rules 115 checks, items, purchases and opening stock 66, sales 44, both returns 67, the reports 40, the rest of the company 26, and the switch module |
| The books by hand | On the whole-company module: customer 16,150 and vendor 21,600 after a sale, both returns, a receipt and a payment; cash 523,700; cost of goods sold 33,600 (each phone at its own price, the accessories oldest first, less the returned ones); Stock Worth 100,500, equal to the stock account; the trial balance balances; the closed month's Income Statement equals its close |
| Stock | Every piece is in stock, sold or returned to the vendor and never two of them; no piece of an item kept by quantity has a typed serial and no phone a generated one; the Stock Report counts the pieces in stock |
| Hidden serials | Every answer of every module was searched (pages, reports, PDF data, CSV, the email's text, HTML and CSV, Spotlight, refusals), and the check at the door had nothing to take out |
| The serial harnesses on such a company | `test_system.py` (0 failures) and `test_transaction_lifecycle_deep.py` (2,702 of 2,702) ran unchanged on a company with the option on and no item kept by quantity |
| Whole-system regression | The complete suite on the final code: all modules passed, with a company that has the option and documents present in the database. `test_http.py`, every Node test, the catalogue test and every repository contract passed |
| CI's own gates, run locally | See "CI gates" below |
| Switch and isolation | Off for a new company; refused on a company with documents; each refusal between options, asked either way round, on the admin page under its own switch and from each command; two ticks that cannot go together refused on the page; nothing reaches another company; a reinstall keeps the setting |
| Load | A bill of 2,000 covers and 200 phones saves in about 0.1 s however large the company (0.25 s on a plain serial company where every cover is typed); a sale of 500 covers 0.4 s (0.6 s typed); every report over 20,000 pieces under 0.4 s |
| Upgrade and restart | The build before the feature, restored from the Phase 1 database, upgraded to the final code and restarted: healthy, patch applied to every company, comparison above |
| The earlier build on the upgraded database | The build before the feature was started again on the upgraded database that holds a company with the option and documents: healthy, its start-up SQL ran on every company without a failure, the other companies read as the baseline, and that company's books, balances and Stock Report read the same. As expected, its Stock Serial Wise and Stock Worth then show the generated numbers. Putting the final code back restored every answer |
| Backup and restore | The database was copied through `pg_dump` and `pg_restore` into a scratch database: that company's journal lines, pieces, setting, chosen items and numbering are identical, and the next generated numbers do not collide |
| By eye | Light and dark: the item pages, a bill, an opening stock load, a sale and both returns with both kinds of line, every report named above, the attach screen, Spotlight and the admin's company page. Phone width: a bill and a sale. Urdu: the sale screen |

### CI gates

Run locally from this branch on throwaway stacks, as `.github/workflows/ci.yml` runs them:

| Gate | Result |
| --- | --- |
| First job's checks (`manage.py check`, no missing migration, every Node test, every contract script, the remote and backup unit tests, the review stack test) | passed |
| `tests/ci_phase27_stack.sh serial` (fresh install, the serial matrix, the Phase 0 audit) | passed |
| `tests/ci_phase27_stack.sh full` (fresh install, two companies, the complete suite) | passed: all 68 modules, the seven of the option among them |
| `tests/phase3_recovery_local.py --cleanup-test` and `--executor-test` (the Phase 3B rehearsal, which runs the new tests on an older image) | passed, both |

The other gates of the workflow (creation freeze, runtime removal, metadata inventory,
compatibility, isolation, arm64, migration transition, recovery and staging) were not run
locally; they run on the push.

### Found and fixed along the way

- Item History listed shipping typed on a bill once for each piece of a quantity line; it
  is one amount for each voucher now.
- The attach screen spoke of "every serial on the bill" for such a company; it speaks of
  pieces now.
- Only the "Draft Invoices" tick is refused with the option, and a company could keep the
  other draft ticks, so the draft screens, the pending drafts report and the dashboard's
  card are now hidden for such a company whatever its ticks say.
- Two ticks that are each accepted alone but cannot go together (the option with stock
  locations, in one save) were refused only after the company row was saved; the page now
  asks for all changed modules together and refuses them before anything is saved.

### Not covered here

- A browser pass over every screen in all five languages and at phone width was done for a
  bill and a sale only; the owner's checklist below covers the rest.
- The gates listed above as not run locally.
- The encrypted backup tooling itself is unchanged and was not run again; the round trip
  above used `pg_dump` and `pg_restore` directly.
- Production. Nothing was read from or written to the production server in this work.

### Outside this work

Two things seen in passing, which are existing behaviour and were left alone:

- A plain serial company's purchase screen saves a line sent with a quantity and no serials
  (the browser never sends one, a crafted request can).
- A reopened bill or invoice may list its lines in another order than they were typed.

## Review stack

`python3 deploy/review_stack.py start --project financee_review_email_bothitems --port 8274`,
from a clean worktree on `5d40018`, the commit before the one that records this section
(which changes this file only). The project carries the report email's name because the
tool switches the report email on, with its capture inbox, only for a project of that name.
Application: `http://financee-review-email-bothitems.localhost:8274`. Capture inbox:
`http://financee-review-email-bothitems-mail.localhost:8275`. Two companies were then added
to it with a script of this review, with synthetic data only:

- **Phones and Accessories** (`both_manager`): the option on, with shipping on purchase
  bills, linked expenses, invoice allocation and walk-in bank payments. Items: GALAXY A15
  and IPHONE 13 by serial number, USB CABLE, PHONE CASE and CHARGER by quantity. Two bills,
  two sales, a customer return, a return to the vendor and three freight payments, two of
  them attached. A capture-only mailbox and one recipient are saved for the report email;
  a test email of 2026-12-12 was sent and read in the capture inbox: 13 units, a Quantity
  column, no generated number.
- **New Shop** (`newshop_manager`): empty, the option off, for switching it on.

The stack's own companies (`alpha_manager`, `beta_manager`) are ordinary serial companies,
and `review_operator` signs in to the admin panel. All accounts share the stack's one
synthetic password, kept in its private hand-off note outside the repository.

## Manual checklist

### A. Phones and Accessories (sign in as `both_manager`)

1. Items → edit GALAXY A15: "Stock kept" shows "By serial number" and cannot be changed,
   because the item has been bought. CHARGER shows "By quantity" and can still be changed.
   Adding an item shows the same choice, "By serial number" unless changed.
2. Purchases → Previous: the saved bills. The first holds four phones with their serials
   and cables and cases as quantities.
3. A new bill from CITY MOBILES: IPHONE 13 with two serials, CHARGER with quantity 30 and a
   price, shipping per piece on either. Save. Reopen it: the phones with their serials,
   the chargers as 30.
4. Sales → a new sale to WALK-IN TRADERS: GALAXY A15 by the serial IMEI-003, USB CABLE with
   a quantity. The line says how many are in stock. Save. Then ask for more cables than
   there are: the refusal names the item and the quantity.
5. A cash sale paid partly by bank: both kinds of line, the payment split.
6. Sale Return: scan a sold phone's serial and add a line of invoice, USB CABLE and a
   quantity. Purchase Return: a phone's serial and a line of bill, PHONE CASE and a quantity.
7. Reports: Stock Report, Stock Serial Wise (phones only), Stock Worth (a row for each
   phone, a row for each line of accessories), Item History, Item Detail, a Serial Ledger
   by a phone's serial, Sale-wise Profit, the Income Statement (cost of goods sold) and the
   Detailed Ledger of CITY MOBILES and WALK-IN TRADERS. Download a PDF and a CSV of two.
8. Pay Money → the payment of 900 to FREIGHT is not attached yet: attach it to the first
   bill and see its share on Stock Worth. Linked Expenses report.
9. Search (Spotlight): "IMEI" finds the phones; "AS-" finds nothing.
10. More → Report Email: send a test for a day with a sale and open the capture inbox.
11. Nowhere, on any screen, PDF, CSV or email, a number like AS-0000000001.

### B. The admin panel (sign in as `review_operator`, `/admin/`)

1. Companies → New Shop. Under "Features — Invoice allocation, linked expenses, stock
   locations, automatic serials, items by quantity" tick "Serial items and quantity items"
   and save: refused, "Switch Draft Invoices off first…" (checked on the review copy, and
   left unsaved). Untick "Draft Invoices" under the add-on modules, keep "Serial items and
   quantity items" ticked, and save: saved.
2. On New Shop now tick "Stock locations" (with a starting location), then "Automatic
   serials": each is refused under its own tick.
3. Companies → Phones and Accessories: untick "Serial items and quantity items" and save:
   refused, because the company has documents.
4. Sign in as `newshop_manager`: add an item "By quantity", buy it, sell it.

### C. The other companies (sign in as `alpha_manager`, then `beta_manager`)

1. Items show no "Stock kept" choice.
2. The purchase, sale and return screens ask for serials as before; the reports are as
   before; Draft Invoices are there.

### D. Languages, themes and phone width

1. Settings → Urdu, then Arabic: the choice on an item, a quantity line on a bill and a
   sale, and a refusal.
2. Dark mode on the same screens and on Stock Worth and Sale-wise Profit.
3. A phone-width window: a bill and a sale with both kinds of line.

### E. The switch from a terminal

`python manage.py auto_serial_items status --company-id <id>` inside the web container;
`enable` and `disable` need `--actor` and `--reason`.
