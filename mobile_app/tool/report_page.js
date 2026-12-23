/* The website's report screens on a pretend page: its own scripts (static/js) show the answer they
   are given and make the PDF and the list for Excel out of their table. website_cases.js keeps what
   they show for the app's tests, and tests/test_phone_app.js holds the app's files equal to theirs. */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const script = (name) => fs.readFileSync(path.join(__dirname, "..", "..", "static", "js", name), "utf8").replace(/\r\n/g, "\n");
const read = (html) => html.replace(/<[^>]+>/g, "").replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&lt;/g, "<")
  .replace(/&gt;/g, ">").replace(/&amp;/g, "&");

/* A document that says what was written on it, and draws a page for its table. */
function sheet(calls, pages = 3) {
  return class {
    constructor(...how) {
      calls.push(["new", ...JSON.parse(JSON.stringify(how))]);
      const inside = { pageSize: { width: 595, height: 842, getWidth: () => 595, getHeight: () => 842 }, getNumberOfPages: () => pages };
      return new Proxy(this, { get: (own, name) => (Object.hasOwn(own, name) ? own[name] : name === "internal" ? inside : name === "splitTextToSize" ? (text) => [String(text)]
        : name === "getTextWidth" ? (text) => String(text).length * 4 : name === "lastAutoTable" ? { finalY: 300 } : (...given) => {
          calls.push([name, ...JSON.parse(JSON.stringify(given))]);
          if (name === "autoTable") given[0].didDrawPage?.({ pageNumber: 1, settings: { startY: 72 }, cursor: { y: 200 } });
        }) });
    }
  };
}

/* The rows of a piece of a table, as a page would give them out. */
function rowsOf(html) {
  return [...html.matchAll(/<tr([^>]*)>([\s\S]*?)<\/tr>/g)].map(([, own, inside]) => {
    const cells = [...inside.matchAll(/<(t[dh])([^>]*)>([\s\S]*?)<\/\1>/g)].map(([, , said, text]) => ({
      textContent: read(text), colSpan: Number(/colspan="(\d+)"/.exec(said)?.[1] || 1),
      dataset: Object.fromEntries([...said.matchAll(/data-([\w-]+)="([^"]*)"/g)]
        .map(([, name, value]) => [name.replace(/-(\w)/g, (_, letter) => letter.toUpperCase()), value])),
    }));
    return { cells, querySelectorAll: () => cells, detail: /data-detail-row/.test(own), empty: /data-zero-stock/.test(own) };
  });
}

