#!/usr/bin/env node
/* What the website's Dashboard makes of the server's answers, and what its sale screens say about a
   line by quantity, kept in test/website_cases.json.
   It runs static/js/home_dashboard.js itself over made-up answers; test/board_test.dart gives the
   app the same answers and asks for the same figures, orders, words and PDF tables. The accounts
   reports and the Linked Expenses are kept the same way, for test/reports_test.dart.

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
  ];
  const shown = [];
  for (const one of made) shown.push({ ...one, today, table: (await reportPage.accounts({ ...one, today })).table });
  return shown;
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
      + "then the app's own tests (scripts/run_mobile_tests.sh), and bring lib/board.dart, lib/amounts.dart, lib/sale.dart, lib/returns.dart, lib/reports.dart and lib/linked_list.dart in line.");
    process.exit(1);
  }
}).catch((error) => { console.error(error); process.exit(1); });
