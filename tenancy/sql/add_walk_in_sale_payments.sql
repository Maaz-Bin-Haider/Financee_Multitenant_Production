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

CREATE OR REPLACE FUNCTION walk_in_payment_banks()
RETURNS TABLE (bank_key text, party_id bigint, bank_name text, posting_account_id bigint)
LANGUAGE sql STABLE AS $$
    SELECT current_schema() || ':' || p.party_id, p.party_id, p.party_name::text, p.ap_account_id
    FROM parties p
    JOIN party_reporting_classifications c ON c.party_id = p.party_id
    WHERE c.secondary_account_type = 'bank' AND p.party_type IN ('Both', 'Vendor')
      AND NOT COALESCE(p.is_cash, false)
      AND p.ap_account_id = party_control_account('2000')
    ORDER BY p.party_name;
$$;

CREATE OR REPLACE FUNCTION post_walk_in_sale_debits(p_invoice_id bigint, p_journal_id bigint, p_total numeric)
RETURNS boolean LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM walk_in_sale_settlements WHERE sales_invoice_id = p_invoice_id) THEN
        RETURN false;
    END IF;
    IF (SELECT SUM(amount) FROM walk_in_sale_payments WHERE sales_invoice_id = p_invoice_id)
        IS DISTINCT FROM p_total THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'Payments must equal the sale total.';
    END IF;
    INSERT INTO journallines (journal_id, account_id, party_id, debit)
    SELECT p_journal_id, account_id, bank_party_id, amount
    FROM walk_in_sale_payments
    WHERE sales_invoice_id = p_invoice_id;
    RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION guard_walk_in_posting_date(p_date date) RETURNS void
LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF p_date IS NULL OR p_date > CURRENT_DATE THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP09', MESSAGE = 'Enter a valid posting date.';
    END IF;
    IF EXISTS (SELECT 1 FROM period_closes
        WHERE period_year = extract(year FROM p_date) AND period_month = extract(month FROM p_date)) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP09', MESSAGE = 'The selected accounting period is closed.';
    END IF;
END;
$$;

-- All serial-based sale paths write SoldUnits, including editable legacy sales,
-- opening-stock sales and draft conversion. Install this regardless of checkout settings.
CREATE OR REPLACE FUNCTION check_sold_unit_acquisition_date() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    acquired_on date;
    sold_on date;
    serial text;
BEGIN
    SELECT p.invoice_date, s.invoice_date, u.serial_number INTO acquired_on, sold_on, serial
    FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id)
    JOIN purchaseinvoices p USING (purchase_invoice_id)
    JOIN salesitems si ON si.sales_item_id = NEW.sales_item_id
    JOIN salesinvoices s USING (sales_invoice_id)
    WHERE u.unit_id = NEW.unit_id
    FOR SHARE OF p;
    IF sold_on < acquired_on THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP13',
            MESSAGE = format('Sale date cannot be before serial "%s" was acquired on %s.', serial, acquired_on);
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS check_sold_unit_acquisition_date ON soldunits;
CREATE TRIGGER check_sold_unit_acquisition_date
    BEFORE INSERT OR UPDATE OF sales_item_id, unit_id ON soldunits
    FOR EACH ROW EXECUTE FUNCTION check_sold_unit_acquisition_date();

CREATE OR REPLACE FUNCTION check_purchase_date_against_sales() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    linked_sale record;
    linked_return record;