/* `values` are the page's boxes; `answer` is the server's. */
function page(scripts, { today, values = {}, answer, words = (text) => text, JsPDF, more = {} }) {
  const boxes = {}, clicks = {}, files = [];
  const box = (id) => boxes[id] ??= { id, value: values[id] ?? "", innerHTML: "", dataset: {}, style: {}, click() {}, remove() {}, appendChild() {}, removeChild() {} };
  const chain = (element) => new Proxy(function () {}, { get: (_, name) => ({
    val: () => element.value, ready: () => {}, hasClass: () => true,
    html: (html) => { if (html === undefined) return element.innerHTML; element.innerHTML = html; return chain(element); },
    empty: () => { element.innerHTML = ""; return chain(element); },
    text: (text) => { element.innerHTML = String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); return chain(element); },
    on: (type, where, run) => { if (type === "click" && run) clicks[where] = run; return chain(element); },
  })[name] ?? (() => chain(element)) });
  let wanted = "";   // what the search box of the page holds
  const left = (row) => row.cells.some((cell) => cell.textContent.toLowerCase().includes(wanted)) || !wanted;
  const parts = { head: () => rowsOf(box("reportHeader").innerHTML), body: () => rowsOf(box("reportBody").innerHTML), foot: () => rowsOf(box("reportTotals").innerHTML) };
  const found = (selector) => (/thead th|#reportHeader th/.test(selector) ? parts.head().flatMap((row) => row.cells)
    : /#reportTotals tr > \*/.test(selector) ? parts.foot().flatMap((row) => row.cells) : /tfoot tr/.test(selector) ? parts.foot()
      : /#reportBody tr|tbody tr/.test(selector) ? parts.body().filter((row) => !(/detail-row/.test(selector) && row.detail) && !(/zero-stock/.test(selector) && row.empty)
        && (left(row) || !/filtered-out/.test(selector))) : []);
  const window = { gettext: words, financeeDisplayLocale: () => "en-GB", financeeColumnLabel: (name) => `[${name}]`, jspdf: { jsPDF: JsPDF } };
  const context = vm.createContext({
    window, gettext: words, console, Intl, Date, $: (what) => chain(typeof what === "string" ? box(what.replace(/^#/, "")) : {}),
    document: { getElementById: (id) => (id === "reportTable" ? { querySelectorAll: found } : box(id)), querySelector: () => null, querySelectorAll: found,
      createElement: () => (files.link = {}, box("link")), body: box("body"), cookie: "", addEventListener() {} },
    financeeToday: () => today, Swal: { close() {} },
    Alerts: { loading() {}, warning(text) { throw new Error(text); }, error(text) { throw new Error(text); } },
    Blob: class { constructor(made) { files.push(made.join("")); } }, URL: { createObjectURL: () => "", revokeObjectURL() {} },
    fetch: async () => ({ ok: true, json: async () => JSON.parse(JSON.stringify(answer)) }), ...more,
  });
  for (const name of scripts) vm.runInContext(script(name), context);
  return {
    context, files, box, run: (code) => vm.runInContext(code, context), settled: () => new Promise(setImmediate),
    press: (id) => { clicks[id].call({}); return files.at(-1); },
    name: () => box("link").download, search: (text) => { wanted = text.toLowerCase(); return parts.body().flatMap((row, n) => (left(row) ? [n] : [])); },
  };
}

/* Each accounts report, as the page asks for it. */
const ASKING = {
  cash: "fetchCashLedger()", ledger: "fetchLedgerReport()", trial: "fetchTrialBalance()", receivable: "fetchAccountsReceivable()",
  payable: "fetchAccountsPayable()", banks: "fetchBankAccounts()", expenses: "fetchExpenses()",
};
async function accounts({ report, party = "", from = "", to = "", today, answer, search = "" }, { words, JsPDF } = {}) {
  const shown = page(["accounts_reports.js"], { today, answer, words, JsPDF, values: {
    cash_from_date: from, cash_to_date: to, search_name: party, from_date: from, to_date: to,
    expense_period: !from ? "current" : from === to ? "day" : "range", expense_day: from, expense_from: from, expense_to: to } });
  shown.run(ASKING[report]);
  for (let turn = 0; turn < 4; turn++) await shown.settled();
  // The totals are those of the rows the search leaves, but for the ones the server sent.
  const left = shown.kept = shown.search(search);
  if (search) shown.run(`renderReportTotals(${JSON.stringify(report === "trial" ? answer.totals : undefined)})`);
  const kept = (cells) => cells.filter((cell) => cell.dataset.noExport !== "1").map((cell) => cell.textContent.trim());
  const meta = JSON.parse(shown.run("JSON.stringify(_rMeta)"));
  shown.table = {
    title: meta.title, about: meta.subtitle, filters: Object.entries(meta.filters),
    head: kept(rowsOf(shown.box("reportHeader").innerHTML)[0].cells),
    rows: rowsOf(shown.box("reportBody").innerHTML).filter((_, n) => left.includes(n)).map((row) => kept(row.cells)),
    foot: rowsOf(shown.box("reportTotals").innerHTML).map((row) => row.cells.map((cell) => ({ content: cell.textContent.trim(), colSpan: cell.colSpan }))),
  };
  return shown;
}

/* The page of one party's Detailed Ledger. */
async function ledger({ rows, party, from, to }, { words, JsPDF, parts = {} } = {}) {
  const shown = page(["detailed_ledger2.js"], { words, JsPDF, today: to, more: parts });
  shown.context.FinanceeRecordLink = shown.context.window.FinanceeRecordLink = { url: () => "" };
  shown.run(`renderDetailedLedger2(${JSON.stringify(rows)}, ${JSON.stringify(party)}, ${JSON.stringify(from)}, ${JSON.stringify(to)})`);
  return shown;
}

/* The files of the Sales Invoices and Purchase Bills: what their page gives FinanceePdf, and its list
   for Excel. */
function invoices({ kind, company, today, from, to, query, answer, statuses, JsPDF }) {
  const source = script("invoice_lists.js"), files = [];
  const piece = (name) => source.match(new RegExp(`^  (?:const ${name} = .*|function ${name}\\([\\s\\S]*?\\n  \\})$`, "m"))[0];
  let given;
  const root = { FinanceePdf: { save: (options) => { given = options; } }, jspdf: { jsPDF: JsPDF }, financeeToday: () => today,
    Blob: class { constructor(made) { files.push(made.join("")); } }, URL: { createObjectURL: () => "", revokeObjectURL() {} },
    document: { createElement: () => root.saved, body: { append() {} } }, saved: { click() {}, remove() {} } };
  const format = (text, values) => text.replace(/%\((\w+)\)s/g, (_, key) => String(values[key]));
  const shown = { ...answer, from, to, query }, count = (value) => Number(value).toLocaleString("en-US");
  const told = answer.count > answer.rows.length ? format("The newest %(shown)s of %(count)s are listed. The totals count all of them.",
    { shown: count(answer.rows.length), count: count(answer.count) }) : "";
  // A status and a party are drawn on the page only.
  new Function("root", "page", "shown", "sale", "words", "financeeFormat", "at", "name", "status", "document",
    `${["money", "count", "day", "columns", "title", "period", "savePdf", "saveCsv"].map(piece).join("\n")} savePdf(); saveCsv();`)(
    root, { kind, company, statuses }, shown, kind === "sale", (text) => text, format, () => ({ textContent: told }), String, String, root.document);
  return { given, csv: files[0], name: root.saved.download };
}

/* ── The stock, sales and monthly reports ─────────────────────────────
   Their scripts build parts of the page themselves, so these run on a small page of real elements. */
class Element {
  constructor(tag, id = "") {
    Object.assign(this, { tag, id, parts: [], dataset: {}, style: {}, className: "", value: "", hidden: false });
    this.classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
  }
  get textContent() { return this.parts.map((part) => (typeof part === "string" ? part : part.textContent)).join(""); }
  set textContent(text) { this.parts = [String(text)]; }
  set innerHTML(html) {
    this.parts = rowsOf(html).map((row) => Object.assign(new Element("tr"), { empty: row.empty, parts: row.cells.map((cell) =>
      Object.assign(new Element("td"), { parts: [cell.textContent], dataset: cell.dataset })) }));
  }
  get innerHTML() { return this.textContent; }
  under(...tags) { return this.parts.filter((part) => tags.includes(part.tag)); }
  get cells() { return this.under("td", "th"); }
  get rows() { return this.tag === "table" ? this.parts.flatMap((part) => part.rows) : this.under("tr"); }
  get tHead() { return this.under("thead")[0] ?? null; }
  get tBodies() { return this.under("tbody"); }
  add(tag) { const made = new Element(tag); this.parts.push(made); return made; }
  createTHead() { return this.tHead ?? this.add("thead"); }
  createTBody() { return this.add("tbody"); }
  createTFoot() { return this.under("tfoot")[0] ?? this.add("tfoot"); }
  deleteTFoot() { this.parts = this.parts.filter((part) => part.tag !== "tfoot"); }
  insertRow() { return this.add("tr"); }
  insertCell() { return this.add("td"); }
  appendChild(part) { this.parts.push(part); return part; }
  replaceChildren(...parts) { this.parts = parts; }
  insertBefore(part, next) { this.parts.splice(next ? this.parts.indexOf(next) : this.parts.length, 0, part); return part; }
  insertAdjacentElement() {}
  addEventListener() {}
  setAttribute() {}
  removeChild() {}
  remove() {}
  click() {}
  querySelectorAll(wanted) {
    return wanted === "td" ? this.cells : wanted === "thead th" ? this.tHead.rows.flatMap((row) => row.cells)
      : this.tBodies.flatMap((body) => body.rows).filter((row) => !(row.hidden && /filtered-out/.test(wanted)));
  }
}

/* The words a page's tag hands to its script, as the Python file has them. */
function labelsOf(file, name) {
  const source = fs.readFileSync(path.join(__dirname, "..", "..", file), "utf8"), block = source.match(new RegExp(`^${name} = \\{\\n([\\s\\S]*?)^\\}`, "m"))[1];
  return Object.fromEntries([...block.matchAll(/"(\w+)": gettext_noop\(\s*((?:"[^"]*"\s*)+)\)/g)].map(([, key, text]) => [key, text.replace(/"\s*"/g, "").trim().slice(1, -1)]));
}

/* `carried` is what the page holds for its scripts, by its id; `answers` are the server's, by address. */
function living(scripts, { today, carried = {}, answers = {}, values = {}, JsPDF }) {
  const boxes = {}, clicks = {}, files = [], links = [];
  const sheet = new Element("table", "reportTable");
  sheet.parts = [["thead", "reportHeader"], ["tbody", "reportBody"]].map(([tag, id]) => (boxes[id] = new Element(tag, id)));
  boxes.reportTable = sheet;
  for (const [id, data] of Object.entries(carried)) boxes[id] = Object.assign(new Element("script", id), { parts: [JSON.stringify(data)] });
  const missing = new Set(["landed-cost-reports-data", "stock-location-reports-data", "auto-serials-reports-data", "landedCostBreakdown", "landedCostSummary",
    "landedCostReportNote", "stockLocationHistory", "stockLocationSummary", "stockLocationReportNote"].filter((id) => !carried[id]));
  const box = (id) => (missing.has(id) ? null : boxes[id] ??= Object.assign(new Element("div", id), { value: values[id] ?? "" }));
  const all = (wanted) => (/reportTable thead th/.test(wanted) ? sheet.tHead.rows.flatMap((row) => row.cells)
    : /reportTable tfoot tr$/.test(wanted) ? sheet.under("tfoot").flatMap((foot) => foot.rows)
      : /^#reportBody tr/.test(wanted) ? boxes.reportBody.rows.filter((row) => !(/zero-stock/.test(wanted) && row.empty) && !(row.hidden && /filtered-out/.test(wanted))) : []);
  const chain = (element) => new Proxy(function () {}, { get: (_, name) => ({
    val: () => element.value, ready: () => {},
    html: (html) => { element.innerHTML = html; return chain(element); }, empty: () => { element.parts = []; return chain(element); },
    on: (type, where, run) => { if (type === "click" && run) clicks[where] = run; return chain(element); },
  })[name] ?? (() => chain(element)) });
  const context = vm.createContext({
    console, Intl, Date, URLSearchParams, gettext: (text) => text, jspdf: { jsPDF: JsPDF },
    $: (what) => chain(typeof what === "string" ? (/^#\w+$/.test(what) && box(what.slice(1))) || new Element("div") : {}), Node: Element, Swal: { close() {} },
    document: { getElementById: box, querySelector: (wanted) => (wanted === ".table-container" ? box("frame") : /filtered-out/.test(wanted) ? boxes.reportBody.rows.find((row) => row.hidden) ?? null : null), querySelectorAll: all, addEventListener() {},
      createElement: (tag) => { const made = new Element(tag); if (tag === "a") links.push(made); return made; }, createTextNode: String,
      createDocumentFragment: () => new Element("part"), body: new Element("body"), cookie: "", documentElement: {} },
    Alerts: { loading() {}, close() {}, notify(text) { throw new Error(text); }, warning(text) { throw new Error(text); }, error(text) { throw new Error(text); } },
    Blob: class { constructor(made) { files.push(made.join("")); } }, URL: { createObjectURL: () => "", revokeObjectURL() {} }, addEventListener() {},
    fetch: async (url) => {
      const answer = answers[url.split("?")[0]];
      return { ok: answer !== undefined, json: async () => JSON.parse(JSON.stringify(answer ?? {})) };
    },
  });
  context.window = context;
  for (const name of scripts) vm.runInContext(script(name), context);
  Object.assign(context, { financeeToday: () => today, financeeDisplayLocale: () => "en-GB" });
  return { context, files, sheet, run: (code) => vm.runInContext(code, context), press: (id) => clicks[id].call({}), name: () => links.at(-1).download,
    // The rows the page's search box leaves, by their places.
    search: (text) => boxes.reportBody.rows.flatMap((row, n) => ((row.hidden = !row.textContent.toLowerCase().includes(text.toLowerCase())) ? [] : [n])) };
}

/* The cells of a line for Excel. */
const cellsOf = (line) => [...line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)].map(([, quoted, plain]) => (quoted === undefined ? plain : quoted.replace(/""/g, '"')));

/* What the page's PDF and list for Excel hold, as the app sends a table (web/report_table.js). */
function filed(shown, drawn) {
  shown.press("#download_pdf");
  shown.press("#download_csv");
  const meta = JSON.parse(shown.run("JSON.stringify(_rMeta)")), [name] = shown.files.slice(-1);
  const [main, ...after] = drawn.filter(([call]) => call === "autoTable").map(([, table]) => table);
  const lines = name.split("\n"), head = lines.indexOf("") + 1, rest = lines.slice(head + 1), end = rest.indexOf("") < 0 ? rest.length : rest.indexOf("");
  const foot = main.foot ?? [], cells = rest.slice(0, end).map(cellsOf), rows = cells.slice(0, cells.length - foot.length);
  const tables = after.map((table) => ({ gap: table.startY - 300, head: table.head[0], rows: table.body,
    ...(table.columnStyles?.[2] && { right: [2] }), ...(table.columnStyles?.[0] && { wide: { 0: table.columnStyles[0].cellWidth } }) }));
  return {
    look: "stock", ...(meta.pdfOrientation === "p" && { page: "p" }), title: meta.title, about: meta.subtitle, filters: Object.entries(meta.filters), head: main.head[0],
    rows: main.body, ...(meta.pdfOrientation === "p" && { csvRows: rows }), ...(foot.length && { foot, footCsv: cells.slice(-foot.length) }),
    ...(tables.length && { after: tables, csvAfter: rest.slice(end).map((line) => (line ? cellsOf(line) : [])) }),
  };
}

const OF_LINES = (page) => ({ "auto-serials-reports-data": { page, labels: labelsOf("auto_serials/templatetags/auto_serials_ui.py", page === "monthly" ? "MONTHLY_LABELS" : "REPORT_LABELS") } });

const STOCK = {
  "stock-summary": '_fetchDirect("/accountsReports/stock-summary/", "Stock Summary", "All items current stock", "p")',
  "stock-report": '_fetchDirect("/accountsReports/stock-report/", "Stock Serial Wise", "All serials and their status")',
  "stock-worth-report": '_fetchDirect("/accountsReports/stock-worth-report/", "Stock Worth Report", "Valuation of current stock")',
  "item-last-purchase": '_fetchDirect("/accountsReports/item-last-purchase/", "Item Last Purchase", "Most recent purchase per item")',
  "item-last-sale": '_fetchDirect("/accountsReports/item-last-sale/", "Item Last Sale", "Most recent sale per item")',
  "item-history": "fetchItemHistory()", "item-detail": "fetchItemDetail()", "serial-ledger": "fetchSerialLedger()",
  "serial-ledger-sold-flag": "fetchSerialLedgerWithSoldFlag()", "serial-ledger-purchase-only": "fetchSerialLedgerPurchaseOnly()",
  "serial-ledger-sale-only": "fetchSerialLedgerSaleOnly()",
};

/* One stock report of a company that enters `lines` by quantity or not; `places` and `cost` are the
   answers about where the pieces are and what the piece cost. */
async function stock({ report, what = "", from = "", to = "", today, answer, places, cost, lines = false }, { JsPDF } = {}) {
  const serial = report.startsWith("serial"), base = "/stock-locations/reports/";
  const shown = living(["locale_ui.js", "stock_reports.js", "landed_cost_reports.js", "stock_location_reports.js", "auto_serial_reports.js"], {
    today, JsPDF, values: { item_name: what, item_detail_name: what, serial_input: what, from_date: from, to_date: to },
    carried: { "landed-cost-reports-data": { labels: labelsOf("landed_cost/reports.py", "REPORT_LABELS"), serial_url: "/cost/" },
      "stock-location-reports-data": { labels: { ...labelsOf("stock_locations/reports.py", "REPORT_LABELS"), ...labelsOf("stock_locations/reports.py", "LIST_LABELS") },
        stock_url: `${base}stock/`, serial_url: `${base}serial/`, stock_reports: places ? [report] : [], serial_reports: places ? [report] : [] },
      ...(lines && OF_LINES("stock")) },
    answers: { [`/accountsReports/${report}/`]: answer, ...(places && { [`${base}${serial ? "serial" : "stock"}/`]: places }), ...(cost && { "/cost/": cost }) },
  });
  shown.run(STOCK[report]);
  for (let turn = 0; turn < 12; turn++) await new Promise(setImmediate);
  return shown;
}

/* The Stock Transfers report, once its answer is there. */
async function transfers({ today, from, to, answer, location = "", state = "", serial = "" }, { JsPDF } = {}) {
  const labels = { ...labelsOf("stock_locations/reports.py", "REPORT_LABELS"), ...labelsOf("stock_locations/reports.py", "LIST_LABELS") };
  const helpers = {}; new Function("module", script("stock_location_reports.js"))(helpers.module = { exports: {} });
  const { reportCells, REPORT_COLUMNS } = helpers.module.exports, shown = living(["locale_ui.js", "stock_reports.js"], { today, JsPDF });
  const line = (tag, cells) => `<tr>${cells.map((cell) => `<${tag}>${String(cell).replace(/&/g, "&amp;").replace(/</g, "&lt;")}</${tag}>`).join("")}</tr>`;
  shown.context.document.getElementById("reportHeader").innerHTML = line("th", REPORT_COLUMNS.map((name) => labels[name]));
  shown.context.document.getElementById("reportBody").innerHTML = answer.rows.map((row) => line("td", reportCells(labels, row))).join("");
  const asked = [["From Date", from], ["To Date", to]].map(([name, day]) => [name, shown.run(`fmt("${day}")`)])
    .concat([["Location", location], ["Status", state && labels[state]], ["Serial", serial]].filter(([, value]) => value));
  shown.run(`_rMeta = ${JSON.stringify({ title: labels.title, subtitle: "", filters: Object.fromEntries(asked), pdfOrientation: "l" })}`);
  return shown;
}

/* One sales report, drawn from its answer. */
async function sales({ report, from, to, answer, lines = false }, { JsPDF } = {}) {
  const shown = living(["locale_ui.js", "sales_reports.js", "auto_serial_reports.js"], { today: to, JsPDF, values: { "sr-from": from, "sr-to": to }, carried: lines ? OF_LINES("sales") : {},
    answers: { [`/sales-reports/api/${report.replace(/_/g, "-")}/`]: answer } });
  shown.context.Chart = class { destroy() {} };
  shown.run(`drawBarChart = () => {}; SR.key = "${report}"; generate()`);
  for (let turn = 0; turn < 12; turn++) await new Promise(setImmediate);
  return shown;
}

/* One of the two monthly reports. */
function monthly({ report, answer, lines = false }, { JsPDF } = {}) {
  const shown = living(["locale_ui.js", "monthly_reports.js", "auto_serial_reports.js"], { today: "2026-12-24", JsPDF, carried: lines ? OF_LINES("monthly") : {} });
  shown.run(`_mprLastData = ${JSON.stringify(answer)}; ${report === "position" ? "mprPdfPosition" : "mprPdfIncome"}()`);
  return shown;
}

/* The owner's entries and the closed months: what their pages make of the server's answer. */
const LOGS = { equity: ["owner_equity.js", "oeLoadList", "oeExport"], months: ["month_close.js", "mcLoadOverview", "mcExport"] };
async function log({ kind, answer, today }, { JsPDF } = {}) {
  const [name, load, make] = LOGS[kind], shown = page([name], { today, answer, JsPDF });
  await shown.run(`${load}()`);
  await shown.run(`${make}PDF()`);
  await shown.run(`${make}CSV()`);
  return { csv: shown.files.at(-1), name: shown.name() };
}

/* The Team Activity page: its own script over made-up answers, with each of its files asked for.
   `api` is what it lends out (FinanceeTeamActivity), `files` what it made. */
async function activity({ carried, answers }) {
  const boxes = {}, lists = [], given = [], ready = [];
  const element = (id) => new Proxy({ id, dataset: {}, value: "", on: {}, style: { setProperty() {} }, classList: { add() {}, remove() {} } }, {
    get: (own, name) => (name in own ? own[name] : name === "closest" ? () => null : name === "querySelectorAll" ? () => []
      : name === "querySelector" ? () => element("inside") : name === "addEventListener" ? (type, run) => { own.on[type] = run; } : () => {}),
  });
  const box = (id) => boxes[id] ??= element(id);
  Object.assign(box("activity-page"), { textContent: JSON.stringify({ ...carried, urls: { year: "year", day: "day", team: "team", watch: "watch" } }) });
  box("taWatchDays").value = "30";
  const context = vm.createContext({ console, Intl, Date, Promise, URLSearchParams, setTimeout, jspdf: {}, addEventListener() {},
    document: { getElementById: box, createElement: () => (lists.link = element("made")), body: element("body"), querySelector: () => null, addEventListener: (type, run) => ready.push([type, run]) },
    Blob: class { constructor(made) { lists.push(made.join("")); } }, URL: { createObjectURL: () => "", revokeObjectURL() {} },
    fetch: async (address) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(answers[address.split("?")[0]])) }) });
  for (const name of ["report_pdf.js", "team_activity.js"]) vm.runInContext(script(name), context);
  const { filename } = context.FinanceePdf;
  context.FinanceePdf = { save: ({ jsPDF, ...file }) => given.push(JSON.parse(JSON.stringify(file))) };
  ready.filter(([type]) => type === "DOMContentLoaded").at(-1)[1]();
  const settled = async () => { for (let turn = 0; turn < 12; turn++) await new Promise(setImmediate); };
  await settled();
  const files = {};
  const take = (name, what) => {
    box(`ta${what}Pdf`).on.click();
    box(`ta${what}Csv`).on.click();
    const pdf = given.at(-1);
    files[name] = { pdf: { ...pdf, filename: filename(pdf.title, new Date(`${answers.team.today}T12:00`)) }, csv: lists.at(-1), name: lists.link.download };
  };
  take("day", "Day"); take("team", "Team"); take("watch", "Watch");
  box("taWatchTypes").on.click({ target: { closest: () => ({ dataset: { type: "delete" } }) } });
  take("deleted", "Watch");
  return { api: context.FinanceeTeamActivity, files };
}

module.exports = { activity, log, sheet, page, accounts, ledger, invoices, rowsOf, stock, transfers, filed, sales, monthly };
