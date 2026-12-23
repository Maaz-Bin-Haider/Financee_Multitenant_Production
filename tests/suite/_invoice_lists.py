"""The Invoices & Bills lists of a company that enters items by quantity: they answer in items and quantities.
The calling module checks every answer kept by ``read`` for a serial number made for a piece."""


def check_quantity_lists(t, group, read, kind, number, lines, partial=False):
    """``read(path, params)`` asks as a user who sees everything and gives the response; ``lines`` are the document's
    (item, quantity) lines without serials. ``partial``: the document has lines kept by serial number too."""
    if not t.has_function("invoice_list_json"):
        return  # this build has no lists
    base = {"sale": "/invoices-and-bills/sales/", "purchase": "/invoices-and-bills/purchases/"}[kind]
    listed = read(base + "list/", {"q": f"#{number}"}).json()
    opened = read(f"{base}{number}/", {}).json().get("document") or {}
    found = [(line["item_name"], line["qty"]) for line in opened.get("lines", []) if not line["serials"]]
    t.check(group, f"Invoices & Bills: the {kind} is listed and opens by item and quantity",
            read(base, {}).status_code == 200 and [row["id"] for row in listed["rows"]] == [number]
            and sorted(found) == sorted(lines) and (partial or len(found) == len(opened["lines"])),
            (found, listed["rows"]))
    hidden = {name for name, _ in lines}
    t.check(group, f"Invoices & Bills: the {kind}'s returns name no hidden serial",
            all(not line["serials"] for each in opened.get("returns", []) for line in each["lines"]
                if line["item_name"] in hidden), opened.get("returns"))
