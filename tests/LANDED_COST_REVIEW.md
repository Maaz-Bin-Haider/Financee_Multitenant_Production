# Landed cost: review checkpoint

Date: 2026-12-13. Branch: `feature/landed-cost`, based on `main` at `d1aaaa3`.
Application candidate: `288f2cc`. Later commits change tests and documentation only.
Nothing is pushed. No real company is switched on. Owner manual review is pending.

`LANDED_COST_PLAN.md` holds the rules and the per-phase log. This file records what the
complete system test showed and what the owner is asked to check by hand.

## What was built

- **Attach a paid expense.** A Payment or Contra entry posted to an Expense party can be
  attached, in whole or in part, to purchase bills, opening stock loads or single serials.
- **Shipping on the purchase bill.** Each item line takes an optional shipping amount per
  piece. Saving the bill posts one voucher for the bill's shipping, paid from Cash, a bank
  account, the bill's vendor or another party, and links each serial at its line's rate.
- **Reports.** The Serial Ledger, the stock reports, Stock Worth and the bill itself show
  purchase cost, linked expenses and final cost. Linked Expenses lists every voucher and
  where it is attached.
- Both options are per company and off for every existing and new company. A link never
  posts: stock value and cost of goods sold stay at purchase price.

## Verification

Mutating tests ran only on two disposable local stacks with synthetic companies:
`financee_review_regression_landed` (a copy of the Phase 1 database, five company schemas)
and `financee_review_regression_lcdev` (three companies holding links and shipping).

| Check | Result |
| --- | --- |
| Existing behavior unchanged | The Phase 1 capture of five company schemas (tables, definitions, views and up to 460 recorded page responses each) was compared with the release build after startup, after a restart, after an encrypted backup was restored, with the previous build started on the upgraded database, and on the release build again: 0 differences each time |
| Whole-system regression, three ways | With both options off, with attaching on, and with both on, for every company: all 36 suite modules passed, `test_system.py` reported 0 failures, `test_http.py` 66 of 66 requests, and the deep lifecycle harness passed. After each run every company's Trial Balance difference was 0 and no bill's shipping was out of step with its voucher |
| Feature modules | Six `test_landed_cost*.py` modules per company: links 151 checks, switches, payment and contra screens 52, reports 49, bill shipping 100, lifecycle 36 |
| Rollback rehearsal | The previous build (`d1aaaa3`) started without a refusal on a database holding 168 links and bills with shipping charged to the vendor, paid from Cash and paid from a bank. Journals, ledgers, Trial Balance and stock read identically, and the vendor's ledger still showed the shipping line. It refused, with the feature's own messages, deleting a linked payment, contra entry or bill, removing a serial that carries shipping, and moving such a bill's date; the bills were unchanged afterwards. Its own suite passed 29 of 30 modules; the thirtieth is a test-tool fault in that build on any review database with a suspended company, already corrected on this branch, and passes with the corrected file. Back on the release build the data was as before |
| Backup with linked data | An encrypted dump of the database holding links and shipping was restored into a scratch database: every landed cost table, the journals, the serials, the triggers and the charge sequence matched in three company schemas, the commit-time check was still deferred, and deleting a linked payment or bill was still refused |
| Fresh install and upgrade | The additive upgrade check passed on a schema from before landed cost existed. The tenant patch applied twice changed nothing. A company provisioned with `--all-features` starts with both options off |
| Load | On a company with about 4,700 serials in stock, a bill of 2,000 serials saved in 0.24 s with shipping and 0.31 s without; a full rewrite took 0.13 s against 0.11 s; a change of the shipping rate alone 0.04 s; a delete 0.08 s against 0.07 s. Stock Worth with final cost took 0.026 s against 0.017 s for the existing view, and the bill panel with 2,000 serials 0.12 s. Local sample, not a production capacity claim |
| Every screen in a browser | A headless Chrome pass loaded all 44 screens, a bill with shipping, an attached payment and the payment and contra attach screens in English, Urdu, Arabic, Hindi and Persian, light and dark, at 1280 and 375 pixels with both options on (980 page loads), and in English and Urdu with both options off and links kept (352 loads). No script error, failed request, wrong language, direction or theme, and no landed cost element outside the screen. The attach screen and the purchase screen's shipping block were also checked by eye on a phone-sized window |
| Languages | All 212 strings marked for translation in the feature are present in the Urdu, Arabic, Hindi and Persian catalogues; the catalogue test passed |
| Contracts and frontend tests | All 16 repository contract scripts, the four backup test scripts, nine Node test files, the settings and report email tests, `manage.py check`, `makemigrations --check --dry-run` and `release_preflight` passed |

### Not covered here

- CI has not run: it needs a push, which the owner has not authorized.
- No production data was read or changed, and no production deployment was rehearsed
  beyond the local rollback and backup checks above.
