var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeHtml = function (message) { return financeeGettext(message).replace(/[&<>"']/g, function (ch) { return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]; }); };
var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
/* ============================================================
   STOCK REPORTS  —  JavaScript  (v3-final)
   • Compact filter forms for all report types
   • Post-render table search/filter with row count
   • Professional branded PDF (green header)
   • CSV exports visible rows only
   ============================================================ */

let _rMeta = { title: financeeGettext("Stock Report"), subtitle: "", filters: {} };

// ═══════════════════════════════════════════
// UTILITIES
// ═══════════════════════════════════════════
function getCSRFToken() {
  for (let c of decodeURIComponent(document.cookie).split(";")) {
    c = c.trim();
    if (c.startsWith("csrftoken=")) return c.slice("csrftoken=".length);
  }
  return "";
}

function showLoader(msg = "Loading…") {
  // Swal.fire({ title: msg, didOpen: () => Swal.showLoading(), allowOutsideClick: false });
  Alerts.loading(msg);
}

function fmt(date) {
  if (!date) return "—";
  return new Date(date).toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"), { day: "2-digit", month: "short", year: "numeric" });
}

// ═══════════════════════════════════════════
// REPORT SELECTOR
// ═══════════════════════════════════════════
function selectReport(type) {
  $(".report-btn").removeClass("active");
  $(`#btn-${type}`).addClass("active");
  $("#reportHeader").empty();
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Loading…")}</td></tr>`);
  $("#reportToolbar").remove();
  $("#report-form-container").empty();
  // What linked expenses added under the last report goes with it.
  if (window.FinanceeLandedCostReports) FinanceeLandedCostReports.clear();
  // So does what stock locations added: a piece's moves, the Stock Transfers totals.
  if (window.FinanceeStockLocationReports) FinanceeStockLocationReports.clear();

  const map = {
    "history":                    () => renderHistoryForm(),
    "serial":                     () => renderSerialForm("fetchSerialLedger", financeeGettext("Serial Ledger")),
    "seril-ledger-with-sold-flag":() => renderSerialForm("fetchSerialLedgerWithSoldFlag", financeeGettext("Serial Ledger — Sold Flag")),
    "serial-purchase-only":       () => renderSerialForm("fetchSerialLedgerPurchaseOnly", financeeGettext("Serial Ledger — Purchase")),
    "serial-sale-only":           () => renderSerialForm("fetchSerialLedgerSaleOnly", financeeGettext("Serial Ledger — Sale")),
    "summary":                    () => _fetchDirect("/accountsReports/stock-summary/", financeeGettext("Stock Summary"), financeeGettext("All items current stock"), "p"),
    "item-detail":                () => renderItemDetailForm(),
    "item-last-purchase":         () => _fetchDirect("/accountsReports/item-last-purchase/", financeeGettext("Item Last Purchase"), financeeGettext("Most recent purchase per item")),
    "item-last-sale":             () => _fetchDirect("/accountsReports/item-last-sale/", financeeGettext("Item Last Sale"), financeeGettext("Most recent sale per item")),
    "stock":                      () => _fetchDirect("/accountsReports/stock-report/", financeeGettext("Stock Serial Wise"), financeeGettext("All serials and their status")),
    "worth":                      () => _fetchDirect("/accountsReports/stock-worth-report/", financeeGettext("Stock Worth Report"), financeeGettext("Valuation of current stock")),
    // A tab of Invoices & Bills, for a company that attaches expenses to stock; it fills the same form, table and toolbar.
    "linked-expenses":            () => FinanceeLandedCostReports.report(meta => { _rMeta = meta; }),
    // Listed only for a company that tracks stock locations; it too fills this page's form, table and toolbar.
    "stock-transfers":            () => FinanceeStockLocationReports.report(meta => { _rMeta = meta; }),
  };

  (map[type] || map["summary"])();
}

// ═══════════════════════════════════════════
// FORM RENDERERS
// ═══════════════════════════════════════════

function renderHistoryForm() {
  const today = financeeToday();
  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field autocomplete-container">
        <label><i class="fa-solid fa-box"></i>&nbsp;${financeeHtml("Item Name")}</label>
        <input type="text" id="item_name" placeholder="${financeeHtml("Type to search item…")}"
               autocomplete="off" data-autocomplete-url="${window.ITEM_AUTOCOMPLETE_URL}">
        <div id="suggestions" style="display:none;"></div>
      </div>
      <div class="filter-field">
        <label><i class="fa-regular fa-calendar"></i>&nbsp;${financeeHtml("From Date")}</label>
        <input type="date" id="from_date" value="2000-01-01">
      </div>
      <div class="filter-field">
        <label><i class="fa-regular fa-calendar"></i>&nbsp;${financeeHtml("To Date")}</label>
        <input type="date" id="to_date" value="${today}" max="${today}">
      </div>
      <button class="generate-btn" onclick="fetchItemHistory()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  $("#reportHeader").empty();
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Enter item name and date range, then click Generate")}</td></tr>`);
  initAutocomplete();
}

function renderSerialForm(fetchFn, label) {
  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field">
        <label><i class="fa-solid fa-barcode"></i>&nbsp;${financeeHtml("Serial No.")}</label>
        <input type="text" id="serial_input" placeholder="${financeeHtml("e.g. IP15-001")}" style="width:200px;">
      </div>
      <button class="generate-btn" onclick="${fetchFn}()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  $("#reportHeader").empty();
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Enter serial number and click Generate")}</td></tr>`);
}

function renderItemDetailForm() {
  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field autocomplete-container">
        <label><i class="fa-solid fa-box"></i>&nbsp;${financeeHtml("Item Name")}</label>
        <input type="text" id="item_detail_name" placeholder="${financeeHtml("Type to search item…")}"
               autocomplete="off" data-autocomplete-url="${window.ITEM_AUTOCOMPLETE_URL}">
        <div id="suggestions_detail" style="display:none;"></div>
      </div>
      <button class="generate-btn" onclick="fetchItemDetail()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  $("#reportHeader").empty();
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Enter item name and click Generate")}</td></tr>`);
  initAutocompleteDetail();
}

// ═══════════════════════════════════════════
// FETCH HELPERS
// ═══════════════════════════════════════════

// For a company that tracks stock locations, a stock report waits for where its pieces are and
// renderTable then adds the columns. Every other company gets its rows straight back.
function _located(url, data, sent) {
  return window.FinanceeStockLocationReports && data && !data.error
    ? FinanceeStockLocationReports.load(url, data, sent) : data;
}

function _fetchDirect(url, title, subtitle = "", pdfOrientation = "l") {
  _rMeta = { title, subtitle, filters: {}, pdfOrientation };
  showLoader(financeeFormat("Loading %(value0)s…", {value0: (title)}));
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() } })
  .then(r => r.json())
  .then(data => _located(url, data))
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => { Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data); })
  // .catch(() => Swal.fire("Error", "Unable to fetch data.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch data.")));
}

