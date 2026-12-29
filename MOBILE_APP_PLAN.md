# Financee Go: the phone app for the multitenant Financee

> **Status, 24 December 2026: approved by the owner and built, phases 0 to 9, and given to the release the owner asked for that day.** What is proved and what is not is in section "Progress"; no real phone has tried it yet. What to try on real phones: `PHONE_TEST_STEPS.md`. Based on the code at `331b6a5`. The live server was not looked at.

## Summary for the owner

**What you get.** An app called **Financee Go** for iPhone and Android, opened from the Home Screen at `/mobile/` on the website's own address. It uses the same accounts, companies, rights and live records. No App Store, no new paid service. The website stays as it is.

**What it does.** Everything the website does, except the admin panel and Report Email. That includes month-end close, opening cash, opening stock, owner equity and the invoice PDF settings.

**Your decisions**

| Subject | Decision |
|---|---|
| Logo | Your own picture: two stacks of coins on blue. Redrawn in every size a phone asks for. The name under the icon is Financee Go |
| Languages | English, Urdu, Arabic, Hindi and Persian, all in the first release |
| Who can open it | Only when three things are on: the main switch, the company's switch and the person's right. The last two start off |
| Who goes first | A made-up test company, then Euronext. Nothing is switched on for Euronext without your yes on the day |
| Search | Parties and items for everyone who may see them. Serials and documents only where the company has Spotlight |
| Lost phone | Sign-in lasts 14 days, as on the website. A new admin button signs one person out of every device |
| PIN, and use without internet (24 December 2026) | A PIN of 6 digits may open the app in place of the user name and password. A phone with a PIN keeps what its person may look at and shows it without internet; nothing can be saved then. Section 13 |

**Pictures** (drawn by Flutter itself, with made-up data): [English](mobile_app/plan/english.png), [Urdu](mobile_app/plan/urdu.png), [dark and Hindi](mobile_app/plan/dark_hindi.png), [the logo](mobile_app/plan/logo.png).

**Four things to know**

1. **Saving is safer in the app than on the website.** The app records each save together with the entry itself, so a lost answer can always be cleared up. The website's own protection is good, but has a small gap when the server stops at the wrong moment.
2. **Two people changing one entry.** On the website today the later save wins silently, except for several amounts saved together. The app will stop and say so. The website can still overwrite a change made in the app; correcting that is a separate job.
3. **Two decimals.** Invoices and books keep two decimals, even for a currency that has three. The app shows and saves the same.
4. **New sentences need a reader.** Most words come from the website's own translations. I write the new ones myself, so someone who reads each language should look at them before release.

**Approving this plan also approves these two choices, unless you say otherwise**

1. **Company switch:** a tick on the company's page in the admin panel, off for every company, old and new.
2. **Testing on real phones:** first planned on a separate copy at an address of its own. On 24 December 2026 the owner chose to release without that copy, so the phones are tried on the live system, in a made-up company, before any real company gets the app.

**After your approval** I build all ten phases on my own branch and send pictures after each one. I still ask before pushing, releasing, touching the live server, or switching anything on.

---

# Details for a developer

## 1. Scope: every page of the website

"Kinds" says which companies have the page: **S** every item by serial, **Q** quantity only (`auto_serials`), **M** some of each (`auto_serial_items`). Creating, changing and deleting also need the `create_`, `update_` or `delete_` right of the same name, and the `view_only_users` group may change nothing. The source is `spotlight/policy.py`, `financee/security.py`, `tenancy/features.py` and the views.

### Entries

| Page | Address | Right to open | Company switch | Kinds |
|---|---|---|---|---|
| Sale | `/sale/sales/` | `view_sale` | `sales` | S serial lines, Q quantity lines, M both |
| Purchase | `/purchase/purchasing/` | `view_purchase` | `purchases` | S, Q, M as above |
| Sale return | `/saleReturn/create-sale-return/` | `view_sale_return` | `sale_returns` | S, Q, M as above |
| Purchase return | `/purchaseReturn/create-purchase-return/` | `view_purchase_return` | `purchase_returns` | S, Q, M as above |
| Receipt | `/receipts/receipt/` | `view_receipt` | `receipts` | all |
| Payment | `/payments/payment/` | `view_payment` | `payments` | all |
| Contra | `/contra/contra/` | `view_contra_entry` | `contra` | all |
| Draft invoice | `/draft/` | `view_draft_invoice` | `draft_invoices.drafts` | S |
| Confirm draft | `/draft/convert/screen/` | `confirm_draft_invoice` | `draft_invoices.confirm` | S |
| Confirmed draft return | `/draft/return/screen/` | `view_draft_return` | `draft_invoices.returns` | S |
| Pending drafts | `/draft/pending/screen/` | `view_pending_drafts_report` | `draft_invoices.pending_report` | S |
| Opening stock | `/opening-stock/` | `view_opening_stock` | `opening_stock` | S, Q, M as above |
| Opening cash | `/set-opening/` | `can_set_or_update_opening` | `opening_cash` | all |
| Owner equity | `/owner-equity/` | `can_manage_owner_equity` | `owner_equity` | all |
| Month-end close | `/month-close/` | `can_close_period` | `month_close` | all |
| Stock locations and transfers | `/stock-locations/` | `view_stock_transfer` or `manage_stock_locations`; shipping `create_stock_transfer`, receiving `receive_stock_transfer` | company setting, not a switch | S |
| Allocations of one entry | `/invoice-allocations/<kind>/<id>/` | the entry's own right | company setting | S, M |
| Linked expenses of one entry | `/landed-cost/<kind>/<id>/` | the entry's own right | company setting | all; no serial targets in Q |

Shipping cost on a purchase bill (S, M), bank payments on a cash sale, notes on the PDF and attached files are parts of the pages above. They follow their own setting or switch.

### Records, lists and settings

| Page | Address | Right to open | Company switch | Kinds |
|---|---|---|---|---|
| Parties | `/parties/parties-dash/` | `view_party` | `parties` | all |
| Items | `/items/items-dash/` | `view_item` | `items` | all; M chooses how an item is kept |
| Sales Invoices | `/invoices-and-bills/sales/` | `view_sale`; cost and profit also `can_view_sale_wise_profit` | `sales` | all |
| Purchase Bills | `/invoices-and-bills/purchases/` | `view_purchase` | `purchases` | all |
| Allocations | `/invoice-allocations/` | `view_accounts_reports_page` and the right of a document it lists | company setting | S, M |
| Linked Expenses | `/invoices-and-bills/linked-expenses/` | `view_stock_reports_page` and the right of an entry it lists | `stock_reports` and company setting | all |
| Team Activity | `/activity/` | `view_team_activity` | `team_activity` | all |
| Settings: language | `/settings/` | anyone signed in | none | all |
| Settings: invoice PDF | `/settings/` | `manage_invoice_pdf` | `pdf_export.documents`; ready texts also `pdf_export.invoice_notes` | all |