BEGIN
    -- Forward corrections must not introduce or worsen a chronology conflict.
    SELECT s.invoice_date, u.serial_number INTO linked_sale
    FROM purchaseitems pi JOIN purchaseunits u USING (purchase_item_id)
    JOIN soldunits su USING (unit_id)
    JOIN salesitems si USING (sales_item_id)
    JOIN salesinvoices s USING (sales_invoice_id)
    WHERE pi.purchase_invoice_id = NEW.purchase_invoice_id AND s.invoice_date < NEW.invoice_date
    ORDER BY s.invoice_date, su.sold_unit_id LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP13',
            MESSAGE = format('Purchase date cannot be after serial "%s" was sold on %s.',
                             linked_sale.serial_number, linked_sale.invoice_date);
    END IF;
    SELECT r.return_date, u.serial_number INTO linked_return
    FROM purchaseitems pi JOIN purchaseunits u USING (purchase_item_id)
    JOIN purchasereturnitems ri ON ri.serial_number = u.serial_number
    JOIN purchasereturns r USING (purchase_return_id)
    WHERE pi.purchase_invoice_id = NEW.purchase_invoice_id AND r.return_date < NEW.invoice_date
    ORDER BY r.return_date, ri.return_item_id LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP13',
            MESSAGE = format('Purchase date cannot be after serial "%s" went back to the vendor on %s.',
                             linked_return.serial_number, linked_return.return_date);
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS check_purchase_date_against_sales ON purchaseinvoices;
CREATE TRIGGER check_purchase_date_against_sales
    BEFORE UPDATE OF invoice_date ON purchaseinvoices
    FOR EACH ROW WHEN (NEW.invoice_date > OLD.invoice_date)
    EXECUTE FUNCTION check_purchase_date_against_sales();

CREATE OR REPLACE FUNCTION create_walk_in_bank_sale(
    p_request_key uuid, p_invoice_date date, p_items jsonb, p_created_by integer,
    p_description text, p_cash numeric, p_bank numeric, p_bank_key text,
    p_reference text, p_transfer_confirmed boolean
) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    invoice_id bigint;
    digest bytea;
    saved_digest bytea;
    bank record;
    cash_account bigint;
    sale_total numeric;
BEGIN
    IF p_request_key IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP02', MESSAGE = 'A checkout request ID is required.';
    END IF;
    digest := sha256(convert_to(jsonb_build_array(p_invoice_date, p_items, p_created_by,
        p_description, p_cash, p_bank, p_bank_key, p_reference, p_transfer_confirmed)::text, 'UTF8'));
    PERFORM pg_advisory_xact_lock(hashtextextended(current_schema() || ':walk-in:' || p_request_key, 0));
    SELECT sales_invoice_id, request_digest INTO invoice_id, saved_digest
    FROM walk_in_sale_settlements WHERE request_key = p_request_key;
    IF FOUND THEN
        IF saved_digest <> digest THEN
            RAISE EXCEPTION USING ERRCODE = 'WIP02', MESSAGE = 'The checkout request was already used for a different sale.';
        END IF;
        RETURN invoice_id;
    END IF;

    PERFORM 1 FROM walk_in_payment_settings WHERE singleton AND enabled FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP03', MESSAGE = 'Bank payments are disabled for this company.';
    END IF;
    IF p_transfer_confirmed IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP04', MESSAGE = 'Confirm receipt of the bank transfer before saving.';
    END IF;
    IF p_cash IS NULL OR p_bank IS NULL OR NOT (p_cash >= 0 AND p_bank > 0
        AND p_cash + p_bank < 1000000000000
        AND p_cash = trunc(p_cash, 2) AND p_bank = trunc(p_bank, 2)) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'Enter valid payment amounts using up to two decimal places.';
    END IF;
    IF length(p_reference) > 120 THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP04', MESSAGE = 'The bank reference must be 120 characters or fewer.';
    END IF;
    SELECT b.* INTO bank
    FROM walk_in_payment_banks() b
    JOIN parties p USING (party_id)
    JOIN party_reporting_classifications c USING (party_id)
    WHERE b.bank_key = p_bank_key
    FOR SHARE OF p, c;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP04', MESSAGE = 'Select a valid bank account for this company.';
    END IF;

    PERFORM guard_walk_in_posting_date(p_invoice_date);
    IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) = 0 THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'Add at least one item to the sale.';
    END IF;
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(p_items) item
        WHERE jsonb_typeof(item->'serials') IS DISTINCT FROM 'array'
           OR (item->>'qty')::integer IS DISTINCT FROM jsonb_array_length(item->'serials')
           OR COALESCE((item->>'qty')::integer, 0) <= 0
           OR COALESCE((item->>'unit_price')::numeric, 0) <= 0
           OR (item->>'unit_price')::numeric <> trunc((item->>'unit_price')::numeric, 2)) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'Enter valid prices and one serial number for each item sold.';
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_items) item
        CROSS JOIN LATERAL jsonb_array_elements_text(item->'serials') requested(serial)
        WHERE NOT EXISTS (
            SELECT 1 FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id)
            JOIN items i USING (item_id)
            WHERE u.serial_number = requested.serial AND i.item_name = item->>'item_name'
        )
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'A serial number does not belong to its selected item.';
    END IF;

    invoice_id := create_sale_records(get_cash_party_id('sale'), p_invoice_date, p_items, p_created_by);
    UPDATE salesinvoices SET description = p_description WHERE sales_invoice_id = invoice_id
    RETURNING total_amount INTO sale_total;
    IF p_cash + p_bank <> sale_total THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP01', MESSAGE = 'Payments must equal the sale total.';
    END IF;
    INSERT INTO walk_in_sale_settlements VALUES (invoice_id, p_request_key, digest);
    IF p_cash > 0 THEN
        SELECT account_id INTO STRICT cash_account FROM chartofaccounts
        WHERE account_name = 'Cash' AND account_type = 'Asset';
        INSERT INTO walk_in_sale_payments (sales_invoice_id, method, amount, account_id)
        VALUES (invoice_id, 'cash', p_cash, cash_account);
    END IF;
    INSERT INTO walk_in_sale_payments
        (sales_invoice_id, method, amount, account_id, bank_party_id, bank_reference)
    VALUES (invoice_id, 'bank', p_bank, bank.posting_account_id, bank.party_id, p_reference);
    PERFORM rebuild_sales_journal(invoice_id);
    RETURN invoice_id;
