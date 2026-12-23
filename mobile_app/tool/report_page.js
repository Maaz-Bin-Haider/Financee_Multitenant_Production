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
  const box = (id) => boxes[id] ??= { id, value: values[id] ?? "", innerHTML: "", dataset: {}, style: {}, click() {}, appendChild() {}, removeChild() {} };
  const chain = (element) => new Proxy(function () {}, { get: (_, name) => ({
    val: () => element.value, ready: () => {}, hasClass: () => true,
    html: (html) => { if (html === undefined) return element.innerHTML; element.innerHTML = html; return chain(element); },
    empty: () => { element.innerHTML = ""; return chain(element); },
    text: (text) => { element.innerHTML = String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); return chain(element); },
    on: (type, where, run) => { if (type === "click" && run) clicks[where] = run; return chain(element); },
  })[name] ?? (() => chain(element)) });
  const parts = { head: () => rowsOf(box("reportHeader").innerHTML), body: () => rowsOf(box("reportBody").innerHTML), foot: () => rowsOf(box("reportTotals").innerHTML) };
  const found = (selector) => (/thead th|#reportHeader th/.test(selector) ? parts.head().flatMap((row) => row.cells)
    : /#reportTotals tr > \*/.test(selector) ? parts.foot().flatMap((row) => row.cells) : /tfoot tr/.test(selector) ? parts.foot()
      : /#reportBody tr|tbody tr/.test(selector) ? parts.body().filter((row) => !(/detail-row/.test(selector) && row.detail) && !(/zero-stock/.test(selector) && row.empty)) : []);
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
    name: () => box("link").download,
  };
}

/* Each accounts report, as the page asks for it. */
const ASKING = {
  cash: "fetchCashLedger()", ledger: "fetchLedgerReport()", trial: "fetchTrialBalance()", receivable: "fetchAccountsReceivable()",
  payable: "fetchAccountsPayable()", banks: "fetchBankAccounts()", expenses: "fetchExpenses()",
};
async function accounts({ report, party = "", from = "", to = "", today, answer }, { words, JsPDF } = {}) {
  const shown = page(["accounts_reports.js"], { today, answer, words, JsPDF, values: {
    cash_from_date: from, cash_to_date: to, search_name: party, from_date: from, to_date: to,
    expense_period: !from ? "current" : from === to ? "day" : "range", expense_day: from, expense_from: from, expense_to: to } });
  shown.run(ASKING[report]);
  for (let turn = 0; turn < 4; turn++) await shown.settled();
  const kept = (cells) => cells.filter((cell) => cell.dataset.noExport !== "1").map((cell) => cell.textContent.trim());
  const meta = JSON.parse(shown.run("JSON.stringify(_rMeta)"));
  shown.table = {
    title: meta.title, about: meta.subtitle, filters: Object.entries(meta.filters),
    head: kept(rowsOf(shown.box("reportHeader").innerHTML)[0].cells),
    rows: rowsOf(shown.box("reportBody").innerHTML).map((row) => kept(row.cells)),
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

module.exports = { page, accounts, ledger, invoices, rowsOf };
