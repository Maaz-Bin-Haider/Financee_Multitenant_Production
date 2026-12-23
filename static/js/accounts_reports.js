var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeHtml = function (message) { return financeeGettext(message).replace(/[&<>"']/g, function (ch) { return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]; }); };
var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
/* ============================================================
   ACCOUNTS REPORTS  —  JavaScript  (v3-final)
   • Compact filter forms (party ledger + cash ledger)
   • Post-render table search/filter with row count
   • Professional branded PDF (header stripe + footer)
   • CSV exports visible rows only
   ============================================================ */

// ── Active report metadata (title, filters) shared by PDF/CSV ──
let _rMeta = { title: financeeGettext("Report"), subtitle: "", filters: {} };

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

// Not "fmt": detailed_ledger2.js, loaded after this file, has a money format by that name.
function reportDate(date) {
  // "2024-01-31" → "31 Jan 2024"
  if (!date) return "—";
  const d = new Date(`${date}T00:00:00`);
  return d.toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"), { day: "2-digit", month: "short", year: "numeric" });
}

// ═══════════════════════════════════════════
// REPORT SELECTOR
// ═══════════════════════════════════════════
function selectReport(type) {
  $(".report-btn").removeClass("active");
  const btnMap = { ledger:"#btn-ledger", "cash-ledger":"#btn-cash-ledger",
                   receivable:"#btn-receivable", payable:"#btn-payable",
                   "bank-accounts":"#btn-bank-accounts", expenses:"#btn-expenses", trial:"#btn-trial", ledger2:"#btn-ledger2" };
  $(btnMap[type] || "#btn-trial").addClass("active");

  // toggle ledger2 vs classic
  if (type === "ledger2") {
    $("#ledger2-section").show();
    $("#classic-section").hide();
    return;
  }
  $("#ledger2-section").hide();
  $("#classic-section").show();

  _clearTable();
  $("#report-form-container").empty();

  if      (type === "ledger")      renderLedgerForm();
  else if (type === "cash-ledger") renderCashLedgerForm();
  else if (type === "receivable")  fetchAccountsReceivable();
  else if (type === "payable")     fetchAccountsPayable();
  else if (type === "bank-accounts") fetchBankAccounts();
  else if (type === "expenses")    renderExpensesForm();
  else                             fetchTrialBalance();
}

function _clearTable() {
  $("#reportHeader").html("");
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Select a report to view results")}</td></tr>`);
  $("#reportTotals").empty();
  $("#reportToolbar").remove();
}

// ═══════════════════════════════════════════
// FORM RENDERERS
// ═══════════════════════════════════════════

// ── Cash Ledger ──────────────────────────────────────────────
function renderCashLedgerForm() {
  const today = financeeToday();
  const yrStart = `${financeeToday().slice(0, 4)}-01-01`;

  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field">
        <label><i class="fa-regular fa-calendar"></i>&nbsp;${financeeHtml("From Date")}</label>
        <input type="date" id="cash_from_date" value="${yrStart}" max="${today}">
      </div>
      <div class="filter-field">
        <label><i class="fa-regular fa-calendar"></i>&nbsp;${financeeHtml("To Date")}</label>
        <input type="date" id="cash_to_date" value="${today}" max="${today}">
      </div>
      <button class="generate-btn" onclick="fetchCashLedger()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  $("#reportHeader").html("");
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Set a date range and click Generate")}</td></tr>`);
}

// ── Party Ledger ─────────────────────────────────────────────
function renderLedgerForm() {
  const today = financeeToday();

  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field autocomplete-container">
        <label><i class="fa-solid fa-building"></i>&nbsp;${financeeHtml("Party Name")}</label>
        <input type="text" id="search_name" placeholder="${financeeHtml("Type to search party…")}"
               autocomplete="off" data-autocomplete-url="/parties/autocomplete-party?include_cash=1">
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
      <button class="generate-btn" onclick="fetchLedgerReport()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  $("#reportHeader").html("");
  $("#reportBody").html(`<tr><td class="no-data">${financeeHtml("Enter party name and date range, then click Generate")}</td></tr>`);
  initAutocomplete();
}

// ── Expenses ─────────────────────────────────────────────────
// Opens on the current balances. For a range of dates or one day it shows what was
// spent then, and the balance at the end of the last day.
function renderExpensesForm() {
  const today = financeeToday();
  const yesterday = new Date(`${today}T00:00:00Z`);
  yesterday.setUTCDate(yesterday.getUTCDate() - 1);
  const field = (id, label, value) => `
      <div class="filter-field" id="${id}_field">
        <label for="${id}"><i class="fa-regular fa-calendar"></i>&nbsp;${financeeHtml(label)}</label>
        <input type="date" id="${id}" value="${value}" max="${today}">
      </div>`;

  $("#report-form-container").html(`
    <div class="filter-form">
      <div class="filter-field">
        <label for="expense_period"><i class="fa-solid fa-filter"></i>&nbsp;${financeeHtml("Period")}</label>
        <select id="expense_period" onchange="changeExpensePeriod()">
          <option value="current">${financeeHtml("Current balances")}</option>
          <option value="range">${financeeHtml("Date range")}</option>
          <option value="day">${financeeHtml("One day")}</option>
        </select>
      </div>
      ${field("expense_from", "From Date", `${today.slice(0, 8)}01`)}
      ${field("expense_to", "To Date", today)}
      ${field("expense_day", "Date", yesterday.toISOString().slice(0, 10))}
      <button class="generate-btn" type="button" onclick="fetchExpenses()">
        <i class="fa-solid fa-bolt"></i> ${financeeHtml("Generate")}
      </button>
    </div>
  `);
  changeExpensePeriod();
}

// The choice of a period shows its own dates and its report at once, so the table
// never stands under another period's name.
function changeExpensePeriod() {
  const period = $("#expense_period").val();
  $("#expense_from_field, #expense_to_field").toggle(period === "range");
  $("#expense_day_field").toggle(period === "day");
  fetchExpenses();
}

// ═══════════════════════════════════════════
// DATA FETCHERS
// ═══════════════════════════════════════════

function fetchCashLedger() {
  const from = $("#cash_from_date").val();
  const to   = $("#cash_to_date").val();
  // if (!from || !to) { Swal.fire("Missing Fields", "Please select both dates.", "warning"); return; }
  if (!from || !to) { Alerts.warning(financeeGettext("Please select both dates."), { title: financeeGettext("Missing Fields") }); return; }

  _rMeta = { title: financeeGettext("Cash Ledger"), subtitle: financeeGettext("Cash account transactions"),
             filters: { From: reportDate(from), To: reportDate(to) } };
  showLoader(financeeGettext("Fetching Cash Ledger…"));

  fetch("/accountsReports/cash-ledger/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    body: JSON.stringify({ from_date: from, to_date: to })
  })
  .then(r => r.json())
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => { Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data); })
  // .catch(() => Swal.fire("Error", "Unable to fetch cash ledger data.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch cash ledger data.")));
}

