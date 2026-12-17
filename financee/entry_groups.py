"""Several amounts for one party, saved together on the Receipt, Payment and Contra screens.

Each amount is an ordinary entry of its own. Every rule, and the saving, changing and deleting of
the group as one step, is in tenancy/sql/add_entry_groups.sql; this module reads the posted lines,
checks the person's permissions for what they ask, and words the answer. A single amount is posted
the way it always was and never comes here.
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from itertools import zip_longest
import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext, gettext_noop

from activity.recorder import record as record_activity
from attachments.utils import delete_document_attachments, save_document_attachments, validate_request_attachments
from financee.db_errors import database_error, database_reason
from financee.entry_dates import too_early

logger = logging.getLogger(__name__)

KINDS = {
    "receipt": {
        "page": "receipts:receipt",
        "template": "receipts_templates/receipt.html",
        "date": "receipt_date",
        "permission": "receipt",
        "refused": {
            "create": gettext_noop("You do not have permission to Create receipts."),
            "update": gettext_noop("You do not have permission to Update receipts."),
            "delete": gettext_noop("You do not have permission to Delete receipt."),
        },
        "saved": gettext_noop("Receipts saved: %(count)s, total %(total)s received from %(party)s."),
        "updated": gettext_noop("Receipts updated: %(count)s, total %(total)s received from %(party)s."),
        "deleted": gettext_noop("Receipts deleted: %(count)s."),
    },
    "payment": {
        "page": "payments:payment",
        "template": "payments_templates/payment.html",
        "date": "payment_date",
        "permission": "payment",
        "refused": {
            "create": gettext_noop("You do not have permission to Create payments."),
            "update": gettext_noop("You do not have permission to Update payments."),
            "delete": gettext_noop("You do not have permission to Delete payments."),
        },
        "saved": gettext_noop("Payments saved: %(count)s, total %(total)s paid to %(party)s."),
        "updated": gettext_noop("Payments updated: %(count)s, total %(total)s paid to %(party)s."),
        "deleted": gettext_noop("Payments deleted: %(count)s."),
    },
    "contra": {
        "page": "contra:contra",
        "template": "contra_templates/contra.html",
        "date": "contra_date",
        "permission": "contra_entry",
        "refused": {
            "create": gettext_noop("You do not have permission to create contra entries."),
            "update": gettext_noop("You do not have permission to update contra entries."),
            "delete": gettext_noop("You do not have permission to delete contra entries."),
        },
        "saved": gettext_noop("Transfers saved: %(count)s, total %(total)s from %(party)s to %(to_party)s."),
        "updated": gettext_noop("Transfers updated: %(count)s, total %(total)s from %(party)s to %(to_party)s."),
        "deleted": gettext_noop("Transfers deleted: %(count)s."),
    },
}

# The refusals raised in tenancy/sql/add_entry_groups.sql, named here for the catalogues.
DATABASE_REFUSALS = (
    gettext_noop("These entries are no longer saved together. Open the entry again."),
    gettext_noop("These entries changed after you opened them. Open them again and repeat the change."),
    gettext_noop("Enter the date."),
    gettext_noop("Choose a party from the list."),
    gettext_noop("From and To party cannot be the same."),
    gettext_noop("Enter at least one amount."),
    gettext_noop("Enter 20 amounts at most in one save."),
    gettext_noop("Enter an amount greater than zero."),
)


class Refused(Exception):
    """A message for the person; nothing was saved."""


def is_group_request(request):
    """Whether a posted form saves, corrects or deletes several entries at once."""
    action = request.POST.get("action")
    return action == "delete_group" or (action == "submit" and "line_amount" in request.POST)


def handle(request, kind):
    """Answer a posted group form. The calling view has already checked the view permission."""
    if request.POST["action"] == "delete_group":
        return _delete(request, kind)
    return _save(request, kind)


def entry_group_view(kind):
    """The read request behind the bar that an entry saved with others shows."""
    @login_required
    def view(request):
        if not request.user.has_perm(f"auth.view_{KINDS[kind]['permission']}"):
            return JsonResponse({"error": gettext("You do not have permission to view this.")}, status=403)
        entry_id = _entry_id(request.GET.get("current_id"))
        try:
            return JsonResponse({"group": _group(kind, entry_id) if entry_id else None})
        except DatabaseError:
            logger.exception("Reading an entry group failed")
            return JsonResponse({"error": gettext("Database error.")}, status=500)
    return view


def _entry_id(value):
    value = str(value or "")
    return int(value) if value.isascii() and value.isdigit() and len(value) < 19 else None


def _call(sql, params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        value = cursor.fetchone()[0]
    return json.loads(value) if isinstance(value, str) else value


def _group(kind, entry_id):
    return _call("SELECT entry_group_json(%s, %s)", [kind, entry_id])


def _require(request, kind, action):
    permission = KINDS[kind]["permission"]
    if (request.user.groups.filter(name="view_only_users").exists()
            or not request.user.has_perm(f"auth.{action}_{permission}")):
        raise Refused(gettext(KINDS[kind]["refused"][action]))


def _plain_amount(text):
    """The amount as plain digits, so 1e3 saves as 1000 like a single entry. Anything else is left to the database."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        return text
    return f"{value:f}" if value.is_finite() and -10 <= value.adjusted() <= 10 else text


def _lines(request):
    """The posted lines in order. A new line left empty is not a line."""
    posted = zip_longest(*(request.POST.getlist(name) for name in ("line_id", "line_amount", "line_note")), fillvalue="")
    lines = []
    for entry_id, amount, note in posted:
        entry_id, amount = _entry_id(entry_id), amount.strip()
        if entry_id or amount or note.strip():
            lines.append({"entry_id": entry_id, "amount": _plain_amount(amount), "note": note})
    return lines


