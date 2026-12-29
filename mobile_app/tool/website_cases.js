#!/usr/bin/env node
/* What the website's Dashboard makes of the server's answers, and what its sale screens say about a
   line by quantity, kept in test/website_cases.json.
   It runs static/js/home_dashboard.js itself over made-up answers; test/board_test.dart gives the
   app the same answers and asks for the same figures, orders, words and PDF tables. The reports,
   the invoice lists and the Linked Expenses are kept the same way, for test/*reports_test.dart.

     node mobile_app/tool/website_cases.js            writes the file
     node mobile_app/tool/website_cases.js --check    fails when the website has changed since
                                                      (tests/test_phone_app.js, in CI) */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.join(__dirname, "..", "..");
const OUT = path.join(__dirname, "..", "test", "website_cases.json");
const reportPage = require("./report_page.js");
const code = fs.readFileSync(path.join(ROOT, "static", "js", "home_dashboard.js"), "utf8").replace(/\r\n/g, "\n");

const own = (value) => JSON.parse(JSON.stringify(value === undefined ? null : value));
const plain = (html) => String(html).replace(/<[^>]+>/g, "").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">")
  .replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const cents = (value) => { const size = Math.round(Math.abs(value) * 100 + 1e-7); return value < 0 && size ? -size : size; };

function box(id) {
  return {
    id, textContent: "", innerHTML: "", hidden: true, value: "", dataset: {}, scrollTop: 0,
    classList: { toggle() {}, add() {}, remove() {}, contains: () => false }, setAttribute() {}, getAttribute: () => null,
    querySelector: () => box("inside"), querySelectorAll: () => [], contains: () => false, focus() {}, scrollIntoView() {},
  };
}

/* The website's script on a page that has every box; `answers` are the server's, by address. */
function website({ today, currency, answers }) {
  const boxes = {};
  const document = {
    body: box("body"), activeElement: null, contains: () => true, addEventListener() {},
    getElementById: (id) => boxes[id] || (boxes[id] = box(id)), querySelector: () => null, querySelectorAll: () => [],
  };
  const context = vm.createContext({
    document, console, setTimeout, clearTimeout, Intl, Promise, URLSearchParams, addEventListener() {}, scrollTo() {},
    financeeToday: () => today, location: { hash: "", pathname: "/home/" }, history: { replaceState() {} }, FINANCEE_CURRENCY: currency,
  });
  context.window = context;
  vm.runInContext(`${code}
    ;globalThis.fd = { API, D, INS, PDF, VIEW, whole, minus, fmt, fmtRs, rsExactHtml, lakhWords, rangeToParams, salesSeries, agingRows, waitChip,
      expenseRanks, attention, monthSoFar, loadMonthSoFar, loadStockKpi, loadLowStock, loadStockWorth, loadExpenseCategories, loadSalesChart,
      loadFastMoving, loadStaleStock, loadDraftCard, loadTopCustomers, loadTopVendors, needAlerts, needAging, needStock, needDrafts,
      needCollect, needPay, needBalances, needExpBal, needExpToday, needCash, needBanks, again,
      entries: (list) => { allTxns = list; } };`, context);
  context.apiFetch = async (url) => own(answers[url.replace("/home/api/", "")]);
  return Object.assign(context.fd, { boxes });
}

/* Amounts as the server sends them: text, numbers, nothing at all. */
const ANSWERS = {
  "dash/sales/chart/": [
    { date: "2026-11-30", revenue: "9000.00", profit: "999.50" }, { date: "2026-12-01", revenue: 500.25, profit: 100.1 },
    { date: "2026-12-05", revenue: "125000.00", profit: "-1200.75" }, { date: "2026-12-17", revenue: "125000.00", profit: "8400.00" },
    { date: "2026-12-18", revenue: "360.40", profit: 160.35 }, { date: "2026-12-19", revenue: "1.00", profit: null },
    { date: "2026-02-28", revenue: "42000.00", profit: "6100.05" }, { date: "2026-12-20", revenue: "77.00", profit: "7.00" },
  ],
  "dash/expenses/kpi/": { today: "1250.50", this_month: "13400.75", this_year: 98000 },
  "dash/expenses/descriptions/": [
    { description: "Tea", category: "Kitchen", total: "250.25", count: 2 }, { description: "", category: "Rent", total: 900, count: "1" },
    { description: "Refund", category: null, total: "-20.00", count: null },
  ],
  "dash/expenses/categories/": [
    { category: "Rent", total: "45000.00" }, { category: "Tea", total: 1200.5 }, { category: "Fuel", total: "1200.50" }, { category: "Salaries", total: "60000" },
    { category: "Repairs", total: "310.40" }, { category: "Money back", total: "-500.00" }, { category: "Printing", total: "90" }, { category: "Water", total: 75 },
    { category: "Internet", total: "3500.00" }, { category: "Taxi", total: "20.15" }, { category: null, total: "5.00" },
  ],
  "dash/stock/kpi/": { total_units: 1234, total_items: 9, low_stock_count: 4, out_of_stock: "1" },
  "dash/stock/worth/": { purchase_value: "2345678.90" },
  "dash/stock/low/": [
    { item_name: "Phone A 128GB", units_in_stock: 3, sale_price: "45999.00", category: "Phones" },
    { item_name: "Cable <2m>", units_in_stock: "1", sale_price: 250.5, category: "N/A" },
    { item_name: "Case & Cover", units_in_stock: 0, sale_price: null, category: null },
    { item_name: "Charger", units_in_stock: 4, sale_price: "1500", category: "Parts" },
    { item_name: "Glass", units_in_stock: 1, sale_price: "99.99", category: "Parts" },
    { item_name: "Phone B", units_in_stock: 1225, sale_price: "20000.00", category: "Phones" },
  ],
  "dash/stock/fast/": [{ item_name: "Phone A 128GB", units_sold: 42, revenue: "1931958.00" }, { item_name: "Glass", units_sold: "7", revenue: 699.93 }],
  "dash/stock/stale/": [
    { item_name: "Charger", last_sold_date: "2026-10-01", days_stale: 79, units_in_stock: 4 }, { item_name: "Case & Cover", last_sold_date: null, days_stale: null, units_in_stock: 12 },
  ],
  "dash/customers/top/": [
    { party_name: "Ali & Sons", invoice_count: 12, last_purchase: "2026-12-18", total_purchases: "540000.00" },
    { party_name: "Bilal \"Mobile\"", invoice_count: 1, last_purchase: null, total_purchases: 1200 },
  ],
  "dash/vendors/top/": [{ party_name: "City Wholesale", invoice_count: 3, last_purchase: "2026-12-02", total_purchased: "910000.50" }],
  "dash/receivables/aging/": {
    overdue: [
      { party_id: 7, party_name: "Ali & Sons", balance: "108900.00", days_overdue: 72 }, { party_id: 8, party_name: "Zain", balance: "50.40", days_overdue: null },
    ],
    medium_risk: [{ party_id: 9, party_name: "Bilal \"Mobile\"", balance: "3000", days_overdue: "45" }, { party_id: 12, party_name: "Noor", balance: "9000.10", days_overdue: 45 }],
    fresh: [{ party_id: 10, party_name: "Sana", balance: 700.75, days_overdue: 0 }, { party_id: 11, party_name: "Umar", balance: "701", days_overdue: 1 }],
    total_overdue_amount: "108950.40", total_medium_amount: "12000.10", total_fresh_amount: 1401.75,
  },
  "dash/alerts/": [
    { title: "No Sales Today", message: "No sales recorded today.", type: "warning" },
    { title: "Stale Receivable: Ali & Sons", message: "Balance PKR 108900.00 — last activity 72 days ago.", type: "warning" },
    { title: "Stale Receivable: Noor", message: "Balance PKR 9000.10 — last activity 45 days ago.", type: "warning" },
    { title: "Risky Customer: Ali & Sons", message: "Balance PKR 108900.00 with no payment in 45 days.", type: "danger" },
    { title: "Risky Customer: Umar", message: "Balance PKR 701.00 with no payment in 45 days.", type: "danger" },
    { title: "Negative Cash Balance", message: "Cash balance is PKR -5250.40.", type: "danger" },
    { title: "Large Expense", message: "PKR 9000 was paid today. PKR in a name stays.", type: "info" },
    { title: "Books Differ", message: "Look at PKR -12.50 now", type: "danger" },
  ],
  "dash/drafts/": {
    open_drafts: 2, reserved_units: 1500, oldest_days: 33,
    recent: [
      { draft_invoice_id: 14, customer: "Sana", draft_date: "2026-12-10", reserved_units: 1499, days_outstanding: 9 },
      { draft_invoice_id: 3, customer: "Umar", draft_date: "2026-11-16", reserved_units: 1, days_outstanding: 33 },
    ],
  },
  "cash/": { cash_balance: "-5250.40" },
  "bank-accounts/": {
    accounts: [{ account: "Meezan", debit_balance: "150000.75", credit_balance: 0 }, { account: "HBL", debit_balance: 0, credit_balance: "2500.25" }],
    debit_total: "150000.75", credit_total: "2500.25",
  },
  "receivable/": [{ party_name: "Sana", balance: 700.75 }, { party_name: "Ali & Sons", balance: "108900.00" }, { name: "Umar", receivable: "701" }, { party_name: "Zain", balance: "700.75" }],
  "payable/": { 1: { party_name: "City Wholesale", balance: "-910000.50" }, 2: { party_name: "Depot", payable: 12.4 } },
  "party-balances/": [
    { party_name: "Sana", balance: 700.75 }, { party_name: "City Wholesale", balance: "-910000.50" }, { party_name: "Nil", balance: "0.49" }, { name: "Minus nil", balance: "-0.50" },
    { party_name: "Half", balance: "0.50" }, { party_name: "Ali & Sons", balance: "108900.00" }, { party_name: "Depot", balance: "-700.75" },
  ],
  "expense-party-balances/": [{ party_name: "Rent", balance: "45000.00" }, { name: "Tea", balance: -20.5 }],
  "dash/transactions/recent/": [
    { type: "Sale", party_name: "Sana", amount: "1.00", txn_date: "2026-12-19", ref_id: 91 }, { type: "Receipt", party_name: "Ali & Sons", amount: 5000.5, txn_date: "2026-12-18", ref_id: 40 },
    { type: "Payment", party_name: "Rent", amount: "900.00", txn_date: "2026-12-18", ref_id: 41 }, { type: "Purchase", party_name: "City Wholesale", amount: "910000.50", txn_date: "2026-12-02", ref_id: 12 },
  ],
};
const NOTHING = Object.fromEntries(Object.entries(ANSWERS).map(([address, answer]) => [address, Array.isArray(answer) ? [] : {}]));
/* One of each, for the words that are different for one. */
const ONE = {
  ...NOTHING,
  "dash/stock/kpi/": { total_units: 1, total_items: 1, low_stock_count: 1, out_of_stock: 0 },
  "dash/stock/low/": [{ item_name: "Phone A", units_in_stock: 1, sale_price: "5", category: "" }],
  "dash/drafts/": { open_drafts: 1, reserved_units: 1, oldest_days: 0, recent: [{ draft_invoice_id: 1, customer: "Sana", draft_date: "2026-12-19", reserved_units: 1, days_outstanding: 0 }] },
  "dash/expenses/kpi/": { today: 0, this_month: 0, this_year: 0 },
  "dash/expenses/descriptions/": [{ description: "Tea", category: "Kitchen", total: "50.00", count: 1 }],
};

