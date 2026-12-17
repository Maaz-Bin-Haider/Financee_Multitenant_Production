"""The documents before the latest 20 of a History popup, twenty at a time."""

from .typed_values import link_number

PAGE = 20
SUMMARIES = ("get_sales_summary", "get_purchase_summary", "get_sales_return_summary", "get_purchase_return_summary")


def latest_documents(cursor, request, summary):
    """Run the summary for the 20 documents after the first ``?skip=`` of the list, newest first."""
    if summary not in SUMMARIES:
        raise ValueError(summary)
    skip = link_number(request, "skip", 0)
    if not skip:
        cursor.execute(f"SELECT {summary}()")
        return
    # A summary of a period lists all its documents in the same order.
    cursor.execute(
        f"SELECT COALESCE(json_agg(document ORDER BY place), '[]'::json) "
        f"FROM json_array_elements({summary}('1900-01-01', '9999-12-31')) WITH ORDINALITY listed(document, place) "
        f"WHERE place > %s AND place <= %s", [skip, skip + PAGE])
