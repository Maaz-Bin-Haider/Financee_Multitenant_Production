-- Optional reporting metadata. Party types, control accounts and journals
-- continue to be managed by the existing accounting functions.
CREATE TABLE IF NOT EXISTS party_reporting_classifications (
    party_id bigint PRIMARY KEY REFERENCES parties (party_id) ON DELETE CASCADE,
    secondary_account_type text NOT NULL
        CHECK (secondary_account_type IN ('bank', 'customer', 'vendor'))
);
