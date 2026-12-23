from django.utils.translation import gettext
from django.shortcuts import render,redirect
from django.db import connection, IntegrityError
from django.http import JsonResponse
import json
from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.http import require_http_methods

from invoice_allocations.ledger import add_ledger_allocations
from landed_cost.reports import linked_costs_visible
from auto_serials.state import auto_serials_enabled
from auto_serial_items.reports import auto_serial_items_enabled, item_history_sql, not_typed, stock_worth_sql

from .balances import bank_balances, expense_balances, trade_balances

@login_required
def detailed_ledger_view(request):
    if not request.user.has_perm("auth.view_accounts_reports_page") or not request.user.has_perm("auth.view_detailed_ledger"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/accounts_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            party_name = data.get("party_name", "").strip()
            from_date = data.get("from_date")
            to_date = data.get("to_date")

            if not party_name or not from_date or not to_date:
                return JsonResponse({"error": gettext("Missing required parameters.")}, status=400)

            try:
                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date, "%Y-%m-%d")
            except ValueError:
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)

            with connection.cursor() as cursor:
                # A company that attaches expenses to stock reads the same ledger with one line
                # added to each attached payment; every other company reads it exactly as before.
                cursor.execute(
                    "SELECT * FROM landed_cost_detailed_ledger(%s, %s, %s)" if linked_costs_visible(request)
                    else "SELECT * FROM detailed_ledger(%s, %s, %s)", [party_name, from_date, to_date])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


@login_required
def detailed_ledger2_view(request):
    if not request.user.has_perm("auth.view_accounts_reports_page") or not request.user.has_perm("auth.view_detailed_ledger"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(request, "display_report_templates/accounts_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            party_name = data.get("party_name", "").strip()
            from_date  = data.get("from_date")
            to_date    = data.get("to_date")

            if not party_name or not from_date or not to_date:
                return JsonResponse({"error": gettext("Missing required parameters.")}, status=400)

            try:
                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date,   "%Y-%m-%d")
            except ValueError:
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)

            with connection.cursor() as cursor:
                if auto_serials_enabled(request):
                    # The same ledger with its invoice panel by item and quantity, and no serial.
                    cursor.execute("SELECT * FROM auto_serial_detailed_ledger2(%s, %s, %s, %s)",
                                   [party_name, from_date, to_date, linked_costs_visible(request)])
                elif auto_serial_items_enabled(request):
                    # The same ledger; a line of an item kept by quantity lists no serials in its panel.
                    cursor.execute("SELECT * FROM auto_serial_items_detailed_ledger2(%s, %s, %s, %s)",
                                   [party_name, from_date, to_date, linked_costs_visible(request)])
                else:
                    cursor.execute(
                        "SELECT * FROM landed_cost_detailed_ledger2(%s, %s, %s)" if linked_costs_visible(request)
                        else "SELECT * FROM detailed_ledger2(%s, %s, %s)",
                        [party_name, from_date, to_date]
                    )
                columns = [col[0] for col in cursor.description]
                rows    = cursor.fetchall()

            result = []
            for row in rows:
                record = {}
                for col, val in zip(columns, row):
                    # invoice_details comes back as a dict (psycopg2 auto-parses jsonb)
                    if col == "invoice_details" and val is not None:
                        record[col] = val  # already a Python dict
                    elif hasattr(val, "isoformat"):
                        record[col] = val.isoformat()
                    else:
                        record[col] = val
                result.append(record)

            add_ledger_allocations(request, result, party_name)
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def cash_ledger_view(request):
    if not request.user.has_perm("auth.view_accounts_reports_page") or not request.user.has_perm("auth.view_cash_ledger"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/accounts_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            from_date = data.get("from_date")
            to_date = data.get("to_date")

            if not from_date or not to_date:
                return JsonResponse({"error": gettext("Missing required date parameters.")}, status=400)

            try:
                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date, "%Y-%m-%d")
            except ValueError:
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)

            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM get_cash_ledger_with_party(%s, %s)", [from_date, to_date])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)



