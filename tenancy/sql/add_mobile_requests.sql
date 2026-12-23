-- What the phone app has saved, by the key each of its saves carries
-- (mobile/saving.py). The key and the document are written in one transaction,
-- so a phone that lost the answer can always be told whether its save was made,
-- and the same save sent again is answered instead of made twice.
--
-- Nothing here posts, moves stock or changes a document, and no other table,
-- function or screen reads it.

CREATE TABLE IF NOT EXISTS mobile_requests (
    request_key uuid PRIMARY KEY,
    user_id integer NOT NULL,
    kind text NOT NULL,
    fingerprint text NOT NULL,      -- what was sent; empty for a key given up unused
    document_id bigint,
    created_at timestamptz NOT NULL DEFAULT now()
);
