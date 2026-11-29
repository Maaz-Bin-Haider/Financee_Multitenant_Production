# Settings and language rollout — local review

The requested module is implemented at `/settings/`, with English, Urdu,
Arabic, Hindi and Persian choices. The owner chose **local-only translation**;
no interface strings were sent to an external translation service. All 2,127
distinct extracted tenant-interface messages have translations in all four
added languages (1,188 Django entries and 1,094 browser entries, with overlap).
The owner authorized pushing the reviewed changes to `main` on 2026-11-29
and monitoring CI through completion. Protected release approvals remain
owner-controlled.

## Implementation

- `user_settings` contains the authenticated GET/POST page. Language POSTs
  require CSRF, accept only configured codes and redirect to the fixed Settings
  URL. Preferences are browser-scoped: the existing `theme` localStorage key
  and a year-long HttpOnly/SameSite=Lax language cookie, secure on HTTPS.
- Settings is a personal utility available to active company users, including
  read-only users, without an additional business permission or feature switch.
  Existing company/subscription guards still apply.
- Django LocaleMiddleware selects language before rendering. Explicit gettext
  hooks cover tenant templates, browser UI and view messages. Urdu, Arabic and
  Persian select RTL; Hindi and English select LTR. User data and protocol keys
  are never translated. Numeric and ISO date-input formats remain stable.
- Response-level validation messages can use the curated PostgreSQL RAISE
  templates in `user_settings/database_messages.py`. This adapter preserves
  embedded values and never traverses document rows. Tenant scope resets in a
  finally block even when localization fails. No tenant SQL or migration changed.
- Report column display names use a separate translation map. PDF exporters
  attach `FinanceePdfText`: complex-script text is shaped by browser canvas and
  embedded as transparent images; ordinary Latin/numeric text remains native.
  Arabic/Indic PDF runs are visually readable but are not searchable text.
  Latin names, punctuation and numbers retain the native searchable-text path.
- Compiled `.mo` files are build outputs, ignored by Git. Docker installs
  gettext and compiles both domains before collectstatic. CI compiles catalogues
  before the new request/theme tests. `makemessages` also extracts inline scripts
  and the explicit browser helper keywords, removing its temporary source.
- Catalogue tests reject empty/fuzzy translations, mismatched interpolation
  placeholders and known internal element IDs. Date display follows the chosen
  locale while retaining the Gregorian calendar and Latin digits. Financial
  numeric formatting and machine-readable dates are unchanged.
- Copy was authored locally using a shared accounting glossary and reusable
  phrase templates, then stored as ordinary gettext translations. User-entered
  text and stored business labels remain intact.

## Validation

- Django system check and all template compilation passed.
- Twelve database-free request/security/format/localization tests passed.
- Settings/sidebar integration, storage failures, cross-tab synchronization and
  translated theme labels passed in Node, along with the existing theme,
  Spotlight, Team Activity, activity-export and report-email checks.
- Headless Chrome checked all five locale choices at 1440px and 390px, theme
  persistence, sidebar synchronization and navigation into Sales, Purchases,
  Items and Cash Ledger. No browser errors or settled-layout overflow.
- A synthetic four-page PDF was generated for the four added scripts and
  rendered to PNG for glyph/amount inspection. Exact-library QA uses jsPDF
  2.5.1 and AutoTable 3.5.31, matching existing CDN versions.
- The disposable regression suite passed **all 25 modules**, including draft
  HTTP, feature flags, serial lifecycles, reports and four-company isolation.
- Real sale invoice #1 was opened and exported in each added language. Native
  validation responses and attachment empty states passed; the original
  `540.00` amount and customer/item/serial values were preserved. All four
  exported PDFs were rendered and visually checked, including translated
  invoice/date/customer headers. A Node guard confirms Latin PDF text and
  metrics continue using the native path.
- The final image passed Django system checks and migration dry-run checks
  (`No changes detected`); catalogue and 29 serial/source contracts passed.

## Current language acceptance

All eight catalogues compile and have no untranslated or fuzzy active entries;
placeholder parity passes for every translation. Translatable CSS/element IDs
found during the source audit were removed. Count messages no longer append an
English plural suffix to translated words. All 24 application screens loaded
in all five locales without browser errors.
Desktop/phone Settings and translated report/transaction screens were visually
reviewed. Real invoice exports and validation messages passed in all four
added languages, with financial values unchanged.

## Local review

The disposable stack is `financee_review_regression_settings`, on app port 8196
and captured-mail port 8197. Source is a separate snapshot in
`/private/tmp/financee-settings-review`. The owner subsequently authorized
committing and pushing the reviewed implementation from the original workspace.
Its private temporary handoff contains synthetic login credentials:
`$TMPDIR/financee-review-501/financee_review_regression_settings/handoff.txt`.
The existing Financee applications and their databases were not used for tests.

Catalogue maintenance:

```sh
python manage.py makemessages -l ur -l ar -l hi -l fa --no-wrap --ignore=static/admin --ignore=tmp --ignore=output --ignore=tests --ignore=deploy
python manage.py makemessages -d djangojs -l ur -l ar -l hi -l fa --no-wrap --ignore=static/admin --ignore=tmp --ignore=output --ignore=tests --ignore=deploy
python manage.py compilemessages -l ur -l ar -l hi -l fa
python tests/test_user_settings.py
node tests/test_user_settings.js
node tests/test_dark_mode.js
node tests/test_locale_pdf.js
python tests/test_translation_catalogues.py
```