def _money(value):
    value = Decimal(value)
    return f"{value:,.{max(2, -value.normalize().as_tuple().exponent)}f}"


def _refusal(exc):
    """The database's own refusal in the person's language, saying which amount or entry it is about."""
    message = database_reason(exc)
    if not message:
        return None
    code, diag = database_error(exc)
    about = (diag.message_detail or "").split(":") if code == "ALC01" else [""]
    if about[0] == "line":
        return gettext("Amount %(line)s: %(message)s") % {"line": about[1], "message": message}
    if about[0] == "entry":
        return gettext("Entry #%(entry)s, %(amount)s: %(message)s") % {
            "entry": about[1], "amount": _money(about[2]), "message": message}
    return message


def _entry_date(text):
    try:
        value = datetime.strptime(text or "", "%Y-%m-%d").date()
    except ValueError:
        raise Refused(gettext("Invalid date. Please use YYYY-MM-DD format."))
    if value > date.today():
        raise Refused(gettext("Date cannot be in the future."))
    if too_early(value):
        raise Refused(too_early(value))
    return value.isoformat()


def _party(name):
    """The party's name as it is stored; the screens show and post it in capitals."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT party_name FROM parties WHERE upper(party_name) = upper(%s) LIMIT 1", [name])
        row = cursor.fetchone()
    if not row:
        raise Refused(gettext("No such party exists with name '%(value0)s'!") % {"value0": name})
    return row[0]


def _parties(request, kind):
    if kind != "contra":
        name = (request.POST.get("search_name") or "").strip()
        if not name:
            raise Refused(gettext("Please Enter a party Name!"))
        return {"party_name": _party(name)}
    names = [(request.POST.get(field) or "").strip() for field in ("from_search_name", "to_search_name")]
    if not all(names):
        raise Refused(gettext("Please choose both a From and a To party."))
    return dict(zip(("from_party_name", "to_party_name"), map(_party, names)))


def _record(request, kind, result, document_date=None):
    for done, action in (("created", "create"), ("updated", "update"), ("deleted", "delete")):
        for entry_id in result[done]:
            record_activity(request, action, kind, entry_id, f"{kind.capitalize()} #{entry_id}",
                            document_date=document_date if action == "update" else None)
    for entry_id in result["deleted"]:
        delete_document_attachments(kind, entry_id)


def _save(request, kind):
    config = KINDS[kind]
    entry_id = _entry_id(request.POST.get("current_id"))
    version = request.POST.get("group_version") or ""
    lines = _lines(request)
    try:
        if not entry_id:
            validate_request_attachments(request)
        data = {**_parties(request, kind), "entry_date": _entry_date(request.POST.get(config["date"])),
                "created_by_id": request.user.id, "lines": lines}
        before = _group(kind, entry_id) if entry_id else None
        if not entry_id:
            _require(request, kind, "create")
            result = _call("SELECT create_entry_group(%s, %s::jsonb)", [kind, json.dumps(data)])
        else:
            _require(request, kind, "update")
            kept = {line["entry_id"] for line in lines}
            if None in kept:
                _require(request, kind, "create")
            if before and any(entry["entry_id"] not in kept for entry in before["entries"]):
                _require(request, kind, "delete")
            result = _call("SELECT update_entry_group(%s, %s, %s, %s::jsonb)",
                           [kind, entry_id, version, json.dumps(data)])
    except (Refused, ValidationError, DatabaseError) as exc:
        if isinstance(exc, DatabaseError):
            message = _refusal(exc)
            if not message:
                logger.exception("Saving an entry group failed")
                message = gettext("These entries could not be saved. Nothing was changed. Please try again.")
        else:
            message = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        messages.error(request, message)
        # The screen comes back as it was filled in.
        posted = {name: (request.POST.get(field) or "").strip().upper() for name, field in (
            ("party_name", "search_name"), ("from_party_name", "from_search_name"), ("to_party_name", "to_search_name"))}
        return render(request, config["template"], {
            **posted, config["date"]: request.POST.get(config["date"]), f"{kind}_id": entry_id or "",
            "entry_group": {"entry_id": entry_id, "version": version, "lines": lines}})

    _record(request, kind, result, document_date=before and before["entry_date"])
    if result["created"] and not entry_id:
        try:
            save_document_attachments(request, kind, result["created"][0])
        except Exception:
            logger.exception("Attaching files to a saved entry group failed")
            messages.error(request, gettext("The entries are saved, but the files could not be attached. "
                                            "Open the first entry to attach them."))
    messages.success(request, gettext(config["updated" if entry_id else "saved"]) % {
        "count": len(lines), "total": _money(sum(Decimal(line["amount"]) for line in lines)),
        "party": data.get("party_name") or data["from_party_name"], "to_party": data.get("to_party_name")})
    return redirect(config["page"])


def _delete(request, kind):
    config = KINDS[kind]
    try:
        _require(request, kind, "delete")
        result = _call("SELECT delete_entry_group(%s, %s, %s)",
                       [kind, _entry_id(request.POST.get("current_id")), request.POST.get("group_version") or ""])
    except (Refused, DatabaseError) as exc:
        message = str(exc) if isinstance(exc, Refused) else _refusal(exc)
        if not message:
            logger.exception("Deleting an entry group failed")
            message = gettext("These entries could not be deleted. Nothing was changed. Please try again.")
        messages.error(request, message)
        return redirect(config["page"])
    _record(request, kind, result)
    messages.success(request, gettext(config["deleted"]) % {"count": len(result["deleted"])})
    return redirect(config["page"])
