var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeHtml = function (message) { return financeeGettext(message).replace(/[&<>"']/g, function (ch) { return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]; }); };
/**
 * home_script.js — Dashboard v2
 * Accounting + Inventory Management System
 */
"use strict";

// ══════════════════════════════════════════════════════════════════════════
// CONFIG & UTILS
// ══════════════════════════════════════════════════════════════════════════
const API = {
  salesToday:          "/home/api/dash/sales/today/",
  salesChart:          "/home/api/dash/sales/chart/",
  stockKpi:            "/home/api/dash/stock/kpi/",
  stockWorth:          "/home/api/dash/stock/worth/",
  lowStock:            "/home/api/dash/stock/low/",
  fastMoving:          "/home/api/dash/stock/fast/",
  staleStock:          "/home/api/dash/stock/stale/",
  topCustomers:        "/home/api/dash/customers/top/",
  topVendors:          "/home/api/dash/vendors/top/",
  receivablesAging:    "/home/api/dash/receivables/aging/",
  recentTransactions:  "/home/api/dash/transactions/recent/",
  expenseKpi:          "/home/api/dash/expenses/kpi/",
  expenseCategories:   "/home/api/dash/expenses/categories/",
  expenseDescriptions: "/home/api/dash/expenses/descriptions/",
  smartAlerts:         "/home/api/dash/alerts/",
  draftReservations:   "/home/api/dash/drafts/",
  cashBalance:         "/home/api/cash/",
  cashLedger:          "/accountsReports/cash-ledger/",
  partyBalances:       "/home/api/party-balances/",
  receivable:          "/home/api/receivable/",
  payable:             "/home/api/payable/",
  bankAccounts:        "/home/api/bank-accounts/",
  expenseParties:      "/home/api/expense-party-balances/",
  parties:             "/home/api/parties/",
  items:               "/home/api/items/",
};

const PKR = new Intl.NumberFormat("en-AE", { style:"currency", currency:"PKR", currencyDisplay:"code", minimumFractionDigits:2, maximumFractionDigits:2 });
const fmt  = n => PKR.format(parseFloat(n) || 0);
const fmtN = n => (parseFloat(n) || 0).toLocaleString("en-AE");
const esc  = s => String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const $    = id => document.getElementById(id);
const setEl = (id, v) => { const e=$(id); if(e) e.textContent=v; };

// The Dashboard's own figures are whole rupees with a small "Rs", as they are
// said in the shop. The ledgers in the popups keep the exact amount (fmt).
const WHOLE  = new Intl.NumberFormat("en-US", { maximumFractionDigits:0 });
const whole  = n => WHOLE.format(Math.abs(Math.round(parseFloat(n) || 0)));
const minus  = n => (Math.round(parseFloat(n) || 0) < 0 ? "−" : "");
const fmtRs  = n => `${minus(n)}Rs ${whole(n)}`;
const rsHtml = n => `${minus(n)}<span class="fd-rs">Rs</span> ${whole(n)}`;
// A figure and, for a long one, a class that sets it a size smaller.
function setMoney(id, n) {
  const e = $(id);
  if(!e) return;
  const digits = whole(n).replace(/\D/g, "").length;
  e.innerHTML = rsHtml(n);
  e.classList.toggle("fd-fig--l", digits >= 8 && digits < 10);
  e.classList.toggle("fd-fig--xl", digits >= 10);
  e.classList.toggle("fd-neg", Math.round(parseFloat(n) || 0) < 0);
}
// 535600 -> "5.36 lakh", 12500000 -> "1.25 crore"; nothing below one lakh.
function lakhWords(n) {
  const v = Math.abs(parseFloat(n) || 0), two = x => String(Math.round(x * 100) / 100);
  if(v >= 1e7) return two(v / 1e7) + " " + financeeGettext("crore");
  if(v >= 1e5) return two(v / 1e5) + " " + financeeGettext("lakh");
  return "";
}
function setWords(id, n) { const words = lakhWords(n); setEl(id, words ? words + " · " : ""); }
const countOf = (n, one, many) => financeeFormat(n === 1 ? one : many, {n: fmtN(n)});
const shown = id => { const e = $(id); return !!e; };

// Per-company switches (tenancy/features.py, via base.html). A switched-off
// widget is not rendered and its endpoint refuses, so it is not loaded either.
const featureOn = (group, sub) => !window.financeeFeatureEnabled || window.financeeFeatureEnabled(group, sub);
const dashOn    = sub => featureOn("dashboard", sub);
const pdfOn     = () => featureOn("pdf_export", "reports");

function skeletonRows(r=3, c=4) {
  return Array.from({length:r},()=>`<tr>${Array.from({length:c},()=>`<td><div class="skeleton"></div></td>`).join("")}</tr>`).join("");
}
function emptyState(msg=financeeGettext("No data available")) {
  return `<div class="empty-state"><i class="fa-solid fa-inbox"></i><p>${msg}</p></div>`;
}
function rankBadge(n) {
  const cls = n===1?"rank-1":n===2?"rank-2":n===3?"rank-3":"rank-n";
  return `<span class="rank-badge ${cls}">${n}</span>`;
}
// Counted from the system's own date. Seven days are today and the six before it, as on the charts.
function rangeToParams(range, today=financeeToday()) {
  const y=+today.slice(0,4), m=today.slice(5,7)-1, d=+today.slice(8);
  const s=(...day)=>new Date(Date.UTC(...day)).toISOString().slice(0,10);
  const from={today:[y,m,d], "7d":[y,m,d-6], "30d":[y,m,d-29], mtd:[y,m,1], ytd:[y,0,1]}[range];
  return from ? {from:s(...from), to:s(y,m,d)} : {};
}

async function apiFetch(url, params={}, method="GET", body=null) {
  const qs = Object.keys(params).length ? "?"+new URLSearchParams(params) : "";
  const opts = { headers:{"X-Requested-With":"XMLHttpRequest"} };
  if(method==="POST") {
    opts.method="POST";
    opts.headers["Content-Type"]="application/json";
    opts.headers["X-CSRFToken"] = getCsrf();
    opts.body = JSON.stringify(body);
  }
  try {
    const r = await fetch(url+qs, opts);
    if(!r.ok) return null;
    let j = await r.json();

    // Unwrap {status, data} envelope (new dash endpoints)
    if(j && typeof j === "object" && !Array.isArray(j) && "status" in j && "data" in j) {
      j = j.data;
    }

    // Handle double-encoded JSON: legacy endpoints return JsonResponse(json_string)
    // so the browser parses the outer JSON and gets a string — parse it again.
    if(typeof j === "string") {
      try { j = JSON.parse(j); } catch { /* leave as-is */ }
    }

    return j;
  } catch { return null; }
}
function getCsrf() {
  return document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "";
}

// ══════════════════════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", () => {
  // The system's own date, not the computer's.
  const [y, m, d] = financeeToday().split("-").map(Number);
  setEl("dash-date", new Date(y, m - 1, d).toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"),{weekday:"long",year:"numeric",month:"long",day:"numeric"}));
  bindPages();
  initDashboard();
  bindEvents();
});

// Dashboard sub-feature -> [the box it fills, its loader]. A box that is not on
// the page (switched off, or not for this user) is not loaded.
const OVERVIEW_WIDGETS = {
  smart_alerts:        [["dash-alerts-bell", () => loadSmartAlerts()]],
  sales_overview:      [["kpi-sales-today", () => loadSalesToday()], ["kpi-sales-today", () => loadMonthSoFar()]],
  stock_overview:      [["kpi-total-units", () => loadStockKpi()], ["kpi-total-units", () => loadStockWorth()]],
  expenses:            [["kpi-expense-today", () => loadExpenseKpi()]],
  cash_balance:        [["cash-kpi-card", () => loadCashBalance()]],
  balances:            [["open-receivable", () => loadReceivableSummary()], ["open-payable", () => loadPayableSummary()],
                        ["open-bank-accounts", () => loadBankAccounts()]],
  recent_transactions: [["txn-feed", () => loadRecentTransactions().then(showEntriesToday)]],
};
const INSIGHTS_WIDGETS = {
  sales_overview:      [["sales-chart", () => loadSalesChart(salesRange.preset, salesRange.from, salesRange.to)]],
  stock_overview:      [["low-stock-body", () => loadLowStock(parseInt($("low-stock-threshold")?.value) || 5)],
                        ["fast-moving-body", () => loadFastMoving(pressed("fastDays", 30))],
                        ["stale-stock-body", () => loadStaleStock(pressed("staleDays", 30))]],
  top_parties:         [["top-customers-body", () => loadTopCustomers(rangeToParams(pressed("partyRange", "all")))],
                        ["top-vendors-body", () => loadTopVendors(rangeToParams(pressed("partyRange", "all")))]],
  receivables_aging:   [["aging-table-body", () => loadReceivablesAging()]],
  expenses:            [["expense-cat-list", () => loadExpenseCategories(rangeToParams(pressed("expenseRange", "mtd")))],
                        ["expense-desc-body", () => loadExpenseDescriptions(rangeToParams(pressed("expenseRange2", "mtd")))]],
  balances:            [["open-party-balance", () => loadPartyBalanceSummary()], ["open-exp-party", () => loadExpensePartySummary()],
                        ["open-parties", () => loadPartiesSummary()]],
};
// The value of the pressed button of a group, e.g. pressed("fastDays", 30) reads [data-fast-days].active.
function pressed(key, fallback) {
  const attr = "data-" + key.replace(/[A-Z]/g, m => "-" + m.toLowerCase());
  const value = document.querySelector(`[${attr}].active`)?.getAttribute(attr);
  return value == null ? fallback : (typeof fallback === "number" ? parseInt(value) || fallback : value);
}
function loadWidgets(widgets) {
  const jobs = [];
  Object.entries(widgets).forEach(([sub, loaders]) => {
    if (dashOn(sub)) loaders.forEach(([box, load]) => { if (shown(box)) jobs.push(load()); });
  });
  return jobs;
}

// Overview loads at once. Insights loads when it is first opened, and again on Refresh.
let insightsLoaded = false;
async function initDashboard() {
  const jobs = loadWidgets(OVERVIEW_WIDGETS);
  insightsLoaded = false;
  if (currentPage() === "insights") jobs.push(loadInsights());
  await Promise.allSettled(jobs);
}
async function loadInsights() {
  if (insightsLoaded) return;
  insightsLoaded = true;
  // The draft card has its own switch and only renders when allowed.
  await Promise.allSettled([...loadWidgets(INSIGHTS_WIDGETS), loadDraftCard()]);
}

// ══════════════════════════════════════════════════════════════════════════
// THE TWO PAGES — Overview and Insights, on one address (#insights)
// ══════════════════════════════════════════════════════════════════════════
let pagesReady = false;   // until the page has started, initDashboard does the loading
function currentPage() { return $("fd-insights") && !$("fd-insights").hidden ? "insights" : "overview"; }
function showPage(page, jumpTo) {
  const insights = page === "insights";
  if($("fd-overview")) $("fd-overview").hidden = insights;
  if($("fd-insights")) $("fd-insights").hidden = !insights;
  document.querySelectorAll(".fd-tab").forEach(tab => {
    const on = tab.dataset.fdTab === page;
    tab.classList.toggle("is-on", on);
    if(on) tab.setAttribute("aria-current", "page"); else tab.removeAttribute("aria-current");
  });
  if($("fd-mbar-insights")) $("fd-mbar-insights").hidden = insights;
  if($("fd-mbar-overview")) $("fd-mbar-overview").hidden = !insights;
  document.body.classList.toggle("fd-on-insights", insights);
  if(location.hash !== (insights ? "#insights" : "") && !(location.hash === "#overview" && !insights)) {
    history.replaceState(null, "", insights ? "#insights" : location.pathname + location.search);
  }
  if(insights && pagesReady) loadInsights();
  const target = jumpTo && $(jumpTo);
  if(target) target.scrollIntoView({block:"start", behavior:"smooth"});
  else window.scrollTo(0, 0);
}
function bindPages() {
  // The jump buttons of Insights: one for each card that is on the page.
  const jump = $("fd-jump");
  if(jump) {
    document.querySelectorAll("#fd-insights .fd-icard").forEach(card => {
      const title = card.querySelector(".fd-card-t h2");
      if(!title || !card.id) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "fd-chip";
      button.dataset.fdJump = card.id;
      button.textContent = title.textContent;
      jump.appendChild(button);
    });
  }
  document.addEventListener("click", e => {
    const jumper = e.target.closest("[data-fd-jump]");
    if(jumper) { e.preventDefault(); showPage("insights", jumper.dataset.fdJump); return; }
    const tab = e.target.closest("[data-fd-tab]");
    if(tab) { e.preventDefault(); showPage(tab.dataset.fdTab); }
  });
  window.addEventListener("hashchange", () => showPage(location.hash === "#insights" ? "insights" : "overview"));
  $("fd-menu")?.addEventListener("click", () => window.financeeMenu && window.financeeMenu(true));
  $("fd-mbar-menu")?.addEventListener("click", () => window.financeeMenu && window.financeeMenu(true));
  if(location.hash === "#insights") showPage("insights");
  pagesReady = true;
}

// ══════════════════════════════════════════════════════════════════════════
// SMART ALERTS — popup, dismiss-for-today via localStorage
// ══════════════════════════════════════════════════════════════════════════
// The bell carries the count and opens the list; nothing opens by itself.
// "Don't show again today" takes the count off the bell until tomorrow.
async function loadSmartAlerts() {
  const data = await apiFetch(API.smartAlerts);
  const alerts = Array.isArray(data) ? data : [];
  const quiet = localStorage.getItem("dash_alerts_dismissed") === financeeToday();

  const badge = $("bell-badge");
  if(badge) {
    badge.textContent = alerts.length;
    badge.hidden = quiet || !alerts.length;
    $("dash-alerts-bell")?.classList.toggle("has-n", !badge.hidden);
  }
  const body = $("alerts-modal-body");
  if(!body) return;
  body.innerHTML = alerts.length ? alerts.map(a => `
    <div class="alert-item ${a.type}">
      <i class="fa-solid ${a.icon}"></i>
      <div><strong>${esc(a.title)}</strong>${esc(a.message)}</div>
    </div>`).join("") : emptyState(financeeGettext("Nothing needs your attention right now."));
}

$("dash-alerts-bell")?.addEventListener("click", async () => {
  showModal("alerts-modal-overlay");
  await loadSmartAlerts();
});

$("alerts-modal-ok")?.addEventListener("click", () => {
  if($("alerts-dismiss-today").checked) {
    localStorage.setItem("dash_alerts_dismissed", financeeToday());
    if($("bell-badge")) $("bell-badge").hidden = true;
    $("dash-alerts-bell")?.classList.remove("has-n");
  } else {
    localStorage.removeItem("dash_alerts_dismissed");
  }
  closeModal("alerts-modal-overlay");
});
$("alerts-modal-close")?.addEventListener("click", () => closeModal("alerts-modal-overlay"));

// ══════════════════════════════════════════════════════════════════════════
// 1. SALES TODAY KPIs
// ══════════════════════════════════════════════════════════════════════════
async function loadSalesToday() {
  const data = await apiFetch(API.salesToday);
  if(!data) return;
  const bills = parseInt(data.invoice_count) || 0;
  setMoney("kpi-sales-today", data.sales_today);
  setEl("kpi-invoice-count", bills ? countOf(bills, "1 bill", "%(n)s bills") : financeeGettext("No sale yet today"));
  setMoney("kpi-profit-today", data.profit_today);
}

// The month so far: profit on goods less expenses. A day is never judged alone,
// so a day without a sale does not read as a loss. The same request gives
// yesterday's sale. A month in which expenses are ahead is said calmly.
const monthSoFar = { profit: null, expenses: null };
async function loadMonthSoFar() {
  const today = financeeToday();
  const month = rangeToParams("mtd", today).from;
  const [y, m, d] = today.split("-").map(Number);
  const yesterday = new Date(Date.UTC(y, m - 1, d - 1)).toISOString().slice(0, 10);
  const days = await apiFetch(API.salesChart, {from: yesterday < month ? yesterday : month, to: today});
  if(!Array.isArray(days)) return;
  monthSoFar.profit = days.filter(day => day.date >= month).reduce((sum, day) => sum + (parseFloat(day.profit) || 0), 0);
  const before = days.find(day => day.date === yesterday);
  if($("fd-sale-yesterday")) {
    $("fd-sale-yesterday-amt").innerHTML = rsHtml(before ? before.revenue : 0);
    $("fd-sale-yesterday").hidden = false;
  }
  showMonthSoFar();
}
function showMonthSoFar() {
  if(!$("fd-net-row") || monthSoFar.profit === null || monthSoFar.expenses === null) return;
  const net = monthSoFar.profit - monthSoFar.expenses, behind = Math.round(net) < 0;
  setMoney("fd-net-month", net);
  $("fd-net-month").classList.remove("fd-neg");
  $("fd-net-row").classList.toggle("is-behind", behind);
  setEl("fd-net-note", behind
    ? financeeGettext("Expenses are ahead of profit so far")
    : financeeFormat("Profit %(profit)s − expenses %(expenses)s", {profit: fmtRs(monthSoFar.profit), expenses: fmtRs(monthSoFar.expenses)}));
}

// ══════════════════════════════════════════════════════════════════════════
// 2. SALES CHART (fixed: explicit re-trigger on custom dates)
// ══════════════════════════════════════════════════════════════════════════
let salesChart = null;
let lastChartData = [];
const salesRange = { preset: "7d", from: "", to: "" };   // what the chart shows, for Refresh

async function loadSalesChart(preset, customFrom, customTo) {
  let params = {};
  if(preset && preset !== "custom") params = rangeToParams(preset);
  else if(customFrom && customTo)   params = {from:customFrom, to:customTo};
  Object.assign(salesRange, {preset, from: customFrom || "", to: customTo || ""});

  const data = await apiFetch(API.salesChart, params);
  const none = !data || !data.length;
  if($("sales-chart-none")) $("sales-chart-none").hidden = !none;
  if($("sales-chart")) $("sales-chart").hidden = none;
  if(none) {
    // A time without a sale shows that, not the bars of the time before it.
    lastChartData = [];
    if(salesChart) { salesChart.destroy(); salesChart = null; }
    ["chart-total-revenue", "chart-total-profit", "chart-avg-revenue", "chart-peak-day"].forEach(id => setEl(id, "—"));
    return;
  }
  lastChartData = data;

  const labels   = data.map(d=>d.label);
  const revenues = data.map(d=>parseFloat(d.revenue)||0);
  const profits  = data.map(d=>parseFloat(d.profit)||0);

  // Update chart KPI summary row
  const totalRev = revenues.reduce((a,b)=>a+b,0);
  const totalPro = profits.reduce((a,b)=>a+b,0);
  const avgRev   = revenues.length ? totalRev/revenues.length : 0;
  const peakIdx  = revenues.indexOf(Math.max(...revenues));
  setMoney("chart-total-revenue", totalRev);
  setMoney("chart-total-profit",  totalPro);
  setMoney("chart-avg-revenue",   avgRev);
  setEl("chart-peak-day", labels[peakIdx] || "—");

  const ctx = $("sales-chart")?.getContext("2d");
  if(!ctx) return;
  if(salesChart) salesChart.destroy();

  salesChart = new Chart(ctx, {
    type:"bar",
    data: {
      labels,
      datasets:[
        {
          label:financeeGettext("Revenue"), data:revenues, type:"bar",
          backgroundColor:"rgba(47,102,230,.22)", borderColor:"#2f66e6",
          borderWidth:2, borderRadius:6, order:2,
        },
        {
          label:financeeGettext("Profit"), data:profits, type:"line",
          borderColor:"#12a36b", backgroundColor:"rgba(18,163,107,.08)",
          borderWidth:2.5, pointRadius:4, pointBackgroundColor:"#12a36b",
          tension:0.4, fill:true, order:1,
        },
      ],
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      interaction:{mode:"index",intersect:false},
      plugins:{
        legend:{position:"top",labels:{boxWidth:12,color:chartInk(),font:{size:13}}},
        tooltip:{callbacks:{label:c=>` ${c.dataset.label}: ${fmtRs(c.parsed.y)}`}},
      },
      scales:{
        x:{grid:{display:false},ticks:{color:chartInk(),font:{size:12}}},
        y:{grid:{color:chartLine()},ticks:{color:chartInk(),callback:v=>"Rs "+(Math.abs(v)>=1000?(v/1000).toFixed(0)+"k":v),font:{size:12}}},
      },
    },
  });
}

// The chart's ink and grid lines follow the theme of the page.
function chartInk()  { return getComputedStyle($("fd-root") || document.body).getPropertyValue("--fd-ink-2").trim() || "#3f4e64"; }
function chartLine() { return getComputedStyle($("fd-root") || document.body).getPropertyValue("--fd-line").trim() || "#e1e6ed"; }
window.addEventListener("financee:theme-change", () => { if(salesChart) loadSalesChart(salesRange.preset, salesRange.from, salesRange.to); });

// Apply custom date range button
$("sales-custom-apply")?.addEventListener("click", () => {
  const from = $("sales-from").value;
  const to   = $("sales-to").value;
  if(from && to) {
    document.querySelectorAll("[data-sales-range]").forEach(b=>b.classList.remove("active"));
    loadSalesChart("custom", from, to);
  }
});

// Preset buttons
document.addEventListener("click", async e => {
  if(e.target.matches("[data-sales-range]")) {
    document.querySelectorAll("[data-sales-range]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    $("sales-from").value = "";
    $("sales-to").value   = "";
    await loadSalesChart(e.target.dataset.salesRange);
  }
});

// Chart PDF — includes the actual chart image
$("chart-pdf-btn")?.addEventListener("click", async () => {
  const {jsPDF} = window.jspdf;
  const doc = new jsPDF({orientation:"landscape",unit:"mm",format:"a4"});
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  const ts  = new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"));

  // Title
  doc.setFontSize(18); doc.setTextColor(30,41,59);
  doc.text(financeeGettext("Revenue & Profit Trend Report"), 14, 18);
  doc.setFontSize(9); doc.setTextColor(100);
  doc.text(financeeGettext("Generated: ")+ts, 14, 24);

  // KPI summary
  doc.setFontSize(10); doc.setTextColor(30,41,59);
  const kpis = [
    [financeeGettext("Total Revenue"), $("chart-total-revenue").textContent],
    [financeeGettext("Total Profit"),  $("chart-total-profit").textContent],
    [financeeGettext("Avg Daily Revenue"), $("chart-avg-revenue").textContent],
    [financeeGettext("Peak Day"), $("chart-peak-day").textContent],
  ];
  doc.autoTable({
    startY:28, head:[[financeeGettext("Metric"),financeeGettext("Value")]], body:kpis,
    styles:{fontSize:9}, headStyles:{fillColor:[59,130,246]},
    columnStyles:{0:{fontStyle:"bold"}, 1:{halign:"right"}},
    margin:{left:14},
    tableWidth:100,
  });

  // Chart image
  const canvas = $("sales-chart");
  if(canvas) {
    const imgData = canvas.toDataURL("image/png");
    const startY  = doc.lastAutoTable.finalY + 6;
    doc.addImage(imgData, "PNG", 14, startY, 265, 110);
  }

  // Data table
  if(lastChartData.length) {
    const finalY = doc.lastAutoTable ? doc.lastAutoTable.finalY : 150;
    doc.addPage();
    doc.setFontSize(12); doc.text(financeeGettext("Daily Breakdown"), 14, 16);
    doc.autoTable({
      startY:20,
      head:[[financeeGettext("Date"),financeeGettext("Revenue"),financeeGettext("Profit")]],
      body: lastChartData.map(r=>[r.label, fmt(r.revenue), fmt(r.profit)]),
      styles:{fontSize:8}, headStyles:{fillColor:[59,130,246]},
    });
  }
  doc.save(`revenue_profit_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
});

// ══════════════════════════════════════════════════════════════════════════
// 3. CASH BALANCE KPI + LEDGER MODAL
// ══════════════════════════════════════════════════════════════════════════
async function loadCashBalance() {
  const data = await apiFetch(API.cashBalance);
  if(data === null) return;
  const bal = parseFloat(data.cash_balance)||0;
  setMoney("kpi-cash-balance", bal);
  setWords("fd-cash-words", bal);
}

$("cash-kpi-card")?.addEventListener("click", function () {
  // Opens the ledger only while the Cash Ledger report is on (data-ledger).
  if (this.dataset.ledger !== "1") return;
  // Pre-fill last 7 days
  const week = rangeToParams("7d");
  $("cash-from").value = week.from;
  $("cash-to").value   = week.to;
  showModal("cash-modal-overlay");
  loadCashLedger();
});

$("cash-load-btn")?.addEventListener("click", loadCashLedger);
$("cash-modal-close")?.addEventListener("click", () => closeModal("cash-modal-overlay"));

let cashLedgerData = [];
async function loadCashLedger() {
  const from = $("cash-from").value;
  const to   = $("cash-to").value;
  if(!from || !to) return;

  const tbody = $("cash-ledger-body");
  tbody.innerHTML = skeletonRows(6,7);
  $("cash-kpi-row").innerHTML = "";

  const data = await apiFetch(API.cashLedger, {}, "POST", {from_date:from, to_date:to});
  if(!data || !Array.isArray(data) || !data.length) {
    tbody.innerHTML = `<tr><td colspan="7">${emptyState(financeeGettext("No cash transactions in this period"))}</td></tr>`;
    return;
  }
  cashLedgerData = data;

  // Compute KPIs
  const totalDebit  = data.reduce((s,r)=>s+(parseFloat(r.debit)||0),  0);
  const totalCredit = data.reduce((s,r)=>s+(parseFloat(r.credit)||0), 0);
  const closing     = parseFloat(data[data.length-1].balance)||0;

  $("cash-kpi-row").innerHTML = `
    <div class="modal-kpi kpi-inflow">
      <div class="modal-kpi-icon"><i class="fa-solid fa-arrow-down"></i></div>
      <div class="modal-kpi-label">${financeeHtml("Total Inflow")}</div>
      <div class="modal-kpi-val td-pos">${fmt(totalDebit)}</div>
    </div>
    <div class="modal-kpi kpi-outflow">
      <div class="modal-kpi-icon"><i class="fa-solid fa-arrow-up"></i></div>
      <div class="modal-kpi-label">${financeeHtml("Total Outflow")}</div>
      <div class="modal-kpi-val td-neg">${fmt(totalCredit)}</div>
    </div>
    <div class="modal-kpi ${closing<0?"kpi-outflow":"kpi-balance"}">
      <div class="modal-kpi-icon"><i class="fa-solid fa-coins"></i></div>
      <div class="modal-kpi-label">${financeeHtml("Closing Balance")}</div>
      <div class="modal-kpi-val ${closing<0?"td-neg":"td-pos"}">${fmt(closing)}</div>
    </div>`;

  tbody.innerHTML = data.map(r => {
    const bal = parseFloat(r.balance)||0;
    return `<tr>
      <td>${esc(r.entry_date||"")}</td>
      <td class="td-muted">${r.journal_id||"—"}</td>
      <td class="td-name">${esc(r.party_name||"—")}</td>
      <td>${esc(r.description||"")}</td>
      <td class="td-pos">${r.debit?fmt(r.debit):""}</td>
      <td class="td-neg">${r.credit?fmt(r.credit):""}</td>
      <td class="${bal<0?"td-neg":"td-pos"} td-amount">${fmt(bal)}</td>
    </tr>`;
  }).join("");
}

// Cash PDF
$("cash-pdf-btn")?.addEventListener("click", () => {
  if(!cashLedgerData.length) return;
  const {jsPDF} = window.jspdf;
  const doc = new jsPDF({orientation:"landscape",unit:"mm",format:"a4"});
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  doc.setFontSize(16); doc.text(financeeGettext("Cash Ledger"), 14, 16);
  doc.setFontSize(9); doc.setTextColor(100);
  doc.text(financeeFormat("Period: %(value0)s to %(value1)s  |  Generated: %(value2)s", {value0: ($("cash-from").value), value1: ($("cash-to").value), value2: (new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK")))}), 14, 22);
  doc.autoTable({
    startY:26,
    head:[[financeeGettext("Date"),financeeGettext("Journal #"),financeeGettext("Party"),financeeGettext("Description"),financeeGettext("Debit"),financeeGettext("Credit"),financeeGettext("Balance")]],
    body: cashLedgerData.map(r=>[
      r.entry_date||"", r.journal_id||"—", r.party_name||"—", r.description||"",
      r.debit?fmt(r.debit):"", r.credit?fmt(r.credit):"", fmt(r.balance)
    ]),
    styles:{fontSize:7.5}, headStyles:{fillColor:[6,182,212]},
    columnStyles:{4:{halign:"right"},5:{halign:"right"},6:{halign:"right",fontStyle:"bold"}},
  });
  doc.save(`cash_ledger_${$("cash-from").value}_${$("cash-to").value}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
});

// ══════════════════════════════════════════════════════════════════════════
// 4. STOCK KPIs
// ══════════════════════════════════════════════════════════════════════════
async function loadStockKpi() {
  const data = await apiFetch(API.stockKpi);
  if(!data) return;
  setEl("kpi-total-units", fmtN(data.total_units));
  setEl("kpi-total-items", fmtN(data.total_items)+financeeGettext(" total items"));
  // Items with one to four pieces left; the list is on Insights.
  const low = parseInt(data.low_stock_count) || 0;
  if($("fd-stock-low")) {
    $("fd-stock-low").hidden = !low;
    setEl("fd-stock-low-text", countOf(low, "1 item running out", "%(n)s items running out"));
  }
}
// What the stock cost, for those who may open the Stock Worth report.
async function loadStockWorth() {
  if(!$("fd-stock-worth")) return;
  const data = await apiFetch(API.stockWorth);
  if(!data) return;
  $("fd-stock-worth-amt").innerHTML = rsHtml(data.purchase_value);
  const words = lakhWords(data.purchase_value);
  setEl("fd-stock-worth-words", words ? " · " + words : "");
  $("fd-stock-worth").hidden = false;
  if($("kpi-total-items")) $("kpi-total-items").hidden = true;
}

// ══════════════════════════════════════════════════════════════════════════
// 5. LOW STOCK
// ══════════════════════════════════════════════════════════════════════════
async function loadLowStock(threshold=5) {
  const tbody = $("low-stock-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(4,4);
  const data = await apiFetch(API.lowStock, {threshold});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="4">${emptyState(financeeGettext("All items sufficiently stocked ✓"))}</td></tr>`; return; }
  const pct = u => Math.min(100,(u/threshold)*100);
  const cls = u => u===0?"low":u<3?"low":"med";
  tbody.innerHTML = data.map(r=>`
    <tr>
      <td class="td-name">${esc(r.item_name)}</td>
      <td class="td-muted">${esc(r.category)}</td>
      <td>
        <strong style="color:${r.units_in_stock===0?"var(--ink-red)":r.units_in_stock<3?"var(--ink-amber)":"var(--ink-green)"}">${r.units_in_stock}</strong>
        <div class="stock-bar-track"><div class="stock-bar-fill ${cls(r.units_in_stock)}" style="width:${pct(r.units_in_stock)}%"></div></div>
      </td>
      <td class="td-amount">${fmtRs(r.sale_price)}</td>
    </tr>`).join("");
}
$("low-stock-threshold")?.addEventListener("change", function(){ loadLowStock(parseInt(this.value)||5); });

// ══════════════════════════════════════════════════════════════════════════
// 6. FAST MOVING
// ══════════════════════════════════════════════════════════════════════════
async function loadFastMoving(days=30) {
  const tbody = $("fast-moving-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(5,5);
  const data = await apiFetch(API.fastMoving, {days, limit:10});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No sales in this period"))}</td></tr>`; return; }
  tbody.innerHTML = data.map((r,i)=>`
    <tr>
      <td>${rankBadge(i+1)}</td>
      <td class="td-name">${esc(r.item_name)}</td>
      <td class="td-muted">${esc(r.category)}</td>
      <td><strong>${fmtN(r.units_sold)}</strong></td>
      <td class="td-amount">${fmtRs(r.revenue)}</td>
    </tr>`).join("");
}
document.addEventListener("click", async e => {
  if(e.target.matches("[data-fast-days]")) {
    document.querySelectorAll("[data-fast-days]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    await loadFastMoving(parseInt(e.target.dataset.fastDays));
  }
});

// ══════════════════════════════════════════════════════════════════════════
// 7. STALE STOCK
// ══════════════════════════════════════════════════════════════════════════
async function loadStaleStock(days=30) {
  const tbody = $("stale-stock-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(4,5);
  const data = await apiFetch(API.staleStock, {days});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No stale items ✓"))}</td></tr>`; return; }
  tbody.innerHTML = data.map(r=>`
    <tr>
      <td class="td-name">${esc(r.item_name)}</td>
      <td class="td-muted">${esc(r.category)}</td>
      <td>${r.last_sold_date||("<span style=\"color:var(--ink-red);font-size:.72rem;font-weight:700;\">" + financeeHtml("Never sold") + "</span>")}</td>
      <td><span class="days-badge ${(r.days_stale||999)>60?"days-overdue":(r.days_stale||999)>30?"days-medium":"days-fresh"}">${r.days_stale??financeeGettext('N/A')} ${financeeHtml("d")}</span></td>
      <td>${fmtN(r.units_in_stock)} ${financeeHtml("units")}</td>
    </tr>`).join("");
}
document.addEventListener("click", async e => {
  if(e.target.matches("[data-stale-days]")) {
    document.querySelectorAll("[data-stale-days]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    await loadStaleStock(parseInt(e.target.dataset.staleDays));
  }
});

// ══════════════════════════════════════════════════════════════════════════
// 8. TOP CUSTOMERS & VENDORS
// ══════════════════════════════════════════════════════════════════════════
async function loadTopCustomers(p={}) {
  const tbody = $("top-customers-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(5,5);
  const data = await apiFetch(API.topCustomers, {limit:5,...p});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No customer data"))}</td></tr>`; return; }
  tbody.innerHTML = data.map((r,i)=>`
    <tr>
      <td>${rankBadge(i+1)}</td>
      <td class="td-name">${esc(r.party_name)}</td>
      <td class="td-muted">${r.invoice_count}</td>
      <td class="td-muted">${r.last_purchase}</td>
      <td class="td-amount">${fmtRs(r.total_purchases)}</td>
    </tr>`).join("");
}
async function loadTopVendors(p={}) {
  const tbody = $("top-vendors-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(5,5);
  const data = await apiFetch(API.topVendors, {limit:5,...p});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No vendor data"))}</td></tr>`; return; }
  tbody.innerHTML = data.map((r,i)=>`
    <tr>
      <td>${rankBadge(i+1)}</td>
      <td class="td-name">${esc(r.party_name)}</td>
      <td class="td-muted">${r.invoice_count}</td>
      <td class="td-muted">${r.last_purchase}</td>
      <td class="td-amount">${fmtRs(r.total_purchased)}</td>
    </tr>`).join("");
}
document.addEventListener("click", async e => {
  if(e.target.matches("[data-party-range]")) {
    document.querySelectorAll("[data-party-range]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    const p = rangeToParams(e.target.dataset.partyRange);
    await Promise.all([loadTopCustomers(p), loadTopVendors(p)]);
  }
});

// ══════════════════════════════════════════════════════════════════════════
// 9. RECEIVABLES AGING
// ══════════════════════════════════════════════════════════════════════════
let agingData = null;
async function loadReceivablesAging() {
  const data = await apiFetch(API.receivablesAging);
  agingData = data;
  if(!data) return;
  setMoney("aging-overdue-amount", data.total_overdue_amount);
  setMoney("aging-medium-amount",  data.total_medium_amount);
  setMoney("aging-fresh-amount",   data.total_fresh_amount);
  const parties = list => fmtN((list||[]).length) + " " + ((list||[]).length === 1 ? financeeGettext("party") : financeeGettext("parties"));
  setEl("aging-overdue-count", parties(data.overdue));
  setEl("aging-medium-count",  parties(data.medium_risk));
  setEl("aging-fresh-count",   parties(data.fresh));
  renderAgingTable("overdue");
}
function renderAgingTable(bucket) {
  const tbody = $("aging-table-body");
  if(!tbody||!agingData) return;
  document.querySelectorAll(".aging-bucket").forEach(b=>b.classList.remove("active"));
  document.querySelector(`[data-aging="${bucket}"]`)?.classList.add("active");
  const rows = agingData[bucket==="overdue"?"overdue":bucket==="medium"?"medium_risk":"fresh"]||[];
  if(!rows.length) { tbody.innerHTML=`<tr><td colspan="4">${emptyState(financeeGettext("No entries in this bucket"))}</td></tr>`; return; }
  const cls = bucket==="overdue"?"days-overdue":bucket==="medium"?"days-medium":"days-fresh";
  tbody.innerHTML = rows.map(r=>`
    <tr>
      <td class="td-name">${esc(r.party_name)}</td>
      <td class="td-amount">${fmtRs(r.balance)}</td>
      <td class="td-muted">${r.last_txn}</td>
      <td><span class="days-badge ${cls}">${r.days_overdue} ${financeeHtml("days")}</span></td>
    </tr>`).join("");
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-aging]");
  if(b) renderAgingTable(b.dataset.aging);
});

// ══════════════════════════════════════════════════════════════════════════
// 10. RECENT TRANSACTIONS
// ══════════════════════════════════════════════════════════════════════════
let allTxns = [], txnType = "all";
// The latest 20 of every kind together, or of the one kind whose button is pressed.
async function loadRecentTransactions() {
  const feed = $("txn-feed");
  if(!feed) return;
  const asked = txnType;
  feed.innerHTML = `<div class="skeleton" style="height:50px;margin-bottom:6px"></div>`.repeat(4);
  const data = await apiFetch(API.recentTransactions, asked==="all" ? {limit:20} : {limit:20, type:asked});
  if(asked !== txnType) return;  // another button was pressed meanwhile
  allTxns = data||[];
  searchTxns();
}
function searchTxns() {
  const q=($("txn-search")?.value||"").toLowerCase();
  renderTxns(allTxns.filter(t=>t.party_name.toLowerCase().includes(q)||t.type.toLowerCase().includes(q)));
}
function renderTxns(list) {
  const feed = $("txn-feed");
  if(!feed) return;
  if(!list.length) { feed.innerHTML = emptyState(financeeGettext("No recent transactions")); return; }
  const iconMap  = {Sale:"fa-arrow-trend-up",Purchase:"fa-cart-shopping",Receipt:"fa-hand-holding-dollar",Payment:"fa-money-bill-transfer"};
  const clsMap   = {Sale:"txn-sale",Purchase:"txn-purchase",Receipt:"txn-receipt",Payment:"txn-payment"};
  const badgeMap = {Sale:"badge-sale",Purchase:"badge-purchase",Receipt:"badge-receipt",Payment:"badge-payment"};
  feed.innerHTML = `<div class="txn-list">${list.map(r=>`
    <div class="txn-item">
      <div class="txn-icon ${clsMap[r.type]||"txn-sale"}"><i class="fa-solid ${iconMap[r.type]||"fa-circle"}"></i></div>
      <div class="txn-body">
        <div class="txn-title">${esc(r.party_name)}</div>
        <div class="txn-meta">${r.txn_date} &nbsp;·&nbsp;<span class="txn-type-badge ${badgeMap[r.type]}">${r.type}</span></div>
      </div>
      <div class="txn-amount">${fmtRs(r.amount)}</div>
    </div>`).join("")}</div>`;
}
// "5 entries today" on the Overview, counted from the latest 20 of every kind.
function showEntriesToday() {
  const link = $("fd-entries-today");
  if(!link || txnType !== "all") return;
  const today = financeeToday();
  const count = allTxns.filter(t => t.txn_date === today).length;
  link.hidden = !count;
  setEl("fd-entries-count", count >= 20 ? financeeGettext("20+ entries today") : countOf(count, "1 entry today", "%(n)s entries today"));
}
$("txn-search")?.addEventListener("input", searchTxns);
document.addEventListener("click", e => {
  if(e.target.matches("[data-txn-type]")) {
    document.querySelectorAll("[data-txn-type]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    txnType = e.target.dataset.txnType;
    loadRecentTransactions();
  }
});

// ══════════════════════════════════════════════════════════════════════════
// 11. EXPENSE KPIs & CATEGORIES
// ══════════════════════════════════════════════════════════════════════════
async function loadExpenseKpi() {
  const data = await apiFetch(API.expenseKpi);
  if(!data) return;
  setMoney("kpi-expense-today", data.today);
  setMoney("kpi-expense-month", data.this_month);
  setMoney("kpi-expense-year",  data.this_year);
  setMoney("fd-expense-today",  data.today);
  expensesToday = parseFloat(data.today) || 0;
  monthSoFar.expenses = parseFloat(data.this_month) || 0;
  showMonthSoFar();
}

// Today's expenses, one row for each description. What the descriptions leave
// out comes as one last row, so the rows add up to the day's figure: entries
// without a note, or money an expense party gave back.
// An amount of that list is in whole rupees, with its paisas when it has any.
function rsExactHtml(n) {
  const paisas = Math.round((parseFloat(n) || 0) * 100), part = paisas % 100 !== 0 ? 2 : 0;
  const figure = (Math.abs(paisas) / 100).toLocaleString("en-US", {minimumFractionDigits: part, maximumFractionDigits: part});
  return `<span class="fd-money">${paisas < 0 ? "−" : ""}<span class="fd-rs">Rs</span> ${figure}</span>`;
}
let expensesToday = null;
async function openTodayExpenses() {
  const tbody = $("today-expenses-body");
  if(!tbody) return;
  showModal("today-expenses-modal-overlay");
  tbody.innerHTML = skeletonRows(3,3);
  const today = financeeToday();
  const [rows, kpi] = await Promise.all([apiFetch(API.expenseDescriptions, {limit:100, from:today, to:today}), apiFetch(API.expenseKpi)]);
  const list = Array.isArray(rows) ? rows : [];
  const total = kpi ? parseFloat(kpi.today) || 0 : (expensesToday || 0);
  const named = list.reduce((sum, row) => sum + (parseFloat(row.total) || 0), 0);
  const rest = Math.round((total - named) * 100) / 100;
  if(rest) list.push({description: financeeGettext(rest > 0 ? "Other entries" : "Money back"), category: "", total: rest});
  if($("today-expenses-total")) $("today-expenses-total").innerHTML = rsExactHtml(total);
  tbody.innerHTML = list.length ? list.map(row => `
    <tr>
      <td class="td-name">${esc(row.description)}</td>
      <td class="td-muted">${esc(row.category)}</td>
      <td class="td-amount">${rsExactHtml(row.total)}</td>
    </tr>`).join("") : `<tr><td colspan="3">${emptyState(financeeGettext("No expense today."))}</td></tr>`;
}
$("open-today-expenses")?.addEventListener("click", openTodayExpenses);
$("open-today-expenses-2")?.addEventListener("click", openTodayExpenses);
async function loadExpenseCategories(p={}) {
  const cont = $("expense-cat-list");
  if(!cont) return;
  cont.innerHTML = `<div class="skeleton" style="height:24px;margin-bottom:8px"></div>`.repeat(3);
  const data = await apiFetch(API.expenseCategories, {limit:6,...p});
  if(!data||!data.length) { cont.innerHTML=emptyState(financeeGettext("No expense data")); return; }
  const max = Math.max(...data.map(d=>parseFloat(d.total)));
  cont.innerHTML = `<div class="expense-cat-list">${data.map(d=>`
    <div class="expense-cat-item">
      <div class="expense-cat-label"><strong>${esc(d.category)}</strong><span>${fmtRs(d.total)}</span></div>
      <div class="expense-bar-track"><div class="expense-bar-fill" style="width:${((parseFloat(d.total)/max)*100).toFixed(1)}%"></div></div>
    </div>`).join("")}</div>`;
}
async function loadExpenseDescriptions(p={}) {
  const tbody = $("expense-desc-body");
  if(!tbody) return;
  tbody.innerHTML = skeletonRows(4,5);
  const data = await apiFetch(API.expenseDescriptions, {limit:8,...p});
  if(!data||!data.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No data"))}</td></tr>`; return; }
  tbody.innerHTML = data.map((r,i)=>`
    <tr>
      <td>${rankBadge(i+1)}</td>
      <td class="td-name">${esc(r.description)}</td>
      <td class="td-muted">${esc(r.category)}</td>
      <td class="td-amount">${fmtRs(r.total)}</td>
      <td class="td-muted">${r.count}×</td>
    </tr>`).join("");
}
document.addEventListener("click", async e => {
  if(e.target.matches("[data-expense-range]")) {
    document.querySelectorAll("[data-expense-range]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    const p = rangeToParams(e.target.dataset.expenseRange);
    await Promise.all([loadExpenseCategories(p)]);
  }
  if(e.target.matches("[data-expense-range2]")) {
    document.querySelectorAll("[data-expense-range2]").forEach(b=>b.classList.remove("active"));
    e.target.classList.add("active");
    await loadExpenseDescriptions(rangeToParams(e.target.dataset.expenseRange2));
  }
});

// ══════════════════════════════════════════════════════════════════════════
// 12. PARTY BALANCES MODAL
// ══════════════════════════════════════════════════════════════════════════
let pbAllData = [];
async function loadPartyBalanceSummary() {
  const data = await apiFetch(API.partyBalances);
  const arr = Array.isArray(data) ? data : (data ? Object.values(data) : []);
  pbAllData = arr;
  setEl("pb-total-count", arr.length);
  setEl("pb-total-meta", financeeGettext("Total parties with balance"));
}
async function openPartyBalance() {
  showModal("party-balance-modal-overlay");
  if(!pbAllData.length) {
    const data = await apiFetch(API.partyBalances);
    pbAllData = Array.isArray(data) ? data : (data ? Object.values(data) : []);
  }
  renderPartyBalance(pbAllData);
}
function renderPartyBalance(list) {
  const tbody = $("party-balance-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No party balances"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r => {
    // Legacy endpoints return {name, balance} — balance is net (positive=debit, negative=credit)
    const name    = r.party_name || r.name || "";
    const ptype   = r.party_type || r.type || "—";
    const net     = parseFloat(r.balance ?? (r.debit_balance - r.credit_balance) ?? 0);
    const debit   = net > 0 ? net : 0;
    const credit  = net < 0 ? Math.abs(net) : 0;
    return `<tr>
      <td class="td-name">${esc(name)}</td>
      <td class="td-muted">${esc(ptype)}</td>
      <td class="${debit?"td-pos":""}">${debit ? fmt(debit) : "—"}</td>
      <td class="${credit?"td-neg":""}">${credit ? fmt(credit) : "—"}</td>
      <td class="${net<0?"td-neg":"td-pos"} td-amount">${fmt(Math.abs(net))} ${net<0?financeeGettext("(Cr)"):financeeGettext("(Dr)")}</td>
    </tr>`;
  }).join("");
}
// Filters
$("pb-search")?.addEventListener("input", filterPB);
$("pb-type-filter")?.addEventListener("change", filterPB);
$("pb-balance-filter")?.addEventListener("change", filterPB);
function filterPB() {
  const q    = ($("pb-search")?.value||"").toLowerCase();
  const type = ($("pb-type-filter")?.value||"").toLowerCase();
  const bal  = ($("pb-balance-filter")?.value||"");
  renderPartyBalance(pbAllData.filter(r => {
    const name = (r.party_name||r.name||"").toLowerCase();
    const rtype= (r.party_type||r.type||"").toLowerCase();
    const net  = parseFloat(r.balance??0);
    if(q && !name.includes(q)) return false;
    if(type && !rtype.includes(type)) return false;
    if(bal==="debit"  && net <= 0) return false;
    if(bal==="credit" && net >= 0) return false;
    return true;
  }));
}

// ══════════════════════════════════════════════════════════════════════════
// 13. RECEIVABLE MODAL
// ══════════════════════════════════════════════════════════════════════════
let receivableRows = null;
const receivableCategoryLabels = {
  customer: financeeGettext("Customer"),
  vendor: financeeGettext("Vendor"),
  unclassified: financeeGettext("Unclassified"),
};

async function loadReceivableSummary() {
  const data = await apiFetch(API.receivable);
  receivableRows = Array.isArray(data) ? data : [];
  const total = receivableRows.reduce((sum, row) => sum + Math.abs(parseFloat(row.balance ?? 0)), 0);
  const parties = receivableRows.length === 1 ? financeeGettext("party") : financeeGettext("parties");
  setMoney("rec-total", total);
  setWords("fd-rec-words", total);
  setEl("rec-count", fmtN(receivableRows.length) + " " + parties);
  filterReceivables();
}

async function openReceivable() {
  $("rec-search").value = "";
  showModal("receivable-modal-overlay");
  if (receivableRows === null) await loadReceivableSummary();
  else filterReceivables();
}

function renderReceivable(list) {
  const tbody=$("receivable-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="3">${emptyState(financeeGettext("No receivables"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r=>`
    <tr>
      <td class="td-name">${esc(r.party_name||r.name||"")}</td>
      <td class="td-muted">${esc(receivableCategoryLabels[r.secondary_account_type] || receivableCategoryLabels.unclassified)}</td>
      <td class="td-pos td-amount">${fmt(Math.abs(parseFloat(r.balance??r.receivable??0)))}</td>
    </tr>`).join("");
}

function filterReceivables() {
  const search = ($("rec-search")?.value || "").trim().toLowerCase();
  renderReceivable((receivableRows || []).filter(row =>
    (row.party_name || row.name || "").toLowerCase().includes(search)
  ));
}

$("rec-search")?.addEventListener("input", filterReceivables);

let bankAccountRows = null;

async function loadBankAccounts() {
  if (!$("open-bank-accounts")) return;
  const report = await apiFetch(API.bankAccounts);
  bankAccountRows = report?.accounts || [];
  for (const side of ["debit", "credit"]) {
    if (report) setMoney("bank-" + side + "-total", report[side + "_total"]); else setEl("bank-" + side + "-total", "—");
    setEl("bank-report-" + side + "-total", report ? fmt(report[side + "_total"]) : "—");
  }
  // The tile shows the money in the bank. What is owed to a bank (an overdrawn
  // account) takes the place of the line under it, which has room for one fact.
  const owed = !!(report && Math.round(parseFloat(report.credit_total) || 0) > 0);
  setWords("fd-bank-words", report && !owed ? report.debit_total : 0);
  setEl("fd-bank-count", countOf(bankAccountRows.length, "1 account", "%(n)s accounts"));
  if ($("fd-bank-count")) $("fd-bank-count").hidden = owed;
  if ($("fd-bank-owed")) $("fd-bank-owed").hidden = !owed;
  renderBankAccounts();
}

async function openBankAccounts() {
  $("bank-account-search").value = "";
  showModal("bank-accounts-modal-overlay");
  if (bankAccountRows === null) await loadBankAccounts();
  else renderBankAccounts();
}

function renderBankAccounts() {
  const body = $("bank-accounts-body");
  if (!body) return;
  const search = $("bank-account-search").value.trim().toLowerCase();
  const rows = (bankAccountRows || []).filter(row => row.account.toLowerCase().includes(search));
  body.innerHTML = rows.length ? rows.map(row => `<tr>
      <td class="td-name">${esc(row.account)}</td>
      <td class="td-amount">${fmt(row.debit_balance)}</td>
      <td class="td-amount">${fmt(row.credit_balance)}</td>
    </tr>`).join("") : `<tr><td colspan="3">${emptyState(financeeGettext("No records found"))}</td></tr>`;
}

$("bank-account-search")?.addEventListener("input", renderBankAccounts);

// ══════════════════════════════════════════════════════════════════════════
// 14. PAYABLE MODAL
// ══════════════════════════════════════════════════════════════════════════
let payAllData = [];
async function loadPayableSummary() {
  const data = await apiFetch(API.payable);
  const arr  = Array.isArray(data)?data:(data?Object.values(data):[]);
  payAllData = arr;
  const total = arr.reduce((s,r)=>s+Math.abs(parseFloat(r.balance??r.payable??0)),0);
  setMoney("pay-total", total);
  setWords("fd-pay-words", total);
  setEl("pay-count", fmtN(arr.length) + " " + (arr.length === 1 ? financeeGettext("party") : financeeGettext("parties")));
}
async function openPayable() {
  showModal("payable-modal-overlay");
  if(!payAllData.length) { const d=await apiFetch(API.payable); payAllData=Array.isArray(d)?d:(d?Object.values(d):[]); }
  renderPayable(payAllData);
}
function renderPayable(list) {
  const tbody=$("payable-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="2">${emptyState(financeeGettext("No payables"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r=>`
    <tr>
      <td class="td-name">${esc(r.party_name||r.name||"")}</td>
      <td class="td-neg td-amount">${fmt(Math.abs(parseFloat(r.balance??r.payable??0)))}</td>
    </tr>`).join("");
}
$("pay-search")?.addEventListener("input", function() {
  const q=this.value.toLowerCase();
  renderPayable(payAllData.filter(r=>(r.party_name||r.name||"").toLowerCase().includes(q)));
});

// ══════════════════════════════════════════════════════════════════════════
// 15. EXPENSE PARTIES MODAL
// ══════════════════════════════════════════════════════════════════════════
let epAllData = [];
async function loadExpensePartySummary() {
  const data = await apiFetch(API.expenseParties);
  const arr  = Array.isArray(data)?data:(data?Object.values(data):[]);
  epAllData  = arr;
  const total= arr.reduce((s,r)=>s+Math.abs(parseFloat(r.balance??0)),0);
  setMoney("ep-total", total);
}
async function openExpenseParty() {
  showModal("exp-party-modal-overlay");
  if(!epAllData.length) { const d=await apiFetch(API.expenseParties); epAllData=Array.isArray(d)?d:(d?Object.values(d):[]); }
  renderExpenseParty(epAllData);
}
function renderExpenseParty(list) {
  const tbody=$("exp-party-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="2">${emptyState(financeeGettext("No data"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r=>{
    const bal = parseFloat(r.balance??0);
    return `<tr>
      <td class="td-name">${esc(r.party_name||r.name||"")}</td>
      <td class="${bal<0?"td-neg":"td-pos"} td-amount">${fmt(Math.abs(bal))} ${bal<0?financeeGettext("(Cr)"):financeeGettext("(Dr)")}</td>
    </tr>`;
  }).join("");
}
$("ep-search")?.addEventListener("input", function() {
  const q=this.value.toLowerCase();
  renderExpenseParty(epAllData.filter(r=>(r.party_name||r.name||"").toLowerCase().includes(q)));
});

// ══════════════════════════════════════════════════════════════════════════
// 16. ITEMS MODAL
// ══════════════════════════════════════════════════════════════════════════
let itemsAllData = [];
async function loadAndShowItems() {
  showModal("items-modal-overlay");
  if(!itemsAllData.length) {
    $("items-body").innerHTML = skeletonRows(6,5);
    const data = await apiFetch(API.items);
    itemsAllData = Array.isArray(data)?data:(data?Object.values(data):[]);
    // Populate category filter
    const cats = [...new Set(itemsAllData.map(r=>r.category||"N/A").filter(Boolean))].sort();
    const sel  = $("items-cat-filter");
    cats.forEach(c=>{ const o=document.createElement("option"); o.value=c; o.textContent=c; sel.appendChild(o); });
  }
  renderItems(itemsAllData);
}
function renderItems(list) {
  const tbody=$("items-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="5">${emptyState(financeeGettext("No items found"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r=>`
    <tr>
      <td class="td-name">${esc(r.item_name||r.name||"")}</td>
      <td class="td-muted">${esc(r.category||financeeGettext("N/A"))}</td>
      <td class="td-muted">${esc(r.brand||"—")}</td>
      <td class="td-amount">${fmt(r.sale_price||0)}</td>
      <td>${r.units_in_stock==null?"—":fmtN(r.units_in_stock)}</td>
    </tr>`).join("");
}
function filterItems() {
  const q=$("items-search").value.toLowerCase(), cat=$("items-cat-filter").value;
  renderItems(itemsAllData.filter(r=>{
    const c=r.category||"N/A";   // as the category list names an item without one
    return `${r.item_name||r.name||""} ${c}`.toLowerCase().includes(q)&&(!cat||c===cat);
  }));
}
$("items-search")?.addEventListener("input", filterItems);
$("items-cat-filter")?.addEventListener("change", filterItems);

// ══════════════════════════════════════════════════════════════════════════
// 17. PARTIES MODAL
// ══════════════════════════════════════════════════════════════════════════
let partiesAllData = [];
async function loadAndShowParties() {
  showModal("parties-modal-overlay");
  if(!partiesAllData.length) {
    $("parties-body").innerHTML = skeletonRows(6,3);
    const data = await apiFetch(API.parties);
    partiesAllData = Array.isArray(data)?data:(data?Object.values(data):[]);
  }
  setEl("parties-total-count", partiesAllData.length);
  renderParties(partiesAllData);
}
async function loadPartiesSummary() {
  if(!$("parties-total-count")) return;  // for those who may view parties
  const data = await apiFetch(API.parties);
  partiesAllData = Array.isArray(data)?data:(data?Object.values(data):[]);
  setEl("parties-total-count", partiesAllData.length);
}
function renderParties(list) {
  const tbody=$("parties-body");
  if(!tbody) return;
  if(!list.length) { tbody.innerHTML=`<tr><td colspan="3">${emptyState(financeeGettext("No parties found"))}</td></tr>`; return; }
  tbody.innerHTML = list.map(r=>`
    <tr>
      <td class="td-name">${esc(r.party_name||r.name||"")}</td>
      <td class="td-muted">${esc(r.party_type||r.type||"—")}</td>
      <td class="td-muted">${esc(r.contact_info||r.contact||"—")}</td>
    </tr>`).join("");
}
$("parties-search")?.addEventListener("input", filterParties);
$("parties-type-filter")?.addEventListener("change", filterParties);
function filterParties() {
  const q=($("parties-search")?.value||"").toLowerCase();
  const t=($("parties-type-filter")?.value||"").toLowerCase();
  renderParties(partiesAllData.filter(r=>{
    const n=(r.party_name||r.name||"").toLowerCase();
    const rt=(r.party_type||r.type||"").toLowerCase();
    const c=(r.contact_info||r.contact||"").toLowerCase();
    return (n.includes(q)||c.includes(q))&&(!t||rt.includes(t));
  }));
}

// ══════════════════════════════════════════════════════════════════════════
// MODAL HELPERS
// ══════════════════════════════════════════════════════════════════════════
function showModal(id) { const m=$(id); if(m){ m.style.display="flex"; document.body.style.overflow="hidden"; } }
function closeModal(id) { const m=$(id); if(m){ m.style.display="none"; document.body.style.overflow=""; } }

// Close on overlay click
document.addEventListener("click", e => {
  if(e.target.classList.contains("modal-overlay")) closeModal(e.target.id);
});

// ══════════════════════════════════════════════════════════════════════════
// BIND ALL EVENTS (click-to-open cards and buttons)
// ══════════════════════════════════════════════════════════════════════════
function bindEvents() {
  $("open-party-balance")?.addEventListener("click", openPartyBalance);
  $("open-parties")?.addEventListener("click", loadAndShowParties);
  $("open-parties-qa")?.addEventListener("click", loadAndShowParties);
  $("open-receivable")?.addEventListener("click", openReceivable);
  $("open-bank-accounts")?.addEventListener("click", openBankAccounts);
  $("open-payable")?.addEventListener("click", openPayable);
  $("open-exp-party")?.addEventListener("click", openExpenseParty);
  $("open-items-btn")?.addEventListener("click", loadAndShowItems);

  // Modal close buttons (new class)
  document.querySelectorAll(".modal-close-btn").forEach(btn => {
    btn.addEventListener("click", e => {
      const overlay = e.target.closest(".modal-overlay");
      if(overlay) closeModal(overlay.id);
    });
  });

  // Refresh all
  $("dash-refresh-all")?.addEventListener("click", initDashboard);

  // Generic table search
  document.querySelectorAll("[data-search-for]").forEach(inp => {
    inp.addEventListener("input", function() {
      const q=this.value.toLowerCase();
      document.querySelector(`#${this.dataset.searchFor} tbody`)
        ?.querySelectorAll("tr")
        .forEach(tr=>{ tr.style.display=tr.textContent.toLowerCase().includes(q)?"":"none"; });
    });
  });

  // PDF buttons for simple sections
  document.addEventListener("click", e => {
    const btn = e.target.closest("[data-pdf]");
    if(!btn || btn.id==="chart-pdf-btn" || btn.id==="cash-pdf-btn") return;
    exportSectionPdf(btn.dataset.pdf);
  });

  // PDF for modals
  $("pb-pdf-btn")?.addEventListener("click", ()=>exportModalPdf(financeeGettext("Party Balances"),"party-balance-table"));
  $("rec-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Accounts Receivable"),"receivable-table"));
  $("bank-accounts-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Bank Accounts"),"bank-accounts-table"));
  $("pay-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Accounts Payable"),"payable-table"));
  $("items-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Items List"),"items-table"));
  $("parties-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Parties List"),"parties-table"));
  $("ep-pdf-btn")?.addEventListener("click",()=>exportModalPdf(financeeGettext("Expense Party Balances"),"exp-party-table"));
}

