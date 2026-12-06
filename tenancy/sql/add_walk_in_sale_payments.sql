-- Installed after tenant hardening on both startup and tenant provisioning.
CREATE TABLE IF NOT EXISTS walk_in_payment_settings (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    enabled boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS walk_in_sale_settlements (
    sales_invoice_id bigint PRIMARY KEY REFERENCES salesinvoices (sales_invoice_id),
    request_key uuid NOT NULL UNIQUE,
    request_digest bytea NOT NULL CHECK (octet_length(request_digest) = 32)
);

CREATE TABLE IF NOT EXISTS walk_in_sale_payments (
    sales_invoice_id bigint NOT NULL REFERENCES walk_in_sale_settlements (sales_invoice_id),
    method text NOT NULL CHECK (method IN ('cash', 'bank')),
    amount numeric(14,2) NOT NULL CHECK (amount > 0),
    account_id bigint NOT NULL REFERENCES chartofaccounts (account_id),
    bank_party_id bigint REFERENCES parties (party_id),
    bank_reference varchar(120),
    PRIMARY KEY (sales_invoice_id, method),
    CHECK ((method = 'bank' AND bank_party_id IS NOT NULL)
        OR (method = 'cash' AND bank_party_id IS NULL AND bank_reference IS NULL))
);

CREATE TABLE IF NOT EXISTS walk_in_sale_refunds (
    sales_return_id bigint NOT NULL REFERENCES salesreturns (sales_return_id),
    sales_invoice_id bigint NOT NULL,
    method text NOT NULL,
    amount numeric(14,2) NOT NULL CHECK (amount > 0),
    bank_reference varchar(120),
    PRIMARY KEY (sales_return_id, method),
    FOREIGN KEY (sales_invoice_id, method) REFERENCES walk_in_sale_payments (sales_invoice_id, method),
    CHECK (method = 'bank' OR bank_reference IS NULL)
);

CREATE INDEX IF NOT EXISTS walk_in_sale_refunds_payment_idx
    ON walk_in_sale_refunds (sales_invoice_id, method);

CREATE OR REPLACE FUNCTION walk_in_payments_enabled() RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT COALESCE((SELECT enabled FROM walk_in_payment_settings WHERE singleton), false);
$$;
