#!/usr/bin/env node
/* The report screens: the two ledger scripts run together as on their page, so the dates of the Cash
   Ledger's PDF and CSV stay dates; a slow sales report never takes the place of a newer one; and a Detailed Ledger starts with the balance brought forward, on the
   screen and in its PDF and CSV, also when the period has no entry. The Dashboard's list of stock is
   checked in test_dashboard_pages.js. */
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
  console.log("Report screens: all checks passed.");
}

main().catch((error) => { console.error(error); process.exit(1); });
