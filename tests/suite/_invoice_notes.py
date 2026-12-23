"""What prints on the PDF of a sale, in a company that sells by item and quantity: its sales are saved by
code of their own, so the note is checked there too. Companies that sell by serial: test_invoice_pdf_http.py."""


def check_notes(t, group, send, opened, price):
    """``send(price, sale, notes, action)`` posts one sale of one piece and gives the answer; ``opened(sale)`` opens it.
    The sale made here is deleted at the end, so the stock is as it was."""
    if not t.has_function("save_invoice_pdf_sale"):
        return  # this build prints no notes

    def books():
        return t.q("SELECT (SELECT max(line_id) FROM journallines), (SELECT max(movement_id) FROM stockmovements), "
                   "(SELECT sum(debit) FROM journallines), (SELECT max(sales_item_id) FROM salesitems)")

    def held(sale):
        shown = opened(sale)
        return shown.get("pdf_notes"), [float(line["unit_price"]) for line in shown.get("items") or []]

    made = send(price, None, {"note": " For the customer ", "text_ids": []}, "submit")
    sale = made.get("sale_id")
    t.check(group, "a sale by quantity is saved with its note for the PDF", made.get("success") is True
            and held(sale) == ({"note": "For the customer", "texts": []}, [price]), str(made))
    if not sale:
        return
    before = books()
    answer = send(price, sale, {"note": "Only the note", "text_ids": []}, "submit")
    t.check(group, "a change of that note alone does not write the sale again", answer.get("success") is True
            and held(sale) == ({"note": "Only the note", "texts": []}, [price]) and books() == before, str(answer))
    answer = send(price + 10, sale, {"note": "n" * 1001, "text_ids": []}, "submit")
    t.check(group, "a refused note refuses the change with it", answer.get("success") is False
            and "at most 1000 characters" in str(answer.get("message"))
            and held(sale) == ({"note": "Only the note", "texts": []}, [price]) and books() == before, str(answer))
    answer = send(price + 10, sale, {"note": "Both", "text_ids": []}, "submit")
    t.check(group, "a new price and a new note are saved together", answer.get("success") is True
            and held(sale) == ({"note": "Both", "texts": []}, [price + 10]), str(answer))
    answer = send(price + 20, sale, None, "submit")
    t.check(group, "a change sent without a note keeps it", answer.get("success") is True
            and held(sale) == ({"note": "Both", "texts": []}, [price + 20]), str(answer))
    gone = send(price, sale, None, "delete")
    t.check(group, "the deleted sale takes its note with it", gone.get("success") is True
            and t.one("SELECT count(*) FROM invoice_pdf_sale_notes WHERE sales_invoice_id = %s", [sale]) == 0, str(gone))
