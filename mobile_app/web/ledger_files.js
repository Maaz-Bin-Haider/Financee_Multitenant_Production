/* ============================================================
   ledger_files.js — the files of a Detailed Ledger, for the phone app

   The website's own script draws both PDFs (static/js/detailed_ledger2.js,
   downloadLedger2PDF). It is a page's script: it looks for the page when it
   loads, reads what the page has shown, and saves the file itself. This gives
   it what it looks for and keeps the document instead. The list for Excel it
   can only download, so that is made again here.
   tests/test_phone_app.js holds all three equal to the website's.

   FinanceeLedgerFiles.pdf(jsPDF, ledger, details)
   FinanceeLedgerFiles.csv(ledger)
     ledger  {rows: the server's, party, from, to}
   ============================================================ */

(function (root, factory) {
  const api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.FinanceeLedgerFiles = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  // It ends by waiting for its page, which is not there.
  root.$ = root.$ || (() => ({ ready() {} }));

  const size = (value) => parseFloat(value || 0);

  /* As renderDetailedLedger2 leaves it for the files: the balance brought
     forward comes first, and is in no total. */
  function shown({ rows, party, from, to }) {
    const opening = rows[0].journal_id === null ? rows[0] : null, entries = opening ? rows.slice(1) : rows;
    return {
      rows: opening ? [{ ...opening, type: root.financeeGettext("Opening Balance"),
        description: root.financeeGettext("Opening Balance (brought forward)") }, ...entries] : entries,
      partyName: party, fromDate: from, toDate: to,
      totalDebit: entries.reduce((sum, row) => sum + size(row.debit), 0),
      totalCredit: entries.reduce((sum, row) => sum + size(row.credit), 0),
      closingBal: size(rows[rows.length - 1].running_balance),
    };
  }

  function pdf(JsPDF, ledger, details) {
    const library = root.jspdf;
    let made;
    function Kept(...how) {
      made = new JsPDF(...how);
      made.save = () => made;
      return made;
    }
    root._ledger2Data = shown(ledger);
    root.jspdf = { ...library, jsPDF: Kept };
    try {
      root.downloadLedger2PDF(details);
    } finally {
      root.jspdf = library;
      delete root._ledger2Data;
    }
    return made;
  }

  function csv(ledger) {
    const { rows, partyName, fromDate, toDate } = shown(ledger), say = root.financeeGettext;
    return [
      [say("Party Ledger"), partyName],
      ["Period", root.financeeFormat("%(value0)s to %(value1)s", { value0: fromDate, value1: toDate })],
      [],
      ["Date", say("Journal ID"), "Type", "Description", "Debit", "Credit", "Balance", "Dr/Cr"],
      ...rows.map((row) => {
        const details = root.parseInvoiceDetails(row.invoice_details), balance = size(row.running_balance);
        return [row.entry_date || "", row.journal_id || "", (details ? details.type : row.type) || "", row.description || "",
          size(row.debit) > 0 ? row.debit : "", size(row.credit) > 0 ? row.credit : "",
          Math.abs(balance).toFixed(2), balance > 0 ? "Dr" : balance < 0 ? "Cr" : ""];
      }),
    ].map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\n");
  }

  return { pdf, csv };
});
