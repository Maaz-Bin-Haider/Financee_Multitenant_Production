-- ============================================================================
-- INVOICES & BILLS: THE SALES INVOICES AND PURCHASE BILLS TABS
-- Idempotent tenant patch, applied to every company at start.
--
-- Readers only: a list of a company's sales invoices or purchase bills, and one
-- of them in full. Nothing here saves or posts, no table or trigger is added,
-- and nothing that exists is altered, replaced or dropped. Every name begins
-- with invoice_list. An opening stock load is not a purchase bill.
--
-- A company that enters items by quantity never sees the serial numbers made for
-- its pieces: such a line answers with its quantity and without serials.
-- ============================================================================

-- Whether the pieces of an item have serial numbers the company never sees.
CREATE OR REPLACE FUNCTION invoice_list_serials_hidden(p_item_id bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT auto_serial_enabled() OR (auto_serial_items_enabled() AND auto_serial_items_by_quantity(p_item_id));
$$;

-- The documents of one kind, 'sale' or 'purchase', each with what it holds and
-- what of it came back. Returned is counted from the pieces, as the reports do.
-- p_settled adds how it was settled: only for a company that uses Invoice
-- Allocations, as nobody else's receipts and payments name an invoice. An
-- invoice from before the option that nobody checked is 'unverified' and has
-- no amounts; one to the cash party, or paid as it was sold, is 'cash'.
-- p_linked adds the expenses attached to the pieces of a purchase bill.
CREATE OR REPLACE FUNCTION invoice_list_rows(
    p_kind text, p_from date, p_to date, p_query text, p_id bigint, p_settled boolean, p_linked boolean
) RETURNS TABLE (id bigint, posted_on date, party_id bigint, party_name text, description text, created_by integer,
                 items bigint, pieces bigint, total numeric, returned_pieces bigint, returned numeric, net numeric,
                 paid numeric, due numeric, status text, expenses numeric)
LANGUAGE sql STABLE AS $$
    WITH asked AS (
        SELECT NULLIF(btrim(COALESCE(p_query, '')), '') AS query
    ), found AS MATERIALIZED (
        SELECT d.id, d.posted_on, d.party_id, d.total, d.description, d.created_by,
               p.party_name::text AS party_name, COALESCE(p.is_cash, false) AS is_cash
        FROM (SELECT s.sales_invoice_id AS id, s.invoice_date AS posted_on, s.customer_id AS party_id,
                     s.total_amount AS total, s.description::text AS description, s.created_by
              FROM salesinvoices s WHERE p_kind = 'sale'
              UNION ALL
              SELECT b.purchase_invoice_id, b.invoice_date, b.vendor_id, b.total_amount, b.description::text, b.created_by
              FROM purchaseinvoices b WHERE p_kind = 'purchase' AND NOT COALESCE(b.is_opening, false)) d
        LEFT JOIN parties p ON p.party_id = d.party_id
        CROSS JOIN asked a
        WHERE (p_id IS NULL OR d.id = p_id)
          AND (p_from IS NULL OR d.posted_on >= p_from) AND (p_to IS NULL OR d.posted_on <= p_to)
          AND (a.query IS NULL OR strpos(lower(p.party_name), lower(a.query)) > 0 OR d.id::text = ltrim(a.query, '# '))
    ), held AS (
        SELECT l.id, count(DISTINCT l.item_id) AS items, sum(l.quantity) AS pieces
        FROM (SELECT i.sales_invoice_id AS id, i.item_id, i.quantity
              FROM salesitems i JOIN found f ON p_kind = 'sale' AND f.id = i.sales_invoice_id
              UNION ALL
              SELECT i.purchase_invoice_id, i.item_id, i.quantity
              FROM purchaseitems i JOIN found f ON p_kind = 'purchase' AND f.id = i.purchase_invoice_id) l
        GROUP BY l.id
    ), back AS (
        SELECT r.id, count(*) AS pieces, sum(r.amount) AS amount
        FROM (SELECT i.sales_invoice_id AS id, su.sold_price AS amount
              FROM soldunits su
              JOIN salesitems i ON i.sales_item_id = su.sales_item_id
              JOIN found f ON p_kind = 'sale' AND f.id = i.sales_invoice_id
              WHERE su.status = 'Returned'
              UNION ALL
              SELECT i.purchase_invoice_id, r.unit_price
              FROM purchasereturnitems r
              JOIN purchaseunits u ON u.serial_number = r.serial_number
              JOIN purchaseitems i ON i.purchase_item_id = u.purchase_item_id
              JOIN found f ON p_kind = 'purchase' AND f.id = i.purchase_invoice_id) r
        GROUP BY r.id
    ), settled AS (
        SELECT d.id, d.verified, d.net_amount, d.returned_amount,
               COALESCE((SELECT sum(a.amount) FROM invoice_allocations a
                         WHERE a.document_kind = d.kind AND a.document_id = d.id), 0) AS applied
        FROM invoice_allocation_documents d
        WHERE p_settled AND d.kind = p_kind AND d.id IN (SELECT f.id FROM found f)
    ), linked AS (
        SELECT i.purchase_invoice_id AS id, sum(s.amount) AS amount
        FROM landed_cost_shares(p_id) s
        JOIN purchaseunits u ON u.unit_id = s.unit_id
        JOIN purchaseitems i ON i.purchase_item_id = u.purchase_item_id
        WHERE p_linked AND p_kind = 'purchase'
        GROUP BY i.purchase_invoice_id
    ), whole AS (
        SELECT f.*, COALESCE(h.items, 0) AS items, COALESCE(h.pieces, 0) AS pieces,
               COALESCE(b.pieces, 0) AS returned_pieces, COALESCE(b.amount, 0) AS returned,
               f.total - COALESCE(b.amount, 0) AS net, s.id IS NOT NULL AS open_account, s.verified, s.applied,
               s.net_amount, s.returned_amount,
               p_settled AND s.id IS NULL AND (f.is_cash OR (p_kind = 'sale' AND EXISTS (
                   SELECT 1 FROM walk_in_sale_settlements w WHERE w.sales_invoice_id = f.id))) AS cash,
               CASE WHEN p_linked AND p_kind = 'purchase' THEN COALESCE(k.amount, 0) END AS expenses
        FROM found f
        LEFT JOIN held h ON h.id = f.id
        LEFT JOIN back b ON b.id = f.id
        LEFT JOIN settled s ON s.id = f.id
        LEFT JOIN linked k ON k.id = f.id
    )
    SELECT w.id, w.posted_on, w.party_id, w.party_name, w.description, w.created_by,
           w.items, w.pieces::bigint, w.total, w.returned_pieces, w.returned, w.net,
           CASE WHEN w.cash THEN w.net WHEN w.verified THEN w.applied END,
           CASE WHEN w.cash THEN 0 WHEN w.verified THEN GREATEST(w.net_amount - w.applied, 0) END,
           -- The words of the Allocations tab.
           CASE WHEN w.cash THEN CASE WHEN w.net = 0 AND w.returned > 0 THEN 'returned' ELSE 'cash' END
                WHEN NOT w.open_account THEN NULL
                WHEN NOT w.verified THEN 'unverified'
                WHEN w.net_amount = 0 AND w.returned_amount > 0 THEN 'returned'
                WHEN w.applied >= w.net_amount THEN 'settled'
                WHEN w.applied > 0 THEN 'partial' ELSE 'open' END,
           w.expenses
    FROM whole w;
$$;

-- The list of a tab, newest first, with the totals of everything it matched.
-- No more than p_limit rows are sent; 'count' says how many there are.
CREATE OR REPLACE FUNCTION invoice_list_json(
    p_kind text, p_from date, p_to date, p_query text, p_settled boolean, p_linked boolean, p_limit integer
) RETURNS jsonb LANGUAGE sql STABLE AS $$
    WITH rows AS MATERIALIZED (
        SELECT * FROM invoice_list_rows(p_kind, p_from, p_to, p_query, NULL, p_settled, p_linked)
    )
    SELECT jsonb_build_object(
        'rows', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                       'id', r.id, 'date', r.posted_on, 'party', r.party_name, 'items', r.items, 'pieces', r.pieces,
                       'total', r.total, 'returned', r.returned, 'net', r.net, 'paid', r.paid, 'due', r.due,
                       'status', r.status, 'expenses', r.expenses, 'final_cost', r.total + r.expenses)
                   ORDER BY r.posted_on DESC, r.id DESC)
            FROM (SELECT * FROM rows ORDER BY posted_on DESC, id DESC LIMIT p_limit) r), '[]'::jsonb),
        'count', count(*),
        'totals', jsonb_build_object(
            'pieces', COALESCE(sum(w.pieces), 0), 'total', COALESCE(sum(w.total), 0),
            'returned', COALESCE(sum(w.returned), 0), 'net', COALESCE(sum(w.net), 0),
            'paid', COALESCE(sum(w.paid), 0), 'due', COALESCE(sum(w.due), 0),
            'expenses', COALESCE(sum(w.expenses), 0), 'final_cost', COALESCE(sum(w.total + w.expenses), 0)))
    FROM rows w;
