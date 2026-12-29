#!/usr/bin/env python3
"""Run the whole tests/suite/ suite and aggregate results.

Each test file is executed as its own process (the SQL-layer modules run per
tenant via the harness; test_http.py boots Django), so one module's Django
import or connection state never affects another.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec web python tests/suite/run_all.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

MODULES = [
    "test_parties.py",
    "test_items.py",
    "test_purchases.py",
    "test_sales.py",
    "test_returns.py",
    "test_return_dates.py",
    "test_undo_order.py",
    "test_split_payments.py",
    "test_split_payments_http.py",
    "test_cash_movement.py",
    "test_corrections.py",
    "test_entry_groups.py",
    "test_entry_groups_http.py",
    "test_saving_screens_http.py",
    "test_invoice_pdf_http.py",
    "test_invoice_lists_http.py",
    "test_invoice_allocations.py",
    "test_invoice_allocations_http.py",
    "test_invoice_allocation_switch.py",
    "test_landed_cost.py",
    "test_landed_cost_switch.py",
    "test_landed_cost_http.py",
    "test_landed_cost_reports_http.py",
    "test_landed_cost_purchase_shipping.py",
    "test_landed_cost_lifecycle.py",
    "test_stock_locations.py",
    "test_stock_locations_switch.py",
    "test_stock_locations_http.py",
    "test_stock_locations_transfer_http.py",
    "test_stock_locations_reports_http.py",
    "test_stock_locations_matrix.py",
    "test_stock_party_rules.py",
    "test_plain_refusals_http.py",
    "test_auto_serials.py",
    "test_auto_serials_switch.py",
    "test_auto_serials_http.py",
    "test_auto_serials_sale_http.py",
    "test_auto_serials_returns_http.py",
    "test_auto_serials_reports_http.py",
    "test_auto_serials_company_http.py",
    "test_auto_serial_items.py",
    "test_auto_serial_items_http.py",
    "test_auto_serial_items_sale_http.py",
    "test_auto_serial_items_returns_http.py",
    "test_auto_serial_items_reports_http.py",
    "test_auto_serial_items_switch.py",
    "test_auto_serial_items_company_http.py",
    "test_opening.py",
    "test_owner_equity.py",
    "test_month_close.py",
    "test_daily_closing.py",
    "test_daily_closing_http.py",
    "test_reports.py",
    "test_report_figures.py",
    "test_report_rows.py",
    "test_expense_report.py",
    "test_attachments.py",
    "test_document_files_http.py",
    "test_drafts.py",
    "test_subscription.py",
    "test_mobile_app.py",
    "test_mobile_sale_http.py",
    "test_mobile_purchase_http.py",
    "test_mobile_returns_http.py",
    "test_mobile_opening_stock_http.py",
    "test_mobile_vouchers_http.py",
    "test_mobile_links_http.py",
    "test_mobile_drafts_http.py",
    "test_mobile_transfers_http.py",
    "test_mobile_masters_http.py",
    "test_mobile_reports_http.py",
    "test_mobile_stock_reports_http.py",
    "test_mobile_rare_jobs_http.py",
    "test_mobile_files_http.py",
    "test_mobile_apart_http.py",
    "test_mobile_doors_http.py",
    "test_mobile_offline_http.py",
    "test_subscription_emails.py",
    "test_report_email.py",
    "test_spotlight.py",
    "test_team_activity.py",
    "test_feature_flags.py",
    "test_admin_module_switches.py",
    "test_admin_panel.py",
    "test_company_metadata.py",
    "test_company_setup.py",
    "../phase1_serial_only_creation.py",
    "../phase2_serial_runtime_removal.py",
    "../phase24_serial_matrix.py",
    "../phase25_four_company_isolation.py",
    "test_http.py",
]


def main():
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", "/app")
    results = []
    for mod in MODULES:
        path = os.path.join(HERE, mod)
        print(f"\n########## {mod} ##########")
        proc = subprocess.run([sys.executable, path], env=env)
        results.append((mod, proc.returncode))

    print("\n" + "#" * 78)
    print("SUITE SUMMARY")
    print("#" * 78)
    failed = [m for m, rc in results if rc != 0]
    for mod, rc in results:
        print(f"  {'PASS' if rc == 0 else 'FAIL'}  {mod}")
    if failed:
        print(f"\n{len(failed)} module(s) failed: {', '.join(failed)}")
        return 1
    print("\nALL MODULES PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