function fetchLedgerReport() {
  const party = $("#search_name").val().trim();
  const from  = $("#from_date").val();
  const to    = $("#to_date").val();
  // if (!party || !from || !to) { Swal.fire("Missing Fields", "Please fill all fields.", "warning"); return; }
  if (!party || !from || !to) { Alerts.warning(financeeGettext("Please fill all fields."), { title: financeeGettext("Missing Fields") }); return; }

  _rMeta = { title: financeeGettext("Party Ledger"), subtitle: financeeFormat("Account statement for %(value0)s", {value0: (party)}),
             filters: { Party: party, From: reportDate(from), To: reportDate(to) } };
  showLoader(financeeGettext("Fetching Ledger…"));

  fetch("/accountsReports/detailed-ledger/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    body: JSON.stringify({ party_name: party, from_date: from, to_date: to })
  })
  .then(r => r.json())
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => { Swal.close(); data.error ? Alerts.error(data.error) : renderTable(data); })
  // .catch(() => Swal.fire("Error", "Unable to fetch ledger data.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch ledger data.")));
}

function fetchTrialBalance() {
  _rMeta = { title: financeeGettext("Trial Balance"), subtitle: financeeGettext("Summary of all account balances"), filters: {} };
  showLoader(financeeGettext("Loading Trial Balance…"));
  fetch("/accountsReports/trial-balance/?include_totals=1", {
    method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() }
  })
  .then(r => r.json())
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => {
    if (!$("#btn-trial").hasClass("active")) return;
    Swal.close();
    if (data.error) {
      Alerts.error(data.error);
      return;
    }
    renderTable(data.rows, ["total_debit", "total_credit", "balance"], {journalTotals: data.totals});
  })
  // .catch(() => Swal.fire("Error", "Unable to fetch trial balance.", "error"));
  .catch(() => Alerts.error(financeeGettext("Unable to fetch trial balance.")));
}

