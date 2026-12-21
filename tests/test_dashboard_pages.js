#!/usr/bin/env node
/* The Dashboard, run whole on a page of named boxes: figures in whole rupees with lakh and crore
   beside them, the net profit of the month so far (a day is never judged alone and nothing is
   called a loss), the bell that counts and opens nothing by itself, the lists that open from
   Overview (stock, money to collect, today's expenses), the bars of sale and profit, and the
   entries counted for today. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const code = fs.readFileSync(path.join(__dirname, "..", "static", "js", "home_dashboard.js"), "utf8").replace(/\r\n/g, "\n");

/* One box of the page. What is written into it is kept as text, as a test reads it. */
function box(id) {
  const names = new Set(), attrs = {};
  return {
    id, textContent: "", innerHTML: "", hidden: true, value: "", scrollTop: 0, dataset: {},
    classList: {
      toggle(name, on) { if (on === undefined ? !names.has(name) : on) names.add(name); else names.delete(name); },
      add: (name) => names.add(name), remove: (name) => names.delete(name), contains: (name) => names.has(name),
    },
    setAttribute: (name, value) => { attrs[name] = String(value); }, getAttribute: (name) => (name in attrs ? attrs[name] : null),
    querySelector: () => null, querySelectorAll: () => [], contains: () => false, focus() {}, scrollIntoView() {},
  };
}

/* The script on a page that has the named boxes and no others: a box that is not on the page is
   null, as in the browser. The parts of an open list (fd-dlg-…) are there once a list is open. */
function dashboard({ today = "2026-12-19", ids = [], api = async () => null, urls = {}, currency } = {}) {
  const boxes = {}, listeners = {}, asked = [];
  ["fd-root", "fd-overview", "fd-pop", ...ids].forEach((id) => { boxes[id] = box(id); });
  Object.assign(boxes["fd-root"].dataset, urls);
  const body = box("body");
  const document = {
    body, activeElement: body, contains: () => true,
    getElementById(id) {
      if (!boxes[id] && id.startsWith("fd-dlg-") && boxes["fd-pop"].innerHTML.includes(`id="${id}"`)) boxes[id] = box(id);
      return boxes[id] || null;
    },
    addEventListener: (type, fn) => { listeners[type] = fn; }, querySelector: () => null, querySelectorAll: () => [],
  };
  const context = vm.createContext({
    document, console, setTimeout, clearTimeout, Intl, Promise, URLSearchParams,
    financeeToday: () => today, matchMedia: () => ({ matches: true }), location: { hash: "", pathname: "/home/" },
    history: { replaceState() {} }, addEventListener() {}, scrollTo() {}, FINANCEE_CURRENCY: currency,
  });
  context.window = context;
  vm.runInContext(`${code}
    ;globalThis.fd = { API, D, INS, monthSoFar, fmt, fmtRs, rsHtml, ownCurrency, lakhWords, setMoney, attention, salesSeries, salesBody, openDlg, closeDlg,
      loadMonthSoFar, loadExpenseKpi, loadSmartAlerts, loadStockKpi, loadStockWorth, loadReceivablesAging, showEntriesToday, bindEvents, again,
      entries: (list, kind = "all") => { allTxns = list; txnType = kind; }, open: () => dlgNow };`, context);
  context.apiFetch = async (url, params) => { asked.push(own([url, params])); return api(url, params, context.fd.API); };
  // A list closes and opens with the parts of its own frame.
  const frame = () => Object.keys(boxes).filter((id) => id.startsWith("fd-dlg-")).forEach((id) => { delete boxes[id]; });
  const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
  return Object.assign(context.fd, {
    boxes, asked, listeners, settle,
    async list(kind, filter) { frame(); context.fd.openDlg(kind, filter); await settle(); await settle(); return boxes; },
    shut() { context.fd.closeDlg(); frame(); },
  });
}
/* A value the script made, as this file's own arrays and objects, so it can be compared. */
function own(value) { return JSON.parse(JSON.stringify(value)); }
const text = (html) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

