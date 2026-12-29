"""Saving from the phone app, once and only once (MOBILE_APP_PLAN.md, section 5).

A phone loses its connection in the middle of things. When the answer to a save
is lost, nobody at the phone knows whether it was made, and sending it again may
make it twice. So the app gives every save a key of its own, and here the key
and the document are written in one transaction: both, or neither. The same
request again is answered with what was saved the first time, and settle() says
what became of a key.

The saving itself is the website's own view at the website's own address, after
every check of the middleware before this one. Nothing about money or stock is
decided here.
"""
from collections.abc import Callable
import copy
from dataclasses import dataclass, replace
import hashlib
import json
import logging
from urllib.parse import quote
import uuid

from django.contrib.messages import SUCCESS, get_messages
from django.db import DatabaseError, connection, transaction
from django.http import Http404, JsonResponse, QueryDict
from django.urls import resolve, reverse
from django.utils.deprecation import MiddlewareMixin
from django.utils.translation import gettext

from attachments.utils import parse_json_or_multipart_payload
from financee.db_errors import database_error, database_reason, refused_save
from financee.typed_values import BadLink
from tenancy.utils import set_search_path

from . import access

logger = logging.getLogger(__name__)

# With each save: its key, and the version of the document it changes.
KEY, VERSION = "X-Financee-Go-Key", "X-Financee-Go-Version"
GIVEN_UP = ""  # the fingerprint of a key that nothing was, or ever will be, saved with


@dataclass(frozen=True)
class Kind:
    """A document the app saves, by the names the website has for it."""
    key: str      # in mobile_requests, and among what spotlight/policy.py has a page for
    table: str = ""
    column: str = ""
    sent_as: str = ""  # its number in what the page sends, and in most answers to a new one
    reader: str | None = None  # the route that opens it, None for a save that leaves no document to open
    asked: str = "action=current&current_id={}"  # how the reader is asked for one
    named: str = ""  # the column of its name, for one whose reader is asked by name
    called: str = ""  # its number in what the reader gives, where that is not the column's name
    within: str = ""  # where an answer has the document under a name, beside other things
    only_asks: tuple = ()  # actions at the same address that save nothing
    beside: tuple = ()  # what is part of it and has a reader of its own: (route, first arguments, or its question)
    files: bool = False  # it may have a picture and a PDF attached, which are part of it as well
    alone: str = ""  # taken before the save, where nothing else keeps two of them apart
    form: bool = False  # the page sends a form
    paged: bool = False  # and is answered with a page, whose message says what became of it
    about: str = ""  # for a save about an entry that is no document itself: its number in the address
    addressed: str = ""  # for a document whose number stands in the address, of its reader as well
    one: bool = False  # the company has one of it from the start, and it is always there to read
    known: Callable | None = None  # what it is known by, from what is sent, where nothing numbers it

    @property
    def name(self):
        return self.called or self.column

    def found_in(self, answer):
        """The document in what the reader, or a save, answers. None when there is none."""
        document = answer.get(self.within) if self.within else answer
        return document if isinstance(document, dict) and (self.one or document.get(self.name)) else None


SALE = Kind("sale", "salesinvoices", "sales_invoice_id", "sale_id", "sale:get_sale", files=True)
PURCHASE = Kind("purchase", "purchaseinvoices", "purchase_invoice_id", "purchase_id", "purchase:get_purchase",
                beside=(("landed_cost:bill_shipping", ()), ("stock_locations:bill", ("purchase",))), files=True)
SALE_RETURN = Kind("sale_return", "salesreturns", "sales_return_id", "return_id", "saleReturn:get_sale_return",
                   only_asks=("returnable", "refund_preview"), files=True)
PURCHASE_RETURN = Kind("purchase_return", "purchasereturns", "purchase_return_id", "return_id",
                       "purchaseReturn:get_purchase_return", only_asks=("returnable",), files=True)