const NUMBERS = ["0", "0.4", "-0.4", "0.5", "-0.5", "0.49", "1.5", "-1.5", "25", "1250", "-1250", "1250.50", "99999.99", "100000", "535600.40", "-535600.40", "999999.99",
  "9999999", "10000000", "12500000", "-123456789.10", "1005000", "104900", "", null, 0, 12.1, -320.55, 1e7];
const DAYS = ["2026-12-19", "2026-12-01", "2027-01-01", "2028-03-01"];
const SPANS = { week: "7d", days30: "30d", month: "mtd", year: "ytd", all: "all" };

async function books(name, { today, currency, answers }) {
  const page = website({ today, currency, answers }), { D, INS } = page;
  await Promise.all(["loadStockKpi", "loadStockWorth", "loadMonthSoFar", "loadTopCustomers", "loadTopVendors", "loadFastMoving", "loadStaleStock", "loadDraftCard",
    "needAlerts", "needAging", "needStock", "needDrafts", "loadExpenseCategories"].map((load) => page[load]()));
  const amounts = (rows) => rows.map((row) => [row.name, cents(row.balance)]);
  const out = { name, today, currency, answers };
  out.month = { profit: cents(page.monthSoFar.profit || 0), yesterday: plain(page.boxes["fd-sale-yesterday-amt"].innerHTML) };
  out.trends = {};
  for (const [span, range] of Object.entries(SPANS).filter(([span]) => span !== "all")) {
    const series = page.salesSeries(range, answers["dash/sales/chart/"], today);
    INS.sales = range;
    await page.loadSalesChart();
    out.trends[span] = {
      bars: series.points.map((point) => [point.date, cents(point.sales), cents(point.profit)]), days: series.days, sale: cents(series.sales), profit: cents(series.profit),
      average: page.fmtRs(series.avg), best: series.best ? [series.best.date, cents(series.best.sales)] : null, sheet: page.PDF.sales(),
    };
  }
  out.collect = amounts(await page.needCollect());
  out.pay = amounts(await page.needPay());
  out.balances = amounts(await page.needBalances());
  out.expenseBalances = amounts(await page.needExpBal());
  out.ages = Object.fromEntries(["all", "old", "mid", "fresh"].map((key) => [key, page.agingRows(key).map((row) => [row.id, row.name, cents(row.balance), row.days])]));
  out.waits = page.agingRows("all").map((row) => plain(page.waitChip(row.days)));
  out.ranks = [...page.expenseRanks(D.expCats).matchAll(/<div class="fd-i-rank(?: fd-i-rank--total)?"><span class="fd-i-rank-n">(.*?)<\/span><span class="fd-i-rank-bar">.*?<\/span><span class="fd-amt fd-out">(.*?<\/span>.*?)<\/span><small[^>]*>(.*?)<\/small>/g)]
    .map((row) => row.slice(1).map(plain));
  const day = await page.needExpToday();
  out.expensesToday = { list: day.list.map((row) => [row.name, row.cat, cents(row.total), row.count]), total: cents(day.total) };
  out.stock = D.stock.map((row) => [row.name, row.cat, row.count, cents(row.price), row.state]);
  const bank = (await page.needBanks()).accounts || [];
  out.banks = bank.map((row) => [row.account, cents(parseFloat(row.debit_balance) - parseFloat(row.credit_balance))]);
  out.attention = page.attention().map((row) => [row.tone, plain(row.title), plain(row.text)]);
  out.sheets = {};
  for (const key of ["5", "1"]) { INS.low = key; await page.loadLowStock(); out.sheets["low" + key] = page.PDF.low(); }
  page.entries(answers["dash/transactions/recent/"]);
  for (const key of ["age", "exp", "topc", "tops", "fast", "stale", "drafts", "parties", "tx"]) out.sheets[key] = page.PDF[key]();
  for (const table of [...Object.values(out.sheets), ...Object.values(out.trends).map((trend) => trend.sheet)]) {
    if (table) table.body = table.body.map((row) => row.map((cell) => (cell == null ? "" : String(cell))));
  }
  return own(out);
}

