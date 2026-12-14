/* Automatic serials on the reports pages: what a company that never sees a serial needs.
 *
 * Loaded only for such a company (templates/auto_serials/reports.html). Its reports come by
 * item and line from the server; this names their new columns on the stock reports page and
 * gives Sale-wise Profit its columns by line on the sales reports page.
 */
(function (root) {
  "use strict";

  const LABELLED = ["bill_id", "bill_date", "pieces", "purchase_value", "document_id", "serial_note"];

  // The stock reports' column names, with the company's new columns named in the page's language.
  function columnLabel(base, labels) {
    return function (key) {
      return LABELLED.indexOf(key) >= 0 && labels[key] ? labels[key] : base(key);
    };
  }

  // Sale-wise Profit by line: the report's own columns where they stay, the serial typed on the
  // line in place of the serial number, and the invoice and quantity added. Text cells are escaped.
  function saleWiseColumns(columns, labels) {
    const own = {};
    columns.forEach(function (column) { own[column.k] = column; });
    const text = function (key) { return Object.assign({}, own[key], { t: "text" }); };
    return [
      own.sale_date,
      { k: "invoice_id", label: labels.invoice_id },
      text("item_name"),
      { k: "serial_note", label: labels.serial_note, t: "text" },
      text("customer_name"),
      { k: "quantity", label: labels.quantity, t: "int" },
      own.sale_price, own.purchase_price, own.profit_loss, own.profit_loss_percent,
      text("vendor_name"),
    ].filter(Boolean);
  }

  function escaped(value) {
    return String(value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch];
    });
  }

  // A text cell, escaped; any other cell as the page draws it.
  function textCell(base) {
    return function (column, value) {
      if (column.t !== "text") return base(column, value);
      return `<td>${value === null || value === undefined || value === "" ? "—" : escaped(value)}</td>`;
    };
  }

  const api = { LABELLED: LABELLED, columnLabel: columnLabel, saleWiseColumns: saleWiseColumns, escaped: escaped,
                textCell: textCell };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.AutoSerialReports = api;

  const node = document.getElementById("auto-serials-reports-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const labels = data.labels || {};
  if (data.page === "stock" && typeof root.financeeColumnLabel === "function") {
    root.financeeColumnLabel = columnLabel(root.financeeColumnLabel, labels);
  }
  // REPORTS and fmtCell are the sales reports page's own (static/js/sales_reports.js).
  if (data.page === "sales" && typeof REPORTS !== "undefined" && REPORTS.sale_wise) {
    if (REPORTS.summary) REPORTS.summary.sub = labels.summary_sub;
    REPORTS.sale_wise.sub = labels.sale_wise_sub;
    REPORTS.sale_wise.columns = saleWiseColumns(REPORTS.sale_wise.columns, labels);
    REPORTS.sale_wise.totals = ["quantity"].concat(REPORTS.sale_wise.totals || []);
    if (typeof root.fmtCell === "function") root.fmtCell = textCell(root.fmtCell);
  }
})(typeof window !== "undefined" ? window : globalThis);