OPENING_STOCK = Kind("opening_stock", "purchaseinvoices", "purchase_invoice_id", "id", "opening_stock:details",
                     asked="id={}", called="opening_stock_id", beside=(("stock_locations:bill", ("opening",)),))
# Moves whatever is on one account to another, so two at once would both move it.
OPENING_BALANCE = Kind("opening_balance", "journalentries", "journal_id", "journal_id",
                       alone="SELECT 1 FROM chartofaccounts WHERE account_name = 'Opening Balance' FOR UPDATE")
RECEIPT = Kind("receipt", "receipts", "receipt_id", "current_id", "receipts:get_receipt", form=True, paged=True,
               files=True)
PAYMENT = Kind("payment", "payments", "payment_id", "current_id", "payments:get_payment", form=True, paged=True,
               files=True)
CONTRA = Kind("contra", "contra_entries", "contra_id", "current_id", "contra:get_contra", form=True, paged=True,
              files=True)
# What of a receipt or a payment goes to which invoice, and what of an expense to which stock. Each
# sends the amounts the screen showed, and the website refuses it when they are not those any more.
ALLOCATION = Kind("allocation", form=True, paged=True, about="entry_id")
LINKED_EXPENSE = Kind("linked_expense", about="entry_id")
# Whatever is done to a draft is a change of it, also the sale that is made from it.
DRAFT = Kind("draft", "draftinvoices", "draft_invoice_id", "draft_invoice_id", "draft:get_draft",
             asked="nav=current&draft_invoice_id={}", within="draft")
DRAFT_RETURN = Kind("draft_return", "draftreturns", "draft_return_id", "draft_return_id", "draft:get_draft_return",
                    asked="nav=current&draft_return_id={}", within="draft_return")
TRANSFER = Kind("transfer", "stock_location_transfers", "transfer_id", reader="stock_locations:transfer", called="id",
                within="transfer", addressed="transfer_id")
PARTY = Kind("party", "parties", "party_id", "party_id", "parties:update_party", asked="search_name={}",
             named="party_name", within="party", form=True)
# How its stock is kept, where a company has that choice, is chosen on the same page.
ITEM = Kind("item", "items", "item_id", "item_id", "items:update_item", asked="search_name={}", named="item_name",
            within="item", form=True, beside=(("items:stock_kept", "id={}"),))
# Set as often as one likes, so two people may both have it open. Before it was ever set there is no row to hold.
OPENING_CASH = Kind("opening_cash", "opening_cash", called="journal_id", reader="set_opening:get_opening_cash", asked="",
                    one=True, alone="LOCK TABLE opening_cash IN SHARE ROW EXCLUSIVE MODE")
# Never changed, only made and deleted: there is nothing of it to open.
OWNER_EQUITY = Kind("owner_equity", "owner_equity_transactions", "txn_id", within="result")
# A month is closed once, and opened again once, whoever asks: the database refuses the second.
MONTH_CLOSE = Kind("month_close", known=lambda sent: int(sent["year"]) * 100 + int(sent["month"]))
# Every count of a day is kept, the last one stands: there is nothing of it to open or to change.
DAILY_CLOSING = Kind("daily_closing", known=lambda sent: int(sent["date"].replace("-", "")))
# The page sends the version it opened, and the website itself refuses an old one.
INVOICE_PDF = Kind("invoice_pdf", known=lambda sent: 1)