async function main() {
  // ── Whole rupees, and lakh and crore in words ────────────────────────────
  const plain = dashboard({ ids: ["cash"] });
  assert.strictEqual(plain.fmtRs(535600.4), "Rs 535,600");
  assert.strictEqual(plain.fmtRs("-1250"), "−Rs 1,250");
  assert.strictEqual(plain.fmtRs(-0.4), "Rs 0", "a few paisas under zero are not a minus");
  assert.strictEqual(plain.rsHtml(25), '<span class="fd-rs">Rs</span> 25');
  assert.strictEqual(plain.lakhWords(535600), "5.36 lakh");
  assert.strictEqual(plain.lakhWords(12500000), "1.25 crore");
  assert.strictEqual(plain.lakhWords(99999), "", "nothing below one lakh");
  plain.setMoney("cash", 123456789);
  assert.ok(plain.boxes.cash.classList.contains("fd-fig--l"), "a long figure is set a size smaller");
  plain.setMoney("not-on-the-page", 5);

  // ── The company's own currency ───────────────────────────────────────────
  // A rupee company reads as it always did; another company has its own code in every place.
  const dirham = dashboard({ ids: ["cash"], currency: "AED" });
  assert.strictEqual(dirham.fmtRs(535600.4), "AED 535,600");
  assert.strictEqual(dirham.rsHtml("-1250"), '−<span class="fd-rs">AED</span> 1,250');
  assert.strictEqual(dirham.fmt(1250.5).replace(/\s/g, " "), "AED 1,250.50");
  assert.strictEqual(dashboard({ currency: "PKR" }).fmt(1250.5).replace(/\s/g, " "), "PKR 1,250.50");
  // The database words every alert with the rupee's code, so the amounts are given the company's.
  const said = "Balance PKR 108900.00 — last activity 72 days ago. Cash balance is PKR -5.25. PKR in a name stays.";
  assert.strictEqual(plain.ownCurrency(said), said);
  assert.strictEqual(dirham.ownCurrency(said), said.replace("PKR 1", "AED 1").replace("PKR -", "AED -"));
  // The earlier Dashboard has the same lines at its head.
  const earlier = fs.readFileSync(path.join(__dirname, "..", "static", "js", "home_script.js"), "utf8").replace(/\r\n/g, "\n");
  const head = earlier.slice(earlier.indexOf("const CURRENCY"), earlier.indexOf("const fmtN"));
  for (const [code, shown] of [[undefined, "PKR"], ["PKR", "PKR"], ["AED", "AED"]]) {
    const old = vm.createContext({ Intl, window: { FINANCEE_CURRENCY: code } });
    vm.runInContext(`${head}; globalThis.made = [fmt(1250.5), ownCurrency("Balance PKR 20.00 — last")]`, old);
    assert.deepStrictEqual(own(old.made).map((words) => words.replace(/\s/g, " ")), [`${shown} 1,250.50`, `Balance ${shown} 20.00 — last`]);
  }
  for (const name of ["home_script.js", "home_dashboard.js"]) {
    const live = fs.readFileSync(path.join(__dirname, "..", "static", "js", name), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    assert.ok(!/["'`>]PKR |"PKR"(?! *;|\) *\?| \?)/.test(live), `${name}: no amount is written with a fixed PKR`);
  }

  // ── The month so far ─────────────────────────────────────────────────────
  const month = ["fd-net-row", "fd-net-month", "fd-net-note", "fd-sale-yesterday", "fd-sale-yesterday-amt",
                 "kpi-expense-today", "kpi-expense-month", "kpi-expense-year", "fd-expense-today"];
  const days = [
    { date: "2026-11-30", revenue: 9000, profit: 999 },
    { date: "2026-12-01", revenue: 500, profit: 100 },
    { date: "2026-12-18", revenue: 360, profit: 160 },
  ];
  let expenses = { today: 0, this_month: 100, this_year: 100 };
  const books = async (url, params, API) => (url === API.salesChart ? days.filter((day) => day.date >= params.from && day.date <= params.to)
    : url === API.expenseKpi ? expenses : null);
  let screen = dashboard({ ids: month, api: books }), boxes = screen.boxes;
  await screen.loadMonthSoFar();
  assert.deepStrictEqual(screen.asked[0], [screen.API.salesChart, { from: "2026-12-01", to: "2026-12-19" }]);
  assert.strictEqual(screen.monthSoFar.profit, 260, "only this month's days are counted");
  assert.strictEqual(boxes["fd-sale-yesterday-amt"].innerHTML, '<span class="fd-rs">Rs</span> 360');
  assert.strictEqual(boxes["fd-sale-yesterday"].hidden, false);
  assert.strictEqual(boxes["fd-net-month"].innerHTML, "", "nothing is shown until the expenses are known too");
  await screen.loadExpenseKpi();
  assert.strictEqual(boxes["fd-net-month"].innerHTML, '<span class="fd-rs">Rs</span> 160');
  assert.strictEqual(boxes["fd-net-note"].textContent, "Profit Rs 260 − expenses Rs 100");
  assert.ok(!boxes["fd-net-row"].classList.contains("is-behind"));
  assert.strictEqual(boxes["fd-expense-today"].innerHTML, '<span class="fd-rs">Rs</span> 0');

  // A day without a sale changes nothing; a month in which expenses are ahead is said calmly.
  expenses = { today: 400, this_month: 500, this_year: 500 };
  await screen.loadExpenseKpi();
  assert.strictEqual(boxes["fd-net-month"].innerHTML, '−<span class="fd-rs">Rs</span> 240');
  assert.strictEqual(boxes["fd-net-note"].textContent, "Expenses are ahead of profit so far");
  assert.ok(boxes["fd-net-row"].classList.contains("is-behind"));
  assert.ok(!boxes["fd-net-month"].classList.contains("fd-neg"), "not in the red of a loss");
  assert.ok(!/\bloss(es)?\b/i.test(code.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "")), "the word is never shown");

  // On the first of a month the same request still brings yesterday's sale, and no profit of the old month.
  screen = dashboard({ today: "2026-12-01", ids: month, api: books });
  await screen.loadMonthSoFar();
  assert.deepStrictEqual(screen.asked[0][1], { from: "2026-11-30", to: "2026-12-01" });
  assert.strictEqual(screen.monthSoFar.profit, 100);
  assert.strictEqual(screen.boxes["fd-sale-yesterday-amt"].innerHTML, '<span class="fd-rs">Rs</span> 9,000');

  // ── The bell ─────────────────────────────────────────────────────────────
  // The books raise four kinds of alert. Each is said in plain words, a customer who is both
  // long unpaid and long quiet is one row, and an alert worded another way is shown as it came.
  const raised = [
    { type: "warning", title: "Stale Receivable: Bilal & Sons", message: "Balance PKR 108900.00 — last activity 72 days ago." },
    { type: "danger", title: "Risky Customer: Bilal & Sons", message: "High receivable PKR 108900.00 with no payment received in the last 45 days." },
    { type: "warning", title: "Stale Receivable: Gulshan", message: "Balance PKR 2500.00 — last activity 31 days ago." },
    { type: "warning", title: "No Sales Today", message: "No sales invoices have been recorded for today yet." },
    { type: "danger", title: "Negative Cash Balance", message: "Cash balance is PKR -586175.25. Immediate action required." },
    { type: "warning", title: "Something <new>", message: "said its own way" },
  ];
  const stock = [
    { item_name: "Nokia 105", category: "Phones", units_in_stock: 33, sale_price: 3600 },
    { item_name: "Vivo Y03", category: "N/A", units_in_stock: 3, sale_price: 28500 },
    { item_name: "AirPods <Pro>", category: "Accessories", units_in_stock: 0, sale_price: 62000 },
  ];
  const shop = async (url, params, API) => (url === API.smartAlerts ? raised : url === API.lowStock ? stock
    : url === API.stockKpi ? { total_units: 36, low_stock_count: 1, out_of_stock: 1, total_items: 3 } : url === API.stockWorth ? { pieces: 36, purchase_value: 204300 } : null);
  const bell = ["dash-alerts-bell", "bell-badge", "cash-kpi-card"];
  screen = dashboard({ ids: bell, api: shop, urls: { uReceipt: "/receipts/receipt/", uSale: "/sale/sales/" } });
  await screen.loadSmartAlerts();
  const words = (page) => own(page.attention()).map((row) => `${row.title} ${row.text}`).join(" ");
  const other = dashboard({ ids: bell, currency: "AED", api: async (url, params, API) => (url === API.smartAlerts
    ? [...raised, { type: "warning", title: "Something new", message: "Balance PKR 7.00 — said its own way" }] : shop(url, params, API)) });
  await other.loadSmartAlerts();
  assert.ok(words(screen).includes("Rs 108,900") && !words(screen).includes("PKR"));
  assert.ok(words(other).includes("AED 108,900") && words(other).includes("Balance AED 7.00") && !/PKR|\bRs\b/.test(words(other)), words(other));
  assert.strictEqual(screen.boxes["bell-badge"].textContent, 5);
  assert.strictEqual(screen.boxes["bell-badge"].hidden, false);
  assert.strictEqual(screen.boxes["fd-pop"].innerHTML, "", "the list does not open by itself");
  let rows = screen.attention();
  assert.deepStrictEqual(own(rows.map((row) => row.tone)), ["danger", "danger", "warn", "warn", "warn"], "what cannot wait comes first");
  assert.deepStrictEqual(own(rows.map((row) => row.title)), ["Bilal &amp; Sons has not paid for over 45 days", "Cash in hand is below zero",
    "Gulshan: no entry for 31 days", "No sale yet today", "<bdi>Something &lt;new&gt;</bdi>"]);
  assert.strictEqual(rows[0].text, "Owes you Rs 108,900. No entry for 72 days.");
  assert.strictEqual(rows[1].text, "It shows −Rs 586,175. Check the cash entries.");
  assert.ok(rows[0].act.includes('href="/receipts/receipt/"') && rows[3].act.includes('href="/sale/sales/"'));
  assert.ok(rows[1].act.includes('data-fd-dlg="bank"'), "the cash row opens Cash and bank");

  // What the Stock card counts is said on the bell too: running out is counted, finished is only listed.
  screen = dashboard({ ids: [...bell, "kpi-total-units", "fd-stock-low", "fd-stock-low-text"], api: async (url, params, API) => (url === API.smartAlerts ? [] : shop(url, params, API)) });
  await screen.loadSmartAlerts();
  assert.strictEqual(screen.boxes["bell-badge"].hidden, true);
  await screen.loadStockKpi();
  assert.strictEqual(screen.boxes["bell-badge"].textContent, 1);
  assert.strictEqual(screen.boxes["fd-stock-low-text"].textContent, "1 item running out");
  assert.deepStrictEqual(own(screen.attention().map((row) => [row.tone, row.title])), [["warn", "1 item is running out"], ["info", "1 item is out of stock"]]);
  boxes = await screen.list("alerts");
  assert.strictEqual(text(boxes["fd-dlg-sub"].innerHTML), "Needs you now: 1 · For your information: 1");
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes("Vivo Y03</bdi> (3)"), "the items running out are named");
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes('data-fd-dlg="stock" data-fd-filter="low"'));
  screen.shut();
  screen = dashboard({ ids: bell });
  await screen.loadSmartAlerts();
  assert.strictEqual(screen.boxes["bell-badge"].hidden, true);
  boxes = await screen.list("alerts");
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes("Nothing needs your attention right now."));

  // ── Available stock: the list behind the pieces on the Stock card ───────
  screen = dashboard({ ids: ["kpi-total-units", "fd-stock-worth", "fd-stock-worth-amt", "fd-stock-worth-words"], api: shop, urls: { uSale: "/sale/sales/", uPurchase: "/purchase/purchasing/", uStockReports: "/stock/" } });
  await screen.loadStockWorth();
  boxes = await screen.list("stock");
  assert.deepStrictEqual(screen.asked.at(-1), [screen.API.lowStock, { threshold: 100000 }], "every item, from the list the card is counted from");
  assert.strictEqual(boxes["fd-pop"].hidden, false);
  assert.ok(boxes["fd-pop"].innerHTML.includes('role="dialog"') && boxes["fd-pop"].innerHTML.includes("Available stock"));
  assert.strictEqual(text(boxes["fd-dlg-sub"].innerHTML), "36 pieces · worth Rs 204,300 at cost");
  assert.ok(/All\s*<b[^>]*>3<[\s\S]*Running out\s*<b[^>]*>1<[\s\S]*Out of stock\s*<b[^>]*>1</.test(boxes["fd-dlg-tools"].innerHTML), "the three buttons carry their counts");
  const items = () => boxes["fd-dlg-body"].innerHTML.split('<div class="fd-lrow">').slice(1).map(text);
  assert.deepStrictEqual(items(), ["AirPods &lt;Pro&gt; Accessories · Sale price Rs 62,000 Out of stock 0 pieces Buy",
    "Nokia 105 Phones · Sale price Rs 3,600 33 pieces Sell", "Vivo Y03 Sale price Rs 28,500 Only 3 left 3 pieces Buy"]);
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes('href="/purchase/purchasing/"') && boxes["fd-dlg-foot"].innerHTML.includes('href="/stock/"'));
  // A button of the list, then the search box.
  screen.bindEvents();
  const press = (attr, data) => screen.listeners.click({ target: { closest: (query) => (query === `[${attr}]` ? { dataset: data } : null) }, preventDefault() {} });
  press("data-fd-filter-set", { fdFilterSet: "out" });
  assert.deepStrictEqual(items().map((row) => row.split(" ")[0]), ["AirPods"]);
  press("data-fd-filter-set", { fdFilterSet: "all" });
  screen.listeners.input({ target: { id: "fd-dlg-q", value: "phones" } });
  assert.deepStrictEqual(items().map((row) => row.split(" ")[0]), ["Nokia"], "the box finds a category too");
  screen.listeners.input({ target: { id: "fd-dlg-q", value: "zzz" } });
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes('No item matches "zzz"'));
  screen.listeners.keydown({ key: "Escape", preventDefault() {} });
  assert.ok(boxes["fd-pop"].hidden && boxes["fd-pop"].innerHTML === "" && !screen.open(), "Escape closes the list");
  // "N items running out" on the card opens the same list on its second button.
  boxes = await screen.list("stock", "low");
  assert.deepStrictEqual(items().map((row) => row.split(" ")[0]), ["Vivo"]);
  screen.shut();

  // ── Money to collect ─────────────────────────────────────────────────────
  const owing = async (url, params, API) => (url === API.receivable ? [{ party_name: "Gulshan", balance: 2500 }, { party_name: "Bilal & Sons", balance: 108900 }]
    : url === API.receivablesAging ? { overdue: [{ party_id: 7, party_name: "Bilal & Sons", balance: 108900, days_overdue: 72 }], medium_risk: [], fresh: [{ party_id: 9, party_name: "Gulshan", balance: 2500, days_overdue: 0 }],
      total_overdue_amount: 108900, total_medium_amount: 0, total_fresh_amount: 2500 } : null);
  screen = dashboard({ ids: ["open-receivable", "rec-total", "rec-count", "aging-list"], api: owing, urls: { uReceipt: "/receipts/receipt/", spot: "1" } });
  boxes = await screen.list("collect");
  assert.strictEqual(text(boxes["fd-dlg-sub"].innerHTML), "2 customers owe you");
  assert.strictEqual(text(boxes["fd-dlg-side"].innerHTML), "Rs 111,400");
  assert.deepStrictEqual(items(), ["BS Bilal &amp; Sons No entry for 72 days Rs 108,900 Receive", "G Gulshan Last entry today Rs 2,500 Receive"]);
  assert.ok(/href="\/receipts\/receipt\/\?party=7&(amp;)?sp_action=receipt"/.test(boxes["fd-dlg-body"].innerHTML), "Receive opens the receipt with the customer in it");
  screen.shut();
  // Without Search everything a name cannot be carried over, so Receive opens the plain screen.
  screen = dashboard({ ids: ["open-receivable", "aging-list"], api: owing, urls: { uReceipt: "/receipts/receipt/" } });
  boxes = await screen.list("collect");
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes('href="/receipts/receipt/"') && !boxes["fd-dlg-body"].innerHTML.includes("sp_action"));
  screen.shut();

  // ── Today's expenses ─────────────────────────────────────────────────────
  let noted = [{ description: "Tea & lunch", category: "Office", total: 200 }, { description: "Rent", category: "Shop", total: 100 }], spent = { today: 450 };
  const day = async (url, params, API) => (url === API.expenseDescriptions ? noted : url === API.expenseKpi ? spent : null);
  screen = dashboard({ ids: ["open-today-expenses"], api: day, urls: { uPayment: "/payments/payment/" } });
  boxes = await screen.list("expenses");
  assert.deepStrictEqual(screen.asked[0], [screen.API.expenseDescriptions, { limit: 100, from: "2026-12-19", to: "2026-12-19" }]);
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes("Tea &amp; lunch"));
  assert.ok(/Other entries[\s\S]*<span class="fd-rs">Rs<\/span> 150</.test(boxes["fd-dlg-body"].innerHTML), "entries without a note make up the difference");
  assert.ok(/Total expenses today[\s\S]*<span class="fd-rs">Rs<\/span> 450</.test(boxes["fd-dlg-body"].innerHTML));
  assert.strictEqual(text(boxes["fd-dlg-side"].innerHTML), "Rs 450");
  assert.ok(boxes["fd-dlg-foot"].innerHTML.includes('href="/payments/payment/"') && boxes["fd-dlg-foot"].innerHTML.includes('data-fd-jump="ins-exp"'));
  noted = [{ description: "Rent", category: "Shop", total: 450 }];
  boxes = await screen.list("expenses");
  assert.ok(!boxes["fd-dlg-body"].innerHTML.includes("Other entries"), "the list is asked again each time it opens");
  noted = [{ description: "Rent", category: "Shop", total: 450.5 }]; spent = { today: 400.5 };
  boxes = await screen.list("expenses");
  assert.ok(/Rent[\s\S]*Rs<\/span> 450\.50<[\s\S]*Money back[\s\S]*−<span class="fd-rs">Rs<\/span> 50</.test(boxes["fd-dlg-body"].innerHTML),
    "money an expense party gave back is named, and paisas are shown when there are any");
  noted = []; spent = { today: 0 };
  boxes = await screen.list("expenses");
  assert.ok(boxes["fd-dlg-body"].innerHTML.includes("No expense today.") && boxes["fd-dlg-side"].hidden);
  screen.shut();

  // ── Sale and profit: one bar for each day, drawn by the page itself ─────
  const week = plain.salesSeries("7d", [{ date: "2026-12-12", revenue: 9999, profit: 1 }, { date: "2026-12-15", revenue: 536000, profit: 29650 },
    { date: "2026-12-19", revenue: 100000, profit: -500 }], "2026-12-19");
  assert.deepStrictEqual(own(week.points.map((point) => [point.date, point.sales])), [["2026-12-13", 0], ["2026-12-14", 0], ["2026-12-15", 536000],
    ["2026-12-16", 0], ["2026-12-17", 0], ["2026-12-18", 0], ["2026-12-19", 100000]], "a day without a sale keeps its place as a nought");
  assert.deepStrictEqual([week.sales, week.profit, week.days, week.best.date], [636000, 29150, 7, "2026-12-15"]);
  assert.strictEqual(Math.round(week.avg), 90857, "the average is over every day of the time, not only the days with a sale");
  const bars = plain.salesBody(week);
  assert.ok(!/<canvas/.test(bars) && !/new Chart\(|chart\.js/i.test(code), "no chart library draws it");
  assert.strictEqual(bars.split('<div class="fd-i-bar').length - 1 - 2, 14, "seven bars of sale and seven of profit");
  assert.ok(/fd-i-bars--sale[\s\S]*>5\.36 lakh<[\s\S]*is-now[\s\S]*fd-i-bars--profit[\s\S]*>29,650</.test(bars), "each bar carries its figure, and today's bar is marked");
  assert.deepStrictEqual(["Total sale", "Profit on goods", "Average per day", "Best day"].filter((label) => !bars.includes(label)), []);
  const year = plain.salesSeries("ytd", [{ date: "2026-01-31", revenue: 10, profit: 1 }, { date: "2026-12-01", revenue: 5, profit: 1 }], "2026-12-19");
  assert.deepStrictEqual([year.points.length, year.points[0].sales, year.points[11].sales, year.days], [12, 10, 5, 353], "a year is a bar for each month");
  assert.ok(plain.salesBody(year).includes("Sale each month"));
  assert.ok(plain.salesBody(plain.salesSeries("30d", [], "2026-12-19")).includes("No sale in this time."));

  // ── Entries today ────────────────────────────────────────────────────────
  screen = dashboard({ ids: ["fd-entries-today", "fd-entries-count"] }); boxes = screen.boxes;
  const entry = (date) => ({ txn_date: date });
  screen.entries([entry("2026-12-19"), entry("2026-12-19"), entry("2026-12-18")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "2 entries today");
  assert.strictEqual(boxes["fd-entries-today"].hidden, false);
  screen.entries([entry("2026-12-19")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "1 entry today");
  screen.entries(Array.from({ length: 20 }, () => entry("2026-12-19"))); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "20+ entries today", "the list holds the latest 20 only");
  screen.entries([entry("2026-12-18")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-today"].hidden, true);
  screen.entries([entry("2026-12-19")], "Sale"); boxes["fd-entries-today"].hidden = true; screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-today"].hidden, true, "a list of one kind is not the day's count");

  // ── The icons are Financee's own line icons ──────────────────────────────
  assert.ok(!/fa-solid|fa-regular|fas fa-|far fa-/.test(code), "no Font Awesome icon is drawn by the Dashboard");

  console.log("dashboard pages: all checks passed");
}

main().catch((error) => { console.error(error); process.exit(1); });
