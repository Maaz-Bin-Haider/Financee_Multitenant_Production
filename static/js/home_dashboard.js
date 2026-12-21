var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeHtml = function (message) { return financeeGettext(message).replace(/[&<>"']/g, function (ch) { return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]; }); };
/**
 * home_dashboard.js — the Dashboard: Overview and Insights, and the lists they open.
 * The figures come from the /home/api/ requests; nothing here works a figure out of the books.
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
  partyBalances:       "/home/api/party-balances/",
  receivable:          "/home/api/receivable/",
  payable:             "/home/api/payable/",
  bankAccounts:        "/home/api/bank-accounts/",
  expenseParties:      "/home/api/expense-party-balances/",
  parties:             "/home/api/parties/",
};

// The company's own currency (base.html). The texts of the alerts come from the
// database naming the rupee, so its code goes in there too.
const CURRENCY    = window.FINANCEE_CURRENCY || "PKR";
const ownCurrency = text => String(text || "").replace(/\bPKR(?= -?\d)/g, CURRENCY);
const MONEY = new Intl.NumberFormat("en-AE", { style:"currency", currency:CURRENCY, currencyDisplay:"code", minimumFractionDigits:2, maximumFractionDigits:2 });
const fmt  = n => MONEY.format(parseFloat(n) || 0);
const fmtN = n => (parseFloat(n) || 0).toLocaleString("en-AE");
const esc  = s => String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const $    = id => document.getElementById(id);
const setEl = (id, v) => { const e=$(id); if(e) e.textContent=v; };

// The Dashboard's own figures are whole rupees with a small "Rs", as they are
// said in the shop; another currency has its code there. The ledgers in the
// popups keep the exact amount (fmt).
const SIGN   = CURRENCY === "PKR" ? "Rs" : CURRENCY;
const WHOLE  = new Intl.NumberFormat("en-US", { maximumFractionDigits:0 });
const whole  = n => WHOLE.format(Math.abs(Math.round(parseFloat(n) || 0)));
const minus  = n => (Math.round(parseFloat(n) || 0) < 0 ? "−" : "");
const fmtRs  = n => `${minus(n)}${SIGN} ${whole(n)}`;
const rsHtml = n => `${minus(n)}<span class="fd-rs">${SIGN}</span> ${whole(n)}`;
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

// ══════════════════════════════════════════════════════════════════════════
// SMALL PARTS
// ══════════════════════════════════════════════════════════════════════════
// Financee's own line icons (static/css/financee_icons.css).
const ic   = (name, cls) => `<i class="fi fi-${name}${cls ? " " + cls : ""}" aria-hidden="true"></i>`;
const att  = s => esc(s).replace(/"/g, "&quot;");
const T    = (message, values) => esc(values ? financeeFormat(message, values) : financeeGettext(message));
const nm   = s => `<bdi>${esc(s)}</bdi>`;   // a name typed by the business keeps its own direction
const num  = n => parseFloat(n) || 0;
const fit  = n => { const digits = whole(n).replace(/\D/g, "").length; return digits >= 10 ? " fd-fig--xl" : digits >= 8 ? " fd-fig--l" : ""; };
const shortFig = n => lakhWords(n) || minus(n) + whole(n);   // 535600 -> "5.36 lakh"
const pct  = (value, top) => (value > 0 ? Math.max(3, Math.round(value / top * 100)) : 0);
const initials = name => {
  const words = String(name || "").replace(/[^A-Za-z\u0600-\u06FF ]/g, " ").trim().split(/\s+/);
  return (((words[0] || "")[0] || "") + ((words[1] || "")[0] || "")).toUpperCase() || "•";
};
const empty = (icon, message, sub, small) => `<div class="fd-empty${small ? " fd-empty--s" : ""}">${ic(icon)}<strong>${message}</strong>${sub ? `<span>${sub}</span>` : ""}</div>`;
const skel  = rows => `<div class="fd-skels">${'<span class="skeleton fd-skel-row"></span>'.repeat(rows)}</div>`;
const more  = (href, label) => (href ? `<a class="fd-link" href="${att(href)}">${T(label)}${ic("chev-r", "fi-flip")}</a>` : "");

// Dates are the system's own (financeeToday), counted as plain days.
const dateLocale = () => (typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK");
const utcDay   = day => new Date(Date.UTC(+day.slice(0, 4), day.slice(5, 7) - 1, +day.slice(8, 10)));
const addDays  = (day, n) => { const d = utcDay(day); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const dateText = (day, how) => utcDay(day).toLocaleDateString(dateLocale(), Object.assign({timeZone: "UTC", day: "numeric", month: "short"}, how));
const dayLabel = (day, today = financeeToday()) => (day === today ? financeeGettext("Today") : day === addDays(today, -1) ? financeeGettext("Yesterday") : dateText(day, {weekday: "short"}));

// Where the buttons of the lists lead, each only when the company and the user may open it
// (data-u-… on the page's root). A document or a name is opened through Search everything.
const URLS = ($("fd-root") && $("fd-root").dataset) || {};
const U    = name => URLS["u" + name] || "";
const SPOT = URLS.spot === "1";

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

// What each list was last given, and one request for a list at a time. Refresh, and
// opening a list, ask again.
const D = {};
const pending = {};
function need(key, load) { return pending[key] || (pending[key] = Promise.resolve(load()).then(value => (D[key] = value))); }
function again(...keys) { keys.forEach(key => { delete pending[key]; }); }
const rowsOf = data => (Array.isArray(data) ? data : data && typeof data === "object" ? Object.values(data) : []);
const owed = (row, field) => ({name: row.party_name || row.name || "", balance: Math.abs(num(row.balance ?? row[field])), kind: row.secondary_account_type || ""});
const byBalance = (a, b) => b.balance - a.balance;

const needCollect  = () => need("collect", async () => rowsOf(await apiFetch(API.receivable)).map(row => owed(row, "receivable")).sort(byBalance));
const needPay      = () => need("pay", async () => rowsOf(await apiFetch(API.payable)).map(row => owed(row, "payable")).sort(byBalance));
const needBanks    = () => need("banks", () => apiFetch(API.bankAccounts));
const needCash     = () => need("cash", () => apiFetch(API.cashBalance));
const needAlerts   = () => need("alerts", async () => rowsOf(await apiFetch(API.smartAlerts)));
const needExpBal   = () => need("expbal", async () => rowsOf(await apiFetch(API.expenseParties)).map(row => ({name: row.party_name || row.name || "", balance: num(row.balance)})));
const needParties  = () => need("parties", async () => rowsOf(await apiFetch(API.parties)));
// Every name with money owed either way: above zero they owe you, below zero you owe them.
const needBalances = () => need("balances", async () => rowsOf(await apiFetch(API.partyBalances))
  .map(row => ({name: row.party_name || row.name || "", balance: num(row.balance)})).filter(row => Math.round(row.balance) !== 0)
  .sort((a, b) => Math.abs(b.balance) - Math.abs(a.balance)));
// Every item with its pieces, from the list the Stock card is counted from. Five or more is
// in stock, one to four is running out, none is out of stock, as the card counts them.
const stockState = count => (count === 0 ? "out" : count < 5 ? "low" : "ok");
const needStock    = () => need("stock", async () => rowsOf(await apiFetch(API.lowStock, {threshold: 100000})).map(row => {
  const count = parseInt(row.units_in_stock) || 0;
  return {name: row.item_name || "", cat: row.category && row.category !== "N/A" ? row.category : "", count, price: num(row.sale_price), state: stockState(count)};
}));
const TX_KINDS = ["all", "Sale", "Purchase", "Receipt", "Payment"];
const needTx       = kind => need("tx:" + kind, async () => rowsOf(await apiFetch(API.recentTransactions, kind === "all" ? {limit: 60} : {limit: 60, type: kind})));
// Today's expenses, one row for each description. What the descriptions leave out comes as
// one last row, so the rows add up to the day's figure: entries without a note, or money an
// expense party gave back.
let expensesToday = null;
const needExpToday = () => need("expToday", async () => {
  const today = financeeToday();
  const [rows, kpi] = await Promise.all([apiFetch(API.expenseDescriptions, {limit: 100, from: today, to: today}), apiFetch(API.expenseKpi)]);
  const list = rowsOf(rows).map(row => ({name: row.description || "", cat: row.category || "", total: num(row.total), count: parseInt(row.count) || 1}));
  const total = kpi ? num(kpi.today) : (expensesToday || 0);
  const rest = Math.round((total - list.reduce((sum, row) => sum + row.total, 0)) * 100) / 100;
  if(rest) list.push({name: financeeGettext(rest > 0 ? "Other entries" : "Money back"), cat: "", total: rest, count: 0});
  return {list, total};
});

// ══════════════════════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", () => {
  // The system's own date, not the computer's.
  const [y, m, d] = financeeToday().split("-").map(Number);
  setEl("dash-date", new Date(y, m - 1, d).toLocaleDateString(dateLocale(), {weekday:"long",year:"numeric",month:"long",day:"numeric"}));
  bindPages();
  bindEvents();
  initDashboard();
});

// Dashboard sub-feature -> [the box it fills, its loader]. A box that is not on
// the page (switched off, or not for this user) is not loaded.
const OVERVIEW_WIDGETS = {
  smart_alerts:        [["dash-alerts-bell", () => loadSmartAlerts()]],
  sales_overview:      [["kpi-sales-today", () => loadSalesToday()], ["kpi-sales-today", () => loadMonthSoFar()]],
  stock_overview:      [["kpi-total-units", () => loadStockKpi()], ["kpi-total-units", () => loadStockWorth()]],
  expenses:            [["fd-expense-today", () => loadExpenseKpi()]],
  cash_balance:        [["cash-kpi-card", () => loadCashBalance()]],
  balances:            [["open-receivable", () => loadReceivableSummary()], ["open-payable", () => loadPayableSummary()],
                        ["open-bank-accounts", () => loadBankAccounts()]],
  recent_transactions: [["txn-feed", () => loadRecentTransactions().then(showEntriesToday)]],
};
const INSIGHTS_WIDGETS = {
  sales_overview:      [["sales-chart", () => loadSalesChart()]],
  stock_overview:      [["low-stock-list", () => loadLowStock()], ["fast-moving-list", () => loadFastMoving()],
                        ["stale-stock-list", () => loadStaleStock()]],
  top_parties:         [["top-customers-list", () => loadTopCustomers()], ["top-vendors-list", () => loadTopVendors()]],
  receivables_aging:   [["aging-list", () => loadReceivablesAging()]],
  expenses:            [["expense-cat-list", () => loadExpenseCategories()]],
  balances:            [["parties-body", () => loadPartiesCard()]],
};
// What each card of Insights shows now: the pressed button of its row.
const INS = { sales: "7d", exp: "mtd", topc: "all", tops: "all", low: "5", fast: "30", stale: "30", age: "all" };
const INS_LOAD = {
  sales: () => loadSalesChart(), exp: () => loadExpenseCategories(), topc: () => loadTopCustomers(), tops: () => loadTopVendors(),
  low: () => loadLowStock(), fast: () => loadFastMoving(), stale: () => loadStaleStock(),
  tx: () => loadRecentTransactions(),
};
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
  again(...Object.keys(pending));
  const jobs = loadWidgets(OVERVIEW_WIDGETS);
  jobs.push(loadDraftBadge());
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
  document.body.classList.toggle("fd-on-insights", insights);
  if(location.hash !== (insights ? "#insights" : "") && !(location.hash === "#overview" && !insights)) {
    history.replaceState(null, "", insights ? "#insights" : location.pathname + location.search);
  }
  if(insights && pagesReady) loadInsights();
  const target = jumpTo && $(jumpTo);
  if(target && !target.hidden) target.scrollIntoView({block:"start", behavior:"smooth"});
  else window.scrollTo(0, 0);
}
function bindPages() {
  window.addEventListener("hashchange", () => showPage(location.hash === "#insights" ? "insights" : "overview"));
  $("fd-menu")?.addEventListener("click", () => window.financeeMenu && window.financeeMenu(true));
  $("fd-mbar-menu")?.addEventListener("click", () => window.financeeMenu && window.financeeMenu(true));
  if(location.hash === "#insights") showPage("insights");
  pagesReady = true;
}

// ══════════════════════════════════════════════════════════════════════════
// OVERVIEW — today, the stock, and the four balances
// ══════════════════════════════════════════════════════════════════════════
// The bell carries the count and opens the list; nothing opens by itself.
async function loadSmartAlerts() {
  await needAlerts();
  showBell();
}
// What needs the owner's eye, in plain words: the alerts the books raise, once for each customer,
// then what the Stock card and the draft bills already show. An alert worded some other way is
// shown as it came. "now" rows are counted on the bell; "info" rows are only listed.
function attention() {
  const list = [], byName = {};
  if($("dash-alerts-bell")) (D.alerts || []).forEach(alert => {
    const title = String(alert.title || ""), text = String(alert.message || "");
    const amount = (text.match(/PKR (-?\d+(?:\.\d+)?)/) || [])[1];
    const who = title.match(/^(Stale Receivable|Risky Customer): (.+)$/);
    if(title === "Negative Cash Balance" && amount != null) {
      list.push({tone: "danger", title: T("Cash in hand is below zero"), text: T("It shows %(amt)s. Check the cash entries.", {amt: fmtRs(amount)}),
        act: $("cash-kpi-card") ? `<button type="button" class="fd-btn fd-btn--sm fd-btn--ghost" data-fd-dlg="bank">${T("View")}</button>` : ""});
    } else if(title === "No Sales Today") {
      list.push({tone: "warn", title: T("No sale yet today"), text: T("The first bill of the day shows here."), act: actLink("Sale", "New Sale", "fd-btn--ghost")});
    } else if(who && amount != null) {
      const row = byName[who[2]] || (byName[who[2]] = {customer: who[2], amount});
      if(who[1] === "Risky Customer") row.risky = true; else row.days = (text.match(/last activity (\d+) days ago/) || [])[1];
      if(!row.listed) { row.listed = true; list.push(row); }
    } else list.push({tone: alert.type === "danger" ? "danger" : "warn", title: nm(title), text: nm(ownCurrency(text))});
  });
  list.forEach(row => {
    if(!row.customer) return;
    const owes = T("Owes you %(amt)s.", {amt: fmtRs(row.amount)}), quiet = row.days ? T("No entry for %(n)s days", {n: fmtN(row.days)}) : "";
    row.tone = row.risky ? "danger" : "warn";
    row.title = row.risky ? T("%(name)s has not paid for over 45 days", {name: row.customer}) : T("%(name)s: no entry for %(n)s days", {name: row.customer, n: fmtN(row.days)});
    row.text = owes + (row.risky && quiet ? " " + quiet + "." : "");
    row.act = actLink("Receipt", "Receive", "fd-btn--in", (agesByName()[row.customer] || {}).id, "receipt");
  });
  if($("dash-alerts-bell") && $("kpi-total-units") && D.kpi) {
    const low = parseInt(D.kpi.low_stock_count) || 0, out = parseInt(D.kpi.out_of_stock) || 0;
    const names = state => (D.stock || []).filter(row => row.state === state).sort((a, b) => a.count - b.count);
    const some = (rows, total, each) => rows.slice(0, 3).map(each).join(", ") + (total > 3 ? "…" : "");
    if(low) list.push({tone: "warn", title: esc(countOf(low, "1 item is running out", "%(n)s items are running out")),
      text: D.stock ? some(names("low"), low, row => `${nm(row.name)} (${fmtN(row.count)})`) : "",
      act: `<button type="button" class="fd-btn fd-btn--sm fd-btn--ghost" data-fd-dlg="stock" data-fd-filter="low">${T("View stock")}</button>`});
    if(out) list.push({tone: "info", title: esc(countOf(out, "1 item is out of stock", "%(n)s items are out of stock")), text: T("Buy more before customers ask."),
      act: `<button type="button" class="fd-btn fd-btn--sm fd-btn--ghost" data-fd-dlg="stock" data-fd-filter="out">${T("View")}</button>`});
  }
  const drafts = $("dash-alerts-bell") && $("draft-reservations-card") && D.drafts ? parseInt(D.drafts.open_drafts) || 0 : 0;
  if(drafts) {
    const held = {n: fmtN(drafts), m: fmtN(D.drafts.reserved_units || 0)}, page = U("PendingDrafts") || U("Draft");
    list.push({tone: "info", title: T(drafts === 1 ? "1 draft bill is holding %(m)s pieces" : "%(n)s draft bills are holding %(m)s pieces", held),
      text: T("Confirm or cancel them so the pieces can be sold."),
      act: page ? `<a class="fd-btn fd-btn--sm fd-btn--ghost" href="${att(page)}">${T("Open")}</a>` : `<button type="button" class="fd-btn fd-btn--sm fd-btn--ghost" data-fd-jump="draft-reservations-card">${T("View")}</button>`});
  }
  const order = {danger: 0, warn: 1, info: 2};
  return list.map((row, at) => [row, at]).sort((a, b) => order[a[0].tone] - order[b[0].tone] || a[1] - b[1]).map(pair => pair[0]);
}
function showBell() {
  const badge = $("bell-badge"), bell = $("dash-alerts-bell");
  if(!bell) return;
  const now = attention().filter(row => row.tone !== "info").length;
  if(badge) {
    badge.textContent = now;
    badge.hidden = !now;
  }
  const tip = now ? countOf(now, "1 thing needs your attention", "%(n)s things need your attention") : financeeGettext("Needs your attention");
  bell.classList.toggle("has-n", !!now);
  bell.setAttribute("aria-label", tip);
  bell.setAttribute("title", tip);
}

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
// An amount of a list is in whole rupees, with its paisas when it has any.
function rsExactHtml(n) {
  const paisas = Math.round((parseFloat(n) || 0) * 100), part = paisas % 100 !== 0 ? 2 : 0;
  const figure = (Math.abs(paisas) / 100).toLocaleString("en-US", {minimumFractionDigits: part, maximumFractionDigits: part});
  return `<span class="fd-money">${paisas < 0 ? "−" : ""}<span class="fd-rs">${SIGN}</span> ${figure}</span>`;
}

async function loadStockKpi() {
  const data = await apiFetch(API.stockKpi);
  if(!data) return;
  D.kpi = data;
  showBell();
  setEl("kpi-total-units", fmtN(data.total_units));
  setEl("kpi-total-items", fmtN(data.total_items)+financeeGettext(" total items"));
  // Items with one to four pieces left; the button opens their list.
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
  D.worth = data;
  $("fd-stock-worth-amt").innerHTML = rsHtml(data.purchase_value);
  const words = lakhWords(data.purchase_value);
  setEl("fd-stock-worth-words", words ? " · " + words : "");
  $("fd-stock-worth").hidden = false;
  if($("kpi-total-items")) $("kpi-total-items").hidden = true;
}

async function loadCashBalance() {
  const data = await needCash();
  if(data === null) return;
  const bal = parseFloat(data.cash_balance)||0;
  setMoney("kpi-cash-balance", bal);
  setWords("fd-cash-words", bal);
}
async function loadBankAccounts() {
  if (!$("open-bank-accounts")) return;
  const report = await needBanks();
  const accounts = (report && report.accounts) || [];
  for (const side of ["debit", "credit"]) {
    if (report) setMoney("bank-" + side + "-total", report[side + "_total"]); else setEl("bank-" + side + "-total", "—");
  }
  // The tile shows the money in the bank. What is owed to a bank (an overdrawn
  // account) takes the place of the line under it, which has room for one fact.
  const overdrawn = !!(report && Math.round(parseFloat(report.credit_total) || 0) > 0);
  setWords("fd-bank-words", report && !overdrawn ? report.debit_total : 0);
  setEl("fd-bank-count", countOf(accounts.length, "1 bank account", "%(n)s bank accounts"));
  setEl("fd-bank-count-brief", countOf(accounts.length, "1 account", "%(n)s accounts"));
  if ($("fd-bank-counts")) $("fd-bank-counts").hidden = overdrawn;
  if ($("fd-bank-owed")) $("fd-bank-owed").hidden = !overdrawn;
}
async function loadReceivableSummary() {
  const rows = await needCollect();
  const total = rows.reduce((sum, row) => sum + row.balance, 0);
  setMoney("rec-total", total);
  setWords("fd-rec-words", total);
  setEl("rec-count", countOf(rows.length, "from 1 customer", "from %(n)s customers"));
  setEl("rec-count-brief", countOf(rows.length, "1 customer", "%(n)s customers"));
}
async function loadPayableSummary() {
  const rows = await needPay();
  const total = rows.reduce((sum, row) => sum + row.balance, 0);
  setMoney("pay-total", total);
  setWords("fd-pay-words", total);
  setEl("pay-count", countOf(rows.length, "to 1 supplier", "to %(n)s suppliers"));
  setEl("pay-count-brief", countOf(rows.length, "1 supplier", "%(n)s suppliers"));
}

// ══════════════════════════════════════════════════════════════════════════
// RECENT ENTRIES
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
// One entry: its kind as an icon, the name, the amount in its colour. A row opens its
// bill where Search everything is on for the company.
const TX = {
  Sale:     {icon: "sale",     tone: "blue",   label: "Sale",           page: "Sale"},
  Purchase: {icon: "purchase", tone: "blue",   label: "Purchase",       page: "Purchase"},
  Receipt:  {icon: "receive",  tone: "green",  label: "Money received", page: "Receipt", sign: "+", cls: " fd-in"},
  Payment:  {icon: "pay",      tone: "orange", label: "Money paid",     page: "Payment", sign: "−", cls: " fd-out"},
};
function txRow(row) {
  const kind = TX[row.type] || TX.Sale;
  const href = SPOT && U(kind.page) && row.ref_id ? `${U(kind.page)}?open=${encodeURIComponent(row.ref_id)}` : "";
  const inner = `<span class="fd-tx-ic fd-tone-${kind.tone}">${ic(kind.icon)}</span>`
    + `<span class="fd-tx-main"><span class="fd-tx-who">${nm(row.party_name)}</span><span class="fd-tx-sub">${T(kind.label)}</span></span>`
    + `<span class="fd-amt${kind.cls || ""}">${kind.sign ? `<span class="fd-sgn">${kind.sign}</span>` : ""}${rsHtml(Math.abs(num(row.amount)))}</span>`
    + (href ? ic("chev-r", "fd-tx-go fi-flip") : "");
  return href ? `<a class="fd-tx" href="${att(href)}">${inner}</a>` : `<div class="fd-tx">${inner}</div>`;
}
// Rows under a small heading for each day: Today, Yesterday, then the date.
function txRows(list) {
  let out = "", last = "";
  list.forEach(row => {
    if(row.txn_date !== last) { last = row.txn_date; out += `<div class="fd-lday">${esc(dayLabel(row.txn_date))}</div>`; }
    out += txRow(row);
  });
  return out;
}
const noEntries = small => empty("list", T("No entries yet."), T("Sales, purchases and money entries show here as you save them."), small);
function renderTxns(list) {
  const feed = $("txn-feed");
  if(!feed) return;
  feed.innerHTML = list.length ? `<div class="fd-i-list fd-i-list--tx">${txRows(list.slice(0, 8))}</div>` : noEntries(true);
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

// ══════════════════════════════════════════════════════════════════════════
// INSIGHTS — every card is a list of rows in the look of the Overview
// ══════════════════════════════════════════════════════════════════════════
const fig = (label, value, sub, how = {}) => {
  const inner = `<span class="fd-l">${T(label)}</span><strong class="fd-amt${how.cls ? " " + how.cls : ""}${how.n != null ? fit(how.n) : ""}">${value}</strong><span class="fd-s">${sub || "&nbsp;"}</span>`;
  return how.act ? `<button type="button" class="fd-i-fig fd-i-fig--btn" ${how.act}>${inner}</button>` : `<div class="fd-i-fig">${inner}</div>`;
};
const countFig = n => `<span class="fd-num" dir="ltr">${fmtN(n)}</span>`;
const ONE = {"pieces": "piece", "pieces held": "piece held"};   // one piece is not "1 pieces"
const qty = (n, label, cls) => `<span class="fd-qty${cls ? " fd-qty--" + cls : ""}"><b class="fd-num" dir="ltr">${fmtN(n)}</b><small>${T(num(n) === 1 ? ONE[label || "pieces"] : label || "pieces")}</small></span>`;
const rank = n => `<span class="fd-i-no fd-num">${n}</span>`;
// A button of a row that leads to a screen; where Search everything is on and the
// name's number is known, the screen opens with that name filled in.
function actLink(page, label, cls, id, action) {
  if(!U(page)) return "";
  const href = U(page) + (SPOT && id && action ? `?party=${encodeURIComponent(id)}&sp_action=${action}` : "");
  return `<a class="fd-btn fd-btn--sm ${cls}" href="${att(href)}">${T(label)}</a>`;
}
// The lower line of a card: what it opens, kept or hidden as the list needs.
function footLink(id, on, label) {
  const link = $(id);
  if(!link) return;
  link.hidden = !on;
  if(on && label) link.querySelector("span").textContent = label;
}

// ── 1. Sale and profit: one bar for each day, or each month of the year ────
// The days of a time, each with its sale and its profit on goods; a day without
// a sale is a nought, so the bars keep their places.
function salesSeries(range, rows, today = financeeToday()) {
  const span = rangeToParams(range, today), byDay = {};
  (rows || []).forEach(row => { byDay[row.date] = {sales: num(row.revenue), profit: num(row.profit)}; });
  const days = [];
  for(let day = span.from; day <= span.to; day = addDays(day, 1)) days.push(Object.assign({date: day, sales: 0, profit: 0}, byDay[day]));
  const total = field => days.reduce((sum, point) => sum + point[field], 0);
  let points = days;
  if(range === "ytd") {
    const months = {};
    days.forEach(point => {
      const key = point.date.slice(0, 7);
      months[key] = months[key] || {date: key + "-01", month: true, sales: 0, profit: 0};
      months[key].sales += point.sales; months[key].profit += point.profit;
    });
    points = Object.keys(months).sort().map(key => months[key]);
  }
  const best = days.reduce((top, point) => (point.sales > (top ? top.sales : 0) ? point : top), null);
  return {range, points, days: days.length, sales: total("sales"), profit: total("profit"), avg: total("sales") / (days.length || 1), best};
}
function salesBars(series, field, cls, label) {
  const n = series.points.length, top = Math.max(1, ...series.points.map(point => point[field]));
  const kind = n > 12 ? " fd-i-bars--many" : n > 7 ? " fd-i-bars--year" : "";
  return `<div class="fd-i-bars ${cls}${kind}" role="img" aria-label="${T(label)}">` + series.points.map((point, i) => {
    const dom = +point.date.slice(8);
    const tick = n <= 12 || i === n - 1 || dom === 1 || dom % 5 === 0;
    const name = point.month ? dateText(point.date, {day: undefined}) : n <= 7 ? dateText(point.date, {day: undefined, month: undefined, weekday: "short"}) : String(dom);
    const full = point.month ? dateText(point.date, {day: undefined, month: "long", year: "numeric"}) : dateText(point.date, {weekday: "short"});
    return `<div class="fd-i-bar${i === n - 1 ? " is-now" : ""}${tick ? " is-tick" : ""}" title="${att(full + ": " + fmtRs(point[field]))}">`
      + (n <= 12 ? `<span class="fd-i-bar-v" dir="ltr">${esc(shortFig(point[field]))}</span>` : "")
      + `<span class="fd-i-bar-box"><i style="height:${pct(point[field], top)}%"></i></span><span class="fd-i-bar-l">${esc(name)}</span></div>`;
  }).join("") + "</div>";
}
function salesBody(series) {
  if(!series.sales && !series.profit) return empty("check", T("No sale in this time."), T("The bars fill in as you save sales."), true);
  const byMonth = series.range === "ytd";
  return `<div class="fd-i-figs fd-i-figs--4">`
    + fig("Total sale", rsHtml(series.sales), "", {n: series.sales})
    + fig("Profit on goods", rsHtml(series.profit), "", {n: series.profit, cls: Math.round(series.profit) < 0 ? "fd-neg" : "fd-in"})
    + fig("Average per day", rsHtml(series.avg), esc(countOf(series.days, "over 1 day", "over %(n)s days")), {n: series.avg})
    + fig("Best day", series.best ? rsHtml(series.best.sales) : "—", series.best ? esc(dateText(series.best.date, {weekday: "short"})) : "", {n: series.best ? series.best.sales : 0})
    + `</div><div class="fd-i-charts">`
    + `<div class="fd-i-chart"><h3>${T(byMonth ? "Sale each month" : "Sale each day")}</h3>${salesBars(series, "sales", "fd-i-bars--sale", byMonth ? "Sale each month" : "Sale each day")}</div>`
    + `<div class="fd-i-chart"><h3>${T(byMonth ? "Profit on goods each month" : "Profit on goods each day")}</h3>${salesBars(series, "profit", "fd-i-bars--profit", byMonth ? "Profit on goods each month" : "Profit on goods each day")}</div></div>`;
}
async function loadSalesChart() {
  const box = $("sales-chart");
  if(!box) return;
  const range = INS.sales;
  box.innerHTML = skel(5);
  const rows = await apiFetch(API.salesChart, rangeToParams(range));
  if(range !== INS.sales) return;   // another button was pressed meanwhile
  D.sales = salesSeries(range, Array.isArray(rows) ? rows : []);
  box.innerHTML = salesBody(D.sales);
}

// ── 2. Money to collect, by age ────────────────────────────────────────────
// The age is counted from the name's last entry of any kind, as the ledger has it.
function waitChip(days) {
  if(days == null) return "";
  const n = {n: fmtN(days)};
  if(days >= 60) return `<span class="fd-chip fd-chip--red">${T("No entry for %(n)s days", n)}</span>`;
  if(days >= 30) return `<span class="fd-chip fd-chip--amber">${T("No entry for %(n)s days", n)}</span>`;
  return `<span class="fd-chip">${days <= 0 ? T("Last entry today") : days === 1 ? T("Last entry yesterday") : T("Last entry %(n)s days ago", n)}</span>`;
}
function partyRow(row, mode) {
  const collect = mode === "collect";
  return `<div class="fd-lrow"><span class="fd-av">${esc(initials(row.name))}</span><div class="fd-lrow-main"><strong>${nm(row.name)}</strong>${row.note ? `<span>${row.note}</span>` : ""}</div>`
    + `<span class="fd-amt ${collect ? "fd-in" : "fd-out"}">${rsHtml(Math.abs(row.balance))}</span>`
    + (collect ? actLink("Receipt", "Receive", "fd-btn--in", row.id, "receipt") : actLink("Payment", "Pay", "fd-btn--out", row.id, "payment")) + `</div>`;
}
const AGES = {old: ["overdue", "total_overdue_amount"], mid: ["medium_risk", "total_medium_amount"], fresh: ["fresh", "total_fresh_amount"]};
function agingRows(key) {
  const report = D.aging || {};
  const keys = key === "all" ? Object.keys(AGES) : [key];
  return keys.flatMap(k => report[AGES[k][0]] || [])
    .map(row => ({id: row.party_id, name: row.party_name || "", balance: num(row.balance), days: row.days_overdue == null ? null : parseInt(row.days_overdue) || 0}))
    .sort((a, b) => (b.days == null ? 9999 : b.days) - (a.days == null ? 9999 : a.days) || b.balance - a.balance);
}
let agingAll = false;   // "See all" pressed, where the full list has no pop-up to open
function agingBody() {
  const report = D.aging, now = INS.age;
  if(!report) return empty("check", T("Nobody owes you money."), T("When you sell on credit, the customer shows here."), true);
  const everyone = agingRows("all");
  if(!everyone.length) return empty("check", T("Nobody owes you money."), T("When you sell on credit, the customer shows here."), true);
  const bucket = (key, label, tone) => {
    const rows = report[AGES[key][0]] || [], total = num(report[AGES[key][1]]);
    return `<button type="button" class="fd-i-bucket fd-i-bucket--${tone}${now === key ? " is-on" : ""}" aria-pressed="${now === key}" data-fd-age="${now === key ? "all" : key}">`
      + `<span class="fd-i-bucket-l">${T(label)}</span><strong class="fd-amt${fit(total)}">${rsHtml(total)}</strong><span class="fd-s">${esc(countOf(rows.length, "1 customer", "%(n)s customers"))}</span></button>`;
  };
  const list = agingRows(now);
  const rows = list.slice(0, agingAll ? 100 : 5).map(row => partyRow(Object.assign(row, {note: waitChip(row.days)}), "collect")).join("");
  return `<div class="fd-i-buckets">${bucket("old", "No entry for over 60 days", "red")}${bucket("mid", "No entry for 30 to 60 days", "amber")}${bucket("fresh", "An entry in the last 30 days", "green")}</div>`
    + `<p class="fd-i-note">${T(now === "all" ? "Longest wait first. Press a box above to see only those customers." : "Showing one box. Press it again to see everyone.")}</p>`
    + `<div class="fd-i-list">${rows || empty("check", T("Nobody in this box."), "", true)}</div>`;
}
function drawAging() {
  const box = $("aging-list");
  if(!box) return;
  box.innerHTML = agingBody();
  const all = agingRows("all").length;
  footLink("aging-more", all > 5 && !agingAll, financeeFormat("See all %(n)s customers", {n: fmtN(all)}));
}
const needAging = () => need("aging", () => apiFetch(API.receivablesAging));
async function loadReceivablesAging() {
  if(!$("aging-list")) return;
  $("aging-list").innerHTML = skel(4);
  await needAging();
  drawAging();
}
// How long each customer has gone without an entry, by name, for those who may see the ages.
function agesByName() {
  const ages = {};
  if(D.aging) agingRows("all").forEach(row => { ages[row.name] = row; });
  return ages;
}

// ── 3. Expenses: where the money went ──────────────────────────────────────
function expenseRanks(rows) {
  const list = rows.map(row => ({name: row.category || "", total: num(row.total)})).filter(row => row.total > 0).sort((a, b) => b.total - a.total);
  if(!list.length) return empty("check", T("No expense in this time."), T("Rent, bills, salaries, tea and transport show here on the day you pay them."), true);
  const total = list.reduce((sum, row) => sum + row.total, 0);
  // The seven largest, and the rest as one row, so the rows add up to the total.
  const shown = list.slice(0, 7), rest = list.slice(7).reduce((sum, row) => sum + row.total, 0);
  if(rest > 0) shown.push({name: financeeGettext("Everything else"), total: rest});
  const top = shown.reduce((most, row) => Math.max(most, row.total), 1);
  return `<div class="fd-i-ranks">` + shown.map(row => `<div class="fd-i-rank"><span class="fd-i-rank-n">${nm(row.name)}</span><span class="fd-i-rank-bar"><i style="width:${pct(row.total, top)}%"></i></span>`
      + `<span class="fd-amt fd-out">${rsHtml(row.total)}</span><small class="fd-num" dir="ltr">${Math.round(row.total / total * 100)}%</small></div>`).join("")
    + `<div class="fd-i-rank fd-i-rank--total"><span class="fd-i-rank-n">${T("Total")}</span><span class="fd-i-rank-bar"></span><span class="fd-amt fd-out">${rsHtml(total)}</span><small></small></div></div>`;
}
async function loadExpenseCategories() {
  const box = $("expense-cat-list");
  if(!box) return;
  const range = INS.exp;
  box.innerHTML = skel(4);
  const rows = await apiFetch(API.expenseCategories, Object.assign({limit: 100}, rangeToParams(range)));
  if(range !== INS.exp) return;
  D.expCats = rowsOf(rows);
  box.innerHTML = expenseRanks(D.expCats);
}

// ── 4, 5. Top customers and top suppliers ──────────────────────────────────
function topRows(rows, none) {
  if(!rows.length) return empty("check", T(none), "", true);
  return `<div class="fd-i-list">` + rows.slice(0, 5).map((row, i) => {
    const bills = parseInt(row.invoice_count) || 0, total = num(row.total_purchases ?? row.total_purchased ?? row.total);
    const last = /^\d{4}-\d{2}-\d{2}/.test(row.last_purchase || "") ? " · " + T("last on %(date)s", {date: dateText(row.last_purchase.slice(0, 10))}) : "";
    return `<div class="fd-lrow fd-i-top">${rank(i + 1)}<div class="fd-lrow-main"><strong>${nm(row.party_name)}</strong><span>${esc(countOf(bills, "1 bill", "%(n)s bills"))}${last}</span></div>`
      + `<span class="fd-amt${fit(total)}">${rsHtml(total)}</span></div>`;
  }).join("") + `</div>`;
}
async function loadTopList(key, box, url, none) {
  if(!$(box)) return;
  const range = INS[key];
  $(box).innerHTML = skel(4);
  const rows = await apiFetch(url, Object.assign({limit: 5}, rangeToParams(range)));
  if(range !== INS[key]) return;
  D[key] = rowsOf(rows);
  $(box).innerHTML = topRows(D[key], none);
}
const loadTopCustomers = () => loadTopList("topc", "top-customers-list", API.topCustomers, "No sale to a named customer in this time.");
const loadTopVendors   = () => loadTopList("tops", "top-vendors-list", API.topVendors, "No purchase in this time.");

// ── 6, 7, 8. Stock: running out, selling fast, not selling ─────────────────
// "Fewer than 5" is one to four pieces; an item with none is under Finished.
async function loadLowStock() {
  const box = $("low-stock-list");
  if(!box) return;
  const key = INS.low;
  box.innerHTML = skel(4);
  const rows = await apiFetch(API.lowStock, {threshold: key});
  if(key !== INS.low) return;
  const list = D.low = rowsOf(rows).map(row => ({name: row.item_name || "", count: parseInt(row.units_in_stock) || 0, price: num(row.sale_price)}))
    .filter(row => key === "1" || row.count > 0);
  box.innerHTML = list.length ? `<div class="fd-i-list">` + list.slice(0, 5).map(row => `<div class="fd-lrow"><div class="fd-lrow-main"><strong>${nm(row.name)}</strong><span>${T("Sale price")} ${rsHtml(row.price)}</span></div>`
      + qty(row.count, "pieces", row.count === 0 ? "out" : "low") + actLink("Purchase", "Buy", "fd-btn--ghost") + `</div>`).join("") + `</div>`
    : empty("check", T("Nothing is this low."), "", true);
  footLink("low-stock-more", list.length > 5, financeeFormat("and %(n)s more", {n: fmtN(list.length - 5)}));
  const opens = $("low-stock-more");
  if(opens) opens.dataset.fdFilter = key === "1" ? "out" : "low";
}
async function loadFastMoving() {
  const box = $("fast-moving-list");
  if(!box) return;
  const key = INS.fast;
  box.innerHTML = skel(4);
  const rows = await apiFetch(API.fastMoving, {days: key, limit: 5});
  if(key !== INS.fast) return;
  const list = D.fast = rowsOf(rows);
  box.innerHTML = list.length ? `<div class="fd-i-list">` + list.slice(0, 5).map((row, i) => `<div class="fd-lrow fd-i-top">${rank(i + 1)}<div class="fd-lrow-main"><strong>${nm(row.item_name)}</strong><span>${T("sale")} ${rsHtml(row.revenue)}</span></div>`
      + qty(parseInt(row.units_sold) || 0) + `</div>`).join("") + `</div>`
    : empty("check", T("Nothing sold in this time."), "", true);
}
async function loadStaleStock() {
  const box = $("stale-stock-list");
  if(!box) return;
  const key = INS.stale;
  box.innerHTML = skel(4);
  const rows = await apiFetch(API.staleStock, {days: key});
  if(key !== INS.stale) return;
  const list = D.stale = rowsOf(rows);
  box.innerHTML = list.length ? `<div class="fd-i-list">` + list.slice(0, 5).map(row => {
      const since = row.last_sold_date ? T("Not sold for %(n)s days", {n: fmtN(row.days_stale)}) + " · " + T("last on %(date)s", {date: dateText(String(row.last_sold_date).slice(0, 10))}) : T("Never sold");
      return `<div class="fd-lrow"><div class="fd-lrow-main"><strong>${nm(row.item_name)}</strong><span>${since}</span></div>${qty(parseInt(row.units_in_stock) || 0)}</div>`;
    }).join("") + `</div>`
    : empty("check", T("Nothing has waited this long."), "", true);
}

// ── 9. Draft bills, and the stock they hold ────────────────────────────────
// The card is only rendered for users who may see it (and only when drafts are
// switched on for the company), so return early, fetching nothing, when it is
// absent. With no open draft the card steps aside.
const needDrafts = () => need("drafts", () => apiFetch(API.draftReservations, { limit: 5 }));
// The count of open drafts beside Draft Bills in the side panel, for those who may see the card.
async function loadDraftBadge() {
  const badge = $("nav-drafts-badge");
  if (!badge || !$("draft-reservations-card")) return;
  const data = await needDrafts(), open = data ? parseInt(data.open_drafts) || 0 : 0;
  badge.textContent = fmtN(open);
  badge.title = countOf(open, "1 draft bill waiting", "%(n)s draft bills waiting");
  badge.hidden = !open;
  showBell();
}
async function loadDraftCard() {
  const card = $("draft-reservations-card");
  if (!card) return;
  const data = await needDrafts();
  if (!data) return;
  const rows = D.draftRows = data.recent || [], open = parseInt(data.open_drafts) || 0, oldest = parseInt(data.oldest_days) || 0;
  card.hidden = !open;
  document.querySelectorAll("[data-fd-jump=\"draft-reservations-card\"]").forEach(chip => { chip.hidden = !open; });
  $("ins-parties")?.classList.toggle("fd-i-card--12", !open);
  $("ins-parties")?.classList.toggle("fd-i-card--6", !!open);
  const box = $("draft-reservations-list");
  if (!box || !open) return;
  const opens = featureOn("draft_invoices", "drafts") && U("Draft");
  box.innerHTML = `<div class="fd-i-figs fd-i-figs--3">`
    + fig("Drafts still open", countFig(open), "")
    + fig("Pieces held", countFig(data.reserved_units || 0), T("cannot be sold meanwhile"))
    + fig("Oldest draft", countFig(oldest), T(oldest === 1 ? "day" : "days"))
    + `</div><div class="fd-i-list">` + rows.map(row => {
      const days = parseInt(row.days_outstanding) || 0;
      const inner = `<div class="fd-lrow-main"><strong>${nm(row.customer)}</strong><span><span class="fd-docno" dir="ltr">#${esc(row.draft_invoice_id)}</span> · ${esc(dateText(String(row.draft_date).slice(0, 10)))} · ${days > 0 ? esc(countOf(days, "open for 1 day", "open for %(n)s days")) : T("opened today")}</span></div>`
        + qty(parseInt(row.reserved_units) || 0, "pieces held") + (opens ? ic("chev-r", "fd-lrow-go fi-flip") : "");
      return opens ? `<a class="fd-lrow fd-lrow--link" href="${att(U("Draft") + "?open=" + encodeURIComponent(row.draft_invoice_id))}">${inner}</a>` : `<div class="fd-lrow">${inner}</div>`;
    }).join("") + `</div>`;
}

// ── 10. Customers and suppliers, and what is owed ──────────────────────────
// The counts are for those who may open the list of names, the balances for
// those who may see what is owed (data-names, data-owed on the box).
async function loadPartiesCard() {
  const box = $("parties-body");
  if(!box) return;
  const names = box.dataset.names === "1", owes = box.dataset.owed === "1";
  box.innerHTML = skel(4);
  const [parties, balances, collect, pay] = await Promise.all([names ? needParties() : [], owes ? needBalances() : [], owes ? needCollect() : [], owes ? needPay() : []]);
  const kinds = kind => parties.filter(row => row.party_type === kind || row.party_type === "Both").length;
  const sum = rows => rows.reduce((total, row) => total + row.balance, 0);
  const line = (label, text, total, cls, dlg) => `<button type="button" class="fd-lrow fd-lrow--link fd-lrow--btn" data-fd-dlg="${dlg}" aria-haspopup="dialog"><span class="fd-lrow-main"><strong>${T(label)}</strong><span>${esc(text)}</span></span>`
    + `<span class="fd-amt ${cls}${fit(total)}">${rsHtml(total)}</span>${ic("chev-r", "fd-lrow-go fi-flip")}</button>`;
  box.innerHTML = `<div class="fd-i-figs fd-i-figs--3">`
    + (names ? fig("Customers", countFig(kinds("Customer")), "") + fig("Suppliers", countFig(kinds("Vendor")), "") : "")
    + (owes ? fig("With a balance", countFig(balances.length), T("money owed either way"), {act: 'data-fd-dlg="balances" aria-haspopup="dialog"'}) : "")
    + `</div>` + (owes ? `<div class="fd-i-list">`
      + line("They owe you", countOf(collect.length, "1 customer", "%(n)s customers"), sum(collect), "fd-in", "collect")
      + line("You owe them", countOf(pay.length, "1 supplier", "%(n)s suppliers"), sum(pay), "fd-out", "pay") + `</div>` : "");
}

// ══════════════════════════════════════════════════════════════════════════
// THE POP-UP LISTS — one frame, drawn for the list that was asked
// ══════════════════════════════════════════════════════════════════════════
const DLG = {
  collect:  {icon: "receive", tone: "green",  title: "Money to collect",         load: () => { again("collect"); return Promise.all([loadReceivableSummary(), $("aging-list") && needAging()]); }},
  pay:      {icon: "pay",     tone: "orange", title: "Money to pay",             load: () => { again("pay"); return loadPayableSummary(); }},
  bank:     {icon: "wallet",  tone: "blue",   title: "Cash and bank", sm: true,  load: () => { again("cash", "banks"); return Promise.all([$("cash-kpi-card") && loadCashBalance(), $("open-bank-accounts") && loadBankAccounts()]); }},
  stock:    {icon: "stock",   tone: "blue",   title: "Available stock",          load: () => { again("stock"); return needStock(); }},
  activity: {icon: "list",    tone: "blue",   title: "Recent activity",          load: d => { again("tx:" + txKind(d)); return needTx(txKind(d)); }, asks: true},
  alerts:   {icon: "bell",    tone: "amber",  title: "Needs your attention", sm: true, load: () => { again("alerts"); return Promise.all([loadSmartAlerts(), $("kpi-total-units") && needStock(), $("aging-list") && needAging()]); }},
  expenses: {icon: "expense", tone: "orange", title: "Today's expenses", sm: true, load: () => { again("expToday"); return needExpToday(); }},
  balances: {icon: "users",   tone: "blue",   title: "Every balance",            load: () => { again("balances"); return needBalances(); }},
  expbal:   {icon: "expense", tone: "orange", title: "Expense balances", sm: true, load: () => { again("expbal"); return needExpBal(); }},
  actions:  {icon: "grid",    tone: "blue",   title: "What do you want to do?", sm: true},
  reports:  {icon: "reports", tone: "blue",   title: "Reports", sm: true},
};
const txKind = d => (TX_KINDS.includes(d.filter) ? d.filter : "all");
const has = (text, q) => String(text || "").toLowerCase().includes(q);
const searchBox = (d, hint) => `<div class="fd-searchbox">${ic("search")}<input type="search" id="fd-dlg-q" autocomplete="off" placeholder="${T(hint)}" aria-label="${T(hint)}" value="${att(d.q)}"></div>`;
const segs = (d, options) => `<div class="fd-chips" role="group">` + options.map(option => `<button type="button" class="fd-chipbtn${d.filter === option[0] ? " is-on" : ""}" aria-pressed="${d.filter === option[0]}" data-fd-filter-set="${option[0]}">${T(option[1])}${option[2] != null ? ` <b>${fmtN(option[2])}</b>` : ""}</button>`).join("") + `</div>`;
const sideTotal = (n, cls) => `<span class="fd-amt ${cls} fd-dlg-total">${rsHtml(n)}</span>`;
const totalRow = (label, value, cls) => `<div class="fd-lrow fd-lrow--total"><div class="fd-lrow-main"><strong>${T(label)}</strong></div><span class="fd-amt${cls ? " " + cls : ""}">${value}</span></div>`;
const LONGEST = 200;   // rows drawn at once; the search finds the rest

function stockRow(row) {
  const chip = row.state === "out" ? `<span class="fd-chip fd-chip--red">${T("Out of stock")}</span>` : row.state === "low" ? `<span class="fd-chip fd-chip--amber">${T("Only %(n)s left", {n: fmtN(row.count)})}</span>` : "";
  return `<div class="fd-lrow"><span class="fd-av fd-av--sq">${ic("phone")}</span><div class="fd-lrow-main"><strong>${nm(row.name)}</strong><span>${row.cat ? nm(row.cat) + " · " : ""}${T("Sale price")} ${rsHtml(row.price)} ${chip}</span></div>`
    + qty(row.count, "pieces", row.state === "ok" ? "" : row.state)
    + (row.state === "ok" ? actLink("Sale", "Sell", "fd-btn--ghost") : actLink("Purchase", "Buy", "fd-btn--ghost")) + `</div>`;
}
function balRow(row) {
  const theirs = row.balance > 0;
  return `<div class="fd-lrow"><span class="fd-av">${esc(initials(row.name))}</span><div class="fd-lrow-main"><strong>${nm(row.name)}</strong>`
    + `<span><span class="${theirs ? "fd-in" : "fd-out"}">${T(theirs ? "Owes you" : "You owe")} ${rsHtml(Math.abs(row.balance))}</span></span></div>`
    + (theirs ? actLink("Receipt", "Receive", "fd-btn--in") : actLink("Payment", "Pay", "fd-btn--out")) + `</div>`;
}
const actTile = (how, icon, label, cls) => (how ? `<${how.href ? `a href="${att(how.href)}"` : `button type="button" ${how.attr}`} class="fd-acttile${cls ? " " + cls : ""}">${ic(icon)}<span>${T(label)}</span></${how.href ? "a" : "button"}>` : "");
const goes = page => (U(page) ? {href: U(page)} : null);

// The parts of one list: the line under its title, the figure beside it, its tools, rows and foot.
const VIEW = {
  collect(d) { return owedView(d, "collect", D.collect); },
  pay(d) { return owedView(d, "pay", D.pay); },
  bank() {
    const wantCash = !!$("cash-kpi-card"), wantBank = !!$("open-bank-accounts");
    const cash = wantCash ? D.cash : null, report = wantBank ? D.banks : null;
    const row = (icon, name, sub, bal) => `<div class="fd-lrow"><span class="fd-av fd-av--sq">${ic(icon)}</span><div class="fd-lrow-main"><strong>${nm(name)}</strong>`
      + `<span>${esc(sub)}${bal < -0.005 ? ` <span class="fd-chip fd-chip--red">${T("Below zero")}</span>` : ""}</span></div><span class="fd-amt${bal < -0.005 ? " fd-neg" : ""}">${rsExactHtml(bal)}</span></div>`;
    const accounts = (report && report.accounts) || [], balance = account => num(account.debit_balance) - num(account.credit_balance);
    const inCash = cash ? num(cash.cash_balance) : 0, inBank = accounts.reduce((sum, account) => sum + balance(account), 0);
    const body = (wantCash && !("cash" in D)) || (wantBank && !("banks" in D)) ? skel(3)
      : (cash ? row("cash", financeeGettext("Cash in hand"), financeeGettext("In the shop"), inCash) : "")
        + accounts.map(account => row("bank", account.account, financeeGettext("Bank account"), balance(account))).join("")
        + (cash && report ? totalRow("All your money (cash + bank)", rsExactHtml(inCash + inBank)) : accounts.length > 1 ? totalRow("All your bank accounts", rsExactHtml(inBank)) : "");
    return {sub: T("What you have right now"), body,
      foot: (U("Contra") ? `<a class="fd-btn fd-btn--ghost" href="${att(U("Contra"))}">${ic("transfer")}${T("Transfer Money")}</a>` : "") + (more(U("CashLedger"), "Open the cash ledger") || more(U("BankReport"), "Open the full report"))};
  },
  stock(d) {
    const all = D.stock, q = d.q.trim().toLowerCase();
    if(!all) return {sub: "", body: skel(5), tools: searchBox(d, "Search an item"), foot: more(U("StockReports"), "Open Stock Reports")};
    const pieces = all.reduce((sum, row) => sum + row.count, 0), low = all.filter(row => row.state === "low").length, out = all.filter(row => row.state === "out").length;
    const list = all.filter(row => (d.filter === "all" || row.state === d.filter) && (!q || has(row.name, q) || has(row.cat, q)))
      .sort((a, b) => (d.filter === "all" ? a.name.localeCompare(b.name) : a.count - b.count || a.name.localeCompare(b.name)));
    const none = q ? empty("search", T("No item matches \"%(q)s\"", {q: d.q}))
      : !all.length ? empty("check", T("No items yet."), T("Stock shows here after your first purchase."))
      : empty("check", T(d.filter === "out" ? "Nothing is out of stock." : "Nothing is running out."));
    return {
      sub: D.worth ? T("%(n)s pieces · worth %(amt)s at cost", {n: fmtN(pieces), amt: fmtRs(D.worth.purchase_value)}) : esc(countOf(pieces, "1 piece", "%(n)s pieces")),
      tools: searchBox(d, "Search an item") + segs(d, [["all", "All", all.length], ["low", "Running out", low], ["out", "Out of stock", out]]),
      body: list.length ? list.slice(0, LONGEST).map(stockRow).join("") + (list.length > LONGEST ? `<p class="fd-i-note">${T("%(n)s more. Search to find an item.", {n: fmtN(list.length - LONGEST)})}</p>` : "") : none,
      foot: more(U("StockReports"), "Open Stock Reports"),
    };
  },
  activity(d) {
    const list = D["tx:" + txKind(d)];
    return {
      sub: T(SPOT ? "Newest first. Open any row to see its bill." : "Newest first."),
      tools: segs(d, [["all", "All"], ["Sale", "Sales"], ["Purchase", "Purchases"], ["Receipt", "Money in"], ["Payment", "Money out"]]),
      body: !list ? skel(5) : list.length ? txRows(list) : noEntries(),
      foot: more(U("Ledger"), "Open the full ledger"),
    };
  },
  alerts() {
    if(!D.alerts) return {sub: "", body: skel(3)};
    const list = attention(), now = list.filter(row => row.tone !== "info").length, info = list.length - now;
    const icon = {danger: "alert", warn: "alert", info: "info"};
    return {
      sub: [now ? T("Needs you now: %(n)s", {n: fmtN(now)}) : "", info ? T("For your information: %(n)s", {n: fmtN(info)}) : ""].filter(Boolean).join(" · "),
      body: list.length ? list.map(row => `<div class="fd-al fd-al--${row.tone}"><span class="fd-al-ic">${ic(icon[row.tone])}</span>`
          + `<div class="fd-al-main"><strong>${row.title}</strong>${row.text ? `<span>${row.text}</span>` : ""}</div>${row.act || ""}</div>`).join("")
        : empty("check", T("All clear"), T("Nothing needs your attention right now.")),
    };
  },
  expenses() {
    const day = D.expToday, today = financeeToday();
    const entries = day ? day.list.reduce((sum, row) => sum + row.count, 0) : 0;
    return {
      sub: esc(dateText(today, {weekday: "short"}) + (entries ? " · " + countOf(entries, "1 expense", "%(n)s expenses") : "")),
      side: day && day.list.length ? sideTotal(day.total, "fd-out") : "",
      body: !day ? skel(3) : day.list.length ? day.list.map(row => `<div class="fd-lrow"><span class="fd-av fd-av--sq fd-tone-orange">${ic("expense")}</span>`
          + `<div class="fd-lrow-main"><strong>${nm(row.name)}</strong>${row.cat ? `<span>${nm(row.cat)}</span>` : ""}</div><span class="fd-amt fd-out">${rsExactHtml(row.total)}</span></div>`).join("")
          + totalRow("Total expenses today", rsExactHtml(day.total), "fd-out")
        : empty("check", T("No expense today."), T("Rent, bills, salaries, tea and transport show here on the day you pay them.")),
      foot: (U("Payment") ? `<a class="fd-btn fd-btn--ghost" href="${att(U("Payment"))}">${ic("plus")}${T("Add an expense")}</a>` : "")
        + `<a class="fd-link" href="#insights" data-fd-jump="ins-exp">${T("Expenses of the month")}${ic("chev-r", "fi-flip")}</a>`,
    };
  },
  balances(d) {
    const all = D.balances, q = d.q.trim().toLowerCase();
    if(!all) return {sub: "", body: skel(5), foot: more(U("AccountsReports"), "Open the full report")};
    const theirs = all.filter(row => row.balance > 0).length;
    const list = all.filter(row => (d.filter === "all" || (d.filter === "collect" ? row.balance > 0 : row.balance < 0)) && (!q || has(row.name, q)));
    return {
      sub: esc(countOf(all.length, "1 name with money owed either way", "%(n)s names with money owed either way")),
      tools: (all.length > 5 ? searchBox(d, "Search a name") : "") + segs(d, [["all", "All", all.length], ["collect", "They owe you", theirs], ["pay", "You owe them", all.length - theirs]]),
      body: list.length ? list.slice(0, LONGEST).map(balRow).join("")
        : q ? empty("search", T("No name matches \"%(q)s\"", {q: d.q})) : empty("check", T("Nobody has a balance."), T("A customer or supplier shows here when money is owed either way.")),
      foot: more(U("AccountsReports"), "Open the full report"),
    };
  },
  expbal() {
    const all = D.expbal;
    return {
      sub: all ? esc(countOf(all.length, "1 expense account", "%(n)s expense accounts")) : "",
      body: !all ? skel(3) : all.length ? all.map(row => `<div class="fd-lrow"><span class="fd-av fd-av--sq fd-tone-orange">${ic("expense")}</span><div class="fd-lrow-main"><strong>${nm(row.name)}</strong></div>`
          + `<span class="fd-amt${row.balance < 0 ? " fd-neg" : ""}">${rsExactHtml(row.balance)}</span></div>`).join("") + totalRow("Total", rsExactHtml(all.reduce((sum, row) => sum + row.balance, 0)))
        : empty("check", T("No expense account has a balance.")),
      foot: more(U("AccountsReports"), "Open the full report"),
    };
  },
  actions() {
    const opens = (kind, on) => (on ? {attr: `data-fd-dlg="${kind}"`} : null);
    const reports = ["AccountsReports", "StockReports", "SalesReports", "MonthlyReports"].some(page => U(page));
    return {body: `<div class="fd-actgrid fd-actgrid--main">`
      + actTile(goes("Sale"), "sale", "New Sale", "fd-acttile--sale") + actTile(goes("Purchase"), "purchase", "New Purchase")
      + actTile(goes("Receipt"), "receive", "Receive Money", "fd-acttile--in") + actTile(goes("Payment"), "pay", "Pay Money", "fd-acttile--out") + `</div>`
      + `<div class="fd-lday">${T("More")}</div><div class="fd-actgrid">`
      + actTile(goes("AddParty"), "user-plus", "Add Customer or Supplier") + actTile(goes("AddItem"), "plus", "Add Item")
      + actTile(goes("SaleReturn"), "return-in", "Sale Return") + actTile(goes("PurchaseReturn"), "return-out", "Purchase Return")
      + actTile(goes("Contra"), "transfer", "Transfer Money") + actTile(opens("stock", $("kpi-total-units")), "stock", "View Stock")
      + actTile(opens("reports", reports), "reports", "View Reports") + actTile({attr: 'data-fd-tab="insights"'}, "insights", "Insights")
      + actTile(goes("Settings"), "gear", "Settings") + `</div>`};
  },
  reports() {
    const row = (page, icon, label, about) => (U(page) ? `<a class="fd-lrow fd-lrow--link" href="${att(U(page))}"><span class="fd-av fd-av--sq">${ic(icon)}</span><div class="fd-lrow-main"><strong>${T(label)}</strong><span>${T(about)}</span></div>${ic("chev-r", "fd-lrow-go fi-flip")}</a>` : "");
    return {sub: T("Every report of the company, in four groups."), body:
      row("AccountsReports", "book", "Ledgers & Balances", "Ledgers, cash, money to collect and to pay, bank accounts")
      + row("StockReports", "stock", "Stock Reports", "What is in stock, by item and by serial")
      + row("SalesReports", "trend", "Sales & Profit Reports", "Sale and profit by item, customer and bill")
      + row("MonthlyReports", "calendar", "Monthly Reports", "The month's position and income statement")};
  },
};
function owedView(d, mode, all) {
  const collect = mode === "collect", report = more(U(collect ? "ReceivableReport" : "PayableReport"), "Open the full report");
  if(!all) return {sub: "", body: skel(5), foot: report};
  const q = d.q.trim().toLowerCase(), list = all.filter(row => !q || has(row.name, q));
  const total = all.reduce((sum, row) => sum + row.balance, 0), ages = collect ? agesByName() : {};
  return {
    sub: esc(collect ? countOf(all.length, "1 customer owes you", "%(n)s customers owe you") : countOf(all.length, "You owe 1 supplier", "You owe %(n)s suppliers")),
    side: sideTotal(total, collect ? "fd-in" : "fd-out"),
    tools: all.length > 5 ? searchBox(d, "Search a name") : "",
    body: list.length ? list.slice(0, LONGEST).map(row => { const age = ages[row.name]; return partyRow(age ? Object.assign({}, row, {id: age.id, note: waitChip(age.days)}) : row, mode); }).join("")
      : q ? empty("search", T("No name matches \"%(q)s\"", {q: d.q}))
      : collect ? empty("check", T("Nobody owes you money."), T("When you sell on credit, the customer shows here."))
      : empty("check", T("You do not owe anybody."), T("When you buy on credit, the supplier shows here.")),
    foot: report,
  };
}
// The frame of a list. Its parts are filled in place, so the frame stays still while a list loads.
function dlgHtml(d) {
  const frame = DLG[d.kind];
  return `<div class="fd-scrim" data-fd-close></div><section class="fd-dlg${frame.sm ? " fd-dlg--sm" : ""} fd-dlg--${d.kind}" role="dialog" aria-modal="true" aria-labelledby="fd-dlg-t">`
    + `<header class="fd-dlg-head"><span class="fd-dlg-ic fd-tone-${frame.tone}">${ic(frame.icon)}</span><div class="fd-dlg-title"><h2 id="fd-dlg-t">${T(frame.title)}</h2><p id="fd-dlg-sub" hidden></p></div><span id="fd-dlg-side" hidden></span>`
    + `<button type="button" class="fd-iconbtn fd-dlg-x" data-fd-close aria-label="${T("Close")}">${ic("close")}</button></header>`
    + `<div class="fd-dlg-tools" id="fd-dlg-tools" hidden></div><div class="fd-dlg-body" id="fd-dlg-body"></div><footer class="fd-dlg-foot" id="fd-dlg-foot" hidden></footer></section>`;
}

let dlgNow = null, dlgFrom = null;
// Fills the open list: the line under its title, the figure beside it, its tools, rows and foot.
// Typing keeps its place in the search box, and a pressed button stays under the finger.
function drawDlg() {
  if(!dlgNow || !$("fd-dlg-body")) return;
  const view = VIEW[dlgNow.kind](dlgNow), at = document.activeElement || {};
  const typing = at.id === "fd-dlg-q", chip = at.dataset && at.dataset.fdFilterSet, scroll = $("fd-dlg-body").scrollTop;
  const part = (id, html) => { const box = $(id); if(box && box.innerHTML !== (html || "")) box.innerHTML = html || ""; if(box) box.hidden = !html; };
  part("fd-dlg-sub", view.sub);
  part("fd-dlg-side", view.side);
  part("fd-dlg-tools", view.tools);
  part("fd-dlg-foot", view.foot);
  $("fd-dlg-body").innerHTML = view.body;
  $("fd-dlg-body").scrollTop = scroll;
  if(typing && $("fd-dlg-q") && document.activeElement !== $("fd-dlg-q")) { const box = $("fd-dlg-q"); box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  else if(chip) $("fd-pop").querySelector(`[data-fd-filter-set="${chip}"]`)?.focus();
}
function askDlg() {
  const d = dlgNow, load = DLG[d.kind].load;
  if(!load) return;
  const done = () => { if(dlgNow === d) drawDlg(); };
  Promise.resolve(load(d)).then(done, done);
}
function openDlg(kind, filter) {
  const pop = $("fd-pop");
  if(!DLG[kind] || !pop) return;
  if(!dlgNow) dlgFrom = document.activeElement;
  dlgNow = {kind, filter: filter || "all", q: ""};
  document.body.classList.add("fd-dlg-open");
  pop.innerHTML = dlgHtml(dlgNow);
  pop.hidden = false;
  drawDlg();
  // On a laptop the search box is ready to type in; on a phone the keyboard stays down.
  const wide = typeof matchMedia === "function" && matchMedia("(min-width: 769px)").matches;
  ((wide && $("fd-dlg-q")) || pop.querySelector(".fd-dlg-x"))?.focus();
  askDlg();
}
function closeDlg() {
  const pop = $("fd-pop");
  if(!pop || !dlgNow) return;
  dlgNow = null;
  pop.hidden = true;
  pop.innerHTML = "";
  document.body.classList.remove("fd-dlg-open");
  if(dlgFrom && dlgFrom.focus && document.contains(dlgFrom)) dlgFrom.focus();
  dlgFrom = null;
}

// ══════════════════════════════════════════════════════════════════════════
// PDF — each card of Insights as a table of what it shows
// ══════════════════════════════════════════════════════════════════════════
const PDF = {
  sales: () => D.sales && {title: "Sale and profit", head: ["Date", "Sale", "Profit on goods"],
    body: D.sales.points.map(point => [point.month ? point.date.slice(0, 7) : point.date, fmt(point.sales), fmt(point.profit)]).concat([[financeeGettext("Total"), fmt(D.sales.sales), fmt(D.sales.profit)]])},
  age: () => D.aging && {title: "Money to collect, by age", head: ["Customer", "Balance", "Days since the last entry"],
    body: agingRows("all").map(row => [row.name, fmt(row.balance), row.days == null ? "" : String(row.days)])},
  exp: () => D.expCats && {title: "Expenses", head: ["Category", "Amount"], body: D.expCats.map(row => [row.category || "", fmt(row.total)])},
  topc: () => D.topc && {title: "Top customers", head: ["#", "Customer", "Bills", "Last", "Total"],
    body: D.topc.map((row, i) => [i + 1, row.party_name, row.invoice_count, row.last_purchase || "", fmt(row.total_purchases ?? row.total)])},
  tops: () => D.tops && {title: "Top suppliers", head: ["#", "Supplier", "Bills", "Last", "Total"],
    body: D.tops.map((row, i) => [i + 1, row.party_name, row.invoice_count, row.last_purchase || "", fmt(row.total_purchased ?? row.total)])},
  low: () => D.low && {title: "Running out", head: ["Item", "Pieces", "Sale price"], body: D.low.map(row => [row.name, row.count, fmt(row.price)])},
  fast: () => D.fast && {title: "Selling fast", head: ["#", "Item", "Pieces", "Sale"], body: D.fast.map((row, i) => [i + 1, row.item_name, row.units_sold, fmt(row.revenue)])},
  stale: () => D.stale && {title: "Not selling", head: ["Item", "Last sold", "Days", "Pieces"],
    body: D.stale.map(row => [row.item_name, row.last_sold_date || financeeGettext("Never sold"), row.days_stale ?? "", row.units_in_stock])},
  drafts: () => D.draftRows && {title: "Draft bills", head: ["Draft #", "Customer", "Date", "Pieces held", "Days open"],
    body: D.draftRows.map(row => [row.draft_invoice_id, row.customer, row.draft_date, row.reserved_units, row.days_outstanding])},
  parties: () => D.balances && {title: "Every balance", head: ["Name", "They owe you", "You owe them"],
    body: D.balances.map(row => [row.name, row.balance > 0 ? fmt(row.balance) : "", row.balance < 0 ? fmt(-row.balance) : ""])},
  tx: () => ({title: "Recent entries", head: ["Date", "Type", "Name", "Amount"], body: allTxns.map(row => [row.txn_date, financeeGettext((TX[row.type] || {}).label || row.type), row.party_name, fmt(row.amount)])}),
};
function exportCardPdf(kind) {
  const table = pdfOn() && PDF[kind] && PDF[kind]();
  if(!table || !window.jspdf) return;
  const {jsPDF} = window.jspdf;
  const doc = new jsPDF({orientation: "landscape", unit: "mm", format: "a4"});
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  doc.setFontSize(15); doc.text(financeeGettext(table.title), 14, 16);
  doc.setFontSize(8); doc.setTextColor(100);
  doc.text(financeeGettext("Generated: ") + utcDay(financeeToday()).toLocaleDateString(dateLocale(), {timeZone: "UTC"}), 14, 22);
  doc.autoTable({startY: 26, head: [table.head.map(name => financeeGettext(name))], body: table.body, styles: {fontSize: 8}, headStyles: {fillColor: [29, 79, 215]}});
  doc.save(`${kind}_${financeeToday()}.pdf`);
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
}

// ══════════════════════════════════════════════════════════════════════════
// EVERY PRESS — one listener for the page and its lists
// ══════════════════════════════════════════════════════════════════════════
function bindEvents() {
  document.addEventListener("click", e => {
    const hit = name => e.target.closest(`[${name}]`);
    let el;
    if((el = hit("data-fd-close"))) { closeDlg(); return; }
    if((el = hit("data-fd-filter-set")) && dlgNow) {
      dlgNow.filter = el.dataset.fdFilterSet;
      if($("fd-dlg-body")) $("fd-dlg-body").scrollTop = 0;
      drawDlg();
      if(DLG[dlgNow.kind].asks) askDlg();
      return;
    }
    if((el = hit("data-fd-dlg"))) { e.preventDefault(); openDlg(el.dataset.fdDlg, el.dataset.fdFilter); return; }
    if((el = hit("data-fd-jump"))) { e.preventDefault(); closeDlg(); showPage("insights", el.dataset.fdJump); return; }
    if((el = hit("data-fd-tab"))) { e.preventDefault(); closeDlg(); showPage(el.dataset.fdTab); return; }
    if((el = hit("data-fd-k"))) {
      const key = el.dataset.fdK, value = el.dataset.fdV;
      el.parentNode.querySelectorAll("[data-fd-k]").forEach(chip => {
        chip.classList.toggle("is-on", chip === el);
        chip.setAttribute("aria-pressed", chip === el ? "true" : "false");
      });
      if(key === "tx") txnType = value; else INS[key] = value;
      INS_LOAD[key]();
      return;
    }
    if((el = hit("data-fd-age"))) { INS.age = el.dataset.fdAge; drawAging(); return; }
    if((el = hit("data-fd-all"))) { agingAll = true; drawAging(); return; }
    if((el = hit("data-fd-pdf"))) { exportCardPdf(el.dataset.fdPdf); return; }
    if(hit("data-fd-refresh")) { initDashboard(); }
  });
  document.addEventListener("input", e => {
    if(e.target.id !== "fd-dlg-q" || !dlgNow) return;
    dlgNow.q = e.target.value;
    if($("fd-dlg-body")) $("fd-dlg-body").innerHTML = VIEW[dlgNow.kind](dlgNow).body;
  });
  document.addEventListener("keydown", e => {
    if(!dlgNow) return;
    if(e.key === "Escape") { e.preventDefault(); closeDlg(); return; }
    if(e.key !== "Tab") return;
    // The keyboard stays inside the open list.
    const stops = Array.from($("fd-pop").querySelectorAll("a[href], button, input")).filter(stop => !stop.disabled && !stop.hidden);
    if(!stops.length) return;
    const first = stops[0], last = stops[stops.length - 1];
    if(!$("fd-pop").contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if(e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if(!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
}