# By the route that saves it.
KINDS = {
    "sale:sales": SALE,
    "purchase:purchasing": PURCHASE,
    "saleReturn:create_sale_return": SALE_RETURN,
    "purchaseReturn:create_purchase_return": PURCHASE_RETURN,
    "opening_stock:create": OPENING_STOCK,
    "opening_stock:delete": OPENING_STOCK,
    "opening_stock:reclassify": OPENING_BALANCE,
    "receipts:receipt": RECEIPT,
    "payments:payment": PAYMENT,
    "contra:contra": CONTRA,
    "invoice_allocations:entry": ALLOCATION,
    "landed_cost:entry": LINKED_EXPENSE,
    "draft:save_draft": DRAFT,
    "draft:delete_draft": DRAFT,
    "draft:release_units": DRAFT,
    "draft:cancel_draft": DRAFT,
    "draft:convert_draft": DRAFT,
    "draft:save_draft_return": DRAFT_RETURN,
    "draft:delete_draft_return": DRAFT_RETURN,
    "stock_locations:create_transfer": TRANSFER,
    "stock_locations:transfer_step": TRANSFER,
    "parties:add_new_party": PARTY,
    "parties:update_party": PARTY,
    "items:add_new_item": ITEM,
    "items:update_item": ITEM,
    "set_opening:set_opening_cash": OPENING_CASH,
    "owner_equity:add_owner_equity": OWNER_EQUITY,
    "owner_equity:delete_owner_equity": replace(OWNER_EQUITY, within=""),
    "month_close:close_month": MONTH_CLOSE,
    "month_close:reverse_month": MONTH_CLOSE,
    "daily_closing:close": DAILY_CLOSING,
    "user_settings:invoice_pdf": INVOICE_PDF,
}
READERS = {kind.reader: kind for kind in KINDS.values() if kind.reader}
BY_KEY = {kind.key: kind for kind in KINDS.values()}

# Where the app posts something that is not a document, or only asks.
WITHOUT_KEY = {
    "authentication:login", "authentication:logout", "user_settings:settings", "activity:record",
    "sale:sale_bulk_serial_lookup", "purchase:purchase_serial_check", "opening_stock:check_serials",
    "invoice_allocations:release_preview", "landed_cost:check_serials", "mobile:settle",
    "mobile:set_pin", "mobile:open_with_pin", "mobile:forget_pin", "mobile:read_ahead",
    "stock_locations:opening_location",  # the location of a load: chosen twice, it is still that one
    "stock_locations:save_location",  # and a name is given once: a second location of that name is refused
    "stock_locations:check_serials", "stock_locations:sale_serials", "draft:serial_lookup", "draft:draft_return_lookup",
    "draft:draft_summary", "draft:draft_return_summary", "draft:pending_report",
    *(f"accountsReports:{report}" for report in (
        "detailed_ledger", "detailed_ledger2", "cash_ledger", "trial_balance", "accounts_receivable", "accounts_payable",
        "bank_accounts", "expenses", "stock_summary", "stock_report", "stock__worth_report", "item_history", "item_detail",
        "items_last_purchasing", "items_last_sale", "serial_ledger", "serial_ledger_with_sold_flag", "serial_ledger_purchase_only",
        "serial_ledger_sale_only", "monthly_position_report", "monthly_income_report")),
}


class Undone(Exception):
    """Nothing is saved: the transaction is undone, the key in it as well, and
    the app gets this answer. The key can be used again."""

    def __init__(self, response):
        super().__init__()
        self.response = response


def refusal(message, code=400, status="error"):
    return JsonResponse({"success": False, "status": status, "message": message}, status=code)


def unreadable(code=400):
    return refusal(gettext("Something in this request could not be read. Close the app, open it again, and try once more."),
                    code)


