"""What a phone reads ahead, to show it without internet (MOBILE_APP_PLAN.md, section 13).

The app sends the website's own addresses, many at a time, as its pages would ask
them. Each is answered by the website itself, behind every check it always has:
session, company, subscription, switches and rights. Two things are different, and
both follow a mark that only this module can set, never something a phone sends.
Nobody is looking at these reports, so Team Activity does not note each as opened;
and they are held back here in their own way, instead of using up what the same
person may ask while they work.
"""
import io
import json
import secrets
import time
from urllib.parse import urlsplit

from django.core.cache import cache
from django.core.handlers.base import BaseHandler
from django.core.handlers.wsgi import WSGIRequest
from django.urls import Resolver404, resolve

# Only what reads, by its route's name: the pages of the app open with these.
GETS = frozenset(
    [f"sales_reports:api_{name}" for name in (
        "summary", "product_profitability", "customer_profitability", "sales_by_product", "sales_by_customer",
        "sale_wise", "trend", "invoice_register")]
    + ["mobile:screen", "parties:parties_list", "items:items_list",
       "invoices:sale_list", "invoices:sale_document", "invoices:purchase_list", "invoices:purchase_document",
       "invoice_allocations:outstanding", "sale:get_sale", "sale:get_sale_summary",
       "purchase:get_purchase", "purchase:get_purchase_summary",
       "saleReturn:get_sale_return", "saleReturn:get_sale_return_summary",
       "purchaseReturn:get_purchase_return", "purchaseReturn:get_purchase_return_summary",
       "opening_stock:list", "opening_stock:details", "payments:get_payment", "payments:get_old_payments",
       "receipts:get_receipt", "receipts:get_old_receipts", "contra:get_contra", "contra:get_old_contras",
       "draft:get_draft", "draft:get_draft_return", "stock_locations:transfers", "stock_locations:transfer",
       "stock_locations:report_stock", "stock_locations:report_transfers", "landed_cost:report_data",
       "owner_equity:get_owner_equity", "owner_equity:get_equity_accounts", "opening_stock:obe_status",
       "set_opening:get_opening_cash", "month_close:get_overview", "attachments:metadata", "items:stock_kept",
       "daily_closing:day", "daily_closing:days",
       # These two open one by its name on a GET, and change it on a POST.
       "parties:update_party", "items:update_item"])
# And these are asked by a POST, with what they are of in it.
POSTS = frozenset(
    [f"accountsReports:{name}" for name in (
        "detailed_ledger", "detailed_ledger2", "cash_ledger", "trial_balance", "accounts_receivable",
        "accounts_payable", "bank_accounts", "expenses", "stock_summary", "stock_report", "stock__worth_report",
        "item_history", "item_detail", "items_last_purchasing", "items_last_sale", "monthly_position_report",
        "monthly_income_report")]
    + ["draft:draft_summary", "draft:draft_return_summary", "draft:pending_report"])
# The dashboard's: every one of them only reads (home/urls.py).
HOME = "/home/api/"

MOST = 40        # addresses in one request
SECONDS = 1.0    # after which it answers with what it has, and the phone asks for the rest
AT_ONCE = 2      # phones served at the same moment, of all companies: the website comes first
HELD = 60        # seconds a place is kept for one of them, should it never be given back

_handler = None


def _website():
    global _handler
    if _handler is None:
        handler = BaseHandler()
        handler.load_middleware()
        _handler = handler
    return _handler


def readable(path, sent=False):
    """Whether a phone may read this address ahead; with ``sent``, by a POST."""
    try:
        name = resolve(path).view_name
    except Resolver404:
        return False
    return name in POSTS if sent else name in GETS or path.startswith(HOME)


def _asked(request, path, query, body):
    """The same person's request for this address, as if it had come by itself."""
    environ = {key: value for key, value in request.META.items()
               if key.startswith(("HTTP_", "SERVER_", "REMOTE_", "wsgi.")) or key == "SCRIPT_NAME"}
    environ |= {"PATH_INFO": path, "QUERY_STRING": query, "REQUEST_METHOD": "GET" if body is None else "POST",
                "CONTENT_TYPE": "" if body is None else "application/json", "CONTENT_LENGTH": str(len(body or b"")),
                "wsgi.input": io.BytesIO(body or b"")}
    one = WSGIRequest(environ)
    one._dont_enforce_csrf_checks = True  # the request it came in has passed them
    one.read_ahead = True
    return one


def _answer(request, asked):
    parts = urlsplit(asked["path"])
    body = json.dumps(asked["send"]).encode() if "send" in asked else None
    if parts.scheme or parts.netloc or not readable(parts.path, "send" in asked):
        return {"code": 404}
    response = _website().get_response(_asked(request, parts.path, parts.query, body))
    if response.status_code != 200 or not response.get("Content-Type", "").startswith("application/json"):
        return {"code": response.status_code if response.status_code != 200 else 204}
    told = {"code": 200, "json": json.loads(response.content)}
    if version := response.get("X-Financee-Go-Version"):
        told["version"] = version
    return told


def _place(whose):
    """One of the places there are, or None: then the phone comes again in a moment."""
    return next((f"mobile:ahead:{n}" for n in range(AT_ONCE) if cache.add(f"mobile:ahead:{n}", whose, HELD)), None)


def answers(request, asks):
    """The answers to the first of these, as many as there was time for; None when it is another's turn."""
    whose = secrets.token_hex(8)
    place = _place(whose)
    if place is None:
        return None
    try:
        until, told = time.monotonic() + SECONDS, []
        for asked in asks[:MOST]:
            told.append(_answer(request, asked))
            if time.monotonic() > until:
                break
        return told
    finally:
        if cache.get(place) == whose:  # and not another's by now, after more than HELD
            cache.delete(place)