$$;

-- The returns that brought back pieces of one document, each with its lines. A
-- piece sold twice came back from the last sale it was returned on, and on an
-- earlier return from the sale as many returns back (as set_return_date reads it).
CREATE OR REPLACE FUNCTION invoice_list_returns_json(p_kind text, p_id bigint) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    WITH pieces AS (
        SELECT r.sales_return_id AS id, d.return_date, r.return_item_id, r.item_id, r.serial_number, su.sold_price AS amount
        FROM salesitems i
        JOIN soldunits su ON su.sales_item_id = i.sales_item_id AND su.status = 'Returned'
        JOIN purchaseunits u ON u.unit_id = su.unit_id
        JOIN LATERAL (SELECT ri.* FROM salesreturnitems ri
                      WHERE ri.serial_number = u.serial_number
                      ORDER BY ri.return_item_id DESC
                      OFFSET (SELECT count(*) FROM soldunits o
                              WHERE o.unit_id = su.unit_id AND o.status = 'Returned' AND o.sold_unit_id > su.sold_unit_id)
                      LIMIT 1) r ON true
        JOIN salesreturns d ON d.sales_return_id = r.sales_return_id
        WHERE p_kind = 'sale' AND i.sales_invoice_id = p_id
        UNION ALL
        SELECT r.purchase_return_id, d.return_date, r.return_item_id, r.item_id, r.serial_number, r.unit_price
        FROM purchaseitems i
        JOIN purchaseunits u ON u.purchase_item_id = i.purchase_item_id
        JOIN purchasereturnitems r ON r.serial_number = u.serial_number
        JOIN purchasereturns d ON d.purchase_return_id = r.purchase_return_id
        WHERE p_kind = 'purchase' AND i.purchase_invoice_id = p_id
    ), lines AS (
        SELECT p.id, p.return_date, p.item_id, count(*) AS qty, sum(p.amount) AS amount, min(p.return_item_id) AS first,
               CASE WHEN invoice_list_serials_hidden(p.item_id) THEN '[]'::jsonb
                    ELSE jsonb_agg(p.serial_number ORDER BY p.return_item_id) END AS serials
        FROM pieces p GROUP BY p.id, p.return_date, p.item_id
    )
    SELECT COALESCE(jsonb_agg(jsonb_build_object('id', g.id, 'date', g.return_date, 'pieces', g.qty, 'amount', g.amount,
                                                 'lines', g.lines) ORDER BY g.return_date, g.id), '[]'::jsonb)
    FROM (SELECT l.id, l.return_date, sum(l.qty) AS qty, sum(l.amount) AS amount,
                 jsonb_agg(jsonb_build_object('item_name', it.item_name, 'qty', l.qty, 'amount', l.amount,
                                              'serials', l.serials) ORDER BY l.first) AS lines
          FROM lines l JOIN items it ON it.item_id = l.item_id
          GROUP BY l.id, l.return_date) g;
