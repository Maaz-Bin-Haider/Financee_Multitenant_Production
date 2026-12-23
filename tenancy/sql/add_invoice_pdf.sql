-- What a company prints on the PDF of a sale invoice: its own address, phone
-- and email, ready texts to choose from (Warranty, Returns, Bank details), and
-- the note and the texts chosen for each invoice.
--
-- Nothing here posts, moves stock or changes a sale. An invoice keeps the
-- wording it was saved with: its texts are copied when they are ticked, so a
-- text corrected or deleted later changes no invoice that has it.

CREATE TABLE IF NOT EXISTS invoice_pdf_settings (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    address text NOT NULL DEFAULT '',
    phone text NOT NULL DEFAULT '',
    email text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by integer
);

CREATE TABLE IF NOT EXISTS invoice_pdf_texts (
    text_id bigserial PRIMARY KEY,
    title text NOT NULL,
    body text NOT NULL,
    on_new_sales boolean NOT NULL DEFAULT false,
    place integer NOT NULL
);

CREATE TABLE IF NOT EXISTS invoice_pdf_sale_notes (
    sales_invoice_id bigint PRIMARY KEY REFERENCES salesinvoices (sales_invoice_id) ON DELETE CASCADE,
    note text NOT NULL DEFAULT '',
    texts jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(texts) = 'array')
);

-- Everything the Settings page holds. The version changes with any of it, so a
-- save made from an old page is refused instead of undoing someone else's.
CREATE OR REPLACE FUNCTION invoice_pdf_settings_json() RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT held.kept || jsonb_build_object('version', md5(held.kept::text))
    FROM (SELECT jsonb_build_object(
        'address', COALESCE((SELECT address FROM invoice_pdf_settings), ''),
        'phone', COALESCE((SELECT phone FROM invoice_pdf_settings), ''),
        'email', COALESCE((SELECT email FROM invoice_pdf_settings), ''),
        'texts', COALESCE((SELECT jsonb_agg(jsonb_build_object('text_id', text_id, 'title', title, 'body', body,
                                                               'on_new_sales', on_new_sales) ORDER BY place, text_id)
                           FROM invoice_pdf_texts), '[]'::jsonb)) AS kept) held;
$$;