@login_required
def trial_balance_view(request):
    if not request.user.has_perm("auth.view_accounts_reports_page")  or not request.user.has_perm("auth.view_trial_balance"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/accounts_reports_template.html")

    elif request.method == "POST":
        try:
            include_totals = request.GET.get("include_totals") == "1"
            with connection.cursor() as cursor:
                if include_totals:
                    # The report rows mix party detail and control account summaries.
                    # Read totals and rows in one snapshot, counting each journal line once.
                    cursor.execute("""
                        SELECT report.*, journal.debit, journal.credit
                        FROM vw_trial_balance AS report
                        CROSS JOIN (
                            SELECT COALESCE(SUM(debit), 0) AS debit,
                                   COALESCE(SUM(credit), 0) AS credit
                            FROM journallines
                        ) AS journal
                        ORDER BY report.code NULLS FIRST, report.name
                    """)
                else:
                    cursor.execute("SELECT * FROM vw_trial_balance")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            if include_totals:
                total_debit, total_credit = rows[0][-2:] if rows else (0, 0)
                return JsonResponse({
                    "rows": [dict(zip(columns[:-2], row[:-2])) for row in rows],
                    "totals": {
                        "total_debit": total_debit,
                        "total_credit": total_credit,
                        "balance": total_debit - total_credit,
                    },
                })

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

def _trade_balance_report(request, report):
    if not request.user.has_perms(("auth.view_accounts_reports_page", f"auth.view_{report}")):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(request, "display_report_templates/accounts_reports_template.html")

    try:
        return JsonResponse(trade_balances(report), safe=False)
    except IntegrityError as e:
        return JsonResponse({"error": gettext("Database error: %(value0)s") % {"value0": str(e)}}, status=500)
    except Exception as e:
        return JsonResponse({"error": gettext("Unexpected error: %(value0)s") % {"value0": str(e)}}, status=500)


@login_required
@require_http_methods(["GET", "POST"])
def receivable(request):
    return _trade_balance_report(request, "receivable")


@login_required
@require_http_methods(["GET", "POST"])
def payable(request):
    return _trade_balance_report(request, "payable")


@login_required
@require_http_methods(["GET", "POST"])
def bank_accounts(request):
    if not request.user.has_perms(
        ("auth.view_accounts_reports_page", "auth.view_receivable", "auth.view_payable")
    ):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(
            request, "display_report_templates/accounts_reports_template.html",
            {"initial_report": "bank-accounts"},
        )
    return JsonResponse(bank_balances())


@login_required
@require_http_methods(["GET", "POST"])
def expenses(request):
    """The expense parties' balances, open to who may see the Trial Balance, which shows the same ones."""
    if not request.user.has_perms(("auth.view_accounts_reports_page", "auth.view_trial_balance")):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(
            request, "display_report_templates/accounts_reports_template.html", {"initial_report": "expenses"},
        )

    try:
        asked = json.loads(request.body or "{}")
        typed = [asked.get("from_date"), asked.get("to_date")]
        if not any(typed):
            return JsonResponse(expense_balances(), safe=False)
        if not all(typed):
            return JsonResponse({"error": gettext("Missing required date parameters.")}, status=400)
        start, end = (datetime.strptime(day, "%Y-%m-%d").date() for day in typed)
    except (AttributeError, TypeError, ValueError):
        return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)
    if start > end:
        return JsonResponse({"error": gettext("Choose a start date that is not after the end date.")}, status=400)
    return JsonResponse(expense_balances(start, end), safe=False)


# Stock Report Serial Wise
@login_required
def stock_report_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_serial_wise_stock"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            with connection.cursor() as cursor:
                # A company that keeps some items by quantity lists the serials of its other items.
                cursor.execute("SELECT * FROM auto_serial_items_stock_report()" if auto_serial_items_enabled(request)
                               else "SELECT * FROM stock_report")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

# Stock Report Summary Wise
@login_required
def stock_summary(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_stock_summary"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")
    

    elif request.method == "POST":
        try:
            with connection.cursor() as cursor:
                # A company with automatic serials has no use for the item's number or for drafts, which
                # it cannot keep; every other company gets the whole summary.
                cursor.execute("SELECT item_name, category, brand, quantity_in_stock FROM stock_summary()"
                               if auto_serials_enabled(request) else "SELECT * FROM stock_summary();")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()
                

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)



