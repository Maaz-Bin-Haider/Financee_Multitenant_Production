# Prevent party edits from corrupting Accounts Payable

## Incident

Converting a `Both` party to `Expense` could reuse and rename the tenant's shared Accounts Payable account. Party creation and edits could then leave a payable link empty, and purchases and credit opening balances could fail to post. The production data repair is complete. This change addresses the shared code path that allowed the incident.

## Implementation

1. Resolve the standard receivable, payable, and opening-capital accounts by account code and verify the expected account name and type. Report inconsistent setup before writing a party or journal.
2. Give a party converted to `Expense` its own expense account. An existing expense can reuse or rename its account when the account belongs to that party. Protect shared receivable and payable accounts against accidental edits.
3. Allow conversion between trading and expense types when the party has no posted trading or expense activity. Allow an existing opening balance to be edited with a valid direction. If a party already has transaction history, keep its primary type and use a separate party for the new purpose. Reports use the party's current type to classify its balances.
4. Validate the supplier's payable mapping in the credit-purchase journal path. Give staff clear errors for invalid mappings and type changes. Keep the secondary reporting category on its metadata path.
5. Apply the same SQL during new-tenant provisioning and during the existing tenant rollout. The rollout must be safe to repeat and preserve account IDs, party links, historical journals, and the production data repair.

## Verification and rollout

- Reproduce the original account rename in a disposable local tenant.
- Verify that converting an unused party leaves Accounts Payable intact and allows another supplier to post a credit purchase and credit opening balance.
- Cover expense renames, parties with posted activity, invalid links, and secondary-category-only edits. Check journal balances and tenant isolation.
- Verify a new tenant and an upgrade of an existing tenant, including running the rollout twice.
- Keep changes in small local commits. After manual review, push and monitor the main CI and its approval-gated production rollout. Verify the account mappings, installed routine, and Trial Balance in both production companies using read-only queries.
