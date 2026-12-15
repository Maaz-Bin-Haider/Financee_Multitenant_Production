#!/usr/bin/env python3
"""Several amounts for one party saved together: the rules, in every company's database.

Each amount is its own ordinary receipt, payment or contra entry, so the books are compared with
the same amounts entered one at a time. The screens are in test_entry_groups_http.py.

Leaves cleanly (exit 0) on a build without the patch: the Phase 3B rehearsal runs the current
tests/ inside an older image.
"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from _harness import DSN, standalone

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tenancy/sql/add_entry_groups.sql"
GROUP = "entry groups"
D = Decimal
TABLES = {"receipt": ("receipts", "receipt_id", "party_id", "receipt_date"),
          "payment": ("payments", "payment_id", "party_id", "payment_date"),
          "contra": ("contra_entries", "contra_id", "from_party_id", "contra_date")}


def run(t):
    g = GROUP

    def data(kind, party, lines, to_party=None, date="2025-07-03", user=None):
        names = {"from_party_name": party, "to_party_name": to_party} if kind == "contra" else {"party_name": party}
        return json.dumps({**names, "entry_date": date, "created_by_id": user or t.user_id, "lines": lines})

    def create(kind, *args, **kwargs):
        return t.call_json("SELECT create_entry_group(%s, %s::jsonb)", [kind, data(kind, *args, **kwargs)])["created"]

    def group(kind, entry):
        return t.call_json("SELECT entry_group_json(%s, %s)", [kind, entry])

    def update(kind, entry, version, *args, **kwargs):
        return t.call_json("SELECT update_entry_group(%s, %s, %s, %s::jsonb)",
                           [kind, entry, version, data(kind, *args, **kwargs)])

    def rows(kind, entries):
        table, key, party, date = TABLES[kind]
        return t.q(f"SELECT {key}, {party}, amount, COALESCE(description, ''), {date}::text, created_by "
                   f"FROM {table} WHERE {key} = ANY(%s) ORDER BY {key}", [entries])

    def journals(kind, entries):
        """What each entry posted, without the numbers that differ between any two entries."""
        table, key, _, _ = TABLES[kind]
        return t.q(f"SELECT e.amount, j.entry_date::text, j.description, l.account_id, l.party_id, l.debit, l.credit "
                   f"FROM {table} e JOIN journalentries j USING (journal_id) JOIN journallines l USING (journal_id) "
                   f"WHERE e.{key} = ANY(%s) ORDER BY e.{key}, l.line_id", [entries])

    def books():
        return t.q("SELECT (SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines), (SELECT COALESCE(sum(credit), 0) FROM journallines), "
                   "(SELECT count(*) FROM receipts), (SELECT count(*) FROM payments), (SELECT count(*) FROM contra_entries)")

    def refused(name, sql, params, contains):
        before = books()
        t.err(g, name, sql, params, contains=contains)
        t.check(g, f"{name}: nothing is written", books() == before)

    def line(entry, amount=None, note=None):
        return {"entry_id": entry["entry_id"], "amount": amount or entry["amount"],
                "note": entry["note"] if note is None else note}

    other_user = t.one("SELECT id FROM public.auth_user WHERE id <> %s ORDER BY id LIMIT 1", [t.user_id]) or t.user_id
    first = [{"amount": "20000", "note": "Rent"}, {"amount": "5000.5", "note": ""}, {"amount": "10000", "note": "Advance"}]

    for kind in TABLES:
        wrong, right, target = (t.add_party("Both") for _ in range(3))
        to_party = target if kind == "contra" else None
        single = {"receipt": t.receipt, "payment": t.payment}.get(kind)

        def one_by_one(amounts):
            made = [t.contra(wrong, target, a["amount"], desc=a["note"]) if kind == "contra"
                    else single(wrong, a["amount"], desc=a["note"]) for a in amounts]
            return [m[TABLES[kind][1]] for m in made]

        # ── Saving ───────────────────────────────────────────────────────────
        singles = one_by_one(first)
        entries = create(kind, wrong, first, to_party)
        t.check(g, f"{kind}: every amount becomes an entry of its own",
                len(entries) == 3 and entries == sorted(entries) and len(set(entries)) == 3, entries)
        t.check(g, f"{kind}: the books are those of the same amounts entered one at a time",
                journals(kind, entries) == journals(kind, singles), journals(kind, entries))
        t.check(g, f"{kind}: each entry keeps its own reference number", t.one(
            f"SELECT count(DISTINCT reference_no) FROM {TABLES[kind][0]} WHERE {TABLES[kind][1]} = ANY(%s)", [entries]) == 3)
        t.assert_tb(g, f"saving several {kind} amounts")
        seen = group(kind, entries[1])
        t.check(g, f"{kind}: opening any of them finds the others",
                seen == group(kind, entries[0]) and [e["entry_id"] for e in seen["entries"]] == entries
                and seen["count"] == 3 and seen["total"] == "35000.5" and seen["party_name"] == wrong
                and seen["to_party_name"] == to_party, seen)
        t.check(g, f"{kind}: an entry saved alone has no group", group(kind, singles[0]) is None)

        # ── The wrong party, corrected once ──────────────────────────────────
        before = {name: t.party_balance(name) for name in (wrong, right)}
        moved = update(kind, entries[2], seen["version"], right, [line(e) for e in seen["entries"]], to_party, user=other_user)
        sign = D(1) if kind == "payment" else D(-1)
        t.check(g, f"{kind}: one correction moves every entry to the right party",
                moved == {"created": [], "updated": entries, "deleted": []}
                and {r[1] for r in rows(kind, entries)} == {t.party_id(right)}, moved)
        t.check(g, f"{kind}: entry numbers, amounts and notes stay as they were",
                [(r[0], r[2], r[3]) for r in rows(kind, entries)]
                == [(e, D(a["amount"]), a["note"]) for e, a in zip(entries, first)])
        t.check(g, f"{kind}: both parties' balances follow",
                D(str(t.party_balance(wrong))) == D(str(before[wrong])) - sign * D("35000.5")
                and D(str(t.party_balance(right))) == D(str(before[right])) + sign * D("35000.5"),
                (before, t.party_balance(wrong), t.party_balance(right)))
        t.assert_tb(g, f"correcting a {kind} group's party")

        # ── Amounts, notes, a missing one, an extra one and the date ─────────
        seen = group(kind, entries[0])
        kept, changed, dropped = seen["entries"]
        result = update(kind, entries[0], seen["version"], right,
                        [line(kept), line(changed, "6000", "Power"), {"amount": "750", "note": "Forgotten"}], to_party)
        added = result["created"]
        t.check(g, f"{kind}: one save changes one entry, adds one and deletes one",
                result == {"created": added, "updated": [changed["entry_id"]], "deleted": [dropped["entry_id"]]}
                and len(added) == 1 and not rows(kind, [dropped["entry_id"]]), result)
        t.check(g, f"{kind}: an entry that did not change keeps who saved it last",
                [r[5] for r in rows(kind, [kept["entry_id"], changed["entry_id"]])] == [other_user, t.user_id])
        now = [kept["entry_id"], changed["entry_id"], added[0]]
        seen = group(kind, added[0])
        t.check(g, f"{kind}: the added entry belongs to the group",
                [e["entry_id"] for e in seen["entries"]] == now and seen["total"] == "26750", seen)
        update(kind, now[0], seen["version"], right, [line(e, note="" if e["note"] == "Rent" else None)
                                                      for e in seen["entries"]], to_party, date="2025-07-05")
        t.check(g, f"{kind}: the date goes to every entry and a note can be cleared",
                {r[4] for r in rows(kind, now)} == {"2025-07-05"} and [r[3] for r in rows(kind, now)] == ["", "Power", "Forgotten"]
                and [j[2] for j in journals(kind, now)][::2] == ["", "Power", "Forgotten"], rows(kind, now))
        t.assert_tb(g, f"correcting a {kind} group's amounts")

        # ── One corrected alone stands alone ─────────────────────────────────
        alone = now[1]
        names = {"from_party_name": wrong, "to_party_name": target} if kind == "contra" else {"party_name": wrong}
        t.exec(f"SELECT update_{kind}(%s, %s::jsonb)", [alone, json.dumps(names)])
        seen = group(kind, now[0])
        t.check(g, f"{kind}: an entry moved to another party alone leaves the group",
                group(kind, alone) is None and [e["entry_id"] for e in seen["entries"]] == [now[0], now[2]], seen)
        update(kind, now[0], seen["version"], wrong, [line(e) for e in seen["entries"]], to_party, date="2025-07-05")
        t.check(g, f"{kind}: and is not pulled back when the rest follow to the same party",
                group(kind, alone) is None and group(kind, now[0])["count"] == 2)

        # ── Refusals ─────────────────────────────────────────────────────────
        seen = group(kind, now[0])
        pair = [line(e) for e in seen["entries"]]
        UPDATE = "SELECT update_entry_group(%s, %s, %s, %s::jsonb)"
        CREATE = "SELECT create_entry_group(%s, %s::jsonb)"
        refused(f"{kind}: a correction from an old screen", UPDATE,
                [kind, now[0], "0" * 32, data(kind, right, pair, to_party)], "changed after you opened them")
        refused(f"{kind}: a correction naming an entry outside the group", UPDATE,
                [kind, now[0], seen["version"], data(kind, right, pair + [{"entry_id": alone, "amount": "1", "note": ""}],
                                                     to_party)], "changed after you opened them")
        refused(f"{kind}: a correction naming an entry twice", UPDATE,
                [kind, now[0], seen["version"], data(kind, right, pair + pair[:1], to_party)], "changed after you opened them")
        refused(f"{kind}: a correction of an entry saved alone", UPDATE,
                [kind, singles[0], seen["version"], data(kind, right, pair, to_party)], "no longer saved together")
        refused(f"{kind}: a correction that leaves nothing", UPDATE,
                [kind, now[0], seen["version"], data(kind, right, [], to_party)], "at least one amount")
        for bad in ("0", "-5", "", "abc", "NaN", "1e3", "0.00001", "10000000000"):
            refused(f"{kind}: an amount of {bad or 'nothing'} among good ones", CREATE,
                    [kind, data(kind, right, [first[0], {"amount": bad, "note": ""}], to_party)], "greater than zero")
        refused(f"{kind}: a party that does not exist", CREATE,
                [kind, data(kind, f"NOBODY {t.tag}", first, to_party)], "Choose a party")
        refused(f"{kind}: no date", CREATE, [kind, data(kind, right, first, to_party, date="")], "Enter the date")
        refused(f"{kind}: more than 20 amounts", CREATE, [kind, data(kind, right, [first[0]] * 21, to_party)], "20 amounts at most")
        t.check(g, f"{kind}: 20 amounts are saved", len(create(kind, right, [{"amount": "1", "note": ""}] * 20, to_party)) == 20)

        # ── Deleting them all ────────────────────────────────────────────────
        refused(f"{kind}: deleting from an old screen", "SELECT delete_entry_group(%s, %s, %s)",
                [kind, now[0], "0" * 32], "changed after you opened them")
        balance = t.party_balance(wrong)
        gone = t.call_json("SELECT delete_entry_group(%s, %s, %s)", [kind, now[2], seen["version"]])["deleted"]
        t.check(g, f"{kind}: deleting the group deletes every entry of it and no other",
                gone == [now[0], now[2]] and not rows(kind, gone) and len(rows(kind, [alone])) == 1
                and D(str(t.party_balance(wrong))) == D(str(balance)) - sign * D(seen["total"]), gone)
        t.assert_tb(g, f"deleting a {kind} group")

    refused("an unknown kind", "SELECT create_entry_group(%s, %s::jsonb)",
            ["sale", data("receipt", t.add_party("Both"), first)], "supported voucher")
    same = t.add_party("Both")
    refused("a transfer to the same party", "SELECT create_entry_group(%s, %s::jsonb)",
            ["contra", data("contra", same, first, same)], "cannot be the same")
    check_linked_entries(t, create, group, update, data, refused, line, rows)
    check_two_at_once(t, create, group, data, line, rows)
    t.no_empty_journals(g, "entry groups")


def check_linked_entries(t, create, group, update, data, refused, line, rows):
    """An entry applied to an invoice, or attached to stock, keeps its party: the whole correction is refused."""
    g = GROUP
    allocations = t.one("SELECT invoice_allocations_enabled()")
    toggle = "SELECT set_invoice_allocations_enabled(%s, 'entry group test', 'disposable fixture')"
    t.exec(toggle, [True])
    try:
        customer, other, vendor = t.add_party("Customer"), t.add_party("Customer"), t.add_party("Vendor")
        serials = t.serials("EGRP", 2)
        bill, item = t.purchase(vendor, serials, unit_price=90)
        invoice = t.sale(customer, serials[:1], unit_price=500, item_name=item)
        entries = create("receipt", customer, [{"amount": "100", "note": ""}, {"amount": "200", "note": ""}])
        t.exec("SELECT review_invoice_allocation_document('sale', %s, 'fixture', 'reviewed test history')", [invoice]) \
            if not t.one("SELECT verified FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [invoice]) else None
        t.exec("SELECT apply_invoice_allocation('receipt', %s, 'sale', %s, 50, %s, '', %s)",
               [entries[1], invoice, t.user_id, str(uuid4())])
        seen = group("receipt", entries[0])
        everything = [line(e) for e in seen["entries"]]
        sql = "SELECT update_entry_group('receipt', %s, %s, %s::jsonb)"
        refused("moving a group with an entry applied to an invoice", sql,
                [entries[0], seen["version"], data("receipt", other, everything)], "Unapply the affected allocations")
        refused("deleting a group with an entry applied to an invoice", "SELECT delete_entry_group('receipt', %s, %s)",
                [entries[0], seen["version"]], "Unapply the allocations")
        t.check(g, "a refusal names the entry and its amount", detail_of(t, sql, [
            entries[0], seen["version"], data("receipt", other, everything)]) == f"entry:{entries[1]}:200")
        t.check(g, "the refused group still belongs to its first party",
                {r[1] for r in rows("receipt", entries)} == {t.party_id(customer)})
        # What the invoice link allows stays possible: the other entry's amount, and a note.
        changed = update("receipt", entries[0], seen["version"], customer,
                         [line(seen["entries"][0], "120"), line(seen["entries"][1], note="On invoice")])
        t.check(g, "amounts and notes the link allows can still be corrected together", changed["updated"] == entries, changed)
    finally:
        t.exec(toggle, [allocations])

    expense, elsewhere = t.add_party("Expense"), t.add_party("Expense")
    entries = create("payment", expense, [{"amount": "300", "note": ""}, {"amount": "400", "note": ""}])
    t.exec("INSERT INTO landed_cost_links (payment_id, purchase_invoice_id, amount, share_method, source, created_by) "
           "VALUES (%s, %s, 400, 'equal', 'manual', %s)", [entries[1], bill, t.user_id])
    seen = group("payment", entries[0])
    refused("moving a group with an expense attached to stock", "SELECT update_entry_group('payment', %s, %s, %s::jsonb)",
            [entries[0], seen["version"], data("payment", elsewhere, [line(e) for e in seen["entries"]])], "attached to stock")
    t.exec("DELETE FROM landed_cost_links WHERE payment_id = %s", [entries[1]])
    moved = update("payment", entries[0], seen["version"], elsewhere, [line(e) for e in seen["entries"]])
    t.check(g, "once the link is removed the group moves", moved["updated"] == entries, moved)
    t.assert_tb(g, "linked entries")


def check_two_at_once(t, create, group, data, line, rows):
    """Two people with the same entries open: the second to save is refused, whatever either of them does."""
    import psycopg2
    g = GROUP
    party, theirs, mine = t.add_party("Both"), t.add_party("Both"), t.add_party("Both")
    amounts = [{"amount": "10", "note": ""}, {"amount": "20", "note": ""}]
    update = "SELECT update_entry_group('payment', %s, %s, %s::jsonb)"
    rename = json.dumps({"party_name": theirs})
    for name, first, second in (
        ("two corrections", lambda e, v, all_: (update, [e[0], v, data("payment", theirs, all_)]),
         lambda e, v, all_: (update, [e[1], v, data("payment", mine, all_)])),
        ("one entry corrected alone, then all", lambda e, v, all_: ("SELECT update_payment(%s, %s::jsonb)", [e[0], rename]),
         lambda e, v, all_: (update, [e[1], v, data("payment", mine, all_)])),
        ("a correction, then Delete all", lambda e, v, all_: (update, [e[0], v, data("payment", theirs, all_)]),
         lambda e, v, all_: ("SELECT delete_entry_group('payment', %s, %s)", [e[1], v])),
        ("Delete all twice", lambda e, v, all_: ("SELECT delete_entry_group('payment', %s, %s)", [e[0], v]),
         lambda e, v, all_: ("SELECT delete_entry_group('payment', %s, %s)", [e[1], v])),
    ):
        entries = create("payment", party, amounts)
        seen = group("payment", entries[0])
        asked = (entries, seen["version"], [line(e) for e in seen["entries"]])
        rival = psycopg2.connect(**DSN)
        rival.autocommit = True

        def late():
            with rival.cursor() as cursor:
                cursor.execute(f'SET search_path TO "{t.schema}", public')
                try:
                    cursor.execute(*second(*asked))
                    return "saved"
                except psycopg2.Error as exc:
                    return f"{exc.pgcode} {exc.diag.message_primary}"

        own = t.cur()
        try:
            own.execute("BEGIN")
            own.execute(*first(*asked))
            with ThreadPoolExecutor(max_workers=1) as pool:
                waiting = pool.submit(late)
                time.sleep(0.4)
                held = not waiting.done()
                own.execute("COMMIT")
                answer = waiting.result(timeout=30)
        finally:
            own.close()
            rival.close()
        t.check(g, f"{name}: the second waits for the first and is refused", held and answer.startswith("ALC01 These entries"),
                (held, answer))
        left = [r[1] for r in rows("payment", entries)]
        moved, kept = t.party_id(theirs), t.party_id(party)
        t.check(g, f"{name}: only the first is saved", left == {
            "two corrections": [moved, moved], "one entry corrected alone, then all": [moved, kept],
            "a correction, then Delete all": [moved, moved], "Delete all twice": []}[name], left)


def detail_of(t, sql, params):
    """The DETAIL of a refusal, which the screens turn into the entry's number and amount."""
    cursor = t.cur()
    try:
        cursor.execute("BEGIN")
        cursor.execute(sql, params)
        return None
    except Exception as exc:
        return exc.diag.message_detail
    finally:
        t._rollback()
        cursor.close()


if __name__ == "__main__":
    if not PATCH.is_file():
        print("Leaving out entry groups: this build does not have them.")
        sys.exit(0)
    sys.exit(standalone(run, GROUP))