def _run(sql, params=()):
    """The first row, or how many rows a statement without rows touched."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone() if cursor.description else cursor.rowcount


def _alone(execute, sql, params, many, context):
    """Each statement stands alone, as it does for the website.

    The website's views run most statements outside a transaction. Where one
    fails, they answer and go on, and nothing else is touched. Inside the one
    transaction of a save, the first failure would make PostgreSQL refuse every
    statement after it, and the answer would be another one than the website's.
    """
    if connection.savepoint_ids or sql.lstrip()[:9].upper() in ("SAVEPOINT", "RELEASE S", "ROLLBACK "):
        return execute(sql, params, many, context)  # a transaction of the view's own fails as a whole
    name = connection.savepoint()
    try:
        result = execute(sql, params, many, context)
    except DatabaseError:
        connection.savepoint_rollback(name)
        raise
    connection.savepoint_commit(name)
    return result


# ── Keys ─────────────────────────────────────────────────────────────

def key_of(text):
    try:
        return str(uuid.UUID(str(text)))
    except ValueError:
        return None


def _take(key, user, kind, fingerprint):
    """Whether the key was free. While another request is at work with it, this
    waits for how that one ends."""
    _run("SET LOCAL lock_timeout = '20s'")
    try:
        return _run("INSERT INTO mobile_requests (request_key, user_id, kind, fingerprint) VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (request_key) DO NOTHING", [key, user.pk, kind.key, fingerprint]) == 1
    except DatabaseError as error:
        if database_error(error)[0] != "55P03":
            raise
        raise Undone(refusal(gettext("This is still being saved. Wait a moment and look at the last entry before you "
                                      "save again."), 409, "saving")) from error


def _earlier(key, user, kind):
    """(fingerprint, number) of what this person saved with the key, or None."""
    return _run("SELECT fingerprint, document_id FROM mobile_requests WHERE request_key = %s AND user_id = %s "
                "AND kind = %s", [key, user.pk, kind.key])


def _fingerprint(request, sent, version):
    whole = hashlib.sha256(json.dumps([request.path, version, sent], sort_keys=True).encode())
    for name in sorted(request.FILES):
        for file in request.FILES.getlist(name):
            whole.update(f"{name}:{file.name}:{file.size}:".encode())
            for chunk in file.chunks():
                whole.update(chunk)
            file.seek(0)
    return whole.hexdigest()


# ── The document itself ──────────────────────────────────────────────

def _said(response):
    if not response.get("Content-Type", "").startswith("application/json"):
        return {}
    said = json.loads(response.content or "null")
    return said if isinstance(said, dict) else {}


# What an answer says beside the document: whether its pieces are still in stock,
# which of them was on the way to another location, where a voucher opens, and
# whether an item was bought yet.
NOT_ITS_OWN = {"in_stock", "locked_by", "url", "bought"}


def _in_order(value):
    """The lines and the serials come in no fixed order."""
    if isinstance(value, dict):
        return {name: _in_order(one) for name, one in value.items() if name not in NOT_ITS_OWN}
    if isinstance(value, list):
        return sorted((_in_order(one) for one in value), key=lambda one: json.dumps(one, sort_keys=True))
    return value


def _view_of(request, route, args=(), query=""):
    """What the website answers at one of its own addresses, inside this request."""
    asked = copy.copy(request)
    asked.method, asked.GET = "GET", QueryDict(query)
    match = resolve(reverse(route, args=args))
    answer = match.func(asked, *match.args, **match.kwargs)
    return _said(answer) if answer.status_code == 200 else {}


def _read(request, kind, number):
    """The document as the website opens it, or None when it is not there."""
    if kind.addressed:
        return kind.found_in(_view_of(request, kind.reader, (number,)))
    asked = number
    if kind.named:
        row = _run(f"SELECT {kind.named} FROM {kind.table} WHERE {kind.column} = %s", [number])
        if row is None:
            return None
        # The reader takes the name for a pattern, in which these three stand for something else.
        asked = quote(row[0].translate({ord(sign): f"\\{sign}" for sign in "\\%_"}))
    document = kind.found_in(_view_of(request, kind.reader, query=kind.asked.format(asked)))
    # Two names may differ in their capitals only, and are one to that reader.
    return document if document and (not kind.named or document[kind.name] == number) else None


def _beside(request, kind, number):
    """What else is part of the document. A part the company does not have is refused, in the words of the
    person's language: None in its place."""
    files = (("attachments:metadata", (kind.key,)),) if kind.files else ()
    for route, how in kind.beside + files:
        said = (_view_of(request, route, query=how.format(number)) if isinstance(how, str)
                else _view_of(request, route, (*how, number)))
        yield said if said and said.get("ok") is not False and said.get("status") != "error" else None


def version_of(request, kind, document):
    """Names a document exactly as it is. Two people may have it open: the one
    who saves second is stopped, and the first one's work is not written over."""
    whole = [document, *_beside(request, kind, document[kind.name])]
    return hashlib.sha256(json.dumps([_in_order(one) for one in whole], sort_keys=True).encode()).hexdigest()[:32]