function fetchItemHistory() {
  const item = $("#item_name").val().trim();
  const from = $("#from_date").val();
  const to   = $("#to_date").val();
  // if (!item) { Swal.fire("Missing Item", "Please enter an item name.", "warning"); return; }
  if (!item) { Alerts.warning(financeeGettext("Please enter an item name."), { title: financeeGettext("Missing Item") }); return; }

  _rMeta = { title: financeeGettext("Item History"), subtitle: financeeFormat("History for: %(value0)s", {value0: (item)}),
             filters: { Item: item, From: fmt(from), To: fmt(to) } };
  showLoader(financeeGettext("Loading item history…"));
  fetch("/accountsReports/item-history/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    body: JSON.stringify({ item_name: item, from_date: from, to_date: to })
  })
  .then(r => r.json())
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => { Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data); })
  // .catch(() => Swal.fire("Error", "Unable to fetch item history.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch item history.")));
}

function _fetchSerial(url, title) {
  const serial = $("#serial_input").val().trim();
  // if (!serial) { Swal.fire("Missing Serial", "Please enter a serial number.", "warning"); return; }
  if (!serial) { Alerts.warning(financeeGettext("Please enter a serial number."), { title: financeeGettext("Missing Serial") }); return; }
  _rMeta = { title, subtitle: `Serial: ${serial}`, filters: { Serial: serial } };
  showLoader(financeeFormat("Loading %(value0)s…", {value0: (title)}));
  fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    body: JSON.stringify({ serial })
  })
  .then(r => r.json())
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => {
    Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data);
    // Linked expenses and final cost under the ledger, for a company that attaches expenses to stock.
    if (!data.error && window.FinanceeLandedCostReports) FinanceeLandedCostReports.serial(url, serial);
    // Where the piece is and every move it made, for a company that tracks stock locations.
    if (!data.error && window.FinanceeStockLocationReports) FinanceeStockLocationReports.serial(url, serial);
  })
  // .catch(() => Swal.fire("Error", "Unable to fetch serial ledger.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch serial ledger.")));
}

