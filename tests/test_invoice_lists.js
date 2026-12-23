#!/usr/bin/env node
/* The Sales Invoices and Purchase Bills tabs, run by their real scripts: what is asked of the server, the columns a
   company has, opening a document and going back, what the list exports, and that the document prints the same PDF
   as its own screen's data. How it looks is checked by eye in a browser. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = (...parts) => fs.readFileSync(path.join(__dirname, "..", ...parts), "utf8").replace(/\r\n/g, "\n");

class Node {
  constructor(tag) { Object.assign(this, { tag, nodes: [], own: "", value: "", hidden: false, dataset: {}, listeners: {}, attributes: {}, className: "" }); }
  get classList() { return { add: (name) => { this.className += ` ${name}`; } }; }
  get textContent() { return this.own + this.nodes.map((node) => (node instanceof Node ? node.textContent : String(node))).join(""); }
  set textContent(text) { this.own = text; this.nodes = []; }
  append(...nodes) { this.nodes.push(...nodes); }
  replaceChildren(...nodes) { this.own = ""; this.nodes = nodes; }
  remove() {}
  setAttribute(name, value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  addEventListener(name, act) { this.listeners[name] = act; }
  all(match) { return this.nodes.filter((node) => node instanceof Node).flatMap((node) => (match(node) ? [node] : []).concat(node.all(match))); }
  querySelectorAll(tag) { return this.all((node) => node.tag === tag); }
  closest() { return this; }
  click() { return this.listeners.click && this.listeners.click({ preventDefault() {}, target: this }); }
}
const settle = async () => { for (let turn = 0; turn < 8; turn += 1) await Promise.resolve(); };

const row = { id: 7, date: "2026-12-15", party: "=Shop <b>", items: 1, pieces: 2, total: 1500, returned: 0, net: 1500, paid: 500, due: 1000,
  status: "partial", expenses: 90, final_cost: 1590 };
const piece = (serial, more) => ({ serial, comment: null, returned: false, ...more });
const paper = { id: 7, date: "2026-12-15", party: "Shop", created_by: "ali", description: "By hand", items: 1, pieces: 2, total: 1500, returned: 750, net: 750,
  paid: 500, due: 250, status: "partial", expenses: null, final_cost: null, cost: 600, profit: 150, walk_in: [], files: {}, pdf_notes: { note: "Thanks", texts: [] },
  lines: [{ item_name: "PHONE", qty: 2, unit_price: 750, amount: 1500, returned: 1, note: null, cost: 600, profit: 150, serials: [piece("A1", { returned: true }), piece("A2")] }],
  returns: [{ id: 3, date: "2026-12-16", pieces: 1, amount: 750, lines: [{ item_name: "PHONE", qty: 1, amount: 750, serials: ["A1"] }] }],
  payments: [{ kind: "receipt", id: 9, amount: 500, date: "2026-12-17", reference: "R-9", name: "Receipt", url: "/receipts/?open=9" }] };

function screen({ kind = "sale", settled = true, linked = false, rows = [row], count = rows.length, search = "", doc = paper, fail, edit = "/sale/sales/" } = {}) {
  const nodes = {}, asked = [], alerts = [], pdfs = [], files = [], exported = [], built = {}, events = {};
  const at = (id) => (nodes[id] ||= new Node("div"));
  at("invoice-list-data").textContent = JSON.stringify({ kind, company: "Example", from: "2026-12-01", to: "2026-12-23", list_url: "/list/", document_url: "/doc/0/",
    edit_url: edit, document_pdf: true, statuses: { partial: "Partially settled", unverified: "Unverified", cash: "Paid", open: "Not settled" } });
  for (const range of ["this_month", "last_month", "this_year", "all"]) { const each = new Node("button"); each.dataset.range = range; at("invoiceRanges").append(each); }
  const history = { stack: [{ search, state: null }], get state() { return this.stack.at(-1).state; },
    put(state, url) { return { state, search: url.includes("?") ? url.slice(url.indexOf("?")) : "" }; },
    pushState(state, _, url) { this.stack.push(this.put(state, url)); }, replaceState(state, _, url) { this.stack[this.stack.length - 1] = this.put(state, url); },
    back() { this.stack.pop(); return events.popstate(); } };
  const document = { getElementById: at, createElement: (tag) => new Node(tag), body: new Node("body"), addEventListener: (name, act) => { events[name] = act; } };
  const window = { document, Node, history, URLSearchParams, console: { error() {} }, FINANCEE_CURRENCY: "AED",
    URL: Object.assign(function () {}, { createObjectURL: (file) => { files.push(file); return "blob:"; }, revokeObjectURL() {} }),
    Blob: class { constructor(parts) { this.text = parts.join(""); } },
    location: { pathname: "/page/", get search() { return history.stack.at(-1).search; } },
    gettext: (text) => text, financeeToday: () => "2026-12-23", financeeDisplayLocale: () => "en-GB",
    addEventListener: (name, act) => { events[name] = act; }, jspdf: { jsPDF: {} },
    Alerts: { warning: (text) => alerts.push(text), error: (text) => alerts.push(text) }, FinanceeActivity: { exported: (what) => exported.push(what) },
    FinanceePdf: { save: (what) => pdfs.push(what) },
    SaleInvoicePdf: { build: (_, what) => { built.sale = what; return { save: (name) => { built.name = name; } }; } },
    PurchaseInvoicePdf: { build: (_, what) => { built.bill = what; return { save: (name) => { built.name = name; } }; } },
    fetch: async (url) => {
      asked.push(url);
      if (fail) return { ok: false, json: async () => ({ success: false, message: fail }) };
      const answer = url.startsWith("/list/") ? { settled, linked, rows, count, totals: row } : url.startsWith("/doc/") ? { document: doc }
        : { company: { name: "Example" }, customer: { phone: "1" } };
      return { ok: true, json: async () => ({ success: true, ...answer }) };
    } };
  window.window = window;
  const context = vm.createContext(window);
  vm.runInContext(read("static", "js", "record_link.js"), context);
  vm.runInContext(read("static", "js", "invoice_lists.js"), context);
  const press = async (text) => { const found = at("invoiceDocument").all((node) => node.tag === "button" && node.textContent === text)[0]; found.click(); await settle(); };
  return { at, asked, alerts, pdfs, files, exported, built, history, press, start: async () => { events.DOMContentLoaded(); await settle(); },
    heads: () => at("invoiceTable").all((node) => node.tag === "th").map((node) => node.textContent),
    rows: () => at("invoiceTable").all((node) => node.className === "invoices-row"), document: () => at("invoiceDocument").textContent };
}

async function main() {
  // ── The list opens on this month, with the columns the company uses ─────────
  let page = screen();
  await page.start();
  assert.deepEqual(page.asked, ["/list/?from=2026-12-01&to=2026-12-23&q="]);
  assert.deepEqual(page.heads(), ["Invoice No.", "Date", "Customer", "Items", "Pieces", "Total", "Returned", "Net", "Paid", "Due", "Status"]);
  assert.equal(page.at("invoiceCount").textContent, "Sales invoices: 1");
  assert.deepEqual(page.rows()[0].nodes.map((cell) => cell.textContent),
    ["#7", "15 Dec 2026", "=Shop <b>", "1", "2", "1,500.00", "0.00", "1,500.00", "500.00", "1,000.00", "Partially settled"]);
  let plain = screen({ settled: false });
  await plain.start();
  assert.ok(!plain.heads().some((head) => ["Paid", "Due", "Status", "Final cost"].includes(head)), "nothing says unpaid where nothing is allocated");
  const bills = screen({ kind: "purchase", linked: true, settled: false });
  await bills.start();
  assert.deepEqual(bills.heads(), ["Bill No.", "Date", "Vendor", "Items", "Pieces", "Total", "Returned", "Net", "Linked expenses", "Final cost"]);

  // An amount nobody can know is a dash, never a zero.
  plain = screen({ rows: [{ ...row, paid: null, due: null, status: "unverified" }] });
  await plain.start();
  assert.deepEqual(plain.rows()[0].nodes.slice(-3).map((cell) => cell.textContent), ["—", "—", "Unverified"]);

  // ── Dates and search ────────────────────────────────────────────────────────
  const range = (which) => page.at("invoiceRanges").listeners.click({ target: { closest: () => ({ dataset: { range: which } }) } });
  for (const [which, from, to] of [["last_month", "2026-11-01", "2026-11-30"], ["this_year", "2026-01-01", "2026-12-23"], ["all", "", ""]]) {
    range(which);
    await settle();
    assert.equal(page.asked.at(-1), `/list/?from=${from}&to=${to}&q=`);
  }
  page.at("invoiceSearch").value = " a&b ";
  page.at("invoiceFilters").listeners.submit({ preventDefault() {} });
  await settle();
  assert.ok(page.asked.at(-1).endsWith("q=a%26b"));
  const before = page.asked.length;
  page.at("invoiceFrom").value = "2026-12-20"; page.at("invoiceTo").value = "2026-12-10";
  page.at("invoiceFilters").listeners.submit({ preventDefault() {} });
  await settle();
  assert.deepEqual([page.asked.length, page.alerts.length], [before, 1]);

  // ── What the list exports ───────────────────────────────────────────────────
  page = screen({ count: 5000 });
  await page.start();
  assert.match(page.at("invoiceCount").textContent, /^The newest 1 of 5,000 are listed/);
  page.at("invoicePdf").click();
  assert.equal(page.pdfs[0].context, "Example  ·  1 Dec 2026  to  23 Dec 2026  ·  " + page.at("invoiceCount").textContent, "a cut list says so on paper");
  assert.deepEqual([page.pdfs[0].body.length, page.pdfs[0].body[1][0], page.pdfs[0].body[1][5]], [2, "Total", "1,500.00"]);
  page.at("invoiceCsv").click();
  const lines = page.files[0].text.split("\n");
  assert.equal(lines[1], '"7","2026-12-15","\'=Shop <b>","1","2","1500","0","1500","500","1000","Partially settled"');
  assert.deepEqual([lines.length, page.exported], [3, ["csv"]]);

  // ── A document opens on the page, and back returns to the list as it was ────
  page.rows()[0].listeners.click({});
  await settle();
  assert.equal(page.asked.at(-1), "/doc/7/");
  assert.deepEqual([page.at("invoiceList").hidden, page.at("invoiceDocument").hidden, page.history.state.fromList], [true, false, true]);
  for (const text of ["Sales invoice #7", "Entry by ali", "AED 1,500.00", "A1Returned", "Receipt #9", "#3", "Cost and profit are for the pieces that did not come back.", "By hand"]) {
    assert.ok(page.document().includes(text), text);
  }
  const links = page.at("invoiceDocument").all((node) => node.tag === "a").map((node) => node.href);
  assert.deepEqual(links, ["/sale/sales/?invoice=7", "/receipts/?open=9"]);
  await page.press("Download PDF");
  assert.deepEqual([page.built.name, page.built.sale.total, page.built.sale.note, page.exported], ["Sale_Invoice_7.pdf", "1500.00", "Thanks", ["csv", "pdf"]]);
  assert.deepEqual(JSON.parse(JSON.stringify(page.built.sale.items)), [{ name: "PHONE", price: 750, qty: 2, amount: 1500, serials: ["A1", "A2"], ownLines: false }]);
  const asked = page.asked.length;
  await page.press("Back to the list");
  assert.deepEqual([page.at("invoiceList").hidden, page.rows().length, page.asked.length], [false, 1, asked], "the list is not asked for again");

  // From a link: the list was never read, so it is read on the way back. Who may not edit is offered no Edit.
  page = screen({ search: "?invoice=7", edit: null, doc: { ...paper, profit: undefined, cost: undefined, payments: null, status: null, paid: null, due: null, returns: [], returned: 0 } });
  await page.start();
  assert.deepEqual(page.asked, ["/doc/7/"]);
  assert.ok(!/Profit|Edit|Payments applied|Returns|Paid|undefined|NaN/.test(page.document()), page.document());
  await page.press("Back to the list");
  assert.deepEqual(page.asked.at(-1).slice(0, 6), "/list/");
  page = screen({ search: "?invoice=7", fail: "That document was not found." });
  await page.start();
  assert.ok(page.document().includes("That document was not found."));

  // ── A purchase bill prints with its serials' comments and its shipping ──────
  page = screen({ kind: "purchase", search: "?invoice=7", doc: { ...paper, cost: undefined, profit: undefined, shipping: { label: "Shipping", total: 20, note: "Apart" },
    lines: [{ ...paper.lines[0], serials: [piece("A1", { comment: "Scratched" })] }] } });
  await page.start();
  await page.press("Download PDF");
  assert.deepEqual([page.built.name, page.built.bill.vendor, page.built.bill.shipping.text], ["Purchase_Invoice_7.pdf", "Shop", "Shipping  AED 20.00"]);
  assert.equal(JSON.stringify(page.built.bill.items[0].serials), '[{"sn":"A1","cmt":"Scratched"}]');
  console.log("Invoice list browser contracts passed");
}
main().catch((error) => { console.error(error); process.exit(1); });
