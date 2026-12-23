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
import copy
from dataclasses import dataclass
import hashlib
import json
import logging
import uuid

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
    key: str      # in mobile_requests, and among the documents of spotlight/policy.py
    table: str
    column: str
    sent_as: str  # its number in what the page sends, and in the answer to a new one
    reader: str   # the route that opens it: ?action=current&current_id=


# By the route that saves it.
KINDS = {
    "sale:sales": Kind("sale", "salesinvoices", "sales_invoice_id", "sale_id", "sale:get_sale"),
}
READERS = {kind.reader: kind for kind in KINDS.values()}
BY_KEY = {kind.key: kind for kind in KINDS.values()}

# Where the app posts something that is not a document, or only asks.
WITHOUT_KEY = {
    "authentication:login", "authentication:logout", "user_settings:settings", "activity:record",
    "sale:sale_bulk_serial_lookup", "mobile:settle",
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


def version_of(document):
    """Names a document exactly as it is. Two people may have it open: the one
    who saves second is stopped, and the first one's work is not written over.
    The lines come in no fixed order, and what is left in stock is not the
    document's own."""
    lines = sorted(json.dumps({name: sorted(value, key=json.dumps) if name == "serials" else value
                               for name, value in line.items() if name != "in_stock"}, sort_keys=True)
                   for line in document.get("items") or [])
    return hashlib.sha256(json.dumps({**document, "items": lines}, sort_keys=True).encode()).hexdigest()[:32]


def _read(request, kind, number):
    """The document as the website opens it, or None when it is not there."""
    asked = copy.copy(request)
    asked.method, asked.GET = "GET", QueryDict(f"action=current&current_id={number}")
    document = _said(resolve(reverse(kind.reader)).func(asked))
    return document if document.get(kind.column) else None


def entry_of(request, kind, number):
    """What was saved, as it is now: the app shows and shares this, not what it
    sent. No document: it was deleted, by this save or since."""
    document = _read(request, kind, number)
    return {"id": number, "document": document, "version": version_of(document) if document else None}


def _check_version(request, kind, number, version):
    """Refused, unless the document is still the one that was opened. Its row
    stays locked, so nobody can come in between the look and the save."""
    _run(f"SELECT 1 FROM {kind.table} WHERE {kind.column} = %s FOR UPDATE", [number])
    document = _read(request, kind, number)
    if document is None:
        raise Undone(refusal(gettext("This entry was deleted meanwhile, so nothing was saved."), 409, "deleted"))
    if version_of(document) != version:
        raise Undone(refusal(gettext("Someone changed this entry after you opened it, so nothing was saved. Open it "
                                      "again to see it as it is now."), 409, "stale"))


# ── Saving ───────────────────────────────────────────────────────────

def _again(request, kind, key, fingerprint):
    """The answer to a save that was already made."""
    before = _earlier(key, request.user, kind)
    if before is None or before[0] != fingerprint:
        raise Undone(unreadable(409))
    response = JsonResponse({"success": True, "status": "success", "message": gettext("This was already saved."),
                             kind.sent_as: before[1], "entry": entry_of(request, kind, before[1])})
    response.saved_before = True  # Team Activity has it already
    return response


def _save(request, kind, view, args, kwargs):
    key, version = key_of(request.headers.get(KEY)), request.headers.get(VERSION, "")
    try:
        sent = parse_json_or_multipart_payload(request)
    except ValueError:
        sent = None
    if key is None or not isinstance(sent, dict):
        return unreadable()
    number = sent.get(kind.sent_as)
    if number and not (type(number) is int and version):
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
            if number:
                _check_version(request, kind, number, version)
            response = view(request, *args, **kwargs)
            said = _said(response)
            if response.status_code != 200 or not (said.get("success") is True or said.get("status") == "success"):
                raise Undone(response)
            number = number or said.get(kind.sent_as) or said.get(kind.column)
            # What the database would only check at the end, while it can still be told in its own words.
            _run("SET CONSTRAINTS ALL IMMEDIATE")
            said["entry"] = entry_of(request, kind, number)
            # Last, so that nothing after it can undo the transaction unseen: this fails if anything did.
            if _run("UPDATE mobile_requests SET document_id = %s WHERE request_key = %s", [number, key]) != 1:
                raise RuntimeError(f"The key of a {kind.key} was lost while it was saved")
            return JsonResponse(said)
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
            return _save(request, KINDS[name], view, args, kwargs)
        if name in WITHOUT_KEY:
            return None
        logger.error("The phone app sent a save to %s, which is not on the list of mobile/saving.py", name)
        return refusal(gettext("The phone app cannot save this yet. Use the website."), 400)

    def process_response(self, request, response):
        match = getattr(request, "resolver_match", None)
        if (match and match.view_name in READERS and request.method == "GET" and access.HEADER in request.headers
                and response.status_code == 200):
            document = _said(response)
            if document.get(READERS[match.view_name].column):
                response[VERSION] = version_of(document)
        return response