async function cases() {
  const numbers = {};
  for (const currency of ["PKR", "KWD"]) {
    const page = website({ today: DAYS[0], currency, answers: NOTHING });
    numbers[currency] = NUMBERS.map((value) => ({
      value, whole: page.minus(value) + page.whole(value), said: page.fmtRs(value), exact: plain(page.rsExactHtml(value)), lakh: page.lakhWords(value), printed: page.fmt(value),
    }));
  }
  const page = website({ today: DAYS[0], currency: "PKR", answers: NOTHING });
  return {
    lines: saleLines(),
    returns: returnLines(),
    reports: await reports(),
    links: links(),
    stock: await stockReports(),
    transfers: await transfersReport(),
    sales: await salesReports(),
    monthly: monthlyReports(),
    logs: await logs(),
    closings: closings(),
    activity: await activity(),
    invoices: invoices(),
    numbers,
    spans: DAYS.map((today) => ({ today, spans: Object.fromEntries(Object.entries(SPANS).map(([span, range]) => [span, own(page.rangeToParams(range, today))])) })),
    books: [
      await books("a busy shop", { today: "2026-12-19", currency: "PKR", answers: ANSWERS }),
      await books("the first of a month, in another currency", { today: "2026-12-01", currency: "AED", answers: ANSWERS }),
      await books("one of each", { today: "2026-12-19", currency: "PKR", answers: ONE }),
      await books("a new shop", { today: "2026-12-19", currency: "PKR", answers: NOTHING }),
    ],
  };
}

/* What the sale screens of a company that keeps stock by quantity say about a line. */
function saleLines() {
  const quantity = require(path.join(ROOT, "static", "js", "auto_serial_lines.js"));
  const mixed = require(path.join(ROOT, "static", "js", "auto_serial_items.js"));
  const stock = { CHARGER: 5, CASE: 0, "GLASS 9H": 1200 };
  const rows = [
    [["Charger", 3]], [["charger", 6]], [["CHARGER", 3], [" charger ", 3]], [["CASE", 0]], [["CASE", 1]], [["GLASS 9H", 1200]],
    [["", 4], ["CHARGER", 0]], [["CHARGER", 5], ["CASE", 2], ["GLASS 9H", 1201]],
  ];
  return {
    stock,
    hints: rows.flatMap((lines) => [{}, { CHARGER: 2 }, { CASE: 2 }].map((held) => {
      const typed = lines.map(([name, qty]) => ({ name, qty })), said = own(quantity.stockHints(typed, stock, held));
      if (JSON.stringify(said) !== JSON.stringify(own(mixed.stockHints(typed, stock, held)))) throw new Error("the two screens differ");
      return { lines, held, said };
    })),
    pieces: ["", " ", "3", " 3 ", "03", "3.0", "2.5", "0", "-1", "abc", "9999", "10000", "10001", "1e3"].map((typed) => [typed, quantity.wholeQuantity(typed)]),
    most: quantity.MAX_QTY,
    notes: ["", "  ", "A1, A2", "one two  three", "x".repeat(200), `${"a".repeat(60)}, ${"b".repeat(40)}, c`,
      Array.from({ length: 40 }, (_, n) => `SN-${1000 + n}`).join(", ")].map((note) => [note, quantity.noteLines(note, quantity.NOTE_LINE)]),
  };
}

/* What the website's return screens say about a line by quantity, and what it comes to. */
function returnLines() {
  const screen = require(path.join(ROOT, "static", "js", "auto_serial_returns.js"));
  const choices = [{ number: 41, item_name: "CHARGER", returnable: 5 }, { number: 40, item_name: "CHARGER", returnable: 1 }];
  const rows = [
    [[41, "CHARGER", "5"]], [[41, "charger", "6"]], [[41, "CHARGER", "3"], [41, "Charger ", "3"], [40, "CHARGER", "1"]],
    [[null, "", "4"], [41, "CHARGER", ""]], [[39, "CHARGER", "1"]],
  ];
  const amounts = [
    { qty: "3", price: 1450.5 }, { qty: "2.5", price: 100 }, { qty: "3", price: null, savedQty: 3, savedAmount: 300.25 },
    { qty: "2", price: null, savedQty: 3, savedAmount: 300.25 }, { qty: "2", price: null },
  ];
  return {
    choices,
    hints: rows.map((lines) => ({ lines, said: own(screen.returnHints(lines.map(([number, item, qty]) => ({ number, item, qty })), choices)) })),
    amounts: amounts.map((line) => ({ ...line, cents: cents(screen.lineAmount(line)) })),
  };
}

/* The accounts reports as their page shows them, and so as its files hold them. */
async function reports() {
  const today = "2026-12-22", line = (day, journal, description, party, debit, credit, balance, more = {}) => ({ entry_date: day, journal_id: journal,
    description, party_name: party, account_type: "Accounts Receivable", debit, credit, running_balance: balance, ...more, created_by: journal ? "sara" : null });
  const brought = line("2026-11-30", null, "Opening Balance", "AL NOOR & SONS", "500.00", "0.00", "500.00");
  const ledger = [brought, line("2026-12-02", 71, "Sale Invoice 9", "AL NOOR & SONS", "2901.00", "0.00", "3401.00"),
    line("2026-12-03", 72, 'Paid, "in part"', "AL NOOR & SONS", "0.00", "3500.50", "-99.50"), line("2026-12-20", 73, " two  words ", "AL NOOR & SONS", "0.00", "0.50", "-100.00")];
  const cash = (rows) => rows.map(({ running_balance: balance, account_type: _, ...row }) => { const { created_by: by, ...rest } = row; return { ...rest, balance: `${balance}00`, created_by: by }; });
  const trial = [{ code: null, name: "AL NOOR, SONS", type: "Accounts Receivable", total_debit: 120500.5, total_credit: 20000, balance: 100500.5 },
    { code: "1000", name: "Cash", type: "Asset", total_debit: 1500, total_credit: 0.75, balance: 1499.25 }, { code: "4000", name: "Sales Revenue", type: "Revenue", total_debit: 0, total_credit: 102000, balance: -102000 }];
  const made = [
    { report: "ledger", party: "AL NOOR & SONS", from: "2026-12-01", to: "2026-12-22", answer: ledger },
    { report: "ledger", party: "AL NOOR & SONS", from: "2000-01-01", to: today, answer: ledger.slice(1) },
    { report: "cash", from: "2026-01-01", to: today, answer: cash(ledger) },
    { report: "trial", answer: { rows: trial, totals: { total_debit: "122000.50", total_credit: "122000.75", balance: "-0.25" } } },
    { report: "receivable", answer: [{ name: "AL NOOR, SONS", balance: 100500.5 }, { name: 'THE "BEST" SHOP', balance: 1499.25 }, { name: "CITY PHONES", balance: 250 }] },
    { report: "payable", answer: [{ name: "PRIME WHOLESALE", balance: 1234567.89 }] },
    { report: "banks", answer: { accounts: [{ account: "HBL & CO", debit_balance: 250000, credit_balance: 0 }, { account: "MEEZAN", debit_balance: 0, credit_balance: 1200.1 }], debit_total: 250000, credit_total: 1200.1 } },
    { report: "expenses", answer: [{ name: "RENT", balance: 45000 }, { name: "TEA & CAKE", balance: 1250.5 }, { name: "MONEY BACK", balance: -20 }] },
    { report: "expenses", from: "2026-12-01", to: today, answer: [{ name: "RENT", spent: 15000, closing_balance: 45000 }, { name: "TEA, CAKE", spent: 0.1, closing_balance: 1250.5 }] },
    { report: "expenses", from: "2026-12-21", to: "2026-12-21", answer: [{ name: "RENT", spent: -15.25, closing_balance: 0 }] },
    // The rows that the page's search leaves.
    { report: "ledger", party: "AL NOOR & SONS", from: "2026-12-01", to: "2026-12-22", answer: ledger, search: "invoice" },
    { report: "cash", from: "2026-01-01", to: today, answer: cash(ledger), search: "2026-12-2" },
    { report: "trial", answer: { rows: trial, totals: { total_debit: "122000.50", total_credit: "122000.75", balance: "-0.25" } }, search: "cash" },
    { report: "receivable", answer: [{ name: "AL NOOR, SONS", balance: 100500.5 }, { name: 'THE "BEST" SHOP', balance: 1499.25 }, { name: "CITY PHONES", balance: 250 }], search: "shop" },
  ];
  const shown = [];
  for (const one of made) {
    const { table, kept } = await reportPage.accounts({ ...one, today });
    shown.push({ ...one, today, ...(one.search && { kept }), table });
  }
  return shown;
}