def entry_of(request, kind, number):
    """What was saved, as it is now: the app shows and shares this, not what it
    sent. No document: it was deleted, by this save or since, or there is none."""
    document = _read(request, kind, number) if kind.reader else None
    return {"id": number, "document": document,
            "version": version_of(request, kind, document) if document else None}


def _newest(kind):
    """The number this very connection has just given out. Most answers to a new
    document do not name it (Team Activity reads it the same way, activity/work.py)."""
    return _run("SELECT currval(pg_get_serial_sequence(%s, %s))", [kind.table, kind.column])[0]


def _check_version(request, kind, number, version):
    """Refused, unless the document is still the one that was opened. Its row
    stays locked, so nobody can come in between the look and the save."""
    if not kind.one:
        _run(f"SELECT 1 FROM {kind.table} WHERE {kind.column} = %s FOR UPDATE", [number])
    document = _read(request, kind, number)
    if document is None:
        raise Undone(refusal(gettext("This entry was deleted meanwhile, so nothing was saved."), 409, "deleted"))
    if version_of(request, kind, document) != version:
        raise Undone(refusal(gettext("Someone changed this entry after you opened it, so nothing was saved. Open it "
                                      "again to see it as it is now."), 409, "stale"))


# ── Saving ───────────────────────────────────────────────────────────

def _again(request, kind, key, fingerprint):
    """The answer to a save that was already made."""
    before = _earlier(key, request.user, kind)
    if before is None or before[0] != fingerprint:
        raise Undone(unreadable(409))
    response = JsonResponse({"success": True, "status": "success", "message": gettext("This was already saved."),
                             **({kind.sent_as: before[1]} if kind.sent_as else {}),
                             "entry": entry_of(request, kind, before[1])})
    response.saved_before = True  # Team Activity has it already
    return response


def _sent(request, kind):
    """(what the page sends, the number of the document it changes), or ValueError."""
    if kind.form:
        sent = dict(request.POST.lists())
        number = request.POST.get(kind.sent_as) or None
        if not sent or number and not (number.isascii() and number.isdigit() and len(number) < 19):
            raise ValueError
        return sent, number and int(number)
    sent = parse_json_or_multipart_payload(request)
    if not isinstance(sent, dict):
        raise ValueError
    number = 1 if kind.one else sent.get(kind.sent_as)
    if number and type(number) is not int:
        raise ValueError
    return sent, number


def _in_words(request, response, before):
    """The answer to a form, which is a page or the way to one, with its messages."""
    told = list(get_messages(request))[before:]
    text = " ".join(str(one) for one in told)
    if response.status_code == 403:
        raise Undone(refusal(text or response.content.decode(), 403, "denied"))
    if not any(one.level == SUCCESS for one in told):
        raise Undone(refusal(text or gettext("Nothing was changed.")))
    return {"success": True, "status": "success", "message": text}


def _kept(kind, sent, number):
    """The entry to show after several were changed together: the one that was open may have been taken out."""
    if not kind.form or "line_amount" not in sent:
        return number
    lines = [int(one) for one in sent.get("line_id", ()) if one.isascii() and one.isdigit()]
    return number if number in lines else lines[0] if lines else _newest(kind)


