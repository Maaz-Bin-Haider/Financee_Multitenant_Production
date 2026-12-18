/* Automatic serials on the reports pages: what a company that never sees a serial needs.
 *
 * Loaded only for such a company (templates/auto_serials/reports.html). Its reports come by
 * item and line from the server; this names their new columns on the stock reports page and
 * adds Stock Worth's totals under its last row, gives Sale-wise Profit its columns by line on
 * the sales reports page, and shows the Income Statement on the monthly reports page with the
 * cost of the goods sold in place of purchases.
 */
(function (root) {
  "use strict";

  const LABELLED = ["bill_id", "bill_date", "pieces", "purchase_value", "final_cost_per_piece", "document_id",
                    "serial_note"];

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

  // Stock Worth's totals: the pieces and the amounts of every bill line added up, in the
  // table's own columns, with `label` in the first. Prices of one piece are not added. Amounts
  // are added in paisa so no fraction is lost. Null for any other report's rows.
  const COUNTED = ["quantity", "pieces"];
  const ADDED = ["purchase_value", "linked_expenses", "final_cost"];
  function worthTotals(rows, label) {
    if (!rows || !rows.length || !("bill_id" in rows[0]) || !("purchase_value" in rows[0])) return null;
    return Object.keys(rows[0]).map(function (key, index) {
      if (COUNTED.indexOf(key) >= 0) {
        return String(rows.reduce(function (sum, row) { return sum + (parseInt(row[key], 10) || 0); }, 0));
      }
      if (ADDED.indexOf(key) >= 0) {
        const paisa = rows.reduce(function (sum, row) { return sum + Math.round((Number(row[key]) || 0) * 100); }, 0);
        return (paisa / 100).toFixed(2);
      }
      return index === 0 ? label : "";
    });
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

  // The Income Statement's sections above its expenses: each a title and rows of label, value
  // and how the row shows ("less" in brackets, "sub" as a subtotal). The cost of the goods sold
  // stands where purchases stood, with the gross profit under it.
  function incomeSections(report, labels, gettext) {
    return [
      { title: gettext("Sales"), rows: [
        [gettext("Gross Sales"), report.sales_gross, ""],
        [gettext("Less: Sales Returns"), report.sales_returns, "less"],
        [gettext("Total Sales"), report.total_sales, "sub"],
      ] },
      { title: labels.cogs, rows: [
        [labels.cogs_gross, report.cogs_gross, ""],
        [labels.cogs_returns, report.cogs_returns, "less"],
        [labels.total_cogs, report.total_cogs, "sub"],
        [gettext("Gross Profit"), report.gross_profit, "sub"],
      ] },
    ];
  }

  // The Income Statement as the monthly reports page draws its own, with the sections above.
  // `page` holds the page's own gettext, number and date formats and whether PDFs are on.
  function incomeHtml(report, labels, page) {
    const t = page.gettext;
    const amount = function (row) { return row[2] === "less" ? "(" + page.fmt(row[1]) + ")" : page.fmt(row[1]); };
    // Amounts keep to the line's end, so they form one column in a right-to-left language too.
    const rowHtml = function (row) {
      return `<tr${row[2] === "sub" ? ' class="mpr-subtotal"' : ""}><td>${escaped(row[0])}</td>`
        + `<td style="text-align:end">${amount(row)}</td></tr>`;
    };
    const section = function (title, rows) {
      return `<div class="mpr-income-section">
          <div class="mpr-income-section-title">${escaped(title)}</div>
          <table class="mpr-income-table">${rows}</table>
        </div>`;
    };
    const expenses = (report.expenses || []).map(function (e) { return rowHtml([e.category, e.amount, ""]); }).join("")
      || `<tr><td colspan="2" style="text-align:center;color:#94a3b8;">${escaped(t("No expenses"))}</td></tr>`;
    const isProfit = (report.profit_loss || 0) >= 0;
    const tools = page.pdf ? `
      <button class="mpr-toolbar-btn mpr-btn-print" onclick="mprPrintIncome()"><i class="fa-solid fa-print"></i> ${escaped(t("Print"))}</button>
      <button class="mpr-toolbar-btn mpr-btn-pdf" onclick="mprPdfIncome()"><i class="fa-solid fa-file-pdf"></i> PDF</button>` : "";
    return `
    <div class="mpr-toolbar">${tools}
    </div>

    <div class="mpr-report-card" id="mpr-income-card">
      <p class="mpr-report-title">${escaped(t("Income Statement"))}</p>
      <p class="mpr-report-subtitle">${escaped(page.fmtDate(report.from_date) + " – " + page.fmtDate(report.to_date))}</p>

      <div class="mpr-income-block">
        ${incomeSections(report, labels, t).map(function (s) { return section(s.title, s.rows.map(rowHtml).join("")); }).join("")}
        ${section(t("Expenses"), expenses + rowHtml([t("Total Expenses"), report.total_expenses, "sub"]))}

        <div class="mpr-income-banner ${isProfit ? "" : "mpr-loss"}">
          <span class="mpr-income-banner-label">${escaped((isProfit ? t("Net Profit") : t("Net Loss")) + " " + labels.profit_formula)}</span>
          <span class="mpr-income-banner-value">${page.fmt(report.profit_loss)}</span>
        </div>
      </div>
    </div>`;
  }

  // The Income Statement's PDF, as the page makes its own, with the sections above.
  function incomePdf(report, labels, page) {
    const t = page.gettext;
    const doc = new root.jspdf.jsPDF();
    if (typeof root.FinanceePdfText !== "undefined") root.FinanceePdfText.attach(doc);
    doc.setFontSize(15); doc.text(t("Income Statement"), 14, 18);
    doc.setFontSize(10);
    doc.text(page.fmtDate(report.from_date) + " to " + page.fmtDate(report.to_date), 14, 25);
    const body = [];
    incomeSections(report, labels, t).forEach(function (s) {
      s.rows.forEach(function (row) {
        body.push([row[0], row[2] === "less" ? "(" + page.fmt(row[1]) + ")" : page.fmt(row[1])]);
      });
    });
    doc.autoTable({ startY: 32, body: body, theme: "grid" });
    doc.autoTable({
      startY: doc.lastAutoTable.finalY + 6, head: [[t("Expense"), t("Amount")]],
      body: (report.expenses || []).map(function (e) { return [e.category, page.fmt(e.amount)]; })
        .concat([[t("Total Expenses"), page.fmt(report.total_expenses)]]),
      theme: "grid", headStyles: { fillColor: [100, 116, 139] }
    });
    doc.autoTable({
      startY: doc.lastAutoTable.finalY + 6,
      body: [[((report.profit_loss || 0) >= 0 ? t("Net Profit") : t("Net Loss")) + " " + labels.profit_formula,
              page.fmt(report.profit_loss)]],
      theme: "plain", styles: { fontStyle: "bold", fontSize: 12 }
    });
    doc.save("income_statement_" + report.from_date + "_" + report.to_date + ".pdf");
    if (root.FinanceeActivity) root.FinanceeActivity.exported("pdf");
  }

  const api = { LABELLED: LABELLED, columnLabel: columnLabel, saleWiseColumns: saleWiseColumns, escaped: escaped,
                textCell: textCell, incomeSections: incomeSections, incomeHtml: incomeHtml, worthTotals: worthTotals };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.AutoSerialReports = api;

  const node = document.getElementById("auto-serials-reports-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const labels = data.labels || {};
  if (data.page === "stock" && typeof root.financeeColumnLabel === "function") {
    root.financeeColumnLabel = columnLabel(root.financeeColumnLabel, labels);
  }
  // The page draws PDF and CSV buttons above its table, and each report adds its own beside the
  // search box (injectToolbar): the company sees one set.
  if (data.page === "stock") {
    const extra = document.querySelector(".right-panel > .table-actions");
    if (extra) extra.style.display = "none";
  }
  // renderTable and selectReport are the stock reports page's own (static/js/stock_reports.js).
  // Stock Worth gets its totals in the table's footer, which the page's PDF and CSV take while
  // every row shows; the footer hides while the filter leaves rows out, since it adds them all.
  if (data.page === "stock" && typeof root.renderTable === "function") {
    const drop = function () {
      const foot = document.querySelector("#reportTable tfoot.auto-serial-totals");
      if (foot) foot.remove();
    };
    const ownRender = root.renderTable;
    root.renderTable = function (rows) {
      drop();
      const drawn = ownRender.apply(this, arguments);
      const totals = worthTotals(rows, root.financeeGettext ? root.financeeGettext("Total") : "Total");
      const sheet = document.getElementById("reportTable");
      if (totals && sheet) {
        const foot = sheet.createTFoot();
        foot.className = "auto-serial-totals";
        const line = foot.insertRow();
        totals.forEach(function (text) { line.insertCell().textContent = text; });
      }
      return drawn;
    };
    if (typeof root.selectReport === "function") {
      const ownSelect = root.selectReport;
      root.selectReport = function () { drop(); return ownSelect.apply(this, arguments); };
    }
    document.addEventListener("input", function (event) {
      const foot = document.querySelector("#reportTable tfoot.auto-serial-totals");
      if (foot && event.target && event.target.id === "tableSearch") {
        foot.hidden = Boolean(document.querySelector("#reportBody tr.filtered-out"));
      }
    });
  }
  // REPORTS and fmtCell are the sales reports page's own (static/js/sales_reports.js).
  if (data.page === "sales" && typeof REPORTS !== "undefined" && REPORTS.sale_wise) {
    if (REPORTS.summary) REPORTS.summary.sub = labels.summary_sub;
    REPORTS.sale_wise.sub = labels.sale_wise_sub;
    REPORTS.sale_wise.columns = saleWiseColumns(REPORTS.sale_wise.columns, labels);
    REPORTS.sale_wise.totals = ["quantity"].concat(REPORTS.sale_wise.totals || []);
    if (typeof root.fmtCell === "function") root.fmtCell = textCell(root.fmtCell);
  }
  // mprRenderIncome, mprPdfIncome, mprFmt, mprFmtDate and _mprLastData are the monthly reports
  // page's own (static/js/monthly_reports.js). A report with the cost of the goods sold is drawn
  // here; any other goes to the page's own functions.
  if (data.page === "monthly" && typeof root.mprRenderIncome === "function") {
    const ownRender = root.mprRenderIncome;
    const ownPdf = root.mprPdfIncome;
    const page = function () {
      return { gettext: root.financeeGettext, fmt: root.mprFmt, fmtDate: root.mprFmtDate,
               pdf: !(root.financeeFeatureEnabled && !root.financeeFeatureEnabled("pdf_export", "reports")) };
    };
    root.mprRenderIncome = function (report) {
      if (!report || report.cost_basis !== "sold") return ownRender(report);
      document.getElementById("mpr-output").innerHTML = incomeHtml(report, labels, page());
    };
    root.mprPdfIncome = function () {
      const report = typeof _mprLastData !== "undefined" ? _mprLastData : null;
      if (!report || report.cost_basis !== "sold") return ownPdf();
      if (!page().pdf) return;
      incomePdf(report, labels, page());
    };
  }
})(typeof window !== "undefined" ? window : globalThis);