/* ── What the stock reports hold, on their page and in their files ── */
const TODAY = "2026-12-22";
const LOCATIONS = [{ id: 3, name: "Godown" }, { id: 1, name: "Main Shop, Saddar" }, { id: 2, name: "Second Shop" }];
const NAMED = Object.fromEntries(LOCATIONS.map(({ id, name }) => [id, name]));

async function stockReports() {
  const summary = (id, name, quantity, reserved) => ({ item_id: id, item_name: name, category: "Phones", brand: null, quantity_in_stock: quantity, reserved_on_drafts: reserved });
  const stock = [summary(1, "GALAXY A16 128GB", 1206, 2), summary(2, 'CASE 6"', 0, 0), summary(3, "REDMI 13C, BLUE", 3, 0)];
  const piece = (id, name, quantity, serial, more = {}) => ({ item_id: id, item_name: name, quantity, serial_number: serial, serial_comment: null, ...more });
  const aged = { age_in_days: 13, age_in_months: "0.4", reserved_for: null, reserved_on_draft: null };
  const serials = [piece("1", "GALAXY A16 128GB", "2", "SN100406", aged), piece("", "", "", "SN100410", { ...aged, serial_comment: 'Box "open", no cable', reserved_for: "SMART ZONE", reserved_on_draft: 1 }),
    piece("2", "REDMI 13C", "2", "SN100421", aged), piece("", "", "", "SN100422", { ...aged, age_in_days: 0, age_in_months: "0.0" })];
  const worth = [piece("1", "GALAXY A16 128GB", "2", "SN100406", { purchase_price: "41000.00", market_price: "47150.00", running_total_purchase: "41000.00", running_total_market: "47150.00", linked_expenses: "225.50", final_cost: "41225.50", running_total_final: "41225.50" }),
    piece("", "", "", "SN100410", { purchase_price: "41000.00", market_price: "47150.00", running_total_purchase: "82000.00", running_total_market: "94300.00", linked_expenses: "0", final_cost: "41000.00", running_total_final: "82225.50" })];
  // Both kinds of item; and a company that keeps all by quantity.
  const line = (name, quantity, serial, bill, pieces, price, cost, more = {}) => ({ item_name: name, quantity, serial_number: serial, serial_comment: null, bill_id: bill, bill_date: "2026-12-11", pieces,
    purchase_price: price, final_cost_per_piece: price, purchase_value: cost, linked_expenses: "0", final_cost: cost, ...more });
  const mixed = [line("GALAXY A16 128GB", "1", "SN100122", 4, 1, "51250.00", "51250.00", { linked_expenses: "0.1", final_cost: "51250.10", final_cost_per_piece: "51250.10" }),
    line("SCREEN GLASS", "26", null, 3, 2, "188.00", "376.00", { linked_expenses: "0.2", final_cost: "376.20" }), line("", "", null, 4, 24, "188.33", "4519.92")];
  const quantity = [{ item_name: "PHONE CASE", quantity: "26", bill_id: null, bill_date: "2026-10-01", pieces: 2, purchase_price: "256.00", purchase_value: "512.00" },
    { item_name: "", quantity: "", bill_id: 4, bill_date: "2026-12-11", pieces: 24, purchase_price: "120.10", purchase_value: "2882.40" }];
  const last = (kind) => [{ item_name: "GALAXY A16 128GB", category: "Phones", brand: "Galaxy", [`last_${kind}_price`]: "41000.00", [`last_${kind}_date`]: "2026-12-11" },
    { item_name: "NEW, NEVER USED", category: null, brand: null, [`last_${kind}_price`]: null, [`last_${kind}_date`]: null }];
  const moved = (serial, kind, day, party, price, comment = null) => ({ item_name: "GALAXY A16 128GB", serial_number: serial, serial_comment: comment, transaction_date: day, transaction_type: kind, counterparty: party, price });
  const history = [moved("SN100406", "PURCHASE", "2026-12-11", "PRIME, WHOLESALE", "41000.00"), moved("SN100406", "SALE", "2026-12-18", "NEW ERA TRADERS", "45920.00", "Gift, wrapped"),
    moved("SN100406", "SALE RETURN", "2026-12-20", "NEW ERA TRADERS", "45920.00")];
  const byLine = [{ item_name: "PHONE CASE", transaction_date: "2026-09-19", transaction_type: "PURCHASE", document_id: 1, counterparty: "OPENING STOCK", quantity: 24, price: "256.00", serial_note: null },
    { item_name: "PHONE CASE", transaction_date: "2026-12-22", transaction_type: "SALE", document_id: 93, counterparty: "TWO WAY MOBILES", quantity: 2, price: "287.00", serial_note: "A1, A2" }];
  const detail = (id, name, quantity, serial, comment = null) => ({ item_id_out: id, item_name_out: name, serial_number_out: serial, serial_comment_out: comment, quantity_out: quantity });
  const entry = (day, kind, number, into, out, balance, party, more = {}) => ({ serial_number: "SN100406", serial_comment: null, item_name: "GALAXY A16 128GB", txn_date: day, particulars: kind, reference: number,
    qty_in: into, qty_out: out, balance, party_name: party, purchase_price: "41000.00", ...more });
  const ledger = [entry("2026-12-11", "Purchase", "4", 1, 0, 1, "PRIME, WHOLESALE", { sale_price: null, profit: null }), entry("2026-12-18", "Sale", "90", 0, 1, 0, "NEW ERA TRADERS", { sale_price: "45920.00", profit: "4920.00" })];
  // What the piece cost in the end, sold or not, and where it is.
  const share = (id, name, amount, more = {}) => ({ expense_party: name, amount, voucher_id: id, reference_no: `PMT-${id}`, voucher_kind: "payment", posted_on: "2026-12-12", target: "bill",
    source: "manual", share_method: "equal", url: "/payment/", ...more });
  const cost = (more = {}) => ({ ok: true, cost: { sale: null, state: "in_stock", serial: "SN100406", bill_id: 4, opening: false, expenses: [], item_name: "GALAXY A16 128GB", final_cost: 41000, expense_total: 0,
    purchase_cost: 41000, bill_url: "/purchase/", ...more } });
  const costs = cost({ expenses: [share(7, "TRANSPORT, CITY", 125.5), share(8, "CUSTOMS", 100, { reference_no: null, voucher_kind: "contra", target: "serial", share_method: null }),
    share(9, "SHIPPING", 1000, { source: "bill", voucher_kind: "charge", reference_no: null })], expense_total: 1225.5, final_cost: 42225.5 });
  const sold = cost({ ...costs.cost, state: "sold", sale: { sold_price: 45920, margin: 4920, margin_after: 3694.5, invoice_id: 90, sold_on: "2026-12-18" } });
  const opening = cost({ opening: true, bill_id: 2, bill_url: null });
  const place = (more = {}) => ({ ok: true, history: { moves: [], state: "in_stock", serial: "SN100406", bill_id: 4, location: "Main Shop, Saddar", item_name: "GALAXY A16 128GB", ship_date: null, in_shipping: false, location_id: 1,
    to_location: null, transfer_id: null, transfer_no: null, bill_location: "Godown", ...more } });
  const move = (id, state, received, more = {}) => ({ transfer_no: `TR-${id}`, transfer_id: id, ship_date: "2026-12-13", from: "Godown", to: "Main Shop, Saddar", state, received_on: received, sold: false, ...more });
  const shipped = place({ in_shipping: true, to_location: "Second Shop", transfer_id: 2, transfer_no: "TR-2", ship_date: "2026-12-21",
    moves: [move(1, "received", "2026-12-14"), move(2, "in_shipping", null, { from: "Main Shop, Saddar", to: "Second Shop" })] });
  const left = place({ state: "sold", moves: [move(1, "received", "2026-12-14", { sold: true }), move(3, "cancelled", null)] });
  const spread = { ok: true, items: { 1: { 1: 1200, 2: 4, moving: 2 }, 3: { 3: 3 } }, locations: LOCATIONS };
  const spots = { ok: true, serials: [["SN100406", 1, null, null], ["SN100410", 1, 2, "TR-2"], ["SN100421", 3, null, null]], locations: NAMED };
  const of = "GALAXY A16 128GB", serial = "SN100406", days = { from: "2026-12-01", to: TODAY };
  const made = [
    { report: "stock-summary", answer: stock }, { report: "stock-summary", answer: stock, places: spread }, { report: "stock-summary", answer: stock, places: spread, search: "blue" },
    { report: "stock-report", answer: serials }, { report: "stock-report", answer: serials, places: spots }, { report: "stock-report", answer: serials, places: spots, search: "sn10042" },
    { report: "stock-worth-report", answer: worth }, { report: "stock-worth-report", answer: mixed, lines: true }, { report: "stock-worth-report", answer: mixed, lines: true, search: "glass" },
    { report: "stock-worth-report", answer: quantity, lines: true }, { report: "item-last-purchase", answer: last("purchase") }, { report: "item-last-sale", answer: last("sale") },
    { report: "item-history", what: of, from: "2000-01-01", to: TODAY, answer: history }, { report: "item-history", what: of, ...days, answer: history, search: "new era" },
    { report: "item-history", what: "PHONE CASE", ...days, answer: byLine, lines: true }, { report: "item-detail", what: of, answer: [detail("1", of, "2", serial, "All, ok"), detail("1", of, "2", "SN100410")], places: spots },
    { report: "serial-ledger", what: serial, answer: ledger, cost: cost(), places: place() }, { report: "serial-ledger", what: serial, answer: ledger, cost: costs, places: shipped },
    { report: "serial-ledger", what: serial, answer: ledger }, { report: "serial-ledger", what: serial, answer: ledger, cost: opening },
    { report: "serial-ledger-sold-flag", what: serial, answer: ledger, cost: sold, places: left },
    { report: "serial-ledger-purchase-only", what: serial, answer: ledger.slice(0, 1), cost: costs }, { report: "serial-ledger-sale-only", what: serial, answer: ledger.slice(1), places: left },
  ];
  const shown = [];
  for (const one of made) {
    const drawn = [], page = await reportPage.stock({ ...one, today: TODAY }, { JsPDF: reportPage.sheet(drawn) }), kept = page.search(one.search || "");
    shown.push({ ...one, today: TODAY, ...(one.search && { kept }), table: reportPage.filed(page, drawn), name: page.name() });
  }
  return { named: columnNames(), reports: shown };
}

