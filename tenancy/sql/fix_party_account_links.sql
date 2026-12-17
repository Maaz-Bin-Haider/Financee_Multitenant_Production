-- Keep party expense accounts separate from shared accounting control accounts.
CREATE OR REPLACE FUNCTION party_control_account(p_code text) RETURNS bigint
LANGUAGE plpgsql STABLE AS $$
DECLARE
    matched_id bigint;
BEGIN
    SELECT c.account_id INTO matched_id
    FROM ChartOfAccounts c
    JOIN (VALUES
        ('1200', 'Accounts Receivable', 'Asset'),
        ('2000', 'Accounts Payable', 'Liability'),
        ('3000', 'Owner''s Capital', 'Equity')
    ) AS expected(code, name, kind)
      ON expected.code = c.account_code
     AND expected.name = c.account_name
     AND expected.kind = c.account_type
    WHERE c.account_code = p_code
      AND NOT EXISTS (
          SELECT 1 FROM ChartOfAccounts other
          WHERE lower(other.account_name) = lower(c.account_name) AND other.account_id <> c.account_id
      );

    IF matched_id IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA01', MESSAGE = 'Required accounting control account is invalid';
    END IF;
    RETURN matched_id;
END;
$$;

CREATE OR REPLACE FUNCTION party_expense_account(
    p_name text, p_party_id bigint, p_existing_id bigint
) RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE
    expense_id bigint;
    next_code text;