END;
$$;

-- Existing sale update/delete paths rewrite item rows or the invoice itself.
-- Payment-aware returns still need to change the sold unit's status.
CREATE OR REPLACE FUNCTION protect_walk_in_sale() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    invoice_id bigint;
BEGIN
    IF TG_TABLE_NAME = 'soldunits' THEN
        SELECT sales_invoice_id INTO invoice_id FROM salesitems
        WHERE sales_item_id = CASE WHEN TG_OP = 'INSERT' THEN NEW.sales_item_id ELSE OLD.sales_item_id END;
    ELSE
        invoice_id := CASE WHEN TG_OP = 'INSERT' THEN NEW.sales_invoice_id ELSE OLD.sales_invoice_id END;
    END IF;
    IF EXISTS (SELECT 1 FROM walk_in_sale_settlements WHERE sales_invoice_id = invoice_id) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP05', MESSAGE = 'Use Sale Return to correct a sale with a recorded bank payment.';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS protect_walk_in_sale_invoice ON salesinvoices;
CREATE TRIGGER protect_walk_in_sale_invoice
    BEFORE DELETE OR UPDATE OF customer_id, invoice_date, total_amount, draft_invoice_id ON salesinvoices
    FOR EACH ROW EXECUTE FUNCTION protect_walk_in_sale();

DROP TRIGGER IF EXISTS protect_walk_in_sale_items ON salesitems;
CREATE TRIGGER protect_walk_in_sale_items
    BEFORE INSERT OR UPDATE OR DELETE ON salesitems
    FOR EACH ROW EXECUTE FUNCTION protect_walk_in_sale();

DROP TRIGGER IF EXISTS protect_walk_in_sold_units ON soldunits;
CREATE TRIGGER protect_walk_in_sold_units
    BEFORE INSERT OR DELETE OR UPDATE OF sales_item_id, unit_id, sold_price ON soldunits
    FOR EACH ROW EXECUTE FUNCTION protect_walk_in_sale();