/* What the website calls the columns of a report. */
function columnNames() {
  const page = {};
  new Function("window", "document", fs.readFileSync(path.join(ROOT, "static", "js", "locale_ui.js"), "utf8"))(Object.assign(page, { gettext: (text) => text }), { documentElement: {} });
  return Object.fromEntries(["item_id", "item_name", "quantity", "serial_number", "serial_comment", "brand", "purchase_price", "sale_price", "profit", "txn_date", "particulars", "reference", "qty_in", "qty_out", "balance",
    "party_name", "linked_expenses", "final_cost", "running_total_final", "last_purchase_price", "last_purchase_date", "last_sale_price", "last_sale_date", "item_id_out", "item_name_out", "quantity_out", "serial_number_out",
    "serial_comment_out"].map((key) => [key, page.financeeColumnLabel(key)]));
}

/* The Stock Transfers report. */
async function transfersReport() {
  const row = (id, state, received, days, more = {}) => ({ transfer_no: `TR-${id}`, transfer_id: id, ship_date: "2026-12-20", from: "Main Shop, Saddar", to: "Second Shop", item_name: "USB-C CHARGER 25W", serial: `SN10031${id}`,
    state, received_on: received, days, sold: false, ...more });
  const answer = { from: "2026-12-01", to: TODAY, rows: [row(1, "received", "2026-12-21", 1), row(2, "received", "2026-12-20", 0, { sold: true }), row(3, "in_shipping", null, 2), row(4, "cancelled", null, null), row(5, "dropped", null, null)] };
  const shown = [];
  for (const asked of [{}, { location: "Second Shop", state: "received", serial: "SN1003" }, { search: "sold" }]) {
    const drawn = [], given = { ...asked, today: TODAY, from: answer.from, to: answer.to, answer }, page = await reportPage.transfers(given, { JsPDF: reportPage.sheet(drawn) }), kept = page.search(asked.search || "");
    shown.push({ ...given, ...(asked.search && { kept }), table: reportPage.filed(page, drawn), name: page.name() });
  }
  return shown;
}

