/* ============================================================
   report_table.js — a report's table as a PDF and as a list for
   Excel, for the phone app

   The website makes these files out of the table on its page
   (static/js/accounts_reports.js and stock_reports.js, #download_pdf and
   #download_csv; static/js/invoice_lists.js). This makes the same files out
   of the rows themselves. tests/test_phone_app.js holds each equal to the
   website's, call by call.

   FinanceeReportTable.pdf(jsPDF, table)
   FinanceeReportTable.csv(table)
     table   {look: "accounts" or "stock", title, about,
             filters: [[name, a text, or {day} for a date]],
             head: [a text, or {key} for a column the website has a name for],
             rows: [[text]], foot: [[a text, or {content, colSpan}]]}
     footCsv the foot as a spreadsheet reads it; without it the list has none,
             as the website's accounts reports
     csvRows the rows, where a spreadsheet reads them otherwise
     after   tables under it: [{gap: from the last one, head, rows,
             right: the columns to the right, wide: {column: its width}}]
     csvAfter  and the rows of the list that say the same
   FinanceeReportTable.list(jsPDF, list)
     list    what FinanceePdf.build is given (static/js/report_pdf.js), with
             figures: the columns that hold one, the last row being the total
   FinanceeReportTable.cells(rows)   a list for Excel with every cell quoted
   ============================================================ */

