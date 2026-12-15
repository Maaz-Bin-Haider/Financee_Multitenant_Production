-- Several amounts for one party, saved together. Every amount is its own
-- ordinary receipt, payment or contra entry: the functions here call the
-- existing make, update and delete functions once per amount, so the books,
-- the triggers and every guard behave exactly as for a single entry. A group
-- is only a number the entries share, so that they can be corrected together.
--
-- Entries belong together while they share the group number, the date and the
-- party (both parties of a contra entry). One corrected alone to another party
-- or date therefore stands alone, and a correction of the rest gives the rest
-- a new number, so it can never pull that entry back.

ALTER TABLE receipts ADD COLUMN IF NOT EXISTS entry_group_id bigint;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS entry_group_id bigint;
ALTER TABLE contra_entries ADD COLUMN IF NOT EXISTS entry_group_id bigint;
CREATE INDEX IF NOT EXISTS receipts_entry_group ON receipts (entry_group_id) WHERE entry_group_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS payments_entry_group ON payments (entry_group_id) WHERE entry_group_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS contra_entries_entry_group
    ON contra_entries (entry_group_id) WHERE entry_group_id IS NOT NULL;
CREATE SEQUENCE IF NOT EXISTS entry_group_seq;

-- to_party_id is empty except on a contra entry, whose party_id is its From party.
CREATE OR REPLACE VIEW entry_group_entries AS
SELECT 'receipt'::text AS kind, receipt_id AS entry_id, entry_group_id AS group_id, receipt_date AS entry_date,
       party_id, NULL::bigint AS to_party_id, amount, COALESCE(description, '') AS note
FROM receipts WHERE entry_group_id IS NOT NULL
UNION ALL
SELECT 'payment', payment_id, entry_group_id, payment_date, party_id, NULL::bigint, amount, COALESCE(description, '')
FROM payments WHERE entry_group_id IS NOT NULL
UNION ALL
SELECT 'contra', contra_id, entry_group_id, contra_date, from_party_id, to_party_id, amount, COALESCE(description, '')
FROM contra_entries WHERE entry_group_id IS NOT NULL;

-- The entries saved together with this one, itself included. Empty when it stands alone.
-- The version changes with any of them, so a correction made from an old screen is refused.
CREATE OR REPLACE FUNCTION entry_group_json(p_kind text, p_entry_id bigint) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN count(*) > 1 THEN jsonb_build_object(
        'kind', p_kind,
        'entry_date', min(m.entry_date),
        'party_name', min(p.party_name),
        'to_party_name', min(q.party_name),
        'count', count(*),
        'total', trim_scale(sum(m.amount))::text,
        'version', md5(string_agg(concat_ws('|', m.entry_id, m.entry_date, m.party_id, m.to_party_id, m.amount, m.note),
                                  E'\n' ORDER BY m.entry_id)),
        'entries', jsonb_agg(jsonb_build_object('entry_id', m.entry_id, 'amount', trim_scale(m.amount)::text,
                                                'note', m.note) ORDER BY m.entry_id)) END
    FROM entry_group_entries e
    JOIN entry_group_entries m ON m.kind = e.kind AND m.group_id = e.group_id AND m.entry_date = e.entry_date
        AND m.party_id = e.party_id AND m.to_party_id IS NOT DISTINCT FROM e.to_party_id
    JOIN parties p ON p.party_id = m.party_id
    LEFT JOIN parties q ON q.party_id = m.to_party_id
    WHERE e.kind = p_kind AND e.entry_id = p_entry_id;
$$;

-- Locks every entry of the group and returns it as it now stands, or refuses when it is
-- not what the person was looking at.
CREATE OR REPLACE FUNCTION entry_group_lock(p_kind text, p_entry_id bigint, p_version text) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE
    v_group jsonb;
BEGIN
    CASE p_kind
        WHEN 'receipt' THEN
            PERFORM 1 FROM receipts WHERE entry_group_id =
                (SELECT entry_group_id FROM receipts WHERE receipt_id = p_entry_id) ORDER BY receipt_id FOR UPDATE;
        WHEN 'payment' THEN
            PERFORM 1 FROM payments WHERE entry_group_id =
                (SELECT entry_group_id FROM payments WHERE payment_id = p_entry_id) ORDER BY payment_id FOR UPDATE;
        WHEN 'contra' THEN
            PERFORM 1 FROM contra_entries WHERE entry_group_id =
                (SELECT entry_group_id FROM contra_entries WHERE contra_id = p_entry_id) ORDER BY contra_id FOR UPDATE;
        ELSE
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Select a supported voucher.';
    END CASE;
    v_group := entry_group_json(p_kind, p_entry_id);
    IF v_group IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01',
            MESSAGE = 'These entries are no longer saved together. Open the entry again.';
    END IF;
    IF v_group->>'version' IS DISTINCT FROM p_version THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01',
            MESSAGE = 'These entries changed after you opened them. Open them again and repeat the change.';
    END IF;
    RETURN v_group;
END;
$$;

