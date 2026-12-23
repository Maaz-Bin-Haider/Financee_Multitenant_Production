#!/usr/bin/env node
/* The report screens: the two ledger scripts run together as on their page, so the dates of the Cash
   Ledger's PDF and CSV stay dates; a slow sales report never takes the place of a newer one; a Detailed Ledger starts with the balance brought forward, on the
   screen and in its PDF and CSV, also when the period has no entry; the dashboard's View Items
   shows the units, or a dash for who may not see stock, and finds the items without a category; the
   sales reports open also for a company without PDF or CSV; the open stock report is the one that is
   marked; the Expenses report asks for the period that is chosen; and on a phone a wide report scrolls in its own box, not the whole page. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const script = (name) => fs.readFileSync(path.join(__dirname, "..", "static", "js", name), "utf8").replace(/\r\n/g, "\n");
const text = (html) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

/* A page of boxes by id: what a script reads from one or writes into one stays there. */
function page(words = {}) {
  const boxes = {};
  const box = (id) => boxes[id] ??= {
    id, value: "", innerHTML: "", textContent: "", style: {}, dataset: {}, children: [], listeners: {},
    addEventListener(type, run) { this.listeners[type] = run; }, appendChild(child) { this.children.push(child); },
    classList: { add() {}, remove() {}, toggle() {} }, remove() {}, click() {},
  };
  const $ = (id) => {
    if (typeof id !== "string") return chain({});
    return chain(box(id.replace(/^#/, "")));
  };
  const chain = (element) => new Proxy({}, {
    get: (_, name) => name === "val" ? () => element.value
      : name === "html" ? (html) => { if (html !== undefined) element.innerHTML = html; return chain(element); }
      : name === "ready" ? () => {} : name === "hasClass" ? () => true : () => chain(element),
  });
  const files = [];
  const window = { gettext: (word) => words[word] ?? word, financeeDisplayLocale: () => "en-GB", financeeColumnLabel: (name) => name };
  const context = vm.createContext({
    window, $, gettext: window.gettext, console, Intl, Date,
    document: {
      getElementById: box, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, cookie: "",
      createElement: () => box(`made ${Object.keys(boxes).length}`), body: { appendChild() {}, removeChild() {} },
    },
    Swal: { close() {} }, Alerts: { loading() {}, warning: assert.fail, error: assert.fail },
    Blob: class { constructor(parts) { files.push(parts.join("")); } }, URL: { createObjectURL: () => "", revokeObjectURL() {} },
  });
  return { context, box, files, run: (code) => vm.runInContext(code, context) };
}

async function main() {
  // ── The dates of the Cash Ledger and the Party Ledger ────────────────────
  const reports = page({ "Opening Balance": "OB", "Opening Balance (brought forward)": "OB (bf)", "No transactions found for": "None for" });
  reports.run(script("accounts_reports.js"));
  reports.run(script("detailed_ledger2.js"));
  const answer = [{ entry_date: "2026-02-01", journal_id: null, description: "Opening Balance", party_name: "ALI", debit: 5, credit: 0, balance: 5 },
                  { entry_date: "2026-02-03", journal_id: 7, description: "Opening Balance", party_name: "ALI", debit: 1, credit: 0, balance: 6 }];
  reports.context.fetch = async () => ({ ok: true, json: async () => answer });
  Object.assign(reports.box("cash_from_date"), { value: "2026-02-01" });
  Object.assign(reports.box("cash_to_date"), { value: "2026-12-31" });
  Object.assign(reports.box("from_date"), { value: "2026-03-01" });
  Object.assign(reports.box("to_date"), { value: "2026-03-31" });
  Object.assign(reports.box("search_name"), { value: "ALI" });
  const filters = () => JSON.parse(reports.run("JSON.stringify(_rMeta.filters)"));
  reports.run("renderReportTotals = () => {}; injectToolbar = () => {}; fetchCashLedger()");
  assert.deepStrictEqual(filters(), { From: "01 Feb 2026", To: "31 Dec 2026" }, "the Cash Ledger's PDF and CSV name the dates");
  reports.run("fetchLedgerReport()");
  assert.deepStrictEqual(filters(), { Party: "ALI", From: "01 Mar 2026", To: "31 Mar 2026" });
  await new Promise(setImmediate);
  const shown = reports.box("reportBody").innerHTML.split("</tr>").map(text);
  assert.match(shown[0], /^2026-02-01 OB ALI 5 0 5$/, "the balance brought forward is in the user's language");
  assert.match(shown[1], /^2026-02-03 7 Opening Balance ALI/, "an entry's own text is left as it was typed");

  // ── Expenses ─────────────────────────────────────────────────────────────
  const asked = [];
  let reply = { ok: true, json: async () => [{ name: "RENT <b>", balance: 1234.5 }] };
  reports.context.fetch = async (url, options) => { asked.push([url, JSON.parse(options.body)]); return reply; };
  reports.context.financeeToday = () => "2026-03-01";
  const settle = () => new Promise(setImmediate);
  const table = () => [reports.box("reportHeader"), reports.box("reportBody")].map((box) => text(box.innerHTML));
  const choose = async (period, dates = {}) => {
    reports.box("expense_period").value = period;
    Object.entries(dates).forEach(([id, value]) => { reports.box(id).value = value; });
    reports.run("changeExpensePeriod()"); await settle();
  };
  reports.box("expense_period").value = "current";
  reports.run("selectReport('expenses')"); await settle();
  assert.deepStrictEqual(asked.pop(), ["/accountsReports/expenses/", {}], "it opens on the current balances");
  assert.deepStrictEqual(table(), ["expense balance", "RENT &lt;b&gt; 1234.50"], "a name is shown as text");
  const form = reports.box("report-form-container").innerHTML;
  assert.deepStrictEqual([...form.matchAll(/id="(expense_\w+)" value="([^"]+)"/g)].map((m) => m.slice(1)),
    [["expense_from", "2026-03-01"], ["expense_to", "2026-03-01"], ["expense_day", "2026-02-28"]], "this month so far, and yesterday");
  reply = { ok: true, json: async () => [{ name: "RENT", spent: 10, closing_balance: 60 }] };
  await choose("range", { expense_from: "2026-02-01", expense_to: "2026-02-20" });
  assert.deepStrictEqual(asked.pop()[1], { from_date: "2026-02-01", to_date: "2026-02-20" });
  assert.deepStrictEqual(table(), ["expense spent closing_balance", "RENT 10.00 60.00"]);
  assert.deepStrictEqual(filters(), { "From Date": "01 Feb 2026", "To Date": "20 Feb 2026" }, "the PDF and CSV name the dates");
  await choose("day", { expense_day: "2026-02-05" });
  assert.deepStrictEqual(asked.pop()[1], { from_date: "2026-02-05", to_date: "2026-02-05" }, "one day is asked for as that day");
  assert.deepStrictEqual(filters(), { Date: "05 Feb 2026" });
  const told = [];
  Object.assign(reports.context.Alerts, { warning: (message) => told.push(message), error: (message) => told.push(message) });
  await choose("range", { expense_from: "2026-02-21" });
  await choose("range", { expense_from: "" });
  assert.deepStrictEqual([told.splice(0), asked.length], [["The From date is after the To date.", "Please fill all fields."], 0], "nothing is asked");
  reply = { ok: false, json: async () => ({ error: "Not that day." }) };
  await choose("day");
  assert.deepStrictEqual(told.splice(0), ["Not that day."], "a refusal is shown in the server's words");
  const late = [];
  reports.context.fetch = () => new Promise((resolve) => late.push((name) => resolve({ ok: true, json: async () => [{ name, balance: 1 }] })));
  reports.box("expense_period").value = "current";
  reports.run("fetchExpenses(); fetchExpenses()");
  late[1]("NEW"); await settle(); late[0]("OLD"); await settle();
  assert.match(table()[1], /^NEW /, "a slow answer never takes the place of a newer one");
  Object.assign(reports.context.Alerts, { warning: assert.fail, error: assert.fail });

  // ── A Detailed Ledger ────────────────────────────────────────────────────
  const opening = { entry_date: "2026-02-01", journal_id: null, description: "Opening Balance", party_name: "ALI", party_type: "Customer",
    debit: "200.00", credit: "0.00", running_balance: "200.00", invoice_details: null, created_by: null };
  const receipt = { ...opening, entry_date: "2026-02-10", journal_id: 9, description: "Receipt from ALI", debit: "0.00", credit: "60.00",
    running_balance: "140.00", invoice_details: { type: "Receipt", amount: 60 }, created_by: "owner" };
  const draw = (rows) => {
    reports.context.rows = JSON.parse(JSON.stringify(rows));
    reports.run('renderDetailedLedger2(rows, "ALI", "2026-02-01", "2026-02-28")');
    const html = reports.box("ledger2-container").innerHTML;
    const table = /<tbody>([\s\S]*?)<\/tbody>[\s\S]*?<tfoot>([\s\S]*?)<\/tfoot>/.exec(html);
    reports.files.length = 0;
    if (table) reports.run("downloadLedger2CSV()");
    return { html, body: table && text(table[1]), foot: table && text(table[2]), openings: (html.match(/opening-bal-row/g) || []).length,
      csv: (reports.files[0] || "").split("\n").slice(4) };
  };
  const carried = '"2026-02-01","","OB","OB (bf)","200.00","","200.00","Dr"';
  const entry = '"2026-02-10","9","Receipt","Receipt from ALI","","60.00","140.00","Cr"'.replace('"Cr"', '"Dr"');

  let ledger = draw([opening, receipt]);
  assert.strictEqual(ledger.openings, 1);
  assert.match(ledger.body, /^2026-02-01 — ⊙ Opening OB \(bf\) 200\.00 200\.00 Dr/, ledger.body);
  assert.ok(ledger.body.includes("Receipt from ALI"));
  assert.match(ledger.foot, /Totals 0\.00 60\.00 140\.00/, "the balance brought forward is in no total");
  assert.deepStrictEqual(ledger.csv, [carried, entry], "the CSV starts with it too");

  ledger = draw([opening]);
  assert.strictEqual(ledger.openings, 1, "a quiet period shows the balance");
  assert.match(ledger.body, /200\.00 Dr — None for ALI in this period\.$/, ledger.body);
  assert.match(ledger.foot, /Totals 0\.00 0\.00 200\.00/);
  assert.deepStrictEqual(ledger.csv, [carried]);

  ledger = draw([{ ...opening, debit: "0.00", credit: "40.00", running_balance: "-40.00" }]);
  assert.match(ledger.body, /40\.00 40\.00 Cr/);
  assert.deepStrictEqual(ledger.csv, ['"2026-02-01","","OB","OB (bf)","","40.00","40.00","Cr"']);

  ledger = draw([receipt]);
  assert.strictEqual(ledger.openings, 0, "nothing brought forward, no such row");
  assert.deepStrictEqual(ledger.csv, [entry]);
  assert.strictEqual(text(draw([]).html), "None for ALI in this period.");

  // Both PDFs start with the same row; the totals leave it out.
  const pdf = { tables: [], texts: [] };
  const sheet = { internal: { pageSize: { width: 800, height: 600 }, getNumberOfPages: () => 1 }, lastAutoTable: { finalY: 90 },
    autoTable: (table) => pdf.tables.push(table), splitTextToSize: (line) => [line], getTextWidth: () => 10,
    text: (line) => pdf.texts.push([].concat(line).join(" ")) };
  reports.context.window.jspdf = { jsPDF: function () { return new Proxy(sheet, { get: (doc, name) => doc[name] ?? (() => {}) }); } };
  draw([opening, receipt]);
  reports.run("downloadLedger2PDF(false)");
  assert.deepStrictEqual(JSON.parse(JSON.stringify(pdf.tables[0].body)), [["2026-02-01", "", "OB", "OB (bf)", "200.00", "", "200.00 Dr"],
    ["2026-02-10", "9", "Receipt", "Receipt from ALI", "", "60.00", "140.00 Dr"]]);
  assert.deepStrictEqual([...pdf.tables[0].foot[0]].slice(4), ["0.00", "60.00", "140.00 Dr"]);
  pdf.texts.length = 0;
  reports.run("downloadLedger2PDF(true)");
  assert.ok(pdf.texts.some((line) => line.includes("OB (bf)")) && pdf.texts.some((line) => line.includes("Receipt from ALI")), pdf.texts.join("|"));

  // ── A slow sales report and the one opened after it ──────────────────────
  const sales = page();
  sales.context.SR_BASE = "/sales-reports/";
  sales.run(script("sales_reports.js"));
  const answers = [];
  sales.context.fetch = (url) => new Promise((resolve, reject) => answers.push({ url, reject,
    give: (data, ok = true) => resolve({ ok, json: async () => data }) }));
  sales.context.drawn = [];
  sales.run(`destroyChart = () => {}; renderSummary = (d) => drawn.push(["summary", d.n]);
    renderTable = (cfg, d) => drawn.push(["table", d.n]); renderTrend = (cfg, d) => drawn.push(["trend", d.n]);
    showError = (message) => drawn.push(["error", message]);`);
  const wait = () => new Promise(setImmediate);
  const drawnNow = () => JSON.parse(JSON.stringify(sales.context.drawn.splice(0)));
  Object.assign(sales.box("sr-from"), { value: "2026-01-01" });
  Object.assign(sales.box("sr-to"), { value: "2026-12-31" });
  const [first, second] = JSON.parse(sales.run(`JSON.stringify([Object.keys(REPORTS).find((k) => REPORTS[k].kind === "summary"),
    Object.keys(REPORTS).find((k) => !["summary", "trend"].includes(REPORTS[k].kind))])`));
  sales.run(`selectReport("${first}")`);
  sales.run(`selectReport("${second}")`);
  answers[1].give({ n: 2 });
  await wait();
  answers[0].give({ n: 1 });
  await wait();
  assert.deepStrictEqual(drawnNow(), [["table", 2]], "the older answer came last and is not shown");
  for (const late of [(answer) => answer.give({ error: "too slow" }, false), (answer) => answer.reject(new Error("no connection"))]) {
    sales.run("generate()");
    sales.run("generate()");
    const [older, newer] = answers.slice(-2);
    newer.give({ n: 4 });
    await wait();
    late(older);
    await wait();
    assert.deepStrictEqual(drawnNow(), [["table", 4]], "nor is its failure");
  }
  sales.run("generate()");
  answers.at(-1).give({ error: "No." }, false);
  await wait();
  assert.deepStrictEqual(drawnNow(), [["error", "No."]], "the newest report's own failure is shown");
  sales.run("generate()");
  Object.assign(sales.box("sr-from"), { value: "" });
  sales.context.Alerts.warning = () => {};
  sales.run("generate()");
  answers.at(-1).give({ n: 6 });
  await wait();
  assert.deepStrictEqual(drawnNow(), [["table", 6]], "an unfinished date asks nothing, so the report that was asked is shown");

  // ── The sales reports of a company without the PDF or the CSV button ─────
  for (const gone of [[], ["sr-pdf"], ["sr-csv"], ["sr-pdf", "sr-csv"]]) {
    const start = page(), buttons = ["summary", "trend"].map((report) => ({ dataset: { report }, listeners: {},
      addEventListener(type, run) { this.listeners[type] = run; } }));
    let opened = "", begin;
    const box = start.context.document.getElementById;
    Object.assign(start.context.document, { getElementById: (id) => (gone.includes(id) ? null : box(id)),
      addEventListener: (type, run) => { if (type === "DOMContentLoaded") begin = run; },
      querySelector: (query) => (query === "#sr-report-buttons .report-btn" ? buttons[0] : null),
      querySelectorAll: (query) => (query === "#sr-report-buttons .report-btn" ? buttons : []) });
    start.context.window.FinanceeRecordLink = { report: (all, first) => first };
    start.context.open = (report) => { opened = report; };
    start.run(script("sales_reports.js"));
    start.run("setRange = () => {}; selectReport = open");
    begin();
    const without = gone.join(" and ") || "nothing";
    assert.strictEqual(opened, "summary", `the first report opens without ${without}`);
    buttons[1].listeners.click();
    assert.strictEqual(opened, "trend", `and another one can be chosen without ${without}`);
    for (const id of ["sr-pdf", "sr-csv"]) assert.strictEqual(typeof box(id).listeners.click, gone.includes(id) ? "undefined" : "function", id);
  }

  // ── The stock report that is open is the one marked in the list ──────────
  const stockPage = fs.readFileSync(path.join(__dirname, "..", "templates", "display_report_templates", "stock_reports_template.html"), "utf8");
  const listed = [...stockPage.matchAll(/<button class="report-btn[^>]*>/g)].map((button) => button[0]);
  assert.ok(listed.length >= 11);
  for (const button of listed) {
    const report = /data-report="([^"]+)"/.exec(button)[1];
    assert.ok(button.includes(`id="btn-${report}"`) && button.includes(`selectReport('${report}')`), `${report}: selectReport marks #btn-${report}`);
  }

  // ── A phone: the page is as wide as the screen, in both looks ────────────
  for (const name of ["base_styling.css", "base_new_look.css"]) {
    const css = fs.readFileSync(path.join(__dirname, "..", "static", "css", name), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    const phone = css.slice(css.lastIndexOf("@media (max-width: 768px)"));
    assert.match(phone, /\.main-content\s*\{[^}]*\bmin-width:\s*0;/, `${name}: a wide table scrolls in its own box on a phone`);
    assert.ok(!/\bmin-width/.test(/\n\.main-content\s*\{[^}]*\}/.exec(css)[0]), `${name}: on a computer the window's own bar still does it`);
  }

  // ── View Items on the dashboard ──────────────────────────────────────────
  const code = script("home_script.js");
  const part = code.slice(code.indexOf("let itemsAllData"), code.indexOf("// 17. PARTIES MODAL"));
  const home = page();
  home.context.list = [{ item_name: "A10", category: "PHONES", brand: null, sale_price: 900, units_in_stock: 7 },
    { item_name: "B20", category: null, brand: "X", sale_price: 250, units_in_stock: 0 }, { item_name: "C30", category: "PHONES", sale_price: 1 }];
  home.run(`const pick = document.getElementById, $$ = pick; let showModal = () => {}, skeletonRows = () => "", API = {}, emptyState = (t) => t,
    apiFetch = async () => list, fmt = (n) => Number(n).toFixed(2), fmtN = String, esc = String, financeeGettext = gettext;
    (($) => {${part.replace("async function", "globalThis.open = loadAndShowItems; async function")}})(pick)`);
  await home.run("open()");
  const rows = () => home.box("items-body").innerHTML.split("</tr>").map(text).filter(Boolean);
  assert.deepStrictEqual(rows(), ["A10 PHONES — 900.00 7", "B20 N/A X 250.00 0", "C30 PHONES — 1.00 —"]);
  const filter = (words, category) => {
    home.box("items-search").value = words;
    home.box("items-cat-filter").value = category;
    home.box("items-search").listeners.input();
    const typed = rows();
    home.box("items-cat-filter").listeners.change();
    assert.deepStrictEqual(rows(), typed);
    return typed.map((row) => row.split(" ")[0]);
  };
  assert.deepStrictEqual(filter("", "N/A"), ["B20"], "the items without a category can be picked");
  assert.deepStrictEqual(filter("", "PHONES"), ["A10", "C30"]);
  assert.deepStrictEqual(filter("phones", ""), ["A10", "C30"], "the box finds a category, as it says");
  assert.deepStrictEqual(filter("c30", "PHONES"), ["C30"]);
  console.log("Report screens: all checks passed.");
}

main().catch((error) => { console.error(error); process.exit(1); });