CREATE OR REPLACE FUNCTION guard_walk_in_refund_invoice(p_sale_id bigint, p_expected_sale_id bigint)
RETURNS void LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF p_expected_sale_id IS NOT NULL AND p_sale_id <> p_expected_sale_id THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP06', MESSAGE = 'Return items from one bank-paid invoice at a time.';
    END IF;
    IF p_expected_sale_id IS NULL AND EXISTS (
        SELECT 1 FROM walk_in_sale_settlements WHERE sales_invoice_id = p_sale_id
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP06', MESSAGE = 'Record the cash and bank refund amounts for this sale.';
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION walk_in_sale_payment_balances(p_sale_id bigint)
RETURNS TABLE (method text, amount numeric, remaining numeric, bank_name text, bank_reference text)
LANGUAGE sql STABLE AS $$
    SELECT p.method, p.amount, p.amount - COALESCE((
        SELECT SUM(r.amount)
        FROM walk_in_sale_refunds r
        WHERE r.sales_invoice_id = p.sales_invoice_id AND r.method = p.method
    ), 0), b.party_name::text, p.bank_reference::text
    FROM walk_in_sale_payments p
    LEFT JOIN parties b ON b.party_id = p.bank_party_id
    WHERE p.sales_invoice_id = p_sale_id
    ORDER BY p.method DESC;
$$;

CREATE OR REPLACE FUNCTION walk_in_refund_amounts(p_sale_id bigint, p_total numeric)
RETURNS TABLE (cash_refund numeric, bank_refund numeric) LANGUAGE plpgsql STABLE AS $$
DECLARE
    cash_available numeric;
    bank_available numeric;
    total_available numeric;
BEGIN
    SELECT COALESCE(MAX(remaining) FILTER (WHERE method = 'cash'), 0),
           COALESCE(MAX(remaining) FILTER (WHERE method = 'bank'), 0)
    INTO cash_available, bank_available FROM walk_in_sale_payment_balances(p_sale_id);
    total_available := cash_available + bank_available;
    IF p_total IS NULL OR p_total <= 0 OR p_total > total_available
       OR cash_available < 0 OR bank_available < 0 THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP07', MESSAGE = 'This return exceeds the remaining refundable balance or has no refundable amount.';
    END IF;

    -- Round the cash share to cents, with any rounding difference assigned to Bank.
    cash_refund := LEAST(cash_available, GREATEST(p_total - bank_available,
                         round(p_total * cash_available / total_available, 2)));
    bank_refund := p_total - cash_refund;
    RETURN NEXT;
END;
$$;

CREATE OR REPLACE FUNCTION guard_refund_serials(p_serials jsonb) RETURNS void
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
    duplicate_serial text;
BEGIN
    SELECT serial INTO duplicate_serial
    FROM jsonb_array_elements_text(p_serials) AS requested(serial)
    GROUP BY serial HAVING count(*) > 1
    ORDER BY serial LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP12',
            MESSAGE = format('Serial "%s" is entered more than once. Remove the duplicate.', duplicate_serial);
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION guard_walk_in_refund_date(p_date date, p_sale_date date) RETURNS void
LANGUAGE plpgsql STABLE AS $$
BEGIN
    PERFORM guard_walk_in_posting_date(p_date);
    IF p_date < p_sale_date THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP09',
            MESSAGE = format('Return date cannot be before the original sale on %s.', p_sale_date);
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION walk_in_refund_preview(p_serials jsonb, p_return_date date) RETURNS jsonb
LANGUAGE plpgsql STABLE AS $$
DECLARE
    bank_paid boolean;
    invoice_id bigint;
    sale_date date;
    sale_count integer;
    matched_count integer;
    refund_total numeric;
    refund jsonb;
BEGIN
    PERFORM guard_refund_serials(p_serials);
    SELECT bool_or(w.sales_invoice_id IS NOT NULL), min(sold.sales_invoice_id),
           count(DISTINCT sold.sales_invoice_id), count(sold.sales_invoice_id),
           sum(sold.sold_price), max(sold.invoice_date)
    INTO bank_paid, invoice_id, sale_count, matched_count, refund_total, sale_date
    FROM jsonb_array_elements_text(p_serials) AS requested(serial)
    LEFT JOIN LATERAL (
        SELECT si.sales_invoice_id, su.sold_price, s.invoice_date
        FROM purchaseunits pu JOIN soldunits su ON su.unit_id = pu.unit_id
        JOIN salesitems si ON si.sales_item_id = su.sales_item_id
        JOIN salesinvoices s ON s.sales_invoice_id = si.sales_invoice_id
        WHERE pu.serial_number = requested.serial AND su.status = 'Sold'
        ORDER BY su.sold_unit_id DESC LIMIT 1
    ) sold ON true
    LEFT JOIN walk_in_sale_settlements w ON w.sales_invoice_id = sold.sales_invoice_id;
    IF NOT COALESCE(bank_paid, false) THEN
        RETURN NULL;
    END IF;
    IF sale_count <> 1 OR matched_count <> jsonb_array_length(p_serials) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP06', MESSAGE = 'Return items from one bank-paid invoice at a time.';
    END IF;
    PERFORM guard_walk_in_refund_date(p_return_date, sale_date);
    SELECT jsonb_build_object(
        'sale_id', invoice_id,
        'total', refund_total::text,
        'cash', amounts.cash_refund::text,
        'bank', amounts.bank_refund::text,
        'payments', (SELECT jsonb_agg(jsonb_build_object(
                'method', p.method, 'remaining', p.remaining::text, 'bank_name', p.bank_name
            ) ORDER BY p.method DESC) FROM walk_in_sale_payment_balances(invoice_id) p)
    ) INTO refund FROM walk_in_refund_amounts(invoice_id, refund_total) amounts;
    RETURN refund;
END;
$$;

-- Keep the previous split-aware image compatible during rollback.
CREATE OR REPLACE FUNCTION walk_in_refund_preview(p_serials jsonb) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT walk_in_refund_preview(p_serials, CURRENT_DATE);
$$;

CREATE OR REPLACE FUNCTION post_walk_in_return_credits(p_return_id bigint, p_journal_id bigint, p_total numeric)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
    refund_total numeric;
BEGIN
    SELECT SUM(amount) INTO refund_total FROM walk_in_sale_refunds WHERE sales_return_id = p_return_id;
    IF refund_total IS NULL THEN
        RETURN false;
    END IF;
    IF refund_total IS DISTINCT FROM p_total THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP07', MESSAGE = 'Refund allocations must equal the return total.';
    END IF;
    INSERT INTO journallines (journal_id, account_id, party_id, credit)
    SELECT p_journal_id, p.account_id, p.bank_party_id, r.amount
    FROM walk_in_sale_refunds r
    JOIN walk_in_sale_payments p USING (sales_invoice_id, method)
    WHERE r.sales_return_id = p_return_id;
    RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION create_walk_in_sale_return(
    p_sale_id bigint, p_party_name text, p_serials jsonb, p_user_id integer,
    p_date date, p_description text, p_cash numeric, p_bank numeric,
    p_reference text, p_bank_sent boolean
) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    return_id bigint;
    sale_date date;
    refund_total numeric;
    cash_refund numeric;
    bank_refund numeric;
BEGIN
    PERFORM guard_refund_serials(p_serials);
    IF length(p_reference) > 120 THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP07', MESSAGE = 'The bank reference must be 120 characters or fewer.';
    END IF;

    -- Serialize refunds from the same invoice before calculating the available split.
    SELECT s.invoice_date INTO sale_date
    FROM walk_in_sale_settlements w JOIN salesinvoices s USING (sales_invoice_id)
    WHERE w.sales_invoice_id = p_sale_id FOR UPDATE OF w;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP06', MESSAGE = 'Select the original bank-paid invoice.';
    END IF;
    PERFORM guard_walk_in_refund_date(p_date, sale_date);
    return_id := sale_return_records(p_party_name, p_serials, p_user_id, p_date, false, p_sale_id);
    UPDATE salesreturns SET description = p_description WHERE sales_return_id = return_id
    RETURNING total_amount INTO refund_total;
    SELECT a.cash_refund, a.bank_refund INTO cash_refund, bank_refund
    FROM walk_in_refund_amounts(p_sale_id, refund_total) a;
    IF p_cash IS DISTINCT FROM cash_refund OR p_bank IS DISTINCT FROM bank_refund THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP11', MESSAGE = 'Review the current refund breakdown before saving.';
    END IF;
    IF bank_refund > 0 AND p_bank_sent IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP07', MESSAGE = 'Confirm the bank refund has been sent before saving.';
    END IF;
    IF cash_refund > 0 THEN
        INSERT INTO walk_in_sale_refunds (sales_return_id, sales_invoice_id, method, amount)
        VALUES (return_id, p_sale_id, 'cash', cash_refund);
    END IF;
    IF bank_refund > 0 THEN
        INSERT INTO walk_in_sale_refunds (sales_return_id, sales_invoice_id, method, amount, bank_reference)
        VALUES (return_id, p_sale_id, 'bank', bank_refund, p_reference);
    END IF;
    PERFORM rebuild_sales_return_journal(return_id);
    RETURN return_id;
END;
$$;

CREATE OR REPLACE FUNCTION protect_walk_in_return() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    return_id bigint := CASE WHEN TG_OP = 'INSERT' THEN NEW.sales_return_id ELSE OLD.sales_return_id END;
BEGIN
    IF EXISTS (SELECT 1 FROM walk_in_sale_refunds WHERE sales_return_id = return_id) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP08', MESSAGE = 'A posted bank refund cannot be edited or deleted.';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS protect_walk_in_sales_return ON salesreturns;
CREATE TRIGGER protect_walk_in_sales_return
    BEFORE DELETE OR UPDATE OF customer_id, return_date, total_amount ON salesreturns
    FOR EACH ROW EXECUTE FUNCTION protect_walk_in_return();

DROP TRIGGER IF EXISTS protect_walk_in_sales_return_items ON salesreturnitems;
-- Not the cost: a corrected purchase bill books a returned piece at its new cost,
-- and neither the refund nor its journal line is touched by that.
CREATE TRIGGER protect_walk_in_sales_return_items
    BEFORE INSERT OR UPDATE OF sales_return_id, item_id, serial_number, sold_price OR DELETE ON salesreturnitems
    FOR EACH ROW EXECUTE FUNCTION protect_walk_in_return();

-- These deferred checks survive a rollback image replacing the journal builders.
-- A legacy builder or refund path must fail before it can commit a cash-only posting.
CREATE OR REPLACE FUNCTION verify_walk_in_journal() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    allocation record;
    posted_amount numeric;
    final_journal_id bigint;
BEGIN
    IF TG_TABLE_NAME = 'salesinvoices' THEN
        SELECT journal_id INTO final_journal_id FROM salesinvoices WHERE sales_invoice_id = NEW.sales_invoice_id;
        FOR allocation IN
            SELECT p.account_id, p.bank_party_id, p.amount
            FROM walk_in_sale_payments p WHERE p.sales_invoice_id = NEW.sales_invoice_id
        LOOP
            SELECT SUM(debit - credit) INTO posted_amount FROM journallines
            WHERE journal_id = final_journal_id AND account_id = allocation.account_id
              AND party_id IS NOT DISTINCT FROM allocation.bank_party_id;
            IF posted_amount IS DISTINCT FROM allocation.amount THEN
                RAISE EXCEPTION USING ERRCODE = 'WIP10', MESSAGE = 'The sales journal does not match the recorded payment.';
            END IF;
        END LOOP;
    ELSE
        SELECT journal_id INTO final_journal_id FROM salesreturns WHERE sales_return_id = NEW.sales_return_id;
        FOR allocation IN
            SELECT p.account_id, p.bank_party_id, r.amount
            FROM walk_in_sale_refunds r JOIN walk_in_sale_payments p USING (sales_invoice_id, method)
            WHERE r.sales_return_id = NEW.sales_return_id
        LOOP
            SELECT SUM(credit - debit) INTO posted_amount FROM journallines
            WHERE journal_id = final_journal_id AND account_id = allocation.account_id
              AND party_id IS NOT DISTINCT FROM allocation.bank_party_id;
            IF posted_amount IS DISTINCT FROM allocation.amount THEN
                RAISE EXCEPTION USING ERRCODE = 'WIP10', MESSAGE = 'The return journal does not match the recorded refund.';
            END IF;
        END LOOP;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS verify_walk_in_sale_journal ON salesinvoices;
CREATE CONSTRAINT TRIGGER verify_walk_in_sale_journal
    AFTER UPDATE OF journal_id ON salesinvoices DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION verify_walk_in_journal();

DROP TRIGGER IF EXISTS verify_walk_in_return_journal ON salesreturns;
CREATE CONSTRAINT TRIGGER verify_walk_in_return_journal
    AFTER UPDATE OF journal_id ON salesreturns DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION verify_walk_in_journal();

CREATE OR REPLACE FUNCTION verify_walk_in_serial_refund() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    split_sale bigint;
BEGIN
    SELECT s.sales_invoice_id INTO split_sale
    FROM salesitems si JOIN walk_in_sale_settlements s USING (sales_invoice_id)
    WHERE si.sales_item_id = NEW.sales_item_id;
    IF FOUND AND NOT EXISTS (
        SELECT 1 FROM walk_in_sale_refunds r
        JOIN salesreturnitems ri USING (sales_return_id)
        JOIN purchaseunits u ON u.serial_number = ri.serial_number
        WHERE r.sales_invoice_id = split_sale AND u.unit_id = NEW.unit_id
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'WIP06', MESSAGE = 'Record the cash and bank refund amounts for this sale.';
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS verify_walk_in_serial_return ON soldunits;
CREATE CONSTRAINT TRIGGER verify_walk_in_serial_return
    AFTER UPDATE OF status ON soldunits DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW WHEN (OLD.status = 'Sold' AND NEW.status = 'Returned')
    EXECUTE FUNCTION verify_walk_in_serial_refund();

-- For cash from a split sale or refund, report the invoice customer.
-- Bank attribution comes from the separate settlement line.
CREATE OR REPLACE FUNCTION get_cash_ledger_with_party(p_start_date date DEFAULT NULL::date, p_end_date date DEFAULT NULL::date) RETURNS TABLE(entry_date date, journal_id bigint, party_name character varying, description text, debit numeric, credit numeric, balance numeric, created_by text)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_cash_account_id BIGINT;
    v_opening_balance NUMERIC(14,4) := 0;
BEGIN
    SELECT account_id INTO v_cash_account_id
    FROM ChartOfAccounts WHERE account_name = 'Cash' LIMIT 1;

    IF v_cash_account_id IS NULL THEN
        RAISE EXCEPTION 'Cash account not found in Chart of Accounts';
    END IF;

    p_start_date := COALESCE(p_start_date, '1900-01-01'::DATE);
    p_end_date   := COALESCE(p_end_date, CURRENT_DATE);

    -- Opening balance
    SELECT COALESCE(SUM(jl.debit), 0) - COALESCE(SUM(jl.credit), 0)
    INTO v_opening_balance
    FROM JournalLines jl
    JOIN JournalEntries je ON jl.journal_id = je.journal_id
    WHERE jl.account_id = v_cash_account_id
      AND je.entry_date < p_start_date;

    -- Opening balance row (no author)
    IF v_opening_balance <> 0 THEN
        RETURN QUERY
        SELECT
            p_start_date                                                AS entry_date,
            NULL::BIGINT                                                AS journal_id,
            NULL::VARCHAR(150)                                          AS party_name,
            'Opening Balance'::TEXT                                     AS description,
            CASE WHEN v_opening_balance > 0 THEN v_opening_balance ELSE 0 END AS debit,
            CASE WHEN v_opening_balance < 0 THEN ABS(v_opening_balance) ELSE 0 END AS credit,
            v_opening_balance                                           AS balance,
            NULL::TEXT                                                  AS created_by;
    END IF;

    -- Main cash transactions with running balance and author
    RETURN QUERY
    WITH cash_transactions AS (
        SELECT
            je.entry_date,
            je.journal_id,
            COALESCE(
                (SELECT customer.party_name
                 FROM salesinvoices sale
                 JOIN walk_in_sale_payments payment USING (sales_invoice_id)
                 JOIN parties customer ON customer.party_id = sale.customer_id
                 WHERE sale.journal_id = je.journal_id AND payment.method = 'cash'
                 LIMIT 1),
                (SELECT customer.party_name
                 FROM salesreturns sale_return
                 JOIN walk_in_sale_refunds refund USING (sales_return_id)
                 JOIN parties customer ON customer.party_id = sale_return.customer_id
                 WHERE sale_return.journal_id = je.journal_id AND refund.method = 'cash'
                 LIMIT 1),
                (SELECT p.party_name
                 FROM JournalLines jl2
                 LEFT JOIN Parties p ON jl2.party_id = p.party_id
                 WHERE jl2.journal_id = je.journal_id
                   AND jl2.account_id != v_cash_account_id
                   AND jl2.party_id IS NOT NULL
                 LIMIT 1)
            )                                                           AS party_name,
            je.description,
            COALESCE(jl.debit, 0)                                       AS debit,
            COALESCE(jl.credit, 0)                                      AS credit,
            COALESCE(jl.debit, 0) - COALESCE(jl.credit, 0)              AS net_amount
        FROM JournalLines jl
        JOIN JournalEntries je ON jl.journal_id = je.journal_id
        WHERE jl.account_id = v_cash_account_id
          AND je.entry_date >= p_start_date
          AND je.entry_date <= p_end_date
        ORDER BY je.entry_date, je.journal_id
    ),
    -- Resolve author username from whichever document owns this journal
    journal_author AS (
        SELECT py.journal_id, u.username::TEXT
        FROM payments py LEFT JOIN auth_user u ON u.id = py.created_by
        WHERE py.journal_id IS NOT NULL
        UNION ALL
        SELECT r.journal_id, u.username::TEXT
        FROM receipts r LEFT JOIN auth_user u ON u.id = r.created_by
        WHERE r.journal_id IS NOT NULL
        UNION ALL
        SELECT si.journal_id, u.username::TEXT
        FROM salesinvoices si LEFT JOIN auth_user u ON u.id = si.created_by
        WHERE si.journal_id IS NOT NULL
        UNION ALL
        SELECT pi.journal_id, u.username::TEXT
        FROM purchaseinvoices pi LEFT JOIN auth_user u ON u.id = pi.created_by
        WHERE pi.journal_id IS NOT NULL
        UNION ALL
        SELECT sr.journal_id, u.username::TEXT
        FROM salesreturns sr LEFT JOIN auth_user u ON u.id = sr.created_by
        WHERE sr.journal_id IS NOT NULL
        UNION ALL
        SELECT pr.journal_id, u.username::TEXT
        FROM purchasereturns pr LEFT JOIN auth_user u ON u.id = pr.created_by
        WHERE pr.journal_id IS NOT NULL
    )
    SELECT
        ct.entry_date,
        ct.journal_id,
        ct.party_name,
        ct.description,
        ct.debit,
        ct.credit,
        v_opening_balance + SUM(ct.net_amount) OVER (
            ORDER BY ct.entry_date, ct.journal_id
        )                                                               AS balance,
        COALESCE(ja.username::TEXT, 'N/A')                              AS created_by
    FROM cash_transactions ct
    LEFT JOIN journal_author ja ON ja.journal_id = ct.journal_id;

END;
$$;