-- Refuses a save whose date, parties or amounts cannot make entries. DETAIL names the line.
CREATE OR REPLACE FUNCTION entry_group_check(p_kind text, p_data jsonb) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_lines jsonb := p_data->'lines';
    v_names text[] := CASE WHEN p_kind = 'contra'
        THEN ARRAY[p_data->>'from_party_name', p_data->>'to_party_name'] ELSE ARRAY[p_data->>'party_name'] END;
    v_name text;
    v_line integer;
BEGIN
    IF p_kind IS NULL OR p_kind NOT IN ('receipt', 'payment', 'contra') THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Select a supported voucher.';
    END IF;
    IF NULLIF(p_data->>'entry_date', '') IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Enter the date.';
    END IF;
    FOREACH v_name IN ARRAY v_names LOOP
        IF NOT EXISTS (SELECT 1 FROM parties WHERE party_name = v_name) THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Choose a party from the list.';
        END IF;
    END LOOP;
    IF p_kind = 'contra' AND v_names[1] = v_names[2] THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'From and To party cannot be the same.';
    END IF;
    IF jsonb_typeof(v_lines) IS DISTINCT FROM 'array' OR jsonb_array_length(v_lines) = 0 THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Enter at least one amount.';
    END IF;
    IF jsonb_array_length(v_lines) > 20 THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Enter 20 amounts at most in one save.';
    END IF;
    -- Amounts are kept to four decimals, as on a single entry.
    SELECT position INTO v_line
    FROM jsonb_array_elements(v_lines) WITH ORDINALITY AS l(line, position)
    WHERE CASE WHEN COALESCE(line->>'amount', '') ~ '^[0-9]{1,10}(\.[0-9]+)?$'
               THEN round((line->>'amount')::numeric, 4) <= 0 OR round((line->>'amount')::numeric, 4) >= 10000000000
               ELSE true END
    ORDER BY position LIMIT 1;
    IF v_line IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = 'Enter an amount greater than zero.',
            DETAIL = 'line:' || v_line;
    END IF;
END;
$$;

-- Saves one line: a new entry when p_entry_id is empty, a change to that entry otherwise.
CREATE OR REPLACE FUNCTION entry_group_save_line(p_kind text, p_entry_id bigint, p_data jsonb, p_line jsonb)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_note text := COALESCE(p_line->>'note', '');
    v_entry jsonb := jsonb_strip_nulls(jsonb_build_object(
        'party_name', p_data->>'party_name',
        'from_party_name', p_data->>'from_party_name',
        'to_party_name', p_data->>'to_party_name',
        'receipt_date', p_data->>'entry_date',
        'payment_date', p_data->>'entry_date',
        'contra_date', p_data->>'entry_date',
        'created_by_id', p_data->>'created_by_id',
        'amount', p_line->>'amount',
        'description', v_note));
BEGIN
    IF p_entry_id IS NULL THEN
        v_entry := v_entry || '{"method": "Cash"}';
        RETURN CASE p_kind
            WHEN 'receipt' THEN make_receipt(v_entry)->>'receipt_id'
            WHEN 'payment' THEN make_payment(v_entry)->>'payment_id'
            ELSE make_contra(v_entry)->>'contra_id' END;
    END IF;
    -- The update functions read an empty note as "leave it", so a cleared note is cleared first.
    CASE p_kind
        WHEN 'receipt' THEN
            IF v_note = '' THEN
                UPDATE receipts SET description = '' WHERE receipt_id = p_entry_id AND description <> '';
            END IF;
            PERFORM update_receipt(p_entry_id, v_entry);
        WHEN 'payment' THEN
            IF v_note = '' THEN
                UPDATE payments SET description = '' WHERE payment_id = p_entry_id AND description <> '';
            END IF;
            PERFORM update_payment(p_entry_id, v_entry);
        ELSE
            IF v_note = '' THEN
                UPDATE contra_entries SET description = '' WHERE contra_id = p_entry_id AND description <> '';
            END IF;
            PERFORM update_contra(p_entry_id, v_entry);
    END CASE;
    RETURN p_entry_id;
END;
$$;

CREATE OR REPLACE FUNCTION entry_group_delete_entry(p_kind text, p_entry_id bigint) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    CASE p_kind
        WHEN 'receipt' THEN PERFORM delete_receipt(p_entry_id);
        WHEN 'payment' THEN PERFORM delete_payment(p_entry_id);
        ELSE PERFORM delete_contra(p_entry_id);
    END CASE;
END;
$$;

CREATE OR REPLACE FUNCTION entry_group_mark(p_kind text, p_entries bigint[]) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_group bigint := nextval('entry_group_seq');
BEGIN
    CASE p_kind
        WHEN 'receipt' THEN UPDATE receipts SET entry_group_id = v_group WHERE receipt_id = ANY (p_entries);
        WHEN 'payment' THEN UPDATE payments SET entry_group_id = v_group WHERE payment_id = ANY (p_entries);
        ELSE UPDATE contra_entries SET entry_group_id = v_group WHERE contra_id = ANY (p_entries);
    END CASE;
END;
$$;

