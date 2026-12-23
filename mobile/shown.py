"""What a page of the website shows, given to the app as data.

Some pages have no address for their data: the view reads it and writes it into
the page. Such a view answers with a TemplateResponse, which knows its data until
it is drawn. For a request of the app the data goes out in place of the page, so
the app shows what the website shows, after the very checks the website makes, and
nothing is read a second time. A page that is not named here is not given out.
"""
import json

from django.core.serializers.json import DjangoJSONEncoder


def _allocations(page):
    record = page["record"]
    return {
        "record": record and {name: record.get(name) for name in (
            "party_name", "posted_on", "amount", "total_amount", "returned_amount", "net_amount", "applied",
            "available", "verified", "document_kind")},
        "options": [{name: value for name, value in row.items() if name != "url"} for row in page["options"]],
        "active": [{name: row[name] for name in ("kind", "id", "amount")} for row in page["active"]],
        "history": [{name: row[name] for name in ("kind", "id", "old", "new", "date", "actor", "reason")}
                    for row in page["history"]],
        **{name: page[name] for name in ("enabled", "can_edit", "can_remove", "applied_elsewhere")},
    }


def _linked_stock(page):
    return {
        "voucher": page["voucher"],
        "history": [{name: row[name] for name in ("at", "target", "old", "new", "actor_name", "reason_shown")}
                    for row in page["history"]],
        **{name: page[name] for name in ("enabled", "can_edit", "can_remove", "can_add", "fully_attached")},
    }


def _outstanding(page):
    return {
        "rows": [{name: row[name] for name in (
            "id", "party", "date", "total", "returned", "verified", "applied", "due", "status_key")} for row in page["rows"]],
        **{name: page[name] for name in ("kind", "kinds", "page", "next_page")},
    }


PAGES = {
    "invoice_allocations/entry.html": _allocations,
    "invoice_allocations/outstanding.html": _outstanding,
    "landed_cost/entry.html": _linked_stock,
}


def as_data(response):
    """The page that is about to be drawn, as data in its place."""
    shape = PAGES.get(response.template_name)
    if shape is None:
        return response
    # A response that has its content is not drawn any more.
    response.content = json.dumps({"status": "success", **shape(response.context_data)}, cls=DjangoJSONEncoder)
    response["Content-Type"] = "application/json"
    return response