### Home and the dashboard (`/home/`)

| Part | Right | Switch |
|---|---|---|
| Sales and profit, chart | `view_dash_sales_profit` | `dashboard.sales_overview` |
| Cash | `view_accounts_reports_page` | `dashboard.cash_balance` |
| Stock figures, low, fast and slow items | `view_dash_stock_overview` | `dashboard.stock_overview` |
| Stock worth | `view_dash_stock_overview`, `view_stock_reports_page` and `view_stock_worth_report` | `dashboard.stock_overview` and `stock_reports.stock_worth` |
| Party, bank and expense balances; receivable; payable | `view_accounts_reports_page` and `view_company_valuation` | `dashboard.balances` |
| Top customers and vendors | `view_dash_top_parties` | `dashboard.top_parties` |
| Receivables aging | `view_dash_receivables_aging` | `dashboard.receivables_aging` |
| Recent transactions | `view_dash_recent_transactions` | `dashboard.recent_transactions` |
| Expenses | `view_dash_expense_tracking` | `dashboard.expenses` |
| Alerts | `view_dash_smart_alerts` | `dashboard.smart_alerts` |
| Draft reservations | `view_dash_draft_reservations` | `draft_invoices.dashboard_card` |

A part a person may not see is left out, never shown as zero.

### Reports

All accounts reports also need `view_accounts_reports_page`, all stock reports `view_stock_reports_page`. The switch is the group and the name shown.

| Report | Address | Right | Switch | Kinds |
|---|---|---|---|---|
| Party Ledger | `/accountsReports/detailed-ledger/` | `view_detailed_ledger` | `accounts_reports.detailed_ledger` | all |
| Detailed Ledger | `/accountsReports/detailed-ledger2/` | `view_detailed_ledger` | `.detailed_ledger2` | all |
| Cash Ledger | `/accountsReports/cash-ledger/` | `view_cash_ledger` | `.cash_ledger` | all |
| Trial Balance | `/accountsReports/trial-balance/` | `view_trial_balance` | `.trial_balance` | all |
| Expenses | `/accountsReports/expenses/` | `view_trial_balance` | `.expenses` | all |
| Accounts Receivable | `/accountsReports/accounts-receivable/` | `view_receivable` | `.accounts_receivable` | all |
| Accounts Payable | `/accountsReports/accounts-payable/` | `view_payable` | `.accounts_payable` | all |
| Bank Accounts | `/accountsReports/bank-accounts/` | `view_receivable` and `view_payable` | `.bank_accounts` | all |
| Stock Report | `/accountsReports/stock-summary/` | `view_stock_summary` | `stock_reports.stock_summary` | all |
| Stock Serial Wise | `/accountsReports/stock-report/` | `view_serial_wise_stock` | `.stock_report` | S, M |
| Stock Worth | `/accountsReports/stock-worth-report/` | `view_stock_worth_report` | `.stock_worth` | all |
| Item History | `/accountsReports/item-history/` | `view_item_history` | `.item_history` | all |
| Item Detail | `/accountsReports/item-detail/` | `view_item_detail` | `.item_detail` | S, M |
| Serial Ledger | `/accountsReports/serial-ledger/` | `view_serial_ledger` | `.serial_ledger` | S, M |
| Serial Ledger Sold Flag | `/accountsReports/serial-ledger-sold-flag/` | `view_last_purchasing` | `.serial_ledger_sold_flag` | S, M |
| Serial Ledger Purchase | `/accountsReports/serial-ledger-purchase-only/` | `view_serial_ledger_purchase_only` | `.serial_ledger_purchase_only` | S, M |
| Serial Ledger Sale | `/accountsReports/serial-ledger-sale-only/` | `view_serial_ledger_sale_only` | `.serial_ledger_sale_only` | S, M |
| Item Last Purchase | `/accountsReports/item-last-purchase/` | `view_last_purchasing` | `.item_last_purchase` | all |
| Items Last Sale | `/accountsReports/item-last-sale/` | `view_last_sale` | `.item_last_sale` | all |
| Stock, serial and transfer reports by location | `/stock-locations/reports/...` | the stock report's own right; transfers `view_stock_transfer` | company setting | S |
| Company Position | `/accountsReports/monthly-position/` | `view_sale_wise_profit_report` | `monthly_reports.monthly_position` | all |
| Income Statement | `/accountsReports/monthly-income/` | `view_sale_wise_profit_report` | `monthly_reports.monthly_income` | all |
| Eight Sales Reports | `/sales-reports/` | one `can_view_*` right each | `sales_reports.<report>` | all |

**Left out:** the admin panel (user accounts, rights, companies, billing) and Report Email.

**Test for this section:** a test walks the website's address list and fails when an address is in neither this table's list in code nor the list of what is left out. A page added to the website later cannot be forgotten.

## 2. Shape

```text
 Website (as today)          Financee Go at /mobile/
          \                      /
            Cloudflare > nginx > Django
            sign-in, company, subscription, switches, rights, limits
                          |
              PostgreSQL, one schema per company
```

| New folder | What it holds |
|---|---|
| `mobile_app/` | The Flutter project, its fonts, its browser scripts and its tests. Outside `static/` and `templates/` |
| `mobile_app/logo/` | The logo as drawings that keep sharp at any size: rounded, filled, for a browser tab, with the name, and the owner's whole picture. `mobile_app/web/icons/` holds the finished sizes: 512 and 192 (rounded and filled), 180 for iPhone, 32 for a tab |
| `mobile/` | A small Django app: start page, start-up answer, access check, safe saving, "what became of this save" |

**Flutter 3.50.4**, the version of the first app, kept in `mobile_app/.flutter-version`. Django and PostgreSQL decide everything about money, stock and rights. The app only asks and shows.

### Routes

**Reused as they are:** every address in section 1 and the read, lookup and save routes under it. So rights, switches, subscription, limits, CSRF, the filter for generated serials and Team Activity all apply without being written twice.