/* The sales reports' files. */
async function salesReports() {
  const product = (name, units, revenue, cost, profit, margin, share) => ({ item_name: name, brand: units > 1 ? "Galaxy" : null, category: "Phones", units, revenue, cost, profit, margin_pct: margin, pct_of_total: share });
  const customer = (name, invoices, ...rest) => { const { item_name: _, brand, category, ...figures } = product("", ...rest); return { customer_name: name, invoices, ...figures }; };
  const products = [product("GALAXY A16, BLUE", 1230, 1389900.5, 1230000.25, 159900.25, 11.5, 99.67), product('CASE 6"', 1, 4600, 5000, -400, -8.7, 0.33), product("FREE GIFT", 1, 0, 0, 0, null, null)];
  const customers = [customer("GALAXY POINT", 10, 1230, 1389900.5, 1230000.25, 159900.25, 11.5, 99.67), customer("Cash Sale", 1, 1, 4600, 5000, -400, -8.7, 0.33)];
  const sale = (more = {}) => ({ item_name: "SCREEN GLASS", sale_date: "2026-12-19", sale_price: 159, profit_loss: 9.5, vendor_name: "PAK, TELECOM", customer_name: "BRIGHT MOBILES", serial_number: "SN100094", purchase_price: 149.5,
    serial_comment: null, profit_loss_percent: 6.35, ...more });
  const lines = [sale({ quantity: 1005, invoice_id: 1, serial_note: null, serial_number: null }), sale({ quantity: 1, invoice_id: 2, serial_note: "SN100010", sale_price: 140, profit_loss: -9.5, profit_loss_percent: -6.35, vendor_name: null })];
  const sum = { net_sales: 4202584.25, margin_pct: 10.42, total_cost: 3764730, units_sold: 1396, avg_invoice: 43325.61, gross_profit: 437854.25, invoice_count: 97, returns_count: 3, returns_value: 51120 };
  const days = { from: "2026-12-01", to: TODAY };
  const made = [
    { report: "summary", answer: sum }, { report: "summary", answer: { ...sum, net_sales: 0, total_cost: 12.5, gross_profit: -12.5, margin_pct: null }, lines: true },
    { report: "product_profitability", answer: { rows: products } }, { report: "customer_profitability", answer: { rows: customers } }, { report: "sales_by_product", answer: { rows: products } },
    { report: "sales_by_customer", answer: { rows: customers } }, { report: "sale_wise", answer: { rows: [sale(), sale({ sale_price: 140, profit_loss: -9.5, profit_loss_percent: -6.35, vendor_name: null })] } },
    { report: "sale_wise", answer: { rows: lines }, lines: true }, { report: "trend", answer: { rows: [{ units: 35, period: "2026-12-01", profit: 43982, revenue: 382452, invoices: 9 }, { units: 1, period: "2026-12-08", profit: -10.5, revenue: 90, invoices: 1 }] } },
    { report: "invoice_register", answer: { rows: [{ items: 1, units: 2, invoice_date: "2026-12-21", total_amount: 5400, customer_name: "BRIGHT MOBILES", sales_invoice_id: 98 }, { items: 2, units: 1500, invoice_date: "2026-12-20", total_amount: 2500.25, customer_name: 'THE "BEST"', sales_invoice_id: 97 }] } },
  ];
  const shown = [];
  for (const one of made) {
    const drawn = [], page = await reportPage.sales({ ...one, ...days }, { JsPDF: reportPage.sheet(drawn) });
    page.run("exportPDF(); exportCSV()");
    const { head, body, foot, columnStyles } = drawn.find(([call]) => call === "autoTable")[1], [title, sub] = drawn.filter(([call]) => call === "text").map(([, text]) => text);
    shown.push({ ...one, ...days, file: { title, sub, ...days, head: head[0], figures: Object.keys(columnStyles).map(Number), rows: body, ...(foot.length && { foot: foot[0] }) }, csv: page.files.at(-1), name: page.name() });
  }
  return shown;
}

/* The two monthly reports' PDFs. */
function monthlyReports() {
  const position = { as_of_date: TODAY, assets: [{ name: "Accounts Receivable", amount: 3927934 }, { name: "Cash", amount: -670.5 }, { name: "Inventory", amount: 773770 }], total_assets: 4701033.5,
    liabilities: [{ name: "Accounts Payable", amount: 4128500 }], total_liabilities: 4128500, net_position: 572533.5 };
  const income = { from_date: "2026-12-01", to_date: TODAY, sales_gross: 4253704, sales_returns: 51120, total_sales: 4202584, purchases_gross: 4539270, purchase_returns: 770, total_purchases: 4538500,
    expenses: [{ category: "ELECTRICITY & GAS", amount: 9500 }, { category: "TRANSPORT", amount: 9237.5 }], total_expenses: 18737.5, profit_loss: -354653.5 };
  const bySold = { from_date: "2026-12-01", to_date: TODAY, cost_basis: "sold", sales_gross: 5338761, sales_returns: 30000, total_sales: 5308761, cogs_gross: 4777621, cogs_returns: 22500, total_cogs: 4755121, gross_profit: 553640,
    expenses: [], total_expenses: 0, profit_loss: 553640 };
  return [{ report: "position", answer: position }, { report: "position", answer: { ...position, assets: [], total_assets: 0, net_position: -4128500 } }, { report: "income", answer: income },
    { report: "income", answer: { ...income, profit_loss: 0 } }, { report: "income", answer: bySold, lines: true }].map((one) => {
    const drawn = [], page = reportPage.monthly(one, { JsPDF: reportPage.sheet(drawn) }), tables = drawn.filter(([call]) => call === "autoTable").map(([, table]) => table);
    const [title, about] = drawn.filter(([call]) => call === "text").map(([, text]) => text);
    return { ...one, file: { title, about, tables: tables.map(({ head, body, headStyles }) => ({ ...(head && { head: head[0] }), rows: body, ...(headStyles && { colour: headStyles.fillColor }) })) }, name: drawn.at(-1)[1], empty: page.files.length };
  });
}

/* The files of the owner's entries and of the closed months. */
async function logs() {
  const entry = (id, day, direction, amount, description = "") => ({ txn_id: id, txn_date: day, direction, amount, account: "Owner's Capital", description });
  const month = (year, month, sales, cogs, expenses, closed_at) => ({ year, month, sales, cogs, expenses, profit: sales - cogs - expenses, closed_at });
  const made = [
    { kind: "equity", answer: { transactions: [entry(9, "2026-12-20", "withdrawal", 1500.5, "=monthly \"drawing\", home"), { ...entry(4, "2026-01-03", "injection", 250000), account: "Retained Earnings" },
      entry(3, "2025-12-31", "injection", 0.05, "\u0645\u0627\u0644\u06a9")], total_injections: 250000.05, total_withdrawals: 1500.5, net_contributed: 248499.55 } },
    { kind: "equity", answer: { transactions: [entry(1, "2026-12-20", "withdrawal", 20)], total_injections: 0, total_withdrawals: 20, net_contributed: -20 } },
    { kind: "months", answer: { open: [{ year: 2026, month: 12, profit: 5 }], closed: [month(2026, 11, 1250000, 1000000.5, 9500, "2026-12-01T09:05:11.123456"), month(2026, 2, 100, 400, 0, "2026-03-05T23:59:59")],
      total_closed_profit: 240199.5, retained_earnings_balance: -300 } },
  ];
  const found = [];
  for (const one of made) {
    const drawn = [], { csv, name } = await reportPage.log({ ...one, today: TODAY }, { JsPDF: reportPage.sheet(drawn) });
    const [rows, sums] = drawn.filter(([call]) => call === "autoTable").map(([, table]) => table), { columnStyles = {} } = rows;
    found.push({ ...one, today: TODAY, name, csv, pdf: { title: drawn.find(([call]) => call === "text")[1], head: rows.head[0], figures: Object.keys(columnStyles).map(Number), rows: rows.body, sums: sums.body } });
  }
  return found;
}