function fetchAccountsReceivable() {
  _rMeta = { title: financeeGettext("Accounts Receivable"), subtitle: financeeGettext("Outstanding amounts owed to us"), filters: {} };
  showLoader(financeeGettext("Loading Receivables…"));
  fetch("/accountsReports/accounts-receivable/", {
    method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() }
  })
  .then(async r => { const d = await r.json(); return typeof d === "string" ? JSON.parse(d) : d; })
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => {
    if (!$("#btn-receivable").hasClass("active")) return;
    Swal.close();
    data.error ? Alerts.error(data.error) : renderTable(data, ["balance"]);
  })
  // .catch(e => { console.error(e); Swal.fire("Error", "Unable to fetch Receivable.", "error"); });
  .catch(e => { console.error(e); Alerts.error(financeeGettext("Unable to fetch Receivable.")); });
}

function fetchAccountsPayable() {
  _rMeta = { title: financeeGettext("Accounts Payable"), subtitle: financeeGettext("Outstanding amounts we owe"), filters: {} };
  showLoader(financeeGettext("Loading Payables…"));
  fetch("/accountsReports/accounts-payable/", {
    method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() }
  })
  .then(async r => { const d = await r.json(); return typeof d === "string" ? JSON.parse(d) : d; })
  // .then(data => { Swal.close(); data.error ? Swal.fire("Error", data.error, "error") : renderTable(data); })
  .then(data => {
    if (!$("#btn-payable").hasClass("active")) return;
    Swal.close();
    data.error ? Alerts.error(data.error) : renderTable(data, ["balance"]);
  })
  // .catch(e => { console.error(e); Swal.fire("Error", "Unable to fetch Payable.", "error"); });
  .catch(e => { console.error(e); Alerts.error(financeeGettext("Unable to fetch Payable.")); });
}

async function fetchBankAccounts() {
  const button = $("#btn-bank-accounts");
  _rMeta = { title: financeeGettext("Bank Accounts"), subtitle: "", filters: {} };
  showLoader(financeeGettext("Loading…"));

  try {
    const response = await fetch("/accountsReports/bank-accounts/", {
      method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
    });
    if (!response.ok) throw new Error(response.statusText);
    const report = await response.json();
    if (!button.hasClass("active")) return;
    Swal.close();

    const locale = window.financeeDisplayLocale();
    const decimals = {minimumFractionDigits: 2, maximumFractionDigits: 2};
    const totals = new Intl.NumberFormat(locale, decimals);
    const amounts = new Intl.NumberFormat(locale, {...decimals, useGrouping: false});
    $("#report-form-container").html(`
      <div class="filter-form" id="bank-report-totals">
        <div class="filter-field">
          <span>${financeeHtml("Debit Balance")}</span>
          <strong id="bank-report-debit-total">${totals.format(report.debit_total)}</strong>
        </div>
        <div class="filter-field">
          <span>${financeeHtml("Credit Balance")}</span>
          <strong id="bank-report-credit-total">${totals.format(report.credit_total)}</strong>
        </div>
      </div>`);
    renderTable(report.accounts.map(row => ({
      account: $("<span>").text(row.account).html(),
      debit_balance: row.debit_balance,
      credit_balance: row.credit_balance,
    })), ["debit_balance", "credit_balance"], {amountFormatter: amounts});
  } catch {
    if (button.hasClass("active")) Alerts.error(financeeGettext("Unable to load bank accounts."));
  }
}