-- Saves every amount as an entry of its own, or none of them.
CREATE OR REPLACE FUNCTION create_entry_group(p_kind text, p_data jsonb) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE
    v_line jsonb;
    v_created bigint[] := '{}';
BEGIN
    PERFORM entry_group_check(p_kind, p_data);
    FOR v_line IN SELECT value FROM jsonb_array_elements(p_data->'lines') LOOP
        v_created := v_created || entry_group_save_line(p_kind, NULL, p_data, v_line);
    END LOOP;
    PERFORM entry_group_mark(p_kind, v_created);
    RETURN jsonb_build_object('created', to_jsonb(v_created), 'updated', '[]'::jsonb, 'deleted', '[]'::jsonb);
END;
$$;

-- Corrects the whole group at once: the date and the party go to every entry, a line with an
-- entry_id changes that entry, a line without one adds an entry, and an entry no line names is
-- deleted. Only entries that really change are written. All of it happens, or none of it.
CREATE OR REPLACE FUNCTION update_entry_group(p_kind text, p_entry_id bigint, p_version text, p_data jsonb)
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v_group jsonb;
    v_old jsonb;
    v_line jsonb;
    v_id bigint;
    v_all boolean;
    v_kept bigint[] := '{}';
    v_created bigint[] := '{}';
    v_updated bigint[] := '{}';
    v_deleted bigint[] := '{}';
BEGIN
    v_group := entry_group_lock(p_kind, p_entry_id, p_version);
    PERFORM entry_group_check(p_kind, p_data);
    v_all := (v_group->>'entry_date')::date <> (p_data->>'entry_date')::date
        OR v_group->>'party_name' <> COALESCE(p_data->>'party_name', p_data->>'from_party_name')
        OR v_group->>'to_party_name' IS DISTINCT FROM p_data->>'to_party_name';

    FOR v_line IN SELECT value FROM jsonb_array_elements(p_data->'lines') LOOP
        v_id := NULLIF(v_line->>'entry_id', '')::bigint;
        CONTINUE WHEN v_id IS NULL;
        IF v_id = ANY (v_kept) OR NOT v_group->'entries' @> jsonb_build_array(jsonb_build_object('entry_id', v_id)) THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01',
                MESSAGE = 'These entries changed after you opened them. Open them again and repeat the change.';
        END IF;
        v_kept := v_kept || v_id;
    END LOOP;

    -- Entry by entry, so that a refusal (an entry applied to an invoice, or attached to stock) names the entry.
    FOR v_old IN SELECT value FROM jsonb_array_elements(v_group->'entries') LOOP
        v_id := (v_old->>'entry_id')::bigint;
        SELECT value INTO v_line FROM jsonb_array_elements(p_data->'lines') WHERE value->>'entry_id' = v_id::text;
        BEGIN
            IF NOT FOUND THEN
                PERFORM entry_group_delete_entry(p_kind, v_id);
                v_deleted := v_deleted || v_id;
            ELSIF v_all OR round((v_line->>'amount')::numeric, 4) <> (v_old->>'amount')::numeric
                  OR COALESCE(v_line->>'note', '') <> v_old->>'note' THEN
                PERFORM entry_group_save_line(p_kind, v_id, p_data, v_line);
                v_updated := v_updated || v_id;
            END IF;
        EXCEPTION WHEN SQLSTATE 'ALC01' THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = SQLERRM,
                DETAIL = format('entry:%s:%s', v_id, v_old->>'amount');
        END;
    END LOOP;
    FOR v_line IN SELECT value FROM jsonb_array_elements(p_data->'lines')
                  WHERE NULLIF(value->>'entry_id', '') IS NULL LOOP
        v_created := v_created || entry_group_save_line(p_kind, NULL, p_data, v_line);
    END LOOP;
    PERFORM entry_group_mark(p_kind, v_kept || v_created);
    RETURN jsonb_build_object('created', to_jsonb(v_created), 'updated', to_jsonb(v_updated),
                              'deleted', to_jsonb(v_deleted));
END;
$$;

-- Deletes every entry of the group, or none of them.
CREATE OR REPLACE FUNCTION delete_entry_group(p_kind text, p_entry_id bigint, p_version text) RETURNS jsonb
LANGUAGE plpgsql AS $$
DECLARE
    v_old jsonb;
    v_deleted bigint[] := '{}';
BEGIN
    FOR v_old IN SELECT value FROM jsonb_array_elements(entry_group_lock(p_kind, p_entry_id, p_version)->'entries') LOOP
        BEGIN
            PERFORM entry_group_delete_entry(p_kind, (v_old->>'entry_id')::bigint);
        EXCEPTION WHEN SQLSTATE 'ALC01' THEN
            RAISE EXCEPTION USING ERRCODE = 'ALC01', MESSAGE = SQLERRM,
                DETAIL = format('entry:%s:%s', v_old->>'entry_id', v_old->>'amount');
        END;
        v_deleted := v_deleted || (v_old->>'entry_id')::bigint;
    END LOOP;
    RETURN jsonb_build_object('created', '[]'::jsonb, 'updated', '[]'::jsonb, 'deleted', to_jsonb(v_deleted));
END;
$$;