$$;

-- One sales invoice or purchase bill in full, or null when there is none:
-- its lines with the serials of their pieces, its returns, what was applied to
-- it (p_settled), how a walk-in sale was paid, and for a sale the cost and
-- profit of the pieces still sold (p_profit), the Sale-wise Profit report's own
-- figures. A bill's linked expenses have a reader of their own.
CREATE OR REPLACE FUNCTION invoice_list_document_json(
    p_kind text, p_id bigint, p_settled boolean, p_linked boolean, p_profit boolean
) RETURNS jsonb LANGUAGE sql STABLE AS $$
    WITH pieces AS (
        SELECT i.sales_item_id AS line, i.item_id, i.quantity, i.unit_price, su.sold_unit_id AS place, u.serial_number,
               NULL::text AS comment, su.status = 'Returned' AS returned,
               CASE WHEN su.status = 'Sold' THEN su.sold_price END AS sold_for,
               CASE WHEN su.status = 'Sold' THEN COALESCE(bought.unit_price, 0) END AS cost
        FROM salesitems i
        LEFT JOIN soldunits su ON su.sales_item_id = i.sales_item_id
        LEFT JOIN purchaseunits u ON u.unit_id = su.unit_id
        LEFT JOIN purchaseitems bought ON bought.purchase_item_id = u.purchase_item_id
        WHERE p_kind = 'sale' AND i.sales_invoice_id = p_id
        UNION ALL
        SELECT i.purchase_item_id, i.item_id, i.quantity, i.unit_price, u.unit_id, u.serial_number,
               NULLIF(NULLIF(btrim(u.serial_comment), ''), 'All Ok'),
               EXISTS (SELECT 1 FROM purchasereturnitems r WHERE r.serial_number = u.serial_number), NULL, NULL
        FROM purchaseitems i
        LEFT JOIN purchaseunits u ON u.purchase_item_id = i.purchase_item_id
        WHERE p_kind = 'purchase' AND i.purchase_invoice_id = p_id
    ), lines AS (
        SELECT p.line, p.item_id, p.quantity, p.unit_price, count(*) FILTER (WHERE p.returned) AS returned,
               COALESCE(sum(p.sold_for), 0) AS sold_for, COALESCE(sum(p.cost), 0) AS cost,
               CASE WHEN invoice_list_serials_hidden(p.item_id) THEN '[]'::jsonb
                    ELSE COALESCE(jsonb_agg(jsonb_build_object('serial', p.serial_number, 'comment', p.comment,
                                                               'returned', p.returned) ORDER BY p.place)
                                  FILTER (WHERE p.serial_number IS NOT NULL), '[]'::jsonb) END AS serials
        FROM pieces p GROUP BY p.line, p.item_id, p.quantity, p.unit_price
    )
    SELECT jsonb_build_object(
        'id', d.id, 'date', d.posted_on, 'party', d.party_name, 'description', d.description,
        'created_by', COALESCE((SELECT a.username FROM public.auth_user a WHERE a.id = d.created_by), ''),
        'items', d.items, 'pieces', d.pieces, 'total', d.total, 'returned', d.returned, 'net', d.net,
        'paid', d.paid, 'due', d.due, 'status', d.status, 'expenses', d.expenses, 'final_cost', d.total + d.expenses,
        'lines', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                       'item_name', it.item_name, 'qty', l.quantity, 'unit_price', l.unit_price,
                       'amount', l.quantity * l.unit_price, 'returned', l.returned, 'serials', l.serials,
                       'note', CASE WHEN p_kind = 'sale' THEN auto_serial_line_notes(l.line) END)
                       || CASE WHEN p_profit AND p_kind = 'sale'
                               THEN jsonb_build_object('cost', l.cost, 'profit', l.sold_for - l.cost)
                               ELSE '{}'::jsonb END ORDER BY l.line)
            FROM lines l JOIN items it ON it.item_id = l.item_id), '[]'::jsonb),
        'returns', invoice_list_returns_json(p_kind, d.id),
        'payments', CASE WHEN p_settled THEN COALESCE((
            SELECT jsonb_agg(jsonb_build_object('kind', a.voucher_kind, 'id', a.voucher_id, 'amount', a.amount,
                                                'date', v.posted_on, 'reference', v.reference_no) ORDER BY v.posted_on, a.id)
            FROM invoice_allocations a
            LEFT JOIN invoice_allocation_vouchers v
                   ON v.kind = a.voucher_kind AND v.id = a.voucher_id AND v.document_kind = a.document_kind
            WHERE a.document_kind = p_kind AND a.document_id = d.id), '[]'::jsonb) END,
        'walk_in', COALESCE((
            SELECT jsonb_agg(jsonb_build_object('method', w.method, 'bank_name', bank.party_name,
                                                'reference', w.bank_reference, 'amount', w.amount) ORDER BY w.method DESC)
            FROM walk_in_sale_payments w LEFT JOIN parties bank ON bank.party_id = w.bank_party_id
            WHERE p_kind = 'sale' AND w.sales_invoice_id = d.id), '[]'::jsonb))
        || CASE WHEN p_profit AND p_kind = 'sale' THEN (
               SELECT jsonb_build_object('cost', COALESCE(sum(l.cost), 0),
                                         'profit', COALESCE(sum(l.sold_for - l.cost), 0)) FROM lines l)
           ELSE '{}'::jsonb END
    FROM invoice_list_rows(p_kind, NULL, NULL, NULL, p_id, p_settled, p_linked) d;
$$;