**New, four in all**

| Address | What it does | Guard |
|---|---|---|
| `/mobile/` and the app's own page addresses | The start page. Holds no data | Open to all |
| `/mobile/manifest.json` | Name, icons, colours | Open to all |
| `/mobile/api/start/` | Who is signed in and what they may do | Answers in every state; gives business data in none |
| `/mobile/api/settle/` | What became of a save | Every guard; only the person's own key |
| `/mobile/api/screen/<name>/` | The lists a page of the website carries inside itself: for Sale the customers, the items with their stock, the banks and the ready texts; for Purchase and Opening Stock the vendors, the items, the locations and who pays the shipping; for a return the parties, and whether payments can be tied to invoices | Every guard; each list by the website's own right and switch for it |

`/mobile/` is **not** added to `TENANT_GUARD_EXEMPT_PREFIXES`. The first three views carry a mark the middleware knows. A test asserts that no other `/mobile/` address has it.

Each request sends `X-Requested-With: XMLHttpRequest`. An answer that is HTML or a redirect to sign-in is never read as success. `success`, `status`, `ok`, `confirm` and `denied` are read by one function, tested against recorded answers of every route.

## 3. Who may open it

| Gate | Where | At the start |
|---|---|---|
| Main switch | `MOBILE_APP_ENABLED` in the server's settings | On since the release, as the owner chose; by itself it lets nobody in |
| Company | The key `phone_app` in `Company.disabled_features`, whose **presence** means on | Off for every company, because no company has the key |
| Person | The right `auth.use_mobile_app`, made by a `post_migrate` handler | Given to nobody |

- The company key follows the existing `classic_look` pattern. It is not a feature: it is kept by the admin form, `_set_features`, `provision_tenant` and `with_look`, and left out of `switched_off_count`. The field stays a list of strings. No company row is written at a release.
- The right is named in `tests/phase4b_migration_transition.sh`, as seeded and not automatically granted. A superuser who belongs to a company has every right by nature, so only the other two gates hold for them.
- The middleware refuses any request that carries the app's header while a gate is shut. This keeps the app honest. It is not a new wall around the website, which the same person may use anyway.

### What the start-up answer says

| State | What the person sees |
|---|---|
| Not signed in | The sign-in page |
| No company | "Your account is not linked to a company yet." |
| Company inactive, or subscription blocked | The same explanation as the website's suspended page |
| App off, or no right | "The phone app is not switched on for you." With a link to the website |
| Fine | Home. A line in amber when the subscription is close to its end or in its grace days |

For a person who may enter, the answer holds: name, company name, currency and decimals, language and direction, the server's day, subscription notice, the `features` map with the hidden reports taken out, the pages they may open, their rights, the kind of stock, the company settings, and a scope token.

A 403 `denied` can mean no right, switched off or suspended. The app then asks the start-up route again and shows the real reason. PDF and CSV buttons follow the `features` map, because those two switches have no address to block.

## 4. Companies never mix

- The server takes the company from the signed-in user. The app sends no company id or schema name.
- **Scope token:** an HMAC of user, company and session, as Spotlight already has. The app sends it back with every request. The server only ever uses it to **refuse** (409, "sign-in changed"), never to choose a company. So a screen left open by one person cannot save under the next.
- **On the phone:** the theme, and one unfinished entry per kind, stored under a code for user and company. Never a password. Balances, reports and lists of customers only on a phone with a PIN, locked by it, since the owner asked for that on 24 December 2026 (section 13); on any other phone never, and names for search live in memory only.
- **Signing out, or another person signing in:** memory is emptied and the page is loaded afresh before anything is drawn, so the back button has nothing to return to.
- **Coming back to the front:** the app covers the screen, asks the start-up route, and uncovers it only if user, company, rights, switches and subscription are unchanged.
- Every answer to the app is `Cache-Control: no-store`. The service worker (section 13) keeps the app's own files, which are the same for everybody, and lets every answer of the business pass.

**Test:** two companies with the same party names, item names, serials and document numbers. Every route the app uses is called by each with the other's numbers, for reading, changing, deleting and downloading.

## 5. Saving

### Is the website's protection enough?

`@save_once` keeps a key in the cache for 24 hours and gives the first answer again. For phones three things are missing:

1. The key is marked finished after the database has committed. If the worker dies between the two, the key frees itself after 5 minutes and the same entry can be saved again.
2. Nobody can ask what became of a save without sending it again.
3. Drafts, parties and items do not use it.

**So yes, we need a table like the first app's.** `@save_once` stays unchanged for the website.

### Design

- **Table** `mobile_requests` in each company's schema: key, user, kind, fingerprint of the content, document number, time. No journal, no trigger, no change to an existing object.
- **One middleware, innermost,** which acts only when the app's key header is present and the route is on a fixed list. It opens a transaction, takes the key, calls the website's own view, writes the document number, and commits all of it, or none.
- Everything before it (company, subscription, switches, rights, limits, CSRF) has already run. Team Activity reads the answer after it, as for the website.
- Before the commit it runs `SET CONSTRAINTS ALL IMMEDIATE` and a plain `SELECT 1`. The website's views swallow some database errors, and inside an outer transaction such an error has undone everything. The check makes sure that is never reported as saved.
- The app does **not** send `X-Save-Key`. Otherwise the cache could call something saved that was then rolled back.
- **Payment, receipt, contra and allocations** are forms, and answer with a redirect and a message. A `Kind` with `form=True` is sent as a form, with repeated fields for several amounts, and the middleware turns the messages into JSON, so the views stay as they are.
- **An allocation or a linked expense** is saved about a voucher (`about` in its `Kind`) and has no version of its own: it sends the amounts its page showed, and the website refuses it when they are not those any more. Their pages have their data only in HTML, so `mobile/shown.py` gives the app the same data, from the context of the website's own view.

### What happens when

| Event | Result |
|---|---|
| Double tap, or two sends at once | The second waits for the first, then gets the same document |
| The answer is lost | The app asks `/mobile/api/settle/`. Saved: it opens the document. Not saved: the key is used up, so a late copy can never save, and the entry stands ready to send again |
| The app is closed in the middle | The key is kept with the unfinished entry, and asked about at the next opening |
| No signal | "Not known yet." Save stays shut until the server has answered |
| Same key, other content | Refused |
| `confirm` (selling below cost) | Nothing saved, key free, the question is asked |