// ══════════════════════════════════════════════════════════════════════════
// PDF EXPORT
// ══════════════════════════════════════════════════════════════════════════
function exportSectionPdf(section) {
  if (!pdfOn()) return;
  const {jsPDF} = window.jspdf;
  const doc = new jsPDF({orientation:"landscape",unit:"mm",format:"a4"});
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  const titles = {
    "low-stock":financeeGettext("Low Stock Items"),"fast-moving":financeeGettext("Fast Moving Items"),"stale-stock":financeeGettext("Stale Stock"),
    "top-customers":financeeGettext("Top Customers"),"top-vendors":financeeGettext("Top Vendors"),"aging":financeeGettext("Receivables Aging"),
    "transactions":financeeGettext("Recent Transactions"),"expenses":financeeGettext("Top Expense Descriptions"),
  };
  const tableIds = {
    "low-stock":"low-stock-table","fast-moving":"fast-moving-table","stale-stock":"stale-stock-table",
    "top-customers":"top-customers-table","top-vendors":"top-vendors-table","aging":"aging-table",
    "expenses":"expense-desc-table",
  };
  doc.setFontSize(15); doc.text(titles[section]||section, 14, 16);
  doc.setFontSize(8); doc.setTextColor(100); doc.text(financeeGettext("Generated: ")+new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK")),14,22);
  if(section==="transactions") {
    doc.autoTable({startY:26,head:[[financeeGettext("Date"),financeeGettext("Type"),financeeGettext("Party"),financeeGettext("Amount")]],
      body:allTxns.map(t=>[t.txn_date,t.type,t.party_name,fmt(t.amount)]),
      styles:{fontSize:8},headStyles:{fillColor:[59,130,246]}});
  } else if(tableIds[section]) {
    doc.autoTable({html:"#"+tableIds[section],startY:26,styles:{fontSize:8},headStyles:{fillColor:[59,130,246]}});
  }
  doc.save(`${section}_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
}

function exportModalPdf(title, tableId) {
  if (!pdfOn()) return;
  const {jsPDF} = window.jspdf;
  const doc = new jsPDF({unit:"mm",format:"a4"});
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  doc.setFontSize(15); doc.text(title, 14, 16);
  doc.setFontSize(8); doc.setTextColor(100); doc.text(financeeGettext("Generated: ")+new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK")),14,22);
  doc.autoTable({html:"#"+tableId,startY:26,styles:{fontSize:8},headStyles:{fillColor:[59,130,246]}});
  doc.save(`${title.replace(/\s+/g,"_").toLowerCase()}_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
}

// ══════════════════════════════════════════════════════════════════════════
// STOCK RESERVED ON DRAFTS
// The card is only rendered for users who may see it (and only when drafts
// are switched on for the company), so return early — fetching nothing —
// when it is absent.
// ══════════════════════════════════════════════════════════════════════════
async function loadDraftCard() {
  const card = $("draft-reservations-card");
  if (!card) return;

  const data = await apiFetch(API.draftReservations, { limit: 5 });
  if (!data) return;

  setEl("draft-open-count", String(data.open_drafts || 0));
  setEl("draft-reserved-units", String(data.reserved_units || 0));
  setEl("draft-oldest-days", String(data.oldest_days || 0));

  // The ageing chip appears only when something is actually ageing; a
  // permanent "0" trains people to ignore it.
  const aged = Number(data.aged_drafts || 0);
  const agedChip = $("draft-aged-chip");
  if (agedChip) {
    agedChip.hidden = aged === 0;
    setEl("draft-aged-count", String(aged));
  }

  const body = document.querySelector("#draft-reservations-table tbody");
  if (!body) return;
  const rows = data.recent || [];
  body.innerHTML = rows.length
    ? rows.map(r => `<tr>
          <td>${featureOn("draft_invoices", "drafts")
                ? `<a href="/draft/?open=${encodeURIComponent(r.draft_invoice_id)}">#${esc(r.draft_invoice_id)}</a>`
                : `#${esc(r.draft_invoice_id)}`}</td>
          <td>${esc(r.customer)}</td>
          <td>${esc(r.draft_date)}</td>
          <td>${esc(String(r.reserved_units))}</td>
          <td>${esc(String(r.days_outstanding))}</td>
        </tr>`).join("")
    : ("<tr><td colspan=\"5\" style=\"text-align:center;opacity:.6;\">" + financeeHtml("Nothing reserved") + "</td></tr>");
}
