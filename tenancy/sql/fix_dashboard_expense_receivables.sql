-- ============================================================================
-- fix_dashboard_expense_receivables.sql
--
-- No tenant schema version bump. The change replaces one reporting view and is
-- compatible in both directions — the old code reads the new view fine, and the
-- new code reads the old view (it just shows the bug). Raising the version gate
-- would buy nothing and would block the Phase 3B reversal path, whose registry
-- guard requires the tenant to be at exactly serial version 6. Every tenant
-- still receives this fix: production_hardening.sql carries it and is applied
-- on every web container start, before gunicorn accepts traffic.
--
-- Idempotent patch. Apply to every tenant:
--   python manage.py apply_sql_all_tenants \
--       tenancy/sql/fix_dashboard_expense_receivables.sql
--
-- PROBLEM
--   `vw_dash_party_ar_balance` summed EVERY journal line tagged with a party,
--   regardless of which account the line was posted to, and admitted any party
--   whose `ar_account_id` was not null.
--
--   `add_party_from_json` gives an Expense party BOTH `ar_account_id` (the
--   shared Accounts Receivable account) AND `ap_account_id` (its own new
--   Expense account). Paying a shop expense therefore debits the Expense
--   account with the expense party's id attached, and the view counted that
--   debit as a receivable.
--
--   Result: paying rent, salaries or a utility bill made that expense head
--   appear on the dashboard as a customer owing money, and raised
--   "Stale Receivable: Shop Rent" and "Risky Customer: Staff Salaries"
--   alerts from fn_dash_smart_alerts. fn_dash_receivables_aging counted the
--   same amounts in its aging buckets and totals.
--
-- FIX
--   An expense party is never a debtor, so the view leaves expense parties out.
--
--   Until 2026-12-17 the view counted only the lines on a party's receivables
--   account, so a "Both" party stood there as a debtor while we owed it more.
--   It now counts all of a party's lines: what it owes after what we owe it, as
--   the Accounts Receivable report does. A bank account is a "Both" party with a
--   classification of its own and stays out, so this patch needs
--   add_party_secondary_account_types.sql first.
--
-- NOT AFFECTED
--   `get_accounts_receivable_json_excluding` already filtered expense parties
--   out (`type NOT ILIKE '%Expense%'` over vw_trial_balance), so the Accounts
--   Receivable report was always correct. Only the dashboard was wrong.
-- ============================================================================

CREATE OR REPLACE VIEW vw_dash_party_ar_balance AS
 SELECT p.party_id,
    p.party_name,
    p.party_type,
    p.contact_info,
    COALESCE((sum(jl.debit) - sum(jl.credit)), (0)::numeric) AS ar_balance,
    max(je.entry_date) AS last_transaction_date
   FROM ((parties p
     JOIN journallines jl ON ((jl.party_id = p.party_id)))
     JOIN journalentries je ON ((je.journal_id = jl.journal_id)))
  WHERE (p.ar_account_id IS NOT NULL)
    AND ((p.party_type)::text <> 'Expense'::text)
    AND (NOT (EXISTS ( SELECT 1
           FROM party_reporting_classifications c
          WHERE ((c.party_id = p.party_id) AND (c.secondary_account_type = 'bank'::text)))))
  GROUP BY p.party_id, p.party_name, p.party_type, p.contact_info
 HAVING (COALESCE((sum(jl.debit) - sum(jl.credit)), (0)::numeric) > (0)::numeric);

