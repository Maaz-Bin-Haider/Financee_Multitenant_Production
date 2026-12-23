/* ============================================================
   ledger_files.js — the files of a Detailed Ledger, for the phone app

   The website's own script draws both PDFs (static/js/detailed_ledger2.js,
   downloadLedger2PDF). It is a page's script: it looks for the page when it
   loads, reads what the page has shown, and saves the file itself. This gives
   it what it looks for and keeps the document instead, without the signs no
   PDF can print. The list for Excel it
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

  /* A PDF's own font has no arrows: the website's come out as other signs. */
  const printed = (text) => text.replace(/  \u2192  /g, "  \u2013  ").replace(/^[\u2022\u2190-\u2bff]\s+/, "");

  function pdf(JsPDF, ledger, details) {
    const library = root.jspdf;
    let made;
    function Kept(...how) {
      made = new JsPDF(...how);
      made.save = () => made;
      const written = made.text;
      made.text = (text, ...rest) => written.call(made, typeof text === "string" ? printed(text) : text, ...rest);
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
    if (root.financeeCompany) company(made, root.financeeFormat("Party Ledger  —  %(value0)s", { value0: ledger.party }));
    return made;
  }

  /* On the first page, across from the heading: the website's names none. */
  function company(doc, heading) {
    const width = doc.internal.pageSize.width;
    doc.setPage(1);
    doc.setFont("helvetica", "bold"); doc.setFontSize(14); doc.setTextColor(255, 255, 255);
    const room = width - 56 - doc.getTextWidth(heading);
    doc.setFontSize(11);
    if (room > 60) doc.text(root.financeeCompany(doc, room), width - 18, 22, { align: "right" });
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