-- One text as typed: spaces around it and line ends of other systems go.
CREATE OR REPLACE FUNCTION invoice_pdf_typed(p_value text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT btrim(replace(replace(COALESCE(p_value, ''), E'\r\n', E'\n'), E'\r', E'\n'), E' \n\t');
$$;

-- Saves the company's details and its ready texts together. Without a "texts"
-- key the texts stay as they are. A text sent with its number is corrected, one
-- without is new, and one that is not sent any more is deleted.
CREATE OR REPLACE FUNCTION save_invoice_pdf_settings(p_data jsonb, p_user integer) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE
    v_address text := invoice_pdf_typed(p_data->>'address');
    v_phone text := invoice_pdf_typed(p_data->>'phone');
    v_email text := invoice_pdf_typed(p_data->>'email');
    v_texts jsonb := p_data->'texts';
    v_text record;
    v_title text;
    v_body text;
    v_titles text[] := '{}';
    v_kept bigint[] := '{}';
    v_id bigint;
BEGIN
    LOCK TABLE invoice_pdf_settings, invoice_pdf_texts IN SHARE ROW EXCLUSIVE MODE;
    IF p_data->>'version' IS DISTINCT FROM invoice_pdf_settings_json()->>'version' THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01',
            MESSAGE = 'Someone else changed these settings in the meantime. Open the page again and repeat your change.';
    END IF;
    IF length(v_address) > 200 OR length(v_address) - length(replace(v_address, E'\n', '')) > 2 THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01',
            MESSAGE = 'The address can have at most 200 characters on 3 lines.';
    END IF;
    IF length(v_phone) > 80 OR v_phone ~ '\n' THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'The phone line can have at most 80 characters.';
    END IF;
    IF v_email <> '' AND (length(v_email) > 120 OR v_email !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$') THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Enter a valid email address, or leave it empty.';
    END IF;

    INSERT INTO invoice_pdf_settings AS s (singleton, address, phone, email, updated_at, updated_by)
    VALUES (true, v_address, v_phone, v_email, now(), p_user)
    ON CONFLICT (singleton) DO UPDATE
        SET address = excluded.address, phone = excluded.phone, email = excluded.email,
            updated_at = excluded.updated_at, updated_by = excluded.updated_by;

    IF v_texts IS NULL THEN
        RETURN invoice_pdf_settings_json();
    END IF;
    IF jsonb_typeof(v_texts) <> 'array' OR jsonb_array_length(v_texts) > 12 THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'At most 12 ready texts can be kept.';
    END IF;
    FOR v_text IN SELECT value AS sent, ordinality::integer AS place FROM jsonb_array_elements(v_texts) WITH ORDINALITY
    LOOP
        v_title := invoice_pdf_typed(v_text.sent->>'title');
        v_body := invoice_pdf_typed(v_text.sent->>'body');
        IF v_title = '' OR v_body = '' THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Each ready text needs a title and its wording.';
        END IF;
        IF length(v_title) > 40 OR v_title ~ '\n' THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'The title of a ready text can have at most 40 characters.';
        END IF;
        IF length(v_body) > 1000 THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'A ready text can have at most 1000 characters.';
        END IF;
        IF upper(v_title) = ANY (v_titles) THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Two ready texts have the same title.';
        END IF;
        v_titles := v_titles || upper(v_title);

        IF v_text.sent->>'text_id' IS NULL THEN
            INSERT INTO invoice_pdf_texts (title, body, on_new_sales, place)
            VALUES (v_title, v_body, COALESCE((v_text.sent->>'on_new_sales')::boolean, false), v_text.place)
            RETURNING text_id INTO v_id;
        ELSE
            UPDATE invoice_pdf_texts
               SET title = v_title, body = v_body, place = v_text.place,
                   on_new_sales = COALESCE((v_text.sent->>'on_new_sales')::boolean, false)
             WHERE text_id = (v_text.sent->>'text_id')::bigint
            RETURNING text_id INTO v_id;
            IF v_id IS NULL OR v_id = ANY (v_kept) THEN
                RAISE EXCEPTION USING ERRCODE = 'ALC01',
                    MESSAGE = 'Someone else changed these settings in the meantime. Open the page again and repeat your change.';
            END IF;
        END IF;
        v_kept := v_kept || v_id;
    END LOOP;
    DELETE FROM invoice_pdf_texts WHERE text_id <> ALL (v_kept);
    RETURN invoice_pdf_settings_json();
END;
$$;

-- The note and the texts of one invoice, in the wording it was saved with.
CREATE OR REPLACE FUNCTION invoice_pdf_sale_json(p_sales_invoice_id bigint) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT jsonb_build_object('note', COALESCE(min(n.note), ''), 'texts', COALESCE((array_agg(n.texts))[1], '[]'::jsonb))
    FROM invoice_pdf_sale_notes n WHERE n.sales_invoice_id = p_sales_invoice_id;
$$;

-- Whether what was sent for an invoice differs from what it holds.
CREATE OR REPLACE FUNCTION invoice_pdf_sale_differs(p_sales_invoice_id bigint, p_notes jsonb) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT invoice_pdf_typed(p_notes->>'note') <> held.kept->>'note'
        OR COALESCE((SELECT jsonb_agg(id::text ORDER BY place)
                     FROM jsonb_array_elements_text(p_notes->'text_ids') WITH ORDINALITY AS sent (id, place)), '[]'::jsonb)
           <> COALESCE((SELECT jsonb_agg(t->>'text_id' ORDER BY place)
                        FROM jsonb_array_elements(held.kept->'texts') WITH ORDINALITY AS kept (t, place)), '[]'::jsonb)
    FROM (SELECT invoice_pdf_sale_json(p_sales_invoice_id) AS kept) held;
$$;

-- Saves the note and the ticked texts of one invoice, in the transaction that
-- saves the sale. A text the invoice already has keeps its wording, also after
-- it was deleted in the settings; a newly ticked one is copied as it now reads.
CREATE OR REPLACE FUNCTION save_invoice_pdf_sale(p_sales_invoice_id bigint, p_notes jsonb) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_note text := invoice_pdf_typed(p_notes->>'note');
    v_held jsonb := invoice_pdf_sale_json(p_sales_invoice_id)->'texts';
    v_ids bigint[];
    v_texts jsonb;
BEGIN
    IF length(v_note) > 1000 THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'The notes on the PDF can have at most 1000 characters.';
    END IF;
    IF jsonb_typeof(COALESCE(p_notes->'text_ids', '[]'::jsonb)) <> 'array' THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Choose the ready texts from the list.';
    END IF;
    SELECT COALESCE(array_agg(id::bigint ORDER BY place), '{}') INTO v_ids
    FROM jsonb_array_elements_text(COALESCE(p_notes->'text_ids', '[]'::jsonb)) WITH ORDINALITY AS sent (id, place);

    SELECT COALESCE(jsonb_agg(COALESCE(h.text, jsonb_build_object('text_id', t.text_id, 'title', t.title, 'body', t.body))
                              ORDER BY w.place) FILTER (WHERE h.text IS NOT NULL OR t.text_id IS NOT NULL),
                    '[]'::jsonb) INTO v_texts
    FROM (SELECT id, min(place) AS place FROM unnest(v_ids) WITH ORDINALITY AS sent (id, place) GROUP BY id) w
    LEFT JOIN (SELECT value AS text FROM jsonb_array_elements(v_held)) h ON (h.text->>'text_id')::bigint = w.id
    LEFT JOIN invoice_pdf_texts t ON t.text_id = w.id;

    IF jsonb_array_length(v_texts) <> (SELECT count(DISTINCT id) FROM unnest(v_ids) AS id) THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01',
            MESSAGE = 'A ready text you ticked was deleted in Settings. Untick it and save again.';
    END IF;
    IF v_note = '' AND v_texts = '[]'::jsonb THEN
        DELETE FROM invoice_pdf_sale_notes WHERE sales_invoice_id = p_sales_invoice_id;
    ELSE
        INSERT INTO invoice_pdf_sale_notes (sales_invoice_id, note, texts) VALUES (p_sales_invoice_id, v_note, v_texts)
        ON CONFLICT (sales_invoice_id) DO UPDATE SET note = excluded.note, texts = excluded.texts;
    END IF;
END;
$$;

-- An invoice made without the sale screen, from a draft: the texts that come
-- ticked on every new sale.
CREATE OR REPLACE FUNCTION save_invoice_pdf_new_sale(p_sales_invoice_id bigint) RETURNS void
LANGUAGE sql AS $$
    SELECT save_invoice_pdf_sale(p_sales_invoice_id, jsonb_build_object('note', '', 'text_ids',
        COALESCE((SELECT jsonb_agg(text_id ORDER BY place, text_id) FROM invoice_pdf_texts WHERE on_new_sales),
                 '[]'::jsonb)));
$$;

-- What the PDF prints besides the invoice itself: the company's lines, and the
-- phone and address saved for the customer. The Cash party of walk-in sales has none.
CREATE OR REPLACE FUNCTION invoice_pdf_details_json(p_party_name text) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT jsonb_build_object(
        'company', invoice_pdf_settings_json() - 'texts' - 'version',
        'customer', COALESCE((SELECT jsonb_build_object('phone', invoice_pdf_typed(contact_info),
                                                        'address', invoice_pdf_typed(address))
                              FROM parties
                              WHERE upper(party_name) = upper(btrim(p_party_name)) AND NOT COALESCE(is_cash, false)
                              ORDER BY party_name = btrim(p_party_name) DESC LIMIT 1),
                             '{"phone": "", "address": ""}'::jsonb));
$$;