def _save(request, kind, view, args, kwargs):
    key, version = key_of(request.headers.get(KEY)), request.headers.get(VERSION, "")
    try:
        sent, number = _sent(request, kind)
        number = kwargs.get(kind.addressed, number)
    except ValueError:
        return unreadable()
    if key is None or (number and not version):
        return unreadable()
    fingerprint = _fingerprint(request, sent, version)
    try:
        with transaction.atomic(), connection.execute_wrapper(_alone):
            if not _take(key, request.user, kind, fingerprint):
                return _again(request, kind, key, fingerprint)
            if access.stock_kind(request) != "serial":
                # Such a company saves one document at a time. The website's view may give its lock back
                # when it is done (auto_serial_items/documents.py), which is before this commits: held
                # here as well, it lasts until the document can be seen by the next one.
                _run("SELECT auto_serial_lock()")
            if kind.alone:
                _run(kind.alone)
            if number:
                _check_version(request, kind, number, version)
            # Messages of the website that nobody has seen yet are not the answer to this.
            before = len(list(get_messages(request)))
            response = view(request, *args, **kwargs)
            if kind.paged:
                said = _in_words(request, response, before)
            else:
                said = _said(response)
                if response.status_code != 200 or not (said.get("success") is True or said.get("status") == "success"
                                                       or said.get("ok") is True):
                    raise Undone(response)
                list(get_messages(request))  # nor does the website show it later what the app has shown
            number = (_kept(kind, sent, number) if number else
                      kwargs[kind.about] if kind.about else
                      kind.known(sent) if kind.known else
                      said.get(kind.sent_as) or (kind.found_in(said) or {}).get(kind.name) or _newest(kind))
            # What the database would only check at the end, while it can still be told in its own words.
            _run("SET CONSTRAINTS ALL IMMEDIATE")
            said["entry"] = entry_of(request, kind, number)
            # Last, so that nothing after it can undo the transaction unseen: this fails if anything did.
            if _run("UPDATE mobile_requests SET document_id = %s WHERE request_key = %s", [number, key]) != 1:
                raise RuntimeError(f"The key of a {kind.key} was lost while it was saved")
            answer = JsonResponse(said)
            answer.saved_before = kind.paged  # the views that answer with a page have recorded it themselves
            return answer
    except Undone as undone:
        return undone.response
    except (BadLink, Http404) as error:
        return refusal(str(error) if isinstance(error, BadLink) else gettext("This entry no longer exists. Open it again."))
    except DatabaseError as error:
        return refusal(database_reason(error) or refused_save(error))
    except Exception:
        logger.exception("A save from the phone app failed")
        return refusal(gettext("This could not be saved. Nothing was changed. Please try again."), 500)
    finally:
        # A view that could not give a lock back closes the connection. The next one starts without a company.
        if connection.connection is None:
            set_search_path(request.tenant_schema)


def _only_asks(request, kind):
    """The return screens ask what can come back at the address they save at."""
    if not kind.only_asks:
        return False
    try:
        sent = parse_json_or_multipart_payload(request)
    except ValueError:
        return False
    return isinstance(sent, dict) and sent.get("action") in kind.only_asks


def settled(request, kind, key):
    """What became of a save whose answer never came: the number it was saved as, or None.

    A key nothing was saved with is used up here. A copy of the request that is
    still on its way can then save nothing, and the entry may be sent again."""
    with transaction.atomic():
        if _take(key, request.user, kind, GIVEN_UP):
            return None
        before = _earlier(key, request.user, kind)
        if before is None:
            raise Undone(unreadable(409))
        return None if before[0] == GIVEN_UP else before[1]


class SavingMiddleware(MiddlewareMixin):
    """The last before the view, so that the company, the subscription, the
    switches, the rights and the limits have been checked already."""

    def process_view(self, request, view, args, kwargs):
        if access.HEADER not in request.headers or request.method != "POST":
            return None
        name = request.resolver_match.view_name
        if name in KINDS:
            return None if _only_asks(request, KINDS[name]) else _save(request, KINDS[name], view, args, kwargs)
        if name in WITHOUT_KEY:
            return None
        logger.error("The phone app sent a save to %s, which is not on the list of mobile/saving.py", name)
        return refusal(gettext("The phone app cannot save this yet. Use the website."), 400)

    def process_response(self, request, response):
        match = getattr(request, "resolver_match", None)
        if (match and match.view_name in READERS and request.method == "GET" and access.HEADER in request.headers
                and response.status_code == 200):
            kind = READERS[match.view_name]
            document = kind.found_in(_said(response))
            if document:
                response[VERSION] = version_of(request, kind, document)
        return response