**Someone else's change.** When a document is opened, the server adds a version: a hash of what the website's own reader says about it. A save or delete sends it back and is compared while the row is locked. If they differ, nothing is saved and the app says so. Several amounts saved together use the version check they already have. **The website today** has only that one check; for a single sale, purchase, return, receipt, payment or contra, the later save wins.

**Amounts** travel as text. Totals shown before saving are marked as a preview; saved totals come from the server. Dates start from the server's day, never the phone's.

### Steps for the table, as `CLAUDE.md` asks

Idempotent `tenancy/sql/add_mobile_requests.sql`, a file of its own like the newest modules: `rollout_files` and `bootstrap_paths` in `tenancy/schema_families.py` give it to a new company, its line in `deploy/entrypoint.sh` to the existing ones; it is not copied into `tenant_template.sql` or `production_hardening.sql`; new pins; the table sets in `tests/phase24_serial_matrix.py` and `tests/phase30_additive_upgrade.py`. `build_multitenant_db.sql` is left alone. The schema version stays 6. About 12 MB for 100,000 saves.

## 6. Generated serials

- For Q, and for quantity lines in M, the app sends item, quantity, price and an optional note, to the same routes and in the same form as the website's page.
- Every answer already passes `at_the_door` in the middleware. The app shows no serial field where the server says there is none.
- **Test:** every answer, screen text, PDF and CSV of the acceptance run is searched for `AS-` and ten digits.

## 7. Languages

- **Direction:** Urdu, Arabic and Persian mirror the whole screen. Money arrows and trend lines do not mirror. Serials, amounts and dates always read left to right. The first app has 56 places written as left or right; each becomes start or end.
- **Digits:** Western digits everywhere, as on the website.
- **Fonts, packed in the app:** Inter (Latin), Noto Sans Arabic (Urdu, Arabic, Persian) and Noto Sans Devanagari (Hindi), all under the Open Font License. Only the font of the chosen language is loaded. Flutter's own fallback address is turned away from Google.
- **Words:** from the website's catalogues (1,863 entries in each language) wherever the English is the same. New ones go into the app's own files. No text is sent to a translation service.
- **Choosing a language** uses the website's `/settings/` route, so both stay the same.
- **PDFs** use the website's `locale_pdf.js`, given the packed fonts so they look alike on every phone.

**Tests:** every phrase exists in all five languages; every letter in them has a glyph in the packed fonts; no request leaves for another host; every screen is drawn in all five languages at 320, 360 and 430 points, light and dark, with nothing cut off.

## 8. Reports, PDFs and downloads

The server works out every figure. The website's scripts add up the shown columns and lay them out, but most are tied to their page.

| Choice | For | Against |
|---|---|---|
| Split about ten website scripts into shared parts | One place for the layout | Changes many pinned files in daily use, and risks the website |
| **Write the app's version, held equal by a test (recommended)** | The website stays untouched | A change to a website report must be made in both. The test says so |

The test gives the website's script and the app's the same server answers and compares rows, totals, PDF tables and CSV lines.

**Used directly, unchanged:** `report_pdf.js`, `sale_invoice_pdf.js`, `purchase_invoice_pdf.js`, `draft_reports.js`, `landed_cost_reports.js`, `stock_location_reports.js`, `team_activity.js` and `locale_pdf.js`. The PDF of a return stands inside the website's two return pages and cannot be taken from there: `mobile_app/web/return_pdf.js` draws it again, and `tests/test_phone_app.js` holds it equal to theirs line by line. The libraries for PDF and Excel are packed in the app, not fetched from another site.

**Sharing** goes through the phone's share window. The file is made first and shared by the tap, because iPhone allows it only directly after one. Each export is recorded in Team Activity through the website's `/activity/record/`.

**Search:** names of parties and items come from the website's own lists (`/parties/parties-list/`, `/items/items-list/`), which already ask for the right and the switch. They are held in memory and matched on the phone at each letter, with no waiting and no request. Serials and documents are asked from Spotlight where it is on; a late answer to an earlier letter is dropped.

## 9. Build, release and switching off

**Build**
1. One CI job, `phone-app`, builds Flutter once, on the normal processor, with `--no-web-resources-cdn` and `--web-content-hash`, and runs the app's tests, those in Chrome too. Flutter is the version in `mobile_app/.flutter-version`, checked by its SHA-256.
2. It hands the files to every job that builds the image, for both processor types. `tests/test_phone_app.js` refuses a CI file in which one of them does without.
3. The Dockerfile puts them in `static_build/financee-go/<build>/`, where `<build>` comes from their content. The existing start script already copies that folder to the shared volume.
4. An image built without them still works. `/mobile/` then says the app is not installed, and the website is unaffected.

**Serving.** Only the start page comes from Django at `/mobile/`, never stored. It points to `/static/financee-go/<build>/`. A new build has a new address, so Cloudflare cannot hand out old files, and a phone still on the last build keeps finding its own. No nginx, compose or Cloudflare change is needed, and the security headers stay as they are.

**Release**, each step with your yes: push the branch and let the CI run; merge to `main`, which starts a release that waits for your approval; a made-up company, tried on real phones; Euronext. The main switch is on with the first release, which still changes nothing for staff. In the admin panel, the new tick, the new right and the sign-out button appear.

**Switching off, fastest first**
1. One person: take the right away, and use the sign-out button.
2. One company: untick it in the admin panel.
3. Everyone: `MOBILE_APP_ENABLED=False` in the server's `deploy/.env`, then start the web container again with `docker compose up -d web`, so that it reads the file.
4. Go back to the last release. The table may stay; the website does not use it.

**Lost phone.** On the user's page in the admin panel, "Sign out of all devices" deletes that person's sessions, for the website too. It needs the right to change users. A changed password or a deactivated account already does the same today. Each of the three ends the phone's PIN at the server too; what the phone kept is removed the next time it has internet, and without internet it stops opening after 7 days at the latest.

## 10. Tests