let _expenseRequest = 0;

async function fetchExpenses() {
  const period = $("#expense_period").val();
  const [from, to] = period === "range" ? [$("#expense_from").val(), $("#expense_to").val()]
                   : period === "day" ? [$("#expense_day").val(), $("#expense_day").val()] : [null, null];
  if (period !== "current" && (!from || !to)) {
    Alerts.warning(financeeGettext("Please fill all fields."), { title: financeeGettext("Missing Fields") });
    return;
  }
  if (from && from > to) { Alerts.warning(financeeGettext("The From date is after the To date.")); return; }

  // Only the newest request may fill the table, and only while its report is open.
  const request = ++_expenseRequest;
  const wanted = () => request === _expenseRequest && $("#btn-expenses").hasClass("active");
  _clearTable();
  showLoader(financeeGettext("Loading…"));

  try {
    const response = await fetch("/accountsReports/expenses/", {
      method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": getCSRFToken() },
      body: JSON.stringify(from ? { from_date: from, to_date: to } : {}),
    });
    const rows = await response.json();
    if (!wanted()) return;
    Swal.close();
    if (!response.ok || !Array.isArray(rows)) {
      Alerts.error(rows.error || rows.message || financeeGettext("Unable to load expenses."));
      return;
    }

    _rMeta = {
      title: financeeGettext("Expenses"),
      subtitle: financeeGettext({ current: "Current balances", range: "Date range", day: "One day" }[period]),
      filters: period === "range" ? { [financeeGettext("From Date")]: reportDate(from), [financeeGettext("To Date")]: reportDate(to) }
             : period === "day" ? { [financeeGettext("Date")]: reportDate(from) } : {},
    };
    const amounts = new Intl.NumberFormat(window.financeeDisplayLocale(),
                                          { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: false });
    renderTable(rows.map(({ name, ...figures }) => ({ expense: financeeHtml(name), ...figures })),
                ["balance", "spent", "closing_balance"], { amountFormatter: amounts });
  } catch {
    if (wanted()) Alerts.error(financeeGettext("Unable to load expenses."));
  }
}

// ═══════════════════════════════════════════
// TABLE RENDERER
// ═══════════════════════════════════════════
const DISPLAY_ONLY_COLS = ["created_by"];

function renderTable(data, totalColumns = [], {amountFormatter, journalTotals} = {}) {
  const $header = $("#reportHeader");
  const $body   = $("#reportBody");
  $("#reportTotals").empty();

  if (!data || !data.length) {
    $header.html("");
    $body.html(`<tr><td class="no-data">${financeeHtml("No records found")}</td></tr>`);
    injectToolbar(0);
    return;
  }

  const cols = Object.keys(data[0]);

  $header.html(`<tr>${cols.map(c => {
    const isDisplay = DISPLAY_ONLY_COLS.includes(c);
    const label = window.financeeColumnLabel(c);
    return isDisplay
      ? `<th data-no-export="1" class="col-entry-by">${label}</th>`
      : `<th${totalColumns.includes(c) ? ` data-total-column="${c}"` : ""}>${label}</th>`;
  }).join("")}</tr>`);

  $body.html(data.map(row => `<tr>${cols.map(c => {
    // A ledger's first row, the balance brought forward, is the one row without a journal.
    const val = c === "description" && row.journal_id === null ? financeeGettext(row[c]) : row[c] ?? "";
    if (DISPLAY_ONLY_COLS.includes(c)) {
      const pill = (val && val !== "N/A")
        ? `<span class="entry-by-pill"><i class="fa-solid fa-user-pen"></i> ${val}</span>`
        : `<span class="entry-by-pill entry-by-unknown">—</span>`;
      return `<td data-no-export="1" class="col-entry-by">${pill}</td>`;
    }
    if (totalColumns.includes(c)) {
      const cents = Math.round(Number(val) * 100);
      return `<td data-amount-cents="${cents}">${amountFormatter ? amountFormatter.format(val) : val}</td>`;
    }
    return `<td>${val}</td>`;
  }).join("")}</tr>`).join(""));

  renderReportTotals(journalTotals);
  injectToolbar(data.length, journalTotals);
}