/* The Daily Closing: what its page says of a day, but the hour of a closing, which the app writes its own way. */
function closings() {
  const { parts, moved, standing, gap } = require(path.join(ROOT, "static", "js", "daily_closing.js"));
  const entry = (change, kind, number, party, before, now, what = null) => ({ change, kind, number, what, party, before, now, url: number && kind !== "expense" ? "/open/" : null });
  const open = { date: TODAY, today: TODAY, state: "open", may_close: true,
    cash: { opening: "95000.00", in: ["sales", "customers", "vendors", "expenses", "banks", "owner", "purchase_returns", "opening", "unheard"].map((kind, n) => ({ kind, amount: `${n + 1}000.50` })),
      out: ["vendors", "customers", "expenses", "purchases", "banks", "owner", "sale_returns", "opening", "unheard"].map((kind, n) => ({ kind, amount: `${n + 1}00.00` })),
      total_in: "45004.50", total_out: "4500.00", expected: "135504.50" },
    sales: { invoices: 7, cash: "219500.00", into_bank: "20000.00", credit: "87000.00", returns: "1500.00", net: "305000.00" },
    profit: { cost: "260500.00", gross: "44500.00", expenses: "45250.00", profit: "-750.00" },
    balances: { banks: "1056500.00", customers: "4664261.00", vendors: "5858900.00", stock: "1530779.07" }, closing: null, changes: [], moved: [], earlier_counts: [] };
  const closing = (counted, difference_now, more = {}) => ({ by: "sara", at: `${TODAY}T21:20:33.5+05:00`, note: "", counted, expected: "135504.50", difference: "-504.50", difference_now, ...more });
  const { profit, ...few } = open;
  const late = [entry("added", "payment", 31, "TEA HOUSE", null, "3500.00"), entry("changed", "sale", 12, "AHMED MOBILES", "100.00", "90.50"),
    entry("deleted", "contra", 4, null, "71500.00", null), entry("added", "expense", null, "", null, "5.00", "Rent put right"), entry("added", "opening_cash", null, null, null, "1.00")];
  return [open, { ...few, sales: { ...open.sales, into_bank: "0.00" }, balances: { banks: "-20.00" } }, { ...few, balances: {} },
    { ...open, state: "closed", closing: closing("135000.00", "-504.50", { note: "One note was torn" }) }, { ...open, state: "closed", closing: closing("135504.50", "0.00", { difference: "0.00" }) },
    { ...open, state: "changed", closing: closing("136000.00", "495.50", { by: null }), changes: late,
      moved: ["opening", "expected", "sales", "cost", "expenses", "profit"].map((figure, n) => ({ figure, before: `${n}00.00`, now: `-${n}50.25` })) },
    { ...open, state: "changed", closing: closing("135000.00", "-504.50"), changes: late.slice(1, 2) },
    { ...open, state: "earlier", closing: closing("135000.00", "-504.50"), moved: [{ figure: "opening", before: "94000.00", now: "95000.00" }] },
  ].map((answer) => {
    const { title, text, tone } = standing(answer);
    return { answer, standing: { title: answer.state === "closed" ? "" : title, text: answer.state === "closed" ? "" : text.replace(/ ?Closed( by \w+)? \u00b7 .*$/, ""), tone },
      parts: parts(answer).map((part) => ({ key: part.key, title: part.title,
        lines: part.lines.filter((line) => !line.filed).map((line) => [line.name, line.cents, !!line.under, !!line.sum, line.tone || ""]) })),
      moved: moved(answer), gap: answer.closing && gap(cents(answer.closing.difference_now)) };
  });
}