| What | How |
|---|---|
| Same result as the website | Each kind of entry is made, changed and deleted once through the website's screen route and once through the app's, in two fresh companies. Documents, stock, journal lines, balances and Team Activity are compared table by table, for S, Q and M |
| Once only | Double send, lost answer, dead worker, two phones, late copy, for every kind of save |
| Someone else's change | Refused in the app for every kind |
| Rights and switches | Every route, with and without each right and switch; no company, blocked, grace days, view-only group; also by direct address |
| Companies apart | Section 4 |
| Figures | Every report and dashboard figure equals the website's, for the same person and moment |
| Languages, generated serials | Sections 6 and 7 |
| The app itself | Flutter tests, and a browser run of whole tasks at phone size; iPhone simulator and Android emulator |
| Nothing else broken | Every existing test and release check. Pins renewed only for files changed on purpose |

All tests use containers of their own and made-up data.

**Website files expected to change** (with their pins, in the same commit): `tenancy/features.py`, `tenancy/admin.py`, `tenancy/middleware.py`, `provision_tenant.py`, `financee/settings.py`, `financee/urls.py`, the user page of the admin, `deploy/Dockerfile`, `.dockerignore`, `deploy/entrypoint.sh`, the CI file, the tenant SQL files of section 5 and the tests that name rights and tables. No business screen, script or view.

## 11. Phases

| Phase | Content | Done when |
|---|---|---|
| 0 | Start page, sign-in, company state, five languages, fonts, scanner, sharing one PDF | Works in both simulators; nothing fetched from another host |
| 1 | Home, dashboard, search, menu by rights and switches | Every figure equals the website's |
| 2 | Safe saving; Sale for S, Q and M, with its PDF and notes | The saving tests pass for Sale |
| 3 | Purchase, both returns, opening stock | The same for each |
| 4 | Receipt, payment, contra, several amounts, allocations, linked expenses | The same for each |
| 5 | Drafts, stock locations and transfers | The same for each |
| 6 | Parties, items, accounts reports, Invoices & Bills | Reports equal the website's |
| 7 | Stock, sales and monthly reports | The same |
| 8 | Attached files, Team Activity, owner equity, opening cash, month-end close, invoice PDF settings, "Sign out of all devices" | The same |
| 9 | Acceptance: every company kind, right and language | Section 10 is green |

### Progress