@login_required
def stock__worth_report_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_stock_worth_report"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            with connection.cursor() as cursor:
                if auto_serials_enabled(request):
                    # One row for each bill line in stock, with linked expenses for a company that uses them. No
                    # item number, market price or running totals: the page adds the totals under the last row.
                    cursor.execute("SELECT item_name, quantity, bill_id, bill_date, pieces, purchase_price,"
                                   " final_cost_per_piece, purchase_value, linked_expenses, final_cost"
                                   " FROM auto_serial_stock_worth_costs()" if linked_costs_visible(request)
                                   else "SELECT item_name, quantity, bill_id, bill_date, pieces, purchase_price,"
                                        " purchase_value FROM auto_serial_stock_worth()")
                elif auto_serial_items_enabled(request):
                    # A serial of an item kept by serial number, a bill line of an item kept by quantity.
                    cursor.execute(stock_worth_sql(linked_costs_visible(request)))
                # The same rows with linked expenses and final cost for a company that uses them.
                else:
                    cursor.execute("SELECT * FROM landed_cost_stock_worth()" if linked_costs_visible(request)
                                   else "SELECT * FROM stock_worth_report")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def item_history_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_item_history"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            item_name = data.get("item_name", "").strip()
            item_name_cap = item_name.upper()

            from_date = data.get("from_date")
            to_date = data.get("to_date")

            try:
                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date, "%Y-%m-%d")
            except ValueError:
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)



            with connection.cursor() as cursor:
                if auto_serials_enabled(request):
                    # One row for each document line, with the serial typed on a sale line; a purchase line also names
                    # each linked expense with its amount and has the final cost of one piece, for a company that uses them.
                    cursor.execute("SELECT * FROM auto_serial_item_history_expenses(%s, %s, %s)" if linked_costs_visible(request)
                                   else "SELECT * FROM auto_serial_item_history(%s, %s, %s)",[item_name_cap,from_date,to_date])
                elif auto_serial_items_enabled(request):
                    # A piece of an item kept by serial number with its serial, a line of an item kept by quantity.
                    cursor.execute(item_history_sql(linked_costs_visible(request)), [item_name_cap, from_date, to_date])
                else:
                    cursor.execute("SELECT * FROM item_transaction_history(%s,%s, %s)",[item_name_cap,from_date,to_date])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def item_detail_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_item_detail"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            item_name = data.get("item_name", "").strip()
            
            if not item_name:
                return JsonResponse({"error": gettext("Item name is required")}, status=400)
            
            item_name_cap = item_name.upper()

            with connection.cursor() as cursor:
                # An item kept by quantity is one row with how many are in stock.
                cursor.execute("SELECT * FROM auto_serial_items_item_stock(%s)" if auto_serial_items_enabled(request)
                               else "SELECT * FROM get_item_stock_by_name(%s)", [item_name_cap])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def serial_ledger_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_serial_ledger"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            serial = data.get("serial", "").strip()

            if not serial:
                return JsonResponse({"error": gettext("Serial is required")}, status=400)
            


            if not_typed(request, serial):  # a generated number is a serial nobody has
                return JsonResponse([], safe=False)

            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM get_serial_ledger(%s)", [serial])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()



            result = [dict(zip(columns, row)) for row in rows]


            return JsonResponse(result, safe=False)

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def serial_ledger_purchase_only_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_serial_ledger_purchase_only"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            serial = data.get("serial", "").strip()

            if not serial:
                return JsonResponse({"error": gettext("Serial is required")}, status=400)
            


            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM get_serial_ledger_purchase(%s)", [None if not_typed(request, serial) else serial])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()



            result = [dict(zip(columns, row)) for row in rows]


            return JsonResponse(result, safe=False)

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


@login_required
def serial_ledger_view_sale_price_hidden(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_last_purchasing"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            serial = data.get("serial", "").strip()

            if not serial:
                return JsonResponse({"error": gettext("Serial is required")}, status=400)
            


            with connection.cursor() as cursor:
                cursor.execute("SELECT serial_number, serial_comment, item_name, txn_date, particulars, reference, qty_in, qty_out, balance, party_name, purchase_price FROM get_serial_ledger(%s);", [None if not_typed(request, serial) else serial])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()



            result = [dict(zip(columns, row)) for row in rows]


            return JsonResponse(result, safe=False)

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)