function renderReportTotals(journalTotals) {
  const footer = document.getElementById("reportTotals");
  const headers = Array.from(document.querySelectorAll("#reportHeader th"));
  const columns = headers.map(th => th.dataset.totalColumn);
  const labelColumns = columns.findIndex(Boolean);
  const rows = Array.from(document.querySelectorAll("#reportBody tr:not(.filtered-out)"));
  if (labelColumns < 1 || !rows.length) {
    footer.innerHTML = "";
    return;
  }

  const formatter = new Intl.NumberFormat(window.financeeDisplayLocale(), {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const label = journalTotals ? financeeHtml("Full journal totals") : financeeHtml("Displayed totals");
  const cells = columns.slice(labelColumns).map((column, offset) => {
    if (!column) return "<td></td>";
    if (journalTotals) return `<td>${formatter.format(journalTotals[column])}</td>`;
    const index = labelColumns + offset;
    const cents = rows.reduce((sum, row) => sum + (Number(row.cells[index].dataset.amountCents) || 0), 0);
    return `<td>${formatter.format(cents / 100)}</td>`;
  });
  footer.innerHTML = `<tr><th scope="row" colspan="${labelColumns}">${label}</th>${cells.join("")}</tr>`;
}

// ═══════════════════════════════════════════
// TOOLBAR — search filter + download buttons
// ═══════════════════════════════════════════
function injectToolbar(total, journalTotals) {
  $("#reportToolbar").remove();

  const $bar = $(`
    <div id="reportToolbar" class="report-toolbar">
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
    </div>
  `);

  $(".table-container").before($bar);

  // Live filter
  $("#tableSearch").on("input", function () {
    const q = this.value.toLowerCase().trim();
    let vis = 0;
    $("#reportBody tr").each(function () {
      const match = !q || $(this).text().toLowerCase().includes(q);
      $(this).toggleClass("filtered-out", !match);
      if (match) vis++;
    });
    $("#rowCount").text(`${vis} row${vis !== 1 ? "s" : ""}`);
    renderReportTotals(journalTotals);
  });
}

// ═══════════════════════════════════════════
// PDF  —  branded header + footer
// ═══════════════════════════════════════════
$(document).on("click", "#download_pdf", function () {
  if (window.financeeFeatureEnabled && !financeeFeatureEnabled("pdf_export", "reports")) return;
  const { jsPDF } = window.jspdf;

  // Find display-only col indices
  const allTh    = [...document.querySelectorAll("#reportTable thead th")];
  const skipCols = allTh.reduce((a, th, i) => { if (th.dataset.noExport === "1") a.push(i); return a; }, []);

  // Column headers for export
  const colHeaders = allTh.filter((_, i) => !skipCols.includes(i)).map(th => th.textContent.trim());
  const totals = Array.from(document.querySelectorAll("#reportTotals tr > *"))
    .map(cell => ({ content: cell.textContent.trim(), colSpan: cell.colSpan }));

  // Visible rows for export
  const rowData = [];
  document.querySelectorAll("#reportBody tr:not(.filtered-out)").forEach(tr => {
    const cells = [];
    tr.querySelectorAll("td").forEach((td, i) => {
      if (!skipCols.includes(i)) cells.push(td.textContent.trim());
    });
    if (cells.length && !cells[0].includes(financeeGettext("No records"))) rowData.push(cells);
  });

  // if (!rowData.length) { Swal.fire("No Data", "Nothing visible to export.", "warning"); return; }
  if (!rowData.length) { Alerts.warning(financeeGettext("Nothing visible to export."), { title: financeeGettext("No Data") }); return; }

  const doc    = new jsPDF("p", "pt", "a4");
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  const pW     = doc.internal.pageSize.width;
  const pH     = doc.internal.pageSize.height;
  const today  = new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"), { day: "2-digit", month: "short", year: "numeric" });
  const m      = _rMeta;
  const fParts = Object.entries(m.filters || {}).map(([k, v]) => `${k}: ${v}`);

  // ── draw branded header ──
  function drawHeader(pg, total) {
    // Blue top bar
    doc.setFillColor(37, 99, 235);
    doc.rect(0, 0, pW, 38, "F");
    // App name
    doc.setFont("helvetica", "bold"); doc.setFontSize(13); doc.setTextColor(255, 255, 255);
    doc.text("Financee", 36, 25);
    // Report title (right)
    doc.setFont("helvetica", "normal"); doc.setFontSize(10);
    doc.text(m.title, pW - 36, 25, { align: "right" });
    // Light-blue sub-strip
    doc.setFillColor(239, 246, 255);
    doc.rect(0, 38, pW, 26, "F");
    // Subtitle + filters
    doc.setFont("helvetica", "italic"); doc.setFontSize(8); doc.setTextColor(71, 85, 105);
    let sub = m.subtitle || "";
    if (fParts.length) sub += (sub ? "   ·   " : "") + fParts.join("   ·   ");
    doc.text(sub, 36, 55);
    // Generated date (right)
    doc.setFont("helvetica", "normal");
    doc.text(financeeFormat("Generated: %(value0)s   Page %(value1)s of %(value2)s", {value0: (today), value1: (pg), value2: (total)}), pW - 36, 55, { align: "right" });
    // Thin separator
    doc.setDrawColor(203, 213, 225); doc.setLineWidth(0.5);
    doc.line(0, 64, pW, 64);
  }

  // ── draw footer ──
  function drawFooter(pg, total) {
    const y = pH - 18;
    doc.setDrawColor(226, 232, 240); doc.setLineWidth(0.4);
    doc.line(36, y - 7, pW - 36, y - 7);
    doc.setFont("helvetica", "normal"); doc.setFontSize(7.5); doc.setTextColor(148, 163, 184);
    doc.text(financeeGettext("Financee  —  Confidential"), 36, y + 2);
    doc.text(financeeFormat("Page %(value0)s of %(value1)s", {value0: (pg), value1: (total)}), pW - 36, y + 2, { align: "right" });
  }

  doc.autoTable({
    head:   [colHeaders],
    body:   rowData,
    foot:   totals.length ? [totals] : [],
    showFoot: "lastPage",
    footStyles: { fillColor: [239, 246, 255], textColor: [30, 58, 128], fontSize: 8, fontStyle: "bold", cellPadding: 6 },
    startY: 72,
    margin: { left: 36, right: 36, top: 72, bottom: 32 },
    theme:  "grid",
    headStyles: {
      fillColor: [30, 58, 128], textColor: [255, 255, 255],
      fontStyle: "bold", fontSize: 8, cellPadding: 6,
    },
    bodyStyles: {
      fontSize: 8, textColor: [30, 41, 59], cellPadding: 5,
      lineColor: [226, 232, 240],
    },
    alternateRowStyles: { fillColor: [248, 250, 252] },
    didDrawPage: (d) => drawHeader(d.pageNumber, "…"),   // placeholder
  });

  // Redraw header/footer on every page with correct page count
  const totalPg = doc.internal.getNumberOfPages();
  for (let i = 1; i <= totalPg; i++) {
    doc.setPage(i);
    drawHeader(i, totalPg);
    drawFooter(i, totalPg);
  }

  doc.save(`${m.title.replace(/\s+/g, "_")}_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
});

// ═══════════════════════════════════════════
// CSV  —  visible rows + metadata header
// ═══════════════════════════════════════════
$(document).on("click", "#download_csv", function () {
  // Per-company feature flag: CSV/Excel export can be disabled from the admin.
  if (window.financeeFeatureEnabled && !financeeFeatureEnabled("excel_export")) return;
  const tbl = document.getElementById("reportTable");
  // if (!tbl) { Swal.fire("No Data", "No data to export.", "warning"); return; }
  if (!tbl) { Alerts.warning(financeeGettext("No data to export."), { title: financeeGettext("No Data") }); return; }

  const allTh    = [...tbl.querySelectorAll("thead th")];
  const skipCols = allTh.reduce((a, th, i) => { if (th.dataset.noExport === "1") a.push(i); return a; }, []);
  const m        = _rMeta;
  const rows     = [];

  // Meta header
  rows.push([financeeFormat("%(value0)s Report", {value0: (m.title)})]);
  Object.entries(m.filters || {}).forEach(([k, v]) => rows.push([`${k}: ${v}`]));
  rows.push([`Generated: ${new Date().toLocaleString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"))}`]);
  rows.push([]);

  // Column headers
  rows.push(allTh.filter((_, i) => !skipCols.includes(i)).map(th => th.textContent.trim()));

  // Data rows — visible only
  tbl.querySelectorAll("tbody tr:not(.filtered-out)").forEach(tr => {
    const row = [];
    tr.querySelectorAll("td").forEach((td, i) => {
      if (skipCols.includes(i)) return;
      let v = td.textContent.trim();
      if (/[,"\n]/.test(v)) v = `"${v.replace(/"/g, '""')}"`;
      row.push(v);
    });
    if (row.length && !row[0].includes(financeeGettext("No records"))) rows.push(row);
  });

  const blob = new Blob([rows.map(r => r.join(",")).join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(blob),
    download: `${m.title.replace(/\s+/g,"_")}_${financeeToday()}.csv`,
    style: "display:none",
  });
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("csv");
});

// ═══════════════════════════════════════════
// AUTOCOMPLETE
// ═══════════════════════════════════════════
function initAutocomplete() {
  const $inp  = $("#search_name");
  const $box  = $("#suggestions");
  const url   = $inp.data("autocomplete-url");
  let idx = -1, items = [];

  $inp.on("input", function () {
    idx = -1;
    const q = $(this).val();
    if (!q) { $box.hide(); return; }

    $.ajax({ url, data: { term: q }, dataType: "json",
      success(data) {
        $box.empty(); items = data;
        if (!data.length) { $box.hide(); return; }
        data.forEach((p, i) =>
          $("<div>").addClass("suggestion-item").text(p)
            .on("mouseenter", () => { $(".suggestion-item").removeClass("highlight"); $box.children().eq(i).addClass("highlight"); idx = i; })
            .on("click",      () => { $inp.val(p); $box.hide(); })
            .appendTo($box)
        );
        $box.show();
      },
      error(_, s, e) { console.error(financeeGettext("Autocomplete:"), s, e); }
    });
  });

  $inp.on("keydown", function (e) {
    const $it = $box.children(".suggestion-item");
    if      (e.key === "ArrowDown")  { e.preventDefault(); idx = (idx + 1) % $it.length; }
    else if (e.key === "ArrowUp")    { e.preventDefault(); idx = (idx - 1 + $it.length) % $it.length; }
    else if (e.key === "Escape")     { $box.hide(); return; }
    else if (e.key === "Enter") {
      if (items.length === 1) { $inp.val(items[0]); $box.hide(); }
      else if (idx >= 0)      { $inp.val($it.eq(idx).text()); $box.hide(); }
      return;
    } else return;
    $it.removeClass("highlight").eq(idx).addClass("highlight");
  });

  $(document).on("click.acl", e => {
    if (!$(e.target).closest("#search_name,#suggestions").length) $box.hide();
  });
}

// ═══════════════════════════════════════════
// INIT
// ═══════════════════════════════════════════
// $(document).ready(() => selectReport("cash-ledger"));
// Feature flags can hide individual report buttons per company, so start on
// Cash Ledger when present, otherwise on the first report button that is.
$(document).ready(() => {
  const first = document.getElementById("btn-cash-ledger")
    ? "cash-ledger"
    : $(".report-btn").first().data("report");
  const linked = window.FinanceeRecordLink.report(Array.from(document.querySelectorAll(".report-btn[data-report]")).map(b => b.dataset.report), first);
  if (linked) selectReport(linked);
});