function fetchSerialLedger()             { _fetchSerial("/accountsReports/serial-ledger/",               financeeGettext("Serial Ledger")); }
function fetchSerialLedgerWithSoldFlag() { _fetchSerial("/accountsReports/serial-ledger-sold-flag/",     financeeGettext("Serial Ledger — Sold Flag")); }
function fetchSerialLedgerPurchaseOnly() { _fetchSerial("/accountsReports/serial-ledger-purchase-only/", financeeGettext("Serial Ledger — Purchase")); }
function fetchSerialLedgerSaleOnly()     { _fetchSerial("/accountsReports/serial-ledger-sale-only/",     financeeGettext("Serial Ledger — Sale")); }

function fetchItemDetail() {
  const item = $("#item_detail_name").val().trim();
  // if (!item) { Swal.fire("Missing Item", "Please enter an item name.", "warning"); return; }
  if (!item) { Alerts.warning(financeeGettext("Please enter an item name."), { title: financeeGettext("Missing Item") }); return; }
  _rMeta = { title: financeeGettext("Item Detail"), subtitle: financeeFormat("Detail for: %(value0)s", {value0: (item)}), filters: { Item: item } };
  showLoader(financeeGettext("Loading item detail…"));
  fetch("/accountsReports/item-detail/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    body: JSON.stringify({ item_name: item })
  })
  .then(r => r.json())
  .then(data => _located("/accountsReports/item-detail/", data, { item_name: item }))
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => { Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data); })
  // .catch(() => Swal.fire("Error", "Unable to fetch item detail.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch item detail.")));
}