@login_required
def serial_ledger_sale_only_view(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_serial_ledger_sale_only"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            serial = data.get("serial", "").strip()

            if not serial:
                return JsonResponse({"error": gettext("Serial is required")}, status=400)
            


            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM get_serial_ledger_sales(%s)", [None if not_typed(request, serial) else serial])
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()



            result = [dict(zip(columns, row)) for row in rows]


            return JsonResponse(result, safe=False)

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


@login_required
def items_last_purchasing(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_last_purchasing"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM item_last_purchase_view")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


@login_required
def items_last_sale(request):
    if not request.user.has_perm("auth.view_stock_reports_page") or not request.user.has_perm("auth.view_last_sale"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")
    
    if request.method == "GET":
        return render(request, "display_report_templates/stock_reports_template.html")

    elif request.method == "POST":
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM item_last_sale_view")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            result = [dict(zip(columns, row)) for row in rows]
            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


# # =============================================================================
# # VIEW 1 – Monthly Company Position
# # =============================================================================
 
# @login_required
# def monthly_position_report(request):
#     """
#     GET  → renders the monthly reports HTML page (left panel will activate this)
#     POST → calls monthly_company_position(p_as_of_date) and returns JSON
#     """
#     if not request.user.has_perm("auth.view_sale_wise_profit_report"):
#         messages.error(request, "Access Denied!")
#         return redirect("home:home")
 
#     if request.method == "GET":
#         return render(request, "display_report_templates/monthly_reports_template.html")
 
#     elif request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             as_of_date = data.get("as_of_date")
 
#             try:
#                 datetime.strptime(as_of_date, "%Y-%m-%d")
#             except (ValueError, TypeError):
#                 return JsonResponse({"error": "Invalid date format. Use YYYY-MM-DD."}, status=400)
 
#             with connection.cursor() as cursor:
#                 cursor.execute("SELECT monthly_company_position(%s)", [as_of_date])
#                 row = cursor.fetchone()
 
#             result = row[0] if row else None
#             if not result:
#                 return JsonResponse({"error": "No data found."}, status=404)
 
#             return JsonResponse(result, safe=False)
 
#         except IntegrityError as e:
#             return JsonResponse({"error": f"Database error: {str(e)}"}, status=500)
#         except Exception as e:
#             return JsonResponse({"error": f"Unexpected error: {str(e)}"}, status=500)
 
#     return JsonResponse({"error": "Method not allowed"}, status=405)
 
 
# # =============================================================================
# # VIEW 2 – Monthly Income Statement
# # =============================================================================
 
# @login_required
# def monthly_income_report(request):
#     """
#     GET  → renders the monthly reports HTML page
#     POST → calls monthly_income_statement(from, to) and returns JSON
#     """
#     if not request.user.has_perm("auth.view_sale_wise_profit_report"):
#         messages.error(request, "Access Denied!")
#         return redirect("home:home")
 
#     if request.method == "GET":
#         return render(request, "display_report_templates/monthly_reports_template.html")
 
#     elif request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             from_date = data.get("from_date")
#             to_date = data.get("to_date")
 
#             try:
#                 datetime.strptime(from_date, "%Y-%m-%d")
#                 datetime.strptime(to_date, "%Y-%m-%d")
#             except (ValueError, TypeError):
#                 return JsonResponse({"error": "Invalid date format. Use YYYY-MM-DD."}, status=400)
 
#             with connection.cursor() as cursor:
#                 cursor.execute("SELECT monthly_income_statement(%s, %s)", [from_date, to_date])
#                 row = cursor.fetchone()
 
#             result = row[0] if row else None
#             if not result:
#                 return JsonResponse({"error": "No data found."}, status=404)
 
#             return JsonResponse(result, safe=False)
 
#         except IntegrityError as e:
#             return JsonResponse({"error": f"Database error: {str(e)}"}, status=500)
#         except Exception as e:
#             return JsonResponse({"error": f"Unexpected error: {str(e)}"}, status=500)
 
#     return JsonResponse({"error": "Method not allowed"}, status=405)


"""
Views for the two new monthly reports.
Add these functions to accountsReports/views.py
(also add them to the imports in urls.py)

New URL names (unique, won't conflict):
  monthly_position_report   -> /accountsReports/monthly-position/
  monthly_income_report     -> /accountsReports/monthly-income/
"""




# =============================================================================
# VIEW 1 – Monthly Company Position
# =============================================================================

@login_required
def monthly_position_report(request):
    """
    GET  → renders the monthly reports HTML page (left panel will activate this)
    POST → calls monthly_company_position(p_as_of_date) and returns JSON
    """
    if not request.user.has_perm("auth.view_sale_wise_profit_report"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(request, "display_report_templates/monthly_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            as_of_date = data.get("as_of_date")

            try:
                datetime.strptime(as_of_date, "%Y-%m-%d")
            except (ValueError, TypeError):
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)

            with connection.cursor() as cursor:
                cursor.execute("SELECT monthly_company_position(%s)", [as_of_date])
                row = cursor.fetchone()

            result = row[0] if row else None
            if not result:
                return JsonResponse({"error": gettext("No data found.")}, status=404)

            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)


# =============================================================================
# VIEW 2 – Monthly Income Statement
# =============================================================================

@login_required
def monthly_income_report(request):
    """
    GET  → renders the monthly reports HTML page
    POST → calls monthly_income_statement(from_date, to_date) and returns JSON.
           Sales, Purchases and Expenses are auto-calculated for the period
           (Pakistan model: Profit/Loss = Sales − Purchases − Expenses).
           A company with automatic serials gets auto_serial_income_statement,
           with the cost of the goods sold in place of purchases; so does a
           company that keeps some items by quantity.
    """
    if not request.user.has_perm("auth.view_sale_wise_profit_report"):
        messages.error(request, gettext("Access Denied!"))
        return redirect("home:home")

    if request.method == "GET":
        return render(request, "display_report_templates/monthly_reports_template.html")

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            from_date = data.get("from_date")
            to_date   = data.get("to_date")

            try:
                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date, "%Y-%m-%d")
            except (ValueError, TypeError):
                return JsonResponse({"error": gettext("Invalid date format. Use YYYY-MM-DD.")}, status=400)

            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT auto_serial_income_statement(%s, %s)"
                    if auto_serials_enabled(request) or auto_serial_items_enabled(request)
                    else "SELECT monthly_income_statement(%s, %s)",
                    [from_date, to_date]
                )
                row = cursor.fetchone()

            result = row[0] if row else None
            if not result:
                return JsonResponse({"error": gettext("No data found.")}, status=404)

            return JsonResponse(result, safe=False)

        except IntegrityError as e:
            return JsonResponse({"error": gettext('Database error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)
        except Exception as e:
            return JsonResponse({"error": gettext('Unexpected error: %(value0)s') % {'value0': f'{str(e)}'}}, status=500)

    return JsonResponse({"error": gettext("Method not allowed")}, status=405)



# @login_required
# def items_last_purchasing(request):
#     if not request.user.has_perm("auth.view_accounts_reports_page"):
#         messages.error(request, "Access Denied!")
#         return redirect("home:home")
    
#     if request.method == "GET":
#         return render(request, "display_report_templates/stock_reports_template.html")

#     elif request.method == "POST":
#         try:
#             with connection.cursor() as cursor:
#                 cursor.execute("SELECT * FROM item_last_purchase_view")  # or your view call
#                 row = cursor.fetchone()
#                 print(row)
#             # The function/view returns JSON — parse it if needed
#             result_json = row[0] if row else None
#             print(result_json,'----')
#             if not result_json:
#                 return JsonResponse({"error": "No data found."}, status=404)
#             print(result_json,'----')
#             return JsonResponse(result_json, safe=False)

#         except IntegrityError as e:
#             return JsonResponse({"error": f"Database error: {str(e)}"}, status=500)
#         except Exception as e:
#             return JsonResponse({"error": f"Unexpected error: {str(e)}"}, status=500)

#     return JsonResponse({"error": "Method not allowed"}, status=405)