| Phase | State | Proved | Not proved yet |
|---|---|---|---|
| 0 | Done, 23 December 2026 | Locks 69/69; app 60/60; script 20/20; the built app in Chrome in five languages, a barcode read through a made-up camera, nothing asked of another site; iPhone simulator: opening, sign-in, light and dark, the phone's own share window with the PDF; the PDF in five languages | Android (its Chrome asks for Google's terms, which need the owner's yes); a real camera; WhatsApp itself; the app's own translations read by a speaker of each language |
| 1 | Done, 23 December 2026 | App 134 tests; script 21/21; the built app in Chrome 7/7; locks 77/77, website pages 160/160, switches 298/298, subscription 40/40, search 14/14, activity 19/19; nine figures of Home equal to the website's Dashboard, read live by one person in each of the three kinds of company; the lists, orders, words and PDF tables equal to what the website's own script makes of the same answers; every page of figures in five languages at two letter sizes | The whole server suite with the app's middleware (comes with phase 2); each figure of the dashboard's lower cards live against the website (only by the shared cases); the pages behind the menu still say that they come later |
| 2 | Done, 23 December 2026 | Every module of the server suite (73), each in a clean database of its own; Sale saved in the app and on the website equal table by table for the three kinds of company (157, 151 and 159 checks); app 214 tests; script 22/22; the built app in Chrome 8/8; 21 real invoices equal to the website's, the 18 in English byte by byte; the release checks of `ci.yml` except the one named beside | `tests/phase4b_migration_transition.sh` (needs two older published images; it runs with the release); a sale on a real phone, with a real camera and a lost signal; files attached to a sale (phase 8) |
| 3 | Done, 23 December 2026 | Purchase, both returns and opening stock, saved in the app and on the website, equal table by table for the three kinds of company (purchase 171, 122 and 162 checks; returns 244, 215 and 247; opening stock 100, 93 and 94); all 76 modules of the server suite; app 283 tests; script 24/24; the built app in Chrome 9/9; the PDFs of 12 bills and 6 returns beside the website's: the same but for the printed time and one doubled word of theirs; the upgrade check and the release checks of `ci.yml` except the one named beside | `tests/phase4b_migration_transition.sh`, as in phase 2; real phones; files attached to a bill (phase 8); returns of a confirmed draft (phase 5) |
| 4 | Done, 23 December 2026 | Receipts, payments and transfers, one amount or several, saved, changed and deleted in the app and on the website, equal table by table in each kind of company (1,578 checks); allocations and linked expenses the same way (412 checks); all 78 modules of the server suite; app 326 tests; script 24/24; the built app in Chrome 10/10, one of them a payment of two amounts tied to a serial; every new screen walked against the real server, in five languages, light and dark; the slips as PDFs in English, Urdu and Persian; the release checks of `ci.yml` except the one named beside | `tests/phase4b_migration_transition.sh`, as in phase 2; real phones; files attached to a voucher (phase 8); the list of everything that is outstanding (phase 6) |
| 5 | Done, 23 December 2026 | Drafts, the sale made from one, its returns, and stock shipped between locations, saved in the app and on the website, equal table by table (drafts 256 checks, transfers 176); all 80 modules of the server suite; app 365 tests; script 27/27; the built app in Chrome 11/11, one of them a transfer received there; every new screen walked against the real server, in five languages, light and dark; the PDFs of drafts, their lists, pending drafts and the transfer slip beside the website's in English (byte by byte the same but for the printed time), Urdu and Arabic (the same words, in the app's letters); the release checks of `ci.yml` except the one named beside | `tests/phase4b_migration_transition.sh`, as in phase 2; real phones; stock and transfer reports by location (phase 7); in the browser, not walked by hand: cancelling pieces, undoing a receipt, editing a transfer, renaming a location, editing and deleting a draft (the app's own tests cover them) |
| 6 | Done, 24 December 2026 | A party and an item, added and changed in the app and on the website, equal table by table in each kind of company (703 checks); the accounts reports, the lists of Invoices & Bills and the linked expenses, asked by the same person in both and equal (526 checks); all 82 modules of the server suite; app 405 tests; script 31/31; the built app in Chrome 12/12, one of them a new party whose ledger is opened and shared; 42 files (PDF and CSV) beside the website's in English and Urdu: 34 the same byte by byte, the others the same but for the printed time, the commas in dates and the words the app translates and the website does not; every new page walked against the real server, in five languages, light and dark; the release checks of `ci.yml` except the one named beside | `tests/phase4b_migration_transition.sh`, as in phase 2; real phones; the files in Arabic, Hindi and Persian beside the website's; in the browser, not walked by hand: changing a saved party or item (the app's own tests cover it) |
| 7 | Done, 24 December 2026 | The eleven stock reports, the stock transfers report, the eight sales reports and the two monthly ones, asked by the same person in the app and on the website and equal, in each kind of company and for every right and switch (937 checks); all 83 modules of the server suite; app 454 tests; script 36/36; the built app in Chrome 13/13, one of them a stock report and the sales trend shared as PDFs whose words are read back; every new screen walked against the real server in five languages, light and dark, for the three kinds of company; 146 files (PDF and CSV) beside the website's, 106 in English and 40 in Urdu: 94 of the English ones the same byte by byte, the other 12 the same but for the order of colour commands of a newer table library, and in Urdu the same figures with more words translated | A real phone; the files in Arabic, Hindi and Persian beside the website's; `tests/phase4b_migration_transition.sh`, as before |
| 8 | Done, 24 December 2026 | Opening cash, the owner's withdrawals and capital, closing a month and opening it again, and the invoice PDF settings, saved in the app and on the website, equal table by table in each kind of company (678 checks); a picture and a PDF on each of the seven documents that can have them (1,110 checks); Team Activity for the same people as on the website; signing one person out of every device; two companies with the same names, serials and numbers, asked for each other's records at 315 addresses in every kind of company (over 13,000 requests with serials): nothing shown, guessed or changed; all 86 modules of the server suite; app 493 tests; script 41/41; the built app in Chrome 14/14; every new page walked against the real server, in five languages, light and dark, for the three kinds of company; each of the new saves made there once; the upgrade check and the release checks of `ci.yml` except the one named beside | A real phone: taking a photo, choosing a file; files on the documents other than a receipt, in the browser; `tests/phase4b_migration_transition.sh`, as before |
| 9 | Done, 24 December 2026 | Every page and all ten New pages opened in five languages for the three kinds of company, also with letters twice as large, with no line cut off (automatic, and walked against the real server); the app's files in Arabic, Hindi, Persian and Urdu beside the website's: every figure the same, no English left but what people typed; every address of the website asked by people with and without each right and switch, and by direct address; two companies apart, now also by the numbers of each other's people; the message of a company that ends soon, is in its grace days, blocked, suspended or inactive, of a person without a company, without the right, and of a company with modules off, each looked at in the person's language; changing a party, an item, a draft and a group of payments, undoing and cancelling pieces of a transfer, and deleting a sale, a return, a purchase and a group, walked in the browser; all 87 modules of the server suite; app 519 tests; script 43/43; the built app in Chrome 14/14; the upgrade check and the release checks of `ci.yml` except the one named beside | Real phones (`PHONE_TEST_STEPS.md`): the camera, WhatsApp, a weak signal, Android; `tests/phase4b_migration_transition.sh` (needs two older published images) and the new CI job on GitHub, both with the release; the app's own translations read by a speaker of each language |

Found on the way, in the website itself and left as it is: in Urdu, Arabic and Persian its report PDFs print "Generated 23 Dec 2026 at 19:12" with the day in the wrong place.

Learned in phase 2: the app's own tests run outside a browser, and missed that its browser client dropped the headers of an answer. What only a browser can show belongs in `tests/test_phone_app_browser.js`.

Learned in phase 4: a made-up answer that is tidier than the real one hides a fault. The website says "attached" where the app looked for "success", and only the walk against the real server showed it. Copy a made-up answer from the server, word for word.

The slip of a receipt, a payment or a transfer is the app's own: the website has none. The website's allocation pages speak English in every language; the app has its own words for them.

Found in phase 5, in the website itself and left as it is: some words of the draft PDFs ("Customers", "Ageing", "Draft", "Date") are English in every language, and there is no PDF of a single confirmed draft return, so the app has none either.

Learned in phase 5: comparing the app's PDF with the website's in English hides a missing translation. The transfer slip was equal in English and English in Urdu too; only the pair in Urdu showed it. Compare each new PDF in a right-to-left language as well.

Found in phase 6, in the website itself and left as it is: the Detailed Ledger keeps several words in English in every language (Invoice, Customer, Total, Period, Method, Nil, Dr and Cr), and so do "From", "To" and "Party" in the files of the accounts reports; the PDFs of the invoice lists are saved in Urdu as "_20261224.pdf", without a name; and a party or an item changed on the website meanwhile is overwritten there without a word (the app refuses).

Learned in phase 6: comparing the files in Urdu again showed what English hid, dates that kept their English months and a status that wore the word of a button. And the language belongs to the person on the server, so walk one language after another, never two at once with one person.

Found in phase 7, in the website itself and left as it is: many column names of the stock files ("quantity in stock", "age in days") and "Total" in the sales files are English in every language; the arrows of the Detailed Ledger's PDF come out as other signs, because a PDF's own font has none (the app writes a dash); and the Income Statement of a company that keeps stock by serial takes off all purchases of the period, so a month of large purchases shows a loss (the app says so beside it).

Decided in phase 7 from the brief: a PDF of the app names the company. The website's report PDFs say "Financee" there, and its bill and its returns name nobody. The app's say the company's name in that place, or across from the heading; `phone.js` gives it to whatever draws (`financeeCompany`), out of the answer of the server that also names the currency.

Learned in phase 7: a search that goes on while its box looks empty hides rows without a word. What narrows a list must stay visible for as long as it does.

Found in phase 8, in the website itself and left as it is: the PDFs of Team Activity print a question mark for every letter of Urdu, Arabic, Hindi and Persian (the app writes them out); its list says "Edited Party · update" where the app gives the party's number and opens it; two people who set the opening cash at the same moment overwrite each other without a word (the app refuses the second); and the group of several amounts is saved even when its file could not be stored.

Learned in phase 8: a file whose data was right was never made, because it asked for the wrong script, and only the walk in a browser showed it. Every new kind of file is made once in `tests/test_phone_app_browser.js` and once against the real server. And made-up data is too tidy: a real day held 490 lines and pushed everything below it out of reach, so long lists are now shown short, with the rest on request.

Decided in phase 9: what the website's scripts leave in English in every language (the lines above for phases 5 to 7, and the months in "Generated 24 Dec 2026") is put into the person's language in the app's files. Every PDF and CSV is read once more in `web/phone.js` with the words of `leftInEnglish` (`lib/files.dart`): whole words only, so a name is never touched, and never in English, where a file stays the website's but for the company's name. In a CSV the days stay as they are, so that Excel knows them.

Learned in phase 9: a check that opens every page finds what a look at single pages does not, but only at the size where it goes wrong: a second line under an amount was cut off with letters twice as large, and at one and a third nothing showed. An amount that the app writes with commas must also be correctable: "5,980" and one digit more was "Not a number" until this phase, and no test had ever changed an amount that was already there. And words drawn as pictures are missed by whoever reads only the text of a PDF: the Arabic, Hindi and Persian files were compared by the words at the moment they were drawn, and then looked at.

### The new look (24 December 2026, asked for by the owner after phase 9)

The whole app was given one professional look. Nothing was removed: every page, button, figure, word, right and language is as it was, and no server file changed.

- **One place for the look:** `mobile_app/lib/screens/look.dart`. Navy and the logo's blue; green, red and amber keep their meaning everywhere; white cards on a soft ground, near-black with a hairline in the dark.
- **Home:** the logo and the company on top, Sale, Purchase, Receive and Pay as four coloured buttons, today's figures on one night-blue card, then the balances and the dashboard.
- **Documents and reports** begin with the same night-blue card for the figure that counts; lists have thin lines between their rows; menus are tiles with an icon.
- **Small windows** ask with one full-width button per answer, and fit above the keyboard with letters twice as large.
- **Movement** is short (a press, a change of page, a card that loads) and stops where the phone asks for less movement.

Checked on 24 December 2026: app 524 tests, scripts 43/43, the built app in Chrome 14/14; every page opened and photographed against the real server in English, light, with the final version; before the last small changes (spaces, small windows) also in the dark, in Urdu, and for the company that keeps stock by quantity; Home in all five languages; Home and New Sale in Safari on an iPhone simulator. Not on a real phone.

Learned: a style given to a button takes no letters from the page. Urdu, Arabic, Hindi and Persian showed as empty boxes on buttons and choices, and only pictures showed it, because a test's text is right whatever its letters are. The layout test now asks every word of every page which letters it has.

### The swipe back on an iPhone (24 December 2026, found by the owner on their phone)

The arrow went back at once; the swipe from the edge of the screen showed the logo on its blue ground for a second or two first. Nothing was loaded again. An iPhone's browser slides in a picture it took of the page before, and the app gives it only one page before, whose picture is of the moment the app was opening. It leaves the picture there for a while, over the page that is ready under it.

- **The browser is kept from the edge** (`holdEdges` in `web/phone.js`): a touch that begins in the outer 24 points is the app's. Only where Flutter says it is an iPhone or iPad; on any other phone Back is the phone's own, as before.
- **The app answers the finger.** An ordinary page follows it, with the real page before under it (Flutter's own). What has no such movement goes back when the finger is up (`lib/screens/back_swipe.dart`): an open window closes, a page that asks before it is left asks, another tab leads Home. On Home nothing happens, where the browser's swipe would have left the app.
- **Right to left** it works from the right edge, and from the left one too, as the phone itself may be in English.

Proved: `mobile_app/test/back_swipe_test.dart` (11), the script's test, the built app in Chrome as an iPhone and as another phone, and filmed on a simulated iPhone 17 (iOS 26.5), in Safari and from the Home Screen. Not on a real iPhone, whose edge a simulator cannot measure, and not in another browser than Safari.

After each phase: tests, a look at every new screen (light, dark, right to left), a commit on this branch, this file brought up to date, and pictures with a short report.

## 12. Risks

| Risk | What I do about it |
|---|---|
| Camera and sharing differ between phones | Simulators cannot prove either. They stay "not tested" until you try them on real phones |
| The outer transaction changes how a refusal is worded, because an error inside it stops later queries | Tests compare the refusals too, not only the successes |
| `main` moves on while I build | I bring it into my branch at each phase, and the address test shows new pages |
| Five languages multiply the screens to check | `test/layout_test.dart` opens every page in all five, also with letters twice as large; the files are compared with the website's in each language |
| A phone with little memory closes the app | The unfinished entry is kept at each change |

**Not in this release:** saving without internet (the owner decided against it), notifications.

**Known and left alone**, because it belongs to the website: saved names shown without protection on several website screens, which could run as code there. The app draws text only as text, so it is not affected. I can correct the website separately if you want.

## 12a. The Daily Closing (29 December 2026, asked for by the owner)

The website and the app got it together. It stands under All, Daily work, for whoever has the right `view_daily_closing`.

- **What a person sees.** The day, with a step back and forward; how it stands (not closed, closed by whom and when, or changed after closing); net sales, profit, what cash should be there, what is short or extra; what is different since the closing, each entry opened by a tap; the cash drawer; a box to count the cash, for whoever has `close_daily_cash`; sales and profit; the end of the day; and the days of the month. Profit and balances come only to people who may see them on the website.
- **Closing.** The app says what is short or extra while it is typed, asks once, sends it with a key, and asks the server what became of it when no answer comes. Nothing in the accounts changes. It needs the internet; the last seven days and the month can be looked at without.
- **Its files.** The PDF and the CSV are made by the website's own script (`static/js/daily_closing.js`), so they are the same.

Proved: `mobile_app/test/closing_test.dart`, the cases taken from the website's script, the page in five languages with small and large letters (`layout_test.dart`), `test_mobile_rare_jobs_http.py` in the three kinds of company, and the built app in Chrome at phone size, light, dark and in Urdu. Not proved: a real phone.

## 13. A PIN, and looking without internet

Asked for by the owner on 24 December 2026: the app must be very fast, must show ledgers, stock and everything else without internet and refuse only saving, and must open with a PIN in place of the user name and password.

### What a person sees

- After signing in, Home offers "Open the app with a PIN" once; later it is under All, "Set up a PIN", "Change PIN" and "Remove the PIN".
- The PIN is asked for at each opening and after 5 minutes out of sight. The page that was open is still there behind it, with an entry that was begun.
- What was shown the last time is on the screen at once, and the server's answer takes its place when it comes.
- Without internet a bar on top says "No internet. You can look, but nothing can be saved." Each figure says when it is from. A save is refused before anything is sent, and the entry stays. The app tries again every 15 seconds and brings itself up to date.

### The numbers, all of them mine to propose and the owner's to change

| What | Now | Where |
|---|---|---|
| Digits of a PIN; runs like 123456 and one digit six times are refused | 6 | `mobile/pin.py` |
| Wrong tries before the password is asked for and all is removed from the phone | 5 | `mobile/pin.py`, `web/vault.js` |
| Out of sight before the PIN is asked for again | 5 minutes | `lib/app.dart` |
| Looking without any word from the server, never past the subscription's end | 7 days | `MOBILE_APP_OFFLINE_DAYS`; 0 switches keeping off |
| Without the app before the PIN ends | 90 days | `mobile/pin.py` |

### How it works

- **The PIN at the server.** A record of the phone among the sessions, which signs nobody in by itself, and a cookie sent only to `/mobile/`. The two together sign the person in again when their session has ended. No new table. The record's name is made from the cookie with the server's key and is not the cookie itself, so nobody can take the cookie for a session and copy the record, and with it the tries. It ends with another password, an account that is switched off, and "Sign out of all devices". A session of such a phone is the app's alone: a page of the website in the same browser asks for the password, and the app's own addresses, typed by hand while it is locked, say nothing.
- **What the phone keeps** (`web/vault.js`, `lib/shelf.dart`): the answers to questions that only read, each under the name of its question, encrypted (AES-GCM) with a key made of the PIN and of a key of this phone that cannot be read out. Never a search, a save, a file, or a password. An answer not looked at or fetched for 35 days goes.
- **A ledger of any days** is cut out of the whole one, so that one answer serves every choice of days. The rule for the balance brought forward is the server's own; `tests/suite/test_mobile_offline_http.py` compares every field.
- **Fetching ahead** (`lib/ahead.dart`, `mobile/ahead.py`): while the app is open it asks for what its pages open with, many at a time through `/mobile/api/ahead/`: first the lists and the reports, then the ledgers and histories of whoever owes or is owed, then the last documents. The website answers each behind all its checks. Later only what has changed since is asked for, found by the balances and the counts.
- **When it goes.** Other rights, switches, company name or pages: all is removed and fetched again. No longer allowed, subscription blocked, app switched off, signed out, or somebody else signed in: removed, with the first word from the server.
- **The app's own files** (`web/worker.js`, served as `/mobile/worker`): fetched whole for each build beside the old one. A newer build is taken at the next opening. Over a weak line the old one goes on, and is given up after the third time; a server that goes back to a release without the helper takes it along (`renew` in `web/phone.js`).

### Face ID or a fingerprint beside the PIN (28 December 2026, asked for by the owner)

- **What a person sees.** After a PIN is set the app asks whether a face or finger may open it too; later it is a switch under All, which wants the PIN first. At the lock the phone asks for the face by itself, once; a key beside the 0 asks again. The PIN goes on working always.
- **How.** A passkey of the phone, with the extension PRF: the phone gives a secret out only after it has seen the face or finger, and the PIN lies encrypted under that secret and under the browser's own key (`web/vault.js`). What comes out is the PIN, and from there it is the same way in, with the same checks at the server. So the server has nothing new, it works without internet, and there is no weaker door beside the PIN. A face that is not recognised costs none of the five tries.
- **When it goes.** With the PIN: removed, five wrong tries, signed out, somebody else. Another PIN keeps it.
- **Where.** iPhones from iOS 18 and Android phones whose browser has PRF. A phone that says it cannot is not offered it; one that turns out not to is told so, and keeps its PIN.
- **What to know.** The phone decides who is let in: everybody whose face or finger it knows, and whoever knows the code of the phone itself. The page says so before it is turned on. The passkey is in the phone's own list of passwords, and may be copied by the phone's maker to the person's other devices; it opens nothing there, because the encrypted PIN stays on this phone.

Proved: `tests/test_phone_vault.js`, `mobile_app/test/offline_test.dart`, the built app in Chrome with a pretended sensor, also without internet, and Safari on a simulated iPhone (iOS 26): turned on, opened by the face, a stranger's face refused. Safari there answers no when asked whether it has a sensor and yes in its list of what it can do, so one yes is enough to be offered it. Not proved: a real phone.

### What still needs the internet

Saving, deleting and settling; a serial that was not looked at before; an item's history for chosen days; documents older than the last ones, unless opened before; attached pictures and files; searching at the server.

### What to know about its safety

- Six digits are not many. On the phone they are worth something only together with that phone's own key, and at the server only with the phone's cookie, five tries at a time. Somebody who can take apart an unlocked phone can get at what it keeps.
- A person whose right is taken away can go on looking at what their phone kept until it next reaches the server, 7 days at most.
- One person for each phone: another person's sign-in removes the first one's PIN and all that was kept.
- The 7 days go by the phone's clock. A clock turned back by more than a day opens nothing, but somebody who knows the PIN, stays without internet and sets the clock back again and again can look for longer. It is always the same old figures.
- An entry that was begun and not saved is kept outside the PIN's lock, as before there was a PIN, so that it outlasts a forgotten PIN and is there again after the password. Nobody sees it in the app without the PIN; somebody with a computer and the unlocked phone could read it.

### Progress

Built on 24 December 2026 on the branch `app-offline`. Proved: `test_mobile_offline_http.py` in the three kinds of company (68, 21 and 21 checks), `mobile_app/test/offline_test.dart` (37), `tests/test_phone_vault.js` (11), the helper in `tests/test_phone_app.js`, and in Chrome, with the built app: a PIN given, everything fetched, nothing of it readable in the browser's store, the server gone, the app opened anew with the PIN, a ledger looked at, and the server back. The same by hand in Safari on a simulated iPhone 17: a newer build taken by itself, the PIN given, the server stopped, the app opened anew with the PIN, stock and a ledger looked at, and all of it renewed once the server was back. Not proved: a real iPhone or Android phone, where the system may clear what a web app keeps when it is short of room (the PIN then still opens the app, with internet), and a weak signal.

A second reading of the finished code, by somebody who had not written it, found nine faults, each of them now held by a test: two ways past the PIN at the server (above); and on the phone a language change that asked for the PIN three times, a full phone that could not be opened, a slow report that was sent again without end, a page lost while signing in over a weak line, a PIN that was still being looked at when the app was left, a kept answer that went with the server's first trouble, and a sign-out that was believed without being done.

Learned: a figure under the lock is not the only thing to hide. The page below kept the keyboard's focus, a page hid the bar above it from a screen reader, and only a trial in a browser showed the second.