- The browser pass loads every screen and reports script errors, failed requests and
  layout faults. The entry flows (saving a bill with shipping, attaching, editing and
  removing links, the printed bill, exports) were exercised by hand during phases 3 to 6
  on desktop width, in English and Urdu and in both themes, not in every combination.
- The timings are from one laptop.

### Found along the way, outside this feature

These were present before this branch and are left as they are:

- `update_purchase_invoice` inserts a placeholder line with a fixed `item_id = 1`.
- The `walk_in_payments` command's balance check assumes no month has been closed.
- The stock report pages are about 90 pixels wider than a 1280-pixel window.
- `/report-email/` answers 403 for an operator account that is not set up to save reports.
- The invoice allocation and bank-split screens are not in the language catalogues.

## Review stack

Project `financee_review_regression_lcreview`, started with `deploy/review_stack.py` from
the branch head on a fresh database with the standard synthetic review companies.

- Address: `http://financee-review-regression-lcreview.localhost:8196`
- Sign-in names: `alpha_manager`, `alpha_staff`, `alpha_reader`, `beta_manager`,
  `beta_staff`. The shared password is in the stack's private `handoff.txt`, whose
  location the start command prints. It is not in Git.
- Added on top of the standard review seed, for Review Alpha only: expense accounts
  SHIPPING and REPAIRS, bank account REVIEW BANK holding 5,000.00, vendor REVIEW CARRIER,
  two paid expenses that are not attached yet (240.00 courier, 35.00 repair), and one bill
  of five `SHIPDEMO-` phones saved through the purchase screen with shipping of 100.00 a
  piece paid from the bank.
- Stop it with `python3 deploy/review_stack.py stop --project financee_review_regression_lcreview`.

## Manual checklist

Sign in as `alpha_manager`. Review Alpha has both options on, SHIPPING as its shipping
account and REVIEW BANK as the default payer. Review Beta has both options off.

### A. Attach an expense that was paid later

1. Open **Payments**, go back with **Previous** to the payment of 240.00 to SHIPPING
   ("Courier for the REVIEW phones") and choose **Attach to stock**.
2. Choose **Attach to a purchase bill**, find the bill of the `REVIEW-` phones and attach
   the whole amount, shared **Equally per piece**. Save.
3. Open **Stock Reports → Serial Ledger** for one of those serials. Expect purchase cost,
   the courier share and a final cost that is their sum.
4. Open the payment of 35.00 to REPAIRS, choose **Attach to serials** and attach it to one
   serial only. That serial's final cost rises by 35.00; the others do not move.
5. Open **Trial Balance** before and after steps 2 and 4. Expect no change: attaching
   posts nothing.
6. Try to delete the attached payment on the Payments screen. Expect a refusal that says
   to remove its links first.
7. On the attach screen lower the amount or remove the link, giving a reason. The
   **History** list shows who changed what.

### B. Shipping entered on the purchase bill

1. Open **Purchase**, vendor REVIEW VENDOR, item REVIEW PHONE, price 1000, **shipping
   100**, five new serials. The line shows "Shipping 500.00".
2. Under **Shipping**, "Paid from" starts on REVIEW BANK and the message names it. Save.
   Expect "Shipping 500.00 was taken from REVIEW BANK" with a contra entry number.
3. Check: the bill total and what REVIEW VENDOR is owed are 5,000.00; REVIEW BANK is
   500.00 lower; SHIPPING is 500.00 higher; each serial's final cost is 1,100.00.
4. Reopen the bill, change "Paid from" to **Cash** and save. The contra entry is replaced
   by a payment from Cash for 500.00, and REVIEW BANK is back where it was.
5. Change "Paid from" to **The vendor on this bill** and save. REVIEW VENDOR is now owed
   5,500.00, its ledger shows the bill and a separate "Shipping on purchase bill" line,
   and no money has left Cash or the bank.
6. Choose **Another party…**, search REVIEW CARRIER and save. REVIEW CARRIER is owed
   500.00 and REVIEW VENDOR 5,000.00.
7. Remove one serial from the bill and save: shipping becomes 400.00. Change the rate to
   120 and save: 480.00. Clear the rate and save: the voucher is gone.
8. Sell one of the phones below 1,100.00 but above 1,000.00. The below-cost warning
   compares with the final cost.
9. Download the bill's PDF: shipping prints on its own line under the total.
10. Sign in as `beta_manager`: the purchase screen has no shipping field and the payment
    screen has no attach action.

### Also worth a look

- The same screens in Urdu (Settings → Language), in dark mode and on a phone.
- **Stock Reports → Linked Expenses** and **Stock Worth**.
- `python manage.py landed_cost status --company-id 1` inside the web container.
