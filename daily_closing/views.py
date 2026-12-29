"""The Daily Closing report: one day of the company, and the cash that was counted.

Every figure and every rule is in tenancy/sql/add_daily_closing.sql. A closing never
posts and never locks a day; an entry made afterwards is shown beside it as a late one.
This module says who sees which part: profit, what the company has and owes and the
worth of the stock ask for the same rights as the reports they come from.
"""
import calendar
from datetime import date
from decimal import Decimal
import json

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.translation import gettext

from accountsReports.balances import PAYABLE_EXCLUSIONS
from activity.links import record_links
from financee.db_errors import refused_save
from financee.entry_dates import date_refusal
from financee.save_once import save_once
from financee.typed_values import link_date, too_long, typed_amount
from spotlight.policy import PAGES

CLOSE = "auth.close_daily_cash"
MOST = Decimal("999999999999.99")
NOTE_LENGTH = 300

# What of the end of the day is in which reports: whoever may not open one of them does not see it here.
BALANCES = {"banks": ("receivable", "payable"), "customers": ("receivable",), "vendors": ("payable",),
            "stock": ("worth",)}
OF_PROFIT = ("cost", "expenses", "profit")


def may_close(request):
    """Someone in the view-only group looks, whatever else they may do."""
    return request.user.has_perm(CLOSE) and not request.user.groups.filter(name="view_only_users").exists()


def _may_read(request, *reports):
    return all(request.user.has_perm(f"auth.{perm}") for report in reports for perm in PAGES[report].perms)


def _answer(sql, params):
    """What a function says, every amount exactly as the database wrote it."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return json.loads(cursor.fetchone()[0], parse_float=Decimal)


def _shown(request, report):
    """The report without what this person may not see."""
    if not _may_read(request, "income"):
        del report["profit"]
        report["moved"] = [one for one in report["moved"] if one["figure"] not in OF_PROFIT]
    report["balances"] = {name: amount for name, amount in report["balances"].items()
                          if _may_read(request, *BALANCES[name])}
    links = record_links(request, [(one["kind"], "delete" if one["change"] == "deleted" else "", one["number"])
                                   for one in report["changes"]])
    for one in report["changes"]:
        one["url"] = links.get((one["kind"], one["number"]))
    return {**report, "today": date.today().isoformat(), "may_close": may_close(request)}


@login_required
def page(request):
    return render(request, "daily_closing_templates/daily_closing.html",
                  {"may_close": may_close(request), "note_length": NOTE_LENGTH})


@login_required
def day(request):
    """The report of ?date=, or of today."""
    asked = link_date(request, "date") or date.today().isoformat()
    return JsonResponse(_shown(request, _answer("SELECT daily_closing_json(%s, %s)::text",
                                                [asked, PAYABLE_EXCLUSIONS])))


@login_required
def days(request):
    """The days of the month in which ?date= is, or of this month."""
    asked = date.fromisoformat(link_date(request, "date") or date.today().isoformat())
    last = calendar.monthrange(asked.year, asked.month)[1]
    return JsonResponse({"month": f"{asked:%Y-%m}", "days": _answer(
        "SELECT daily_closing_days_json(%s, %s)::text", [asked.replace(day=1), asked.replace(day=last)])})


def _refused(message, code=400):
    return JsonResponse({"status": "error", "message": message}, status=code)


@login_required
@save_once
def close(request):
    if request.method != "POST":
        return _refused(gettext("POST required"), 405)
    if not may_close(request):
        return _refused(gettext("You do not have permission to close the day."), 403)
    try:
        sent = json.loads(request.body or "{}")
        asked, note = str(sent["date"]), str(sent.get("note") or "").strip()
        counted, expected = str(sent.get("counted") or "").strip(), str(Decimal(str(sent["expected"])))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return _refused(gettext("Something is missing. Open the page again and try once more."))

    refusal = date_refusal(asked, future=gettext("A day that has not come yet cannot be closed."))
    if not refusal and not counted:
        refusal = gettext("Enter the cash you counted.")
    if not refusal:
        counted, refusal = typed_amount(counted, gettext("Counted cash"), MOST)
    refusal = refusal or too_long(((gettext("Note"), note, NOTE_LENGTH),))
    if refusal:
        return _refused(refusal)
    try:
        said = _answer("SELECT daily_closing_close(%s::jsonb, %s)::text", [json.dumps({
            "date": asked, "counted": str(counted), "expected": expected, "note": note,
            "created_by_id": request.user.pk}), PAYABLE_EXCLUSIONS])
    except Exception as error:
        return _refused(refused_save(error))
    return JsonResponse(said)