(function (root, factory) {
  const api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.FinanceeReportTable = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const LOOKS = {
    accounts: {
      page: "p", side: 36, band: [37, 99, 235], strip: [239, 246, 255],
      head: { fillColor: [30, 58, 128], textColor: [255, 255, 255], fontStyle: "bold", fontSize: 8, cellPadding: 6 },
      body: { fontSize: 8, textColor: [30, 41, 59], cellPadding: 5, lineColor: [226, 232, 240] },
      every: { fillColor: [248, 250, 252] },
      foot: { fillColor: [239, 246, 255], textColor: [30, 58, 128], fontSize: 8, fontStyle: "bold", cellPadding: 6 },
    },
    stock: {
      page: "l", side: 28, band: [5, 150, 105], strip: [236, 253, 245],
      head: { fillColor: [4, 120, 87], textColor: [255, 255, 255], fontStyle: "bold", fontSize: 7.5, cellPadding: 5 },
      body: { fontSize: 7.5, textColor: [30, 41, 59], cellPadding: 4, lineColor: [226, 232, 240] },
      every: { fillColor: [240, 253, 250] },
      foot: { fillColor: [236, 253, 245], textColor: [30, 41, 59], fontStyle: "bold", fontSize: 7.5, cellPadding: 4,
              lineColor: [226, 232, 240], lineWidth: 0.1 },
    },
  };

  const named = (head) => head.map((one) => (typeof one === "string" ? one : root.financeeColumnLabel(one.key)));
  const date = (day) => day.toLocaleDateString(root.financeeDisplayLocale(), { day: "2-digit", month: "short", year: "numeric" });
  const said = (table) => (table.filters || []).map(([name, value]) => `${name}: ${value.day ? date(new Date(`${value.day}T00:00:00`)) : value}`);

  function pdf(JsPDF, table) {
    const look = LOOKS[table.look], foot = table.foot || [];
    const doc = new JsPDF(table.page || look.page, "pt", "a4");
    if (root.FinanceePdfText) root.FinanceePdfText.attach(doc);
    const width = doc.internal.pageSize.width, height = doc.internal.pageSize.height, right = { align: "right" };
    const today = date(new Date());

    function top(page, pages) {
      doc.setFillColor(...look.band);
      doc.rect(0, 0, width, 38, "F");
      doc.setFont("helvetica", "bold"); doc.setFontSize(13); doc.setTextColor(255, 255, 255);
      doc.text(root.financeeCompany ? root.financeeCompany(doc, width - 100 - doc.getTextWidth(table.title)) : "Financee", 36, 25);
      doc.setFont("helvetica", "normal"); doc.setFontSize(10);
      doc.text(table.title, width - 36, 25, right);
      doc.setFillColor(...look.strip);
      doc.rect(0, 38, width, 26, "F");
      doc.setFont("helvetica", "italic"); doc.setFontSize(8); doc.setTextColor(71, 85, 105);
      doc.text([table.about, ...said(table)].filter(Boolean).join("   ·   "), 36, 55);
      doc.setFont("helvetica", "normal");
      doc.text(root.financeeFormat("Generated: %(value0)s   Page %(value1)s of %(value2)s", { value0: today, value1: page, value2: pages }),
        width - 36, 55, right);
      doc.setDrawColor(203, 213, 225); doc.setLineWidth(0.5);
      doc.line(0, 64, width, 64);
    }

    function bottom(page, pages) {
      const y = height - 18;
      doc.setDrawColor(226, 232, 240); doc.setLineWidth(0.4);
      doc.line(36, y - 7, width - 36, y - 7);
      doc.setFont("helvetica", "normal"); doc.setFontSize(7.5); doc.setTextColor(148, 163, 184);
      doc.text(root.financeeGettext("Financee  —  Confidential"), 36, y + 2);
      doc.text(root.financeeFormat("Page %(value0)s of %(value1)s", { value0: page, value1: pages }), width - 36, y + 2, right);
    }

    doc.autoTable({
      head: [named(table.head)], body: table.rows, startY: 72, theme: "grid",
      margin: { left: look.side, right: look.side, top: 72, bottom: 32 },
      headStyles: look.head, bodyStyles: look.body, alternateRowStyles: look.every,
      ...(foot.length && { foot, showFoot: "lastPage", footStyles: look.foot }),
      didDrawPage: (page) => top(page.pageNumber, "…"),
    });
    for (const { gap, head, rows, right: figures = [], wide = {} } of table.after || []) {
      const columnStyles = Object.fromEntries([...figures.map((column) => [column, { halign: "right" }]),
        ...Object.entries(wide).map(([column, cellWidth]) => [column, { cellWidth }])]);
      doc.autoTable({
        head: [head], body: rows, startY: doc.lastAutoTable.finalY + gap, theme: "grid",
        margin: { left: look.side, right: look.side, top: 72, bottom: 32 }, headStyles: look.head, bodyStyles: look.body,
        ...(Object.keys(columnStyles).length && { columnStyles }),
      });
    }
    const pages = doc.internal.getNumberOfPages();
    for (let page = 1; page <= pages; page++) { doc.setPage(page); top(page, pages); bottom(page, pages); }
    return doc;
  }

  function csv(table) {
    const cell = (text) => (/[,"\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text);
    return [
      [root.financeeFormat("%(value0)s Report", { value0: table.title })],
      ...said(table).map((one) => [one]),
      [root.financeeGettext("Generated: ") + new Date().toLocaleString(root.financeeDisplayLocale())],
      [],
      named(table.head),
      ...[...(table.csvRows || table.rows), ...(table.footCsv || []), ...(table.csvAfter || [])].map((row) => row.map(cell)),
    ].map((row) => row.join(",")).join("\n");
  }

  /* Heads of figures stand over them, and the last row is the total. */
  function list(JsPDF, { figures, ...given }) {
    const last = given.body.length - 1;
    return root.FinanceePdf.build({
      ...given, jsPDF: JsPDF,
      columnStyles: Object.fromEntries(given.head.map((_, column) => [column, { halign: figures.includes(column) ? "right" : "left" }])),
      didParseCell(cell) {
        if (cell.section === "head" && figures.includes(cell.column.index)) cell.cell.styles.halign = "right";
        if (cell.section === "body" && cell.row.index === last) cell.cell.styles.fontStyle = "bold";
      },
    });
  }

  /* A name that begins like a formula is no formula to a spreadsheet. */
  function cells(rows) {
    return rows.map((row) => row.map((value) => {
      const text = typeof value === "string" && /^[=+\-@\t\r]/.test(value) ? `'${value}` : String(value == null ? "" : value);
      return `"${text.replace(/"/g, '""')}"`;
    }).join(",")).join("\n");
  }

  return { pdf, csv, list, cells };
});