/* What the Team Activity page says, the squares it draws and its files. */
async function activity() {
  const event = (time, action, kind, record_id, label, more = {}) => ({ time, action, kind, record_id, label, source: "live", href: "", ...more });
  const work = [
    event("09:03", "create", "sale", 12, "Sale #12", { href: "/sale/sales/?open=12" }), event("09:10", "update", "sale_return", 4, "Sale return #4"),
    event("09:12", "create", "purchase_return", 2, "Purchase return #2"), event("10:00", "convert", "draft", 5, "Draft #5 to Sale #13"),
    event("10:30", "release", "draft", 6, "Draft #6"), event("10:31", "cancel", "draft", 7, "Draft #7"), event("11:00", "delete", "contra", 3, "Contra #3"),
    event("11:05", "delete", "draft_return", 8, "Confirmed draft return #8"), event("11:30", "run", "report", null, "Trial Balance"),
    event("11:31", "export", "report", null, "PDF \u00b7 Trial Balance", { source: "browser" }), event("12:00", "create", "month_close", null, "Month Close \u00b7 2026-11"),
    event("12:10", "update", "opening_cash", null, "Opening Cash"), event("13:00", "create", "payment", 40, "Payment #40", { source: "backfill" }),
    event("21:14", "create", "receipt", 41, "Receipt #41"),
  ];
  const sessions = [event("08:59", "sign_in", "session", null, "Signed in", { ip: "10.0.0.7" }), event("09:03", "sign_in_failed", "session", null, "Failed sign-in", { ip: "" }),
    event("21:20", "sign_out", "session", null, "Signed out", { ip: "10.0.0.7" })];
  const days = [
    { day: "2026-01-02", work: 1, level: 1, approximate: 1, sign_ins: 0, failed_sign_ins: 0, what: { payment: 1 } },
    { day: "2026-12-20", work: 14, level: 3, approximate: 1, sign_ins: 1, failed_sign_ins: 1, what: { draft: 3, sale: 1, contra: 1, run: 1, export: 1, receipt: 3, shelf: 4 } },
    { day: "2026-12-21", work: 0, level: 0, approximate: 0, sign_ins: 1, failed_sign_ins: 0, what: {} },
  ];
  const user = { id: 5, username: "sara k.", active: true }, today = "2026-12-22";
  const person = (id, username, active, last7, last30, days30, last_work, last_sign_in, idle) => ({ id, username, active, last7, last30, days30, last_work, last_sign_in, weeks: Array.from({ length: 12 }, (_, n) => n * last7), idle });
  const seen = (type, at, username, kind, record_id, label, more = {}) => ({ type, at, username, kind, record_id, label, dated: null, attempts: null, ip: "", href: "", ...more });
  const answers = {
    year: { user, year: null, start: "2025-12-23", end: today, today, days, mix: [{ what: "sale", n: 9 }, { what: "run", n: 1 }], hours: [[0, 9, 4], [6, 21, 1]],
      summary: { actions: 15, active_days: 2, per_active_day: 7.5, current_streak: 0, longest_streak: 1, approximate: 2, last_work: "2026-12-20T21:14", last_sign_in: "2026-12-21T09:00" } },
    day: { user, day: "2026-12-20", work, sessions, truncated: false, first: "09:03", last: "21:14", approximate: true },
    team: { today, idle_days: 7, weeks: [], users: [person(5, "sara k.", true, 12, 58, 14, "2026-12-22T21:14", "2026-12-21T09:00", false),
      person(6, "=nadia", true, 0, 0, 0, null, null, true), person(7, "omar", false, 0, 1, 1, "2026-09-01T07:05", null, false)] },
    watch: { days: 30, from: "2026-11-23", today, rules: {}, items: [
      seen("delete", "2026-12-22T11:00", "sara k.", "contra", 3, "Contra #3", { ip: "10.0.0.7" }), seen("old_edit", "2026-12-21T12:00", "omar", "purchase", 9, "Purchase #9", { dated: "2026-08-14" }),
      seen("late", "2026-12-01T08:15", "sara k.", "opening_stock", 2, "Opening Stock #2"), seen("failed_sign_in", "2026-11-30T23:59", "omar", "session", null, "Failed sign-in", { attempts: 3, ip: "10.0.0.9" })] },
  };
  const carried = { company: "Sample Mobile Traders", company_id: 2, timezone: "Asia/Karachi", users: [user], years: [2026, 2025], today, user: 5, thresholds: [1, 5, 11, 26] };
  const { api, files } = await reportPage.activity({ carried, answers });
  const spans = [["2025-12-23", today], ["2026-01-01", "2026-12-31"], ["2024-01-01", "2024-12-31"], ["2026-12-20", "2026-12-20"]];
  const kinds = [...fs.readFileSync(path.join(ROOT, "static", "js", "team_activity.js"), "utf8").match(/const NOUNS = \{([\s\S]*?)\n  \};/)[1].matchAll(/(\w+): \[/g)].map(([, kind]) => kind);
  return own({
    carried, answers, files, kinds: kinds.map((kind) => [kind, api.counted(1, kind), api.counted(2, kind)]),
    events: [...work, ...sessions].map(api.eventText), watched: answers.watch.items.map(api.watchText), happened: answers.watch.items.map((item) => api.WATCH_TYPES[item.type]),
    tooltips: days.map((day) => api.tooltip(day.day, day)),
    moments: [null, "2026-12-22T21:14", "2026-12-21T09:03", "2026-12-20T00:00", "2025-01-05T07:00"].map((local) => [local, api.whenText(local, today), api.whenText(local)]),
    spans: spans.map(([start, end]) => { const weeks = api.weeks(start, end); return { start, end, weeks: weeks.map((week) => week.cells), months: api.monthMarks(weeks).map((mark) => [mark.column, mark.label]) }; }),
    shades: [[0, 0], [0, 9], [1, 100], [25, 100], [26, 100], [50, 100], [75, 100], [76, 100], [100, 100], [1, 1]].map(([n, most]) => [n, most, api.relativeLevel(n, most)]),
  });
}

/* The files of the Sales Invoices and Purchase Bills, for companies that do and do not allocate. */
function invoices() {
  const python = fs.readFileSync(path.join(ROOT, "invoice_allocations", "views.py"), "utf8").match(/^DOCUMENT_STATUSES = \{([\s\S]*?)\}/m)[1];
  const statuses = { ...Object.fromEntries([...python.matchAll(/"(\w+)": \w+\("([^"]*)"\)/g)].map(([, key, text]) => [key, text])), cash: "Paid", open: "Not settled" };
  const row = (id, party, more = {}) => ({ id, date: "2026-12-05", party, items: 2, pieces: 1200, total: "125000.50", returned: "0.00", net: "125000.50", ...more });
  const totals = { pieces: 1203, total: "126000.50", returned: "100.00", net: "125900.50" };
  const settled = [row(12, "AL NOOR, SONS", { paid: "100000.00", due: "25000.50", status: "partial", expenses: "0.00", final_cost: "9000.00" }),
    row(11, "=THE \"BEST\"", { pieces: 3, total: "1000.00", returned: "100.00", net: "900.00", paid: null, due: null, status: "unverified", expenses: null, final_cost: null }),
    row(10, "CASH", { paid: "125000.50", due: "0.00", status: "cash", expenses: "1.00", final_cost: "2.00" })];
  const made = [
    { kind: "sale", from: "2026-12-01", to: "2026-12-22", query: "noor", answer: { settled: true, linked: false, count: 3, rows: settled, totals: { ...totals, paid: "225000.50", due: "25000.50" } } },
    { kind: "purchase", from: "", to: "", query: "", answer: { settled: true, linked: true, count: 2503, rows: settled, totals: { ...totals, paid: "1.00", due: "2.00", expenses: "3.00", final_cost: "4.00" } } },
    { kind: "purchase", from: "2026-12-22", to: "2026-12-22", query: "", answer: { settled: false, linked: false, count: 1, rows: [row(7, "PRIME")], totals } },
  ];
  return made.map((one) => {
    const { given, csv, name } = reportPage.invoices({ ...one, statuses, today: "2026-12-22", company: "Sample Mobile Traders" }), { columnStyles, ...options } = given;
    return { ...one, csv, name, pdf: { ...options, figures: Object.keys(columnStyles).filter((n) => columnStyles[n].halign === "right").map(Number) } };
  });
}

/* What the Linked Expenses report writes into its cells and files, for both kinds of company. */
function links() {
  const page = require(path.join(ROOT, "static", "js", "landed_cost_reports.js"));
  const python = fs.readFileSync(path.join(ROOT, "landed_cost", "reports.py"), "utf8");
  const words = (name) => Object.fromEntries([...python.match(new RegExp(`^${name} = \\{([\\s\\S]*?)^\\}`, "m"))[1]
    .matchAll(/"(\w+)": gettext_noop\(\s*"([^"]*)"\)/g)].map(([, key, text]) => [key, text]));
  const labels = { ...words("REPORT_LABELS"), ...words("AUTO_LABELS"), ...words("LIST_LABELS"), ...words("AUTO_LIST_LABELS") };
  const target = (number, amount, more = {}) => ({ target: "bill", bill_id: number, bill_url: "/purchase/", opening: false, serial: null, amount, ...more });
  const serial = (number, amount) => target(4, amount, { target: "serial", serial: number });
  const row = (id, more = {}) => ({ id, kind: "payment", shown: [target(7, "1500.00")], amount: "1500.00", source: "manual", status: "attached", in_hand: "1000.00",
    on_sold: "500.00", targets: 1, attached: "1500.00", eligible: true, paid_from: "CASH", posted_on: "2026-12-20", remaining: "0.00", on_returned: "0.00",
    reference_no: `PMT-${id}`, expense_party: "TRANSPORT", bills: [{ bill_id: 7, vendor: "PRIME WHOLESALE" }], ...more });
  const rows = [row(1), row(2, { kind: "contra", reference_no: null, paid_from: "HBL BANK", status: "partial", remaining: "250.50", attached: "1249.50", eligible: false }),
    row(3, { kind: "charge", source: "bill", paid_from: null, shown: [target(9, "1234.50", { opening: true })], bills: [] }),
    row(4, { status: "unattached", shown: [], targets: 0, attached: "0.00", remaining: "1500.00", in_hand: "0.00", on_sold: "0.00", source: null, bills: [] }),
    row(5, { targets: 5, shown: [serial("SN-1", "500.00"), serial("SN-2", "500.00"), target(7, "100000.00")], in_hand: "0.00", on_returned: "1500.00" })];
  const totals = { vouchers: 5, amount: "7500.00", attached: "5749.50", remaining: "1750.50", in_hand: "3000.00", on_sold: "1500.00", on_returned: "1500.00" };
  // A bill number's direction marks stay on the screen.
  const file = (cells) => cells.map((text) => String(text).replace(/[\u2066-\u2069]/g, ""));
  const seven = ["date", "voucher", "expense", "amount", "attached_to", "where_now", "status"];
  const table = (heads, cells, foot) => ({ head: heads.map((key) => labels[key]), rows: rows.map((one) => file(cells(labels, one))), csvRows: rows.map((one) => file(cells(labels, one, true))),
    foot: file(foot(labels, totals)), footCsv: file(foot(labels, totals, true)) });
  return { rows, totals, serial: table(page.REPORT_COLUMNS, page.reportCells, page.reportTotals), quantity: table(seven, page.autoCells, page.autoTotals) };
}

cases().then((made) => {
  const text = JSON.stringify(made, null, 1) + "\n";
  if (!process.argv.includes("--check")) {
    fs.writeFileSync(OUT, text);
    console.log(`${path.relative(ROOT, OUT)}: ${made.books.length} books, ${made.numbers.PKR.length} amounts`);
  } else if (fs.readFileSync(OUT, "utf8") !== text) {
    console.error("The website works its figures or its lines by quantity out differently now. Run node mobile_app/tool/website_cases.js, "
      + "then the app's own tests (scripts/run_mobile_tests.sh), and bring lib/board.dart, lib/amounts.dart, lib/sale.dart, lib/returns.dart and the reports (lib/*reports.dart, "
      + "lib/linked_list.dart, lib/invoices.dart) in line.");
    process.exit(1);
  }
}).catch((error) => { console.error(error); process.exit(1); });