// ═══════════════════════════════════════════
// TABLE RENDERER
// ═══════════════════════════════════════════
// Cell values are free text typed by users (item names, serial comments, the
// customer a serial is reserved for), so they are escaped, never parsed as HTML.
function escapeCell(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function renderTable(data) {
  if (window.FinanceeLandedCostReports) FinanceeLandedCostReports.clear();
  if (window.FinanceeStockLocationReports) FinanceeStockLocationReports.clear();
  const $header = $("#reportHeader");
  const $body   = $("#reportBody");

  if (!data || !data.length) {
    $header.empty();
    $body.html(`<tr><td class="no-data">${financeeHtml("No records found")}</td></tr>`);
    injectToolbar(0);
    return;
  }

  const cols = Object.keys(data[0]);
  $header.html(`<tr>${cols.map(c => `<th>${escapeCell(window.financeeColumnLabel(c))}</th>`).join("")}</tr>`);
  $body.html(data.map(row => {
    const zeroStock = row.quantity_in_stock === 0 || row.quantity_in_stock === "0";
    return `<tr${zeroStock ? " data-zero-stock" : ""}>${cols.map(c => `<td>${escapeCell(row[c])}</td>`).join("")}</tr>`;
  }).join(""));
  // The Location column of a serial list, or the Stock Report's quantity at each location.
  if (window.FinanceeStockLocationReports) FinanceeStockLocationReports.columns(data);

  injectToolbar(data.length);
}

// ═══════════════════════════════════════════
// TOOLBAR
// ═══════════════════════════════════════════
function injectToolbar(total) {
  $("#reportToolbar").remove();

  $(`<div id="reportToolbar" class="report-toolbar">
      <div class="table-filter-bar">
        <div class="table-search-wrap">
          <i class="fa-solid fa-magnifying-glass"></i>
          <input type="text" id="tableSearch" placeholder="${financeeHtml("Filter results…")}" autocomplete="off">
        </div>
        <span class="table-row-count" id="rowCount">${total} ${financeeHtml("row")}${total !== 1 ? "s" : ""}</span>
      </div>
      <div class="table-actions">
        ${window.financeeFeatureEnabled && !financeeFeatureEnabled("pdf_export", "reports") ? "" : `
        <button id="download_pdf" class="btn-download">
          <i class="fa-solid fa-file-pdf"></i> PDF
        </button>`}
        ${window.financeeFeatureEnabled && !financeeFeatureEnabled("excel_export") ? "" : `
        <button id="download_csv" class="btn-download btn-csv">
          <i class="fa-solid fa-file-csv"></i> CSV
        </button>`}
      </div>
    </div>`)
    .insertBefore(".table-container");

  $("#tableSearch").on("input", function () {
    const q = this.value.toLowerCase().trim();
    let vis = 0;
    // A row opened under another (data-detail-row) is not one of the report's rows.
    $("#reportBody tr:not([data-detail-row])").each(function () {
      const show = !q || $(this).text().toLowerCase().includes(q);
      $(this).toggleClass("filtered-out", !show);
      if (show) vis++;
    });
    $("#rowCount").text(`${vis} row${vis !== 1 ? "s" : ""}`);
  });
}

// A report's totals row, in the table's footer: exported only while every row is showing, since it adds them all up.
function _totalRows(file) {
  if (document.querySelector("#reportBody tr.filtered-out")) return [];
  return [...document.querySelectorAll("#reportTable tfoot tr")].map(tr =>
    [...tr.cells].map(td => file && td.dataset.csv != null ? td.dataset.csv : td.textContent.trim()));
}

// ═══════════════════════════════════════════
// PDF  —  green branded header + footer
// ═══════════════════════════════════════════
$(document).on("click", "#download_pdf", function () {
  if (window.financeeFeatureEnabled && !financeeFeatureEnabled("pdf_export", "reports")) return;
  const { jsPDF } = window.jspdf;

  const colHeaders = [...document.querySelectorAll("#reportTable thead th")].map(th => th.textContent.trim());
  const rowData    = [];
  document.querySelectorAll("#reportBody tr:not(.filtered-out):not([data-zero-stock]):not([data-detail-row])").forEach(tr => {
    // A cell may carry the text a file shows in place of what it draws (data-pdf).
    const cells = [...tr.querySelectorAll("td")].map(td => td.dataset.pdf != null ? td.dataset.pdf : td.textContent.trim());
    if (cells.length && !cells[0].includes(financeeGettext("No records"))) rowData.push(cells);
  });

  // if (!rowData.length) { Swal.fire("No Data", "Nothing visible to export.", "warning"); return; }
  if (!rowData.length) { Alerts.warning(financeeGettext("Nothing visible to export."), { title: financeeGettext("No Data") }); return; }
  const footData = _totalRows();

  const doc   = new jsPDF(_rMeta.pdfOrientation || "l", "pt", "a4");
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  const pW    = doc.internal.pageSize.width;
  const pH    = doc.internal.pageSize.height;
  const today = new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"), { day: "2-digit", month: "short", year: "numeric" });
  const m     = _rMeta;
  const fStr  = Object.entries(m.filters || {}).map(([k, v]) => `${k}: ${v}`).join("   ·   ");

  function drawHeader(pg, total) {
    doc.setFillColor(5, 150, 105);             // emerald-green brand
    doc.rect(0, 0, pW, 38, "F");
    doc.setFont("helvetica", "bold"); doc.setFontSize(13); doc.setTextColor(255, 255, 255);
    doc.text("Financee", 36, 25);
    doc.setFont("helvetica", "normal"); doc.setFontSize(10);
    doc.text(m.title, pW - 36, 25, { align: "right" });

    doc.setFillColor(236, 253, 245);
    doc.rect(0, 38, pW, 26, "F");
    doc.setFont("helvetica", "italic"); doc.setFontSize(8); doc.setTextColor(71, 85, 105);
    let sub = m.subtitle || "";
    if (fStr) sub += (sub ? "   ·   " : "") + fStr;
    doc.text(sub, 36, 55);
    doc.setFont("helvetica", "normal");
    doc.text(financeeFormat("Generated: %(value0)s   Page %(value1)s of %(value2)s", {value0: (today), value1: (pg), value2: (total)}), pW - 36, 55, { align: "right" });
    doc.setDrawColor(203, 213, 225); doc.setLineWidth(0.5); doc.line(0, 64, pW, 64);
  }

  function drawFooter(pg, total) {
    const y = pH - 18;
    doc.setDrawColor(226, 232, 240); doc.setLineWidth(0.4); doc.line(36, y - 7, pW - 36, y - 7);
    doc.setFont("helvetica", "normal"); doc.setFontSize(7.5); doc.setTextColor(148, 163, 184);
    doc.text(financeeGettext("Financee  —  Confidential"), 36, y + 2);
    doc.text(financeeFormat("Page %(value0)s of %(value1)s", {value0: (pg), value1: (total)}), pW - 36, y + 2, { align: "right" });
  }

  doc.autoTable({
    head: [colHeaders], body: rowData,
    startY: 72,
    margin: { left: 28, right: 28, top: 72, bottom: 32 },
    theme: "grid",
    headStyles:         { fillColor: [4, 120, 87], textColor: [255,255,255], fontStyle: "bold", fontSize: 7.5, cellPadding: 5 },
    bodyStyles:         { fontSize: 7.5, textColor: [30, 41, 59], cellPadding: 4, lineColor: [226, 232, 240] },
    alternateRowStyles: { fillColor: [240, 253, 250] },
    ...(footData.length ? { foot: footData, showFoot: "lastPage",
                            footStyles: { fillColor: [236, 253, 245], textColor: [30, 41, 59], fontStyle: "bold", fontSize: 7.5, cellPadding: 4, lineColor: [226, 232, 240], lineWidth: 0.1 } } : {}),
    didDrawPage: d => drawHeader(d.pageNumber, "…"),
  });

  if (window.FinanceeLandedCostReports) FinanceeLandedCostReports.pdf(doc);
  if (window.FinanceeStockLocationReports) FinanceeStockLocationReports.pdf(doc);
  const totalPg = doc.internal.getNumberOfPages();
  for (let i = 1; i <= totalPg; i++) { doc.setPage(i); drawHeader(i, totalPg); drawFooter(i, totalPg); }

  doc.save(`${m.title.replace(/\s+/g, "_")}_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
});

// ═══════════════════════════════════════════
// CSV
// ═══════════════════════════════════════════
$(document).on("click", "#download_csv", function () {
  // Per-company feature flag: CSV/Excel export can be disabled from the admin.
  if (window.financeeFeatureEnabled && !financeeFeatureEnabled("excel_export")) return;
  const tbl = document.getElementById("reportTable");
  // if (!tbl) { Swal.fire("No Data", "Nothing to export.", "warning"); return; }
  if (!tbl) { Alerts.warning(financeeGettext("Nothing to export."), { title: financeeGettext("No Data") }); return; }

  const m    = _rMeta;
  const rows = [];
  rows.push([financeeFormat("%(value0)s Report", {value0: (m.title)})]);
  Object.entries(m.filters || {}).forEach(([k, v]) => rows.push([`${k}: ${v}`]));
  rows.push([`Generated: ${new Date().toLocaleString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"))}`]);
  rows.push([]);
  rows.push([...tbl.querySelectorAll("thead th")].map(th => th.textContent.trim()));

  tbl.querySelectorAll("tbody tr:not(.filtered-out):not([data-detail-row])").forEach(tr => {
    const row = [...tr.querySelectorAll("td")].map(td => {
      // A cell may carry the plain number a spreadsheet reads beside the grouped one on screen.
      let v = td.dataset.csv != null ? td.dataset.csv : td.textContent.trim();
      if (/[,"\n]/.test(v)) v = `"${v.replace(/"/g, '""')}"`;
      return v;
    });
    if (row.length && !row[0].includes(financeeGettext("No records"))) rows.push(row);
  });
  _totalRows(true).forEach(row => rows.push(row.map(v => /[,"\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v)));
  if (window.FinanceeLandedCostReports) FinanceeLandedCostReports.csv(rows);
  if (window.FinanceeStockLocationReports) FinanceeStockLocationReports.csv(rows);

  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob([rows.map(r => r.join(",")).join("\n")], { type: "text/csv;charset=utf-8;" })),
    download: `${m.title.replace(/\s+/g,"_")}_${financeeToday()}.csv`,
    style: "display:none",
  });
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("csv");
});

// ═══════════════════════════════════════════
// AUTOCOMPLETE — item_name
// ═══════════════════════════════════════════
function initAutocomplete() {
  const $inp = $("#item_name"), $box = $("#suggestions");
  const url  = $inp.data("autocomplete-url");
  let idx = -1, items = [];

  $inp.off(".auto").on("input.auto", function () {
    const q = $(this).val(); idx = -1; items = []; $box.empty();
    if (!q) return $box.hide();
    $.getJSON(url, { term: q }, data => {
      items = data || []; $box.empty();
      if (!items.length) return $box.hide();
      items.forEach(t => $("<div>").addClass("suggestion-item").text(t)
        .on("click", () => { $inp.val(t); $box.hide(); }).appendTo($box));
      $box.show();
    });
  });

  $inp.on("keydown.auto", function (e) {
    const $it = $box.children(".suggestion-item");
    if (e.key === "ArrowDown") { e.preventDefault(); idx = (idx + 1) % $it.length; }
    if (e.key === "ArrowUp")   { e.preventDefault(); idx = (idx - 1 + $it.length) % $it.length; }
    $it.removeClass("highlight").eq(idx).addClass("highlight");
    if (e.key === "Enter") { e.preventDefault(); if (items.length === 1) { $inp.val(items[0]); $box.hide(); } else if (idx >= 0) { $inp.val($it.eq(idx).text()); $box.hide(); } }
    if (e.key === "Escape") $box.hide();
  });

  $(document).on("click.auto", e => { if (!$(e.target).closest("#item_name,#suggestions").length) $box.hide(); });
}

// ═══════════════════════════════════════════
// AUTOCOMPLETE — item_detail_name
// ═══════════════════════════════════════════
function initAutocompleteDetail() {
  const $inp = $("#item_detail_name"), $box = $("#suggestions_detail");
  const url  = $inp.data("autocomplete-url");
  let idx = -1, items = [];

  $inp.off(".autoD").on("input.autoD", function () {
    const q = $(this).val(); idx = -1; items = []; $box.empty();
    if (!q) return $box.hide();
    $.getJSON(url, { term: q }, data => {
      items = data || []; $box.empty();
      if (!items.length) return $box.hide();
      items.forEach(t => $("<div>").addClass("suggestion-item").text(t)
        .on("click", () => { $inp.val(t); $box.hide(); }).appendTo($box));
      $box.show();
    });
  });

  $inp.on("keydown.autoD", function (e) {
    const $it = $box.children(".suggestion-item");
    if (e.key === "ArrowDown") { e.preventDefault(); idx = (idx + 1) % $it.length; }
    if (e.key === "ArrowUp")   { e.preventDefault(); idx = (idx - 1 + $it.length) % $it.length; }
    $it.removeClass("highlight").eq(idx).addClass("highlight");
    if (e.key === "Enter") { e.preventDefault(); if (items.length === 1) { $inp.val(items[0]); $box.hide(); } else if (idx >= 0) { $inp.val($it.eq(idx).text()); $box.hide(); } }
    if (e.key === "Escape") $box.hide();
  });

  $(document).on("click.autoD", e => { if (!$(e.target).closest("#item_detail_name,#suggestions_detail").length) $box.hide(); });
}

// ═══════════════════════════════════════════
// INIT
// ═══════════════════════════════════════════
// $(document).ready(() => selectReport("summary"));
// Feature flags can hide individual report buttons per company, so start on
// the Stock Report when present, otherwise on the first report button that is.
$(document).ready(() => {
  // A page with one report of its own (Linked Expenses in Invoices & Bills) has no buttons to choose from.
  const single = document.querySelector("[data-single-report]");
  if (single) return selectReport(single.dataset.singleReport);
  const first = document.getElementById("btn-summary")
    ? "summary"
    : $(".report-btn").first().data("report");
  const linked = window.FinanceeRecordLink.report(Array.from(document.querySelectorAll(".report-btn[data-report]")).map(b => b.dataset.report), first);
  if (linked) selectReport(linked);
});