BEGIN
    -- Serialize expense account reuse and allocation within this tenant.
    PERFORM pg_advisory_xact_lock(hashtext(current_schema()::text), hashtext('party_expense_account'));

    IF EXISTS (
        SELECT 1 FROM ChartOfAccounts
        WHERE account_code IN ('1000', '1200', '1400', '2000', '3000', '3001', '4000', '5000')
          AND lower(account_name) = lower(p_name)
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA04', MESSAGE = 'The expense name is reserved for a system account';
    END IF;

    IF p_existing_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM ChartOfAccounts
        WHERE account_id = p_existing_id AND account_type = 'Expense' AND account_code <> '5000'
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA04', MESSAGE = 'The party expense account requires review';
    END IF;

    BEGIN
        SELECT account_id INTO STRICT expense_id
        FROM ChartOfAccounts
        WHERE lower(account_name) = lower(p_name)
          AND account_type = 'Expense';
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            expense_id := NULL;
        WHEN TOO_MANY_ROWS THEN
            RAISE EXCEPTION USING ERRCODE = 'PPA04', MESSAGE = 'The party expense account is ambiguous';
    END;

    IF p_existing_id IS NOT NULL AND expense_id IS NOT NULL AND expense_id <> p_existing_id THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA04', MESSAGE = 'The expense account name is already in use';
    END IF;
    expense_id := COALESCE(p_existing_id, expense_id);

    IF expense_id IS NOT NULL THEN
        IF EXISTS (
            SELECT 1 FROM ChartOfAccounts WHERE account_id = expense_id AND account_code = '5000'
        ) OR EXISTS (
            SELECT 1 FROM Parties
            WHERE party_id IS DISTINCT FROM p_party_id
              AND (ar_account_id = expense_id OR ap_account_id = expense_id)
        ) OR (p_existing_id IS NULL AND EXISTS (
            SELECT 1 FROM JournalLines WHERE account_id = expense_id
        )) THEN
            RAISE EXCEPTION USING ERRCODE = 'PPA04', MESSAGE = 'The expense account is already in use';
        END IF;

        UPDATE ChartOfAccounts SET account_name = p_name
        WHERE account_id = expense_id AND account_name IS DISTINCT FROM p_name;
        RETURN expense_id;
    END IF;

    SELECT (COALESCE(max(substring(account_code FROM '^EXP-([0-9]{1,12})$')::bigint), 0) + 1)::text
    INTO next_code FROM ChartOfAccounts;

    INSERT INTO ChartOfAccounts(account_code, account_name, account_type, parent_account)
    VALUES (
        'EXP-' || lpad(next_code, greatest(4, length(next_code)), '0'),
        p_name,
        'Expense',
        (SELECT account_id FROM ChartOfAccounts WHERE account_name ILIKE 'Expenses'
         AND account_type = 'Expense' ORDER BY account_id LIMIT 1)
    )
    RETURNING account_id INTO expense_id;
    RETURN expense_id;
END;
$$;

CREATE OR REPLACE FUNCTION validate_party_opening_balance(
    p_type text, p_direction text, p_amount numeric
) RETURNS void
LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
    IF p_amount < 0 OR (p_amount <> 0 AND (
        p_direction IS NULL OR p_direction NOT IN ('Debit', 'Credit')
        OR (p_type = 'Expense' AND p_direction <> 'Debit')
    )) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA03', MESSAGE = 'The opening balance direction is invalid for this party type';
    END IF;
END;
$$;

-- The account a party's opening balance stands on. A customer who paid in advance and
-- a vendor we paid in advance keep the one account they have.
CREATE OR REPLACE FUNCTION party_opening_account(
    p_type text, p_direction text, p_ar bigint, p_ap bigint
) RETURNS bigint
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN p_type = 'Customer' THEN p_ar
                WHEN p_type IN ('Vendor', 'Expense') THEN p_ap
                WHEN p_direction = 'Debit' THEN p_ar
                ELSE p_ap END;
$$;

-- The opening entry of a new party (trigger trg_party_insert of the template).
CREATE OR REPLACE FUNCTION trg_party_opening_balance() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    j_id bigint;
    cap_acc bigint;
    party_acc bigint := party_opening_account(NEW.party_type, NEW.balance_type, NEW.ar_account_id, NEW.ap_account_id);
    owed_to_us numeric := CASE WHEN NEW.balance_type = 'Debit' THEN NEW.opening_balance ELSE 0 END;
    owed_by_us numeric := CASE WHEN NEW.balance_type = 'Debit' THEN 0 ELSE NEW.opening_balance END;
BEGIN
    IF NEW.opening_balance > 0 THEN
        SELECT account_id INTO cap_acc
        FROM ChartOfAccounts
        WHERE account_name = 'Owner''s Capital';

        IF cap_acc IS NULL THEN
            RAISE EXCEPTION 'Owner''s Capital account not found in COA';
        END IF;

        INSERT INTO JournalEntries(entry_date, description)
        VALUES (CURRENT_DATE, 'Opening Balance for ' || NEW.party_name)
        RETURNING journal_id INTO j_id;

        INSERT INTO JournalLines(journal_id, account_id, party_id, debit, credit)
        VALUES (j_id, party_acc, NEW.party_id, owed_to_us, owed_by_us),
               (j_id, cap_acc, NULL, owed_by_us, owed_to_us);
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION add_party_from_json(party_data jsonb) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_party_type text := trim(both '"' from party_data->>'party_type');
    v_party_name text := trim(both '"' from party_data->>'party_name');
    v_opening numeric := COALESCE((party_data->>'opening_balance')::numeric, 0);
    v_direction text := COALESCE(party_data->>'balance_type', 'Debit');
    v_ar bigint;
    v_ap bigint;
BEGIN
    PERFORM validate_party_opening_balance(v_party_type, v_direction, v_opening);
    IF v_opening <> 0 THEN
        PERFORM party_control_account('3000');
    END IF;

    -- Preserve the existing AR association for newly created expense parties.
    IF v_party_type IN ('Customer', 'Both', 'Expense') THEN
        v_ar := party_control_account('1200');
    END IF;
    IF v_party_type IN ('Vendor', 'Both') THEN
        v_ap := party_control_account('2000');
    ELSIF v_party_type = 'Expense' THEN
        v_ap := party_expense_account(v_party_name, NULL, NULL);
    END IF;

    INSERT INTO Parties(
        party_name, party_type, contact_info, address, opening_balance,
        balance_type, ar_account_id, ap_account_id, created_by
    )
    VALUES (
        v_party_name, v_party_type, party_data->>'contact_info', party_data->>'address',
        v_opening, v_direction, v_ar, v_ap, NULLIF(party_data->>'created_by_id', '')::integer
    );
END;
$$;

-- Whether the party has entries on this account, apart from its opening balance.
CREATE OR REPLACE FUNCTION party_stands_on(p_id bigint, p_account_code text, p_opening_journals bigint[]) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (SELECT 1 FROM JournalLines l JOIN ChartOfAccounts a ON a.account_id = l.account_id
                   WHERE l.party_id = p_id AND a.account_code = p_account_code
                     AND l.journal_id <> ALL (p_opening_journals));
$$;

CREATE OR REPLACE FUNCTION update_party_from_json(p_id bigint, party_data jsonb) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    old_party Parties%ROWTYPE;
    new_name text;
    new_type text;
    new_opening numeric;
    new_direction text;
    opening_journals bigint[];
    rebuild_opening boolean;
    new_ar bigint;
    new_ap bigint;
    capital_id bigint;
    journal bigint;
BEGIN
    SELECT * INTO old_party FROM Parties WHERE party_id = p_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA06', MESSAGE = 'The party no longer exists';
    END IF;

    new_name := COALESCE(party_data->>'party_name', old_party.party_name);
    new_type := COALESCE(party_data->>'party_type', old_party.party_type);
    new_opening := COALESCE((party_data->>'opening_balance')::numeric, old_party.opening_balance, 0);
    new_direction := COALESCE(party_data->>'balance_type', old_party.balance_type, 'Debit');

    -- Cash sales and cash purchases find their party by its name, and the screen sends
    -- every name in capitals: only a different name is a rename.
    IF COALESCE(old_party.is_cash, false) THEN
        IF upper(btrim(new_name)) <> upper(old_party.party_name) OR new_type IS DISTINCT FROM old_party.party_type THEN
            RAISE EXCEPTION USING ERRCODE = 'PPA09', MESSAGE = 'A built-in cash party keeps its name and its type';
        END IF;
        new_name := old_party.party_name;
    END IF;

    rebuild_opening := new_opening IS DISTINCT FROM old_party.opening_balance
        OR new_direction IS DISTINCT FROM old_party.balance_type
        OR new_type IS DISTINCT FROM old_party.party_type;

    IF rebuild_opening OR new_name IS DISTINCT FROM old_party.party_name THEN
        SELECT COALESCE(array_agg(je.journal_id ORDER BY je.journal_id), ARRAY[]::bigint[]) INTO opening_journals
        FROM JournalEntries je
        WHERE lower(je.description) = lower('Opening Balance for ' || old_party.party_name)
          AND EXISTS (
              SELECT 1 FROM JournalLines jl
              WHERE jl.journal_id = je.journal_id AND jl.party_id = p_id
          )
          AND EXISTS (
              SELECT 1 FROM JournalLines jl JOIN ChartOfAccounts c ON c.account_id = jl.account_id
              WHERE jl.journal_id = je.journal_id AND jl.party_id IS NULL AND c.account_code = '3000'
          );
    END IF;

    IF (old_party.party_type = 'Expense') <> (new_type = 'Expense') AND (
        COALESCE(old_party.is_cash, false) OR EXISTS (
            SELECT 1 FROM JournalLines
            WHERE party_id = p_id AND journal_id <> ALL(opening_journals)
        )
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA02', MESSAGE = 'A party with posted transactions cannot switch between trading and expense';
    END IF;

    -- A party keeps the account its entries stand on, or none of them could be corrected
    -- any more. Both keeps the two accounts, so it is always possible.
    IF new_type = 'Vendor' AND old_party.party_type <> 'Vendor'
       AND party_stands_on(p_id, '1200', opening_journals) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA07', MESSAGE = 'This party has entries as a customer, so it cannot become only a vendor; choose Both';
    ELSIF new_type = 'Customer' AND old_party.party_type <> 'Customer'
       AND party_stands_on(p_id, '2000', opening_journals) THEN
        RAISE EXCEPTION USING ERRCODE = 'PPA08', MESSAGE = 'This party has entries as a vendor, so it cannot become only a customer; choose Both';
    END IF;

    IF rebuild_opening THEN
        PERFORM validate_party_opening_balance(new_type, new_direction, new_opening);
        IF new_opening <> 0 THEN
            capital_id := party_control_account('3000');
        END IF;
    END IF;

    IF new_type IN ('Customer', 'Both') THEN
        new_ar := party_control_account('1200');
    END IF;
    IF new_type IN ('Vendor', 'Both') THEN
        new_ap := party_control_account('2000');
    ELSIF new_type = 'Expense' THEN
        new_ap := party_expense_account(new_name, p_id,
            CASE WHEN old_party.party_type = 'Expense' THEN old_party.ap_account_id END);
    END IF;

    UPDATE Parties SET
        party_name = new_name,
        party_type = new_type,
        contact_info = COALESCE(party_data->>'contact_info', old_party.contact_info),
        address = COALESCE(party_data->>'address', old_party.address),
        opening_balance = new_opening,
        balance_type = new_direction,
        ar_account_id = new_ar,
        ap_account_id = new_ap,
        created_by = COALESCE(NULLIF(party_data->>'created_by_id', '')::integer, old_party.created_by)
    WHERE party_id = p_id;

    IF rebuild_opening THEN
        -- A corrected opening entry stays the same entry on its own date: one moved to today
        -- would change every period in between.
        journal := opening_journals[1];
        DELETE FROM JournalEntries WHERE journal_id = ANY(opening_journals)
            AND (new_opening = 0 OR journal_id <> journal);
        IF new_opening <> 0 THEN
            IF journal IS NULL THEN
                INSERT INTO JournalEntries(entry_date, description)
                VALUES (CURRENT_DATE, 'Opening Balance for ' || new_name)
                RETURNING journal_id INTO journal;
            ELSE
                DELETE FROM JournalLines WHERE journal_id = journal;
                UPDATE JournalEntries SET description = 'Opening Balance for ' || new_name WHERE journal_id = journal;
            END IF;

            IF new_direction = 'Credit' THEN
                INSERT INTO JournalLines(journal_id, account_id, party_id, debit, credit)
                VALUES (journal, capital_id, NULL, new_opening, 0),
                       (journal, party_opening_account(new_type, new_direction, new_ar, new_ap), p_id, 0, new_opening);
            ELSE
                INSERT INTO JournalLines(journal_id, account_id, party_id, debit, credit)
                VALUES (journal, party_opening_account(new_type, new_direction, new_ar, new_ap), p_id, new_opening, 0),
                       (journal, capital_id, NULL, 0, new_opening);
            END IF;
        END IF;
    ELSIF new_name IS DISTINCT FROM old_party.party_name THEN
        UPDATE JournalEntries SET description = 'Opening Balance for ' || new_name
        WHERE journal_id = ANY(opening_journals);
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION protect_party_control_accounts() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    expected_name text;
    expected_type text;
BEGIN
    expected_name := CASE OLD.account_code
        WHEN '1200' THEN 'Accounts Receivable' WHEN '2000' THEN 'Accounts Payable' END;
    expected_type := CASE OLD.account_code WHEN '1200' THEN 'Asset' WHEN '2000' THEN 'Liability' END;

    IF expected_name IS NOT NULL THEN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION USING ERRCODE = 'PPA01', MESSAGE = 'A party control account cannot be deleted';
        END IF;
        IF NEW.account_code <> OLD.account_code OR NEW.account_name <> expected_name
            OR NEW.account_type <> expected_type THEN
            RAISE EXCEPTION USING ERRCODE = 'PPA01', MESSAGE = 'A party control account cannot be reclassified or renamed';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS protect_party_control_accounts ON ChartOfAccounts;
CREATE TRIGGER protect_party_control_accounts
BEFORE UPDATE OF account_code, account_name, account_type OR DELETE ON ChartOfAccounts
FOR EACH ROW EXECUTE FUNCTION protect_party_control_accounts();
