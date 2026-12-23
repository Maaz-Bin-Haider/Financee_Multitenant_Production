#!/usr/bin/env node
/* The sale invoice PDF, drawn by the real scripts of the sale screen: what is asked of the server, what is
   printed and where, invoices longer than a page, how a walk-in sale was paid, and the notes that the screen
   shows, sends with the sale and prints. How it looks is checked by eye in a browser. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = (...parts) => fs.readFileSync(path.join(__dirname, "..", ...parts), "utf8").replace(/\r\n/g, "\n");

// ── A page with the boxes these scripts use ──────────────────────────────────
class Node {
  constructor(tag) { Object.assign(this, { tag, children: [], value: "", textContent: "", checked: false, hidden: false }); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  querySelectorAll(tag) { return this.children.flatMap((node) => (node.tag === tag ? [node] : []).concat(node.querySelectorAll(tag))); }
}
class Pdf {
  constructor() { Object.assign(this, { page: 1, pages: 1, texts: [], size: 10, style: "normal" }); Pdf.last = this; }
  setFont(name, style) { this.style = style; }
  getFont() { return { fontStyle: this.style }; }
  setFontSize(size) { this.size = size; }
  getFontSize() { return this.size; }
  setTextColor(...colour) { this.colour = colour; }
  addPage() { this.pages += 1; this.page = this.pages; }
  setPage(page) { this.page = page; }
  getNumberOfPages() { return this.pages; }
  getTextWidth(text) { return text.length * this.size * 0.2; }
  splitTextToSize(text, room) {
    const fits = (line) => this.getTextWidth(line) <= room, lines = [];
    let line = "";
    for (let word of text.split(" ")) {
      if (line && fits(`${line} ${word}`)) { line += ` ${word}`; continue; }
      if (line) lines.push(line);
      while (!fits(word)) { const cut = Math.floor(room / this.size / 0.2); lines.push(word.slice(0, cut)); word = word.slice(cut); }
      line = word;
    }
    return lines.concat(line);
  }
  text(text, x, y, options = {}) {
    assert.equal(typeof text, "string", "only text is printed");
    const width = this.getTextWidth(text.replace(/[\u202b\u202c]/g, "")), left = options.align === "right" ? x - width : options.align === "center" ? x - width / 2 : x;
    this.texts.push({ text, y, page: this.page, left, right: left + width, bold: this.style === "bold", colour: String(this.colour) });
  }
  save(name) { this.name = name; }
}
for (const method of ["setFillColor", "rect", "setDrawColor", "setLineWidth", "line"]) Pdf.prototype[method] = () => {};

const details = { success: true, company: { name: "Example Mobiles", address: "Shop 12\nMain Market", phone: "0300 0000000", email: "" },
  customer: { phone: "0321 0000000", address: "Hall Road" } };
const settings = { texts: [{ text_id: 1, title: "Warranty", body: "12 months.\nNot for water damage.", on_new_sales: true },
  { text_id: 2, title: "Returns", body: "Within 3 days.", on_new_sales: false }] };

function screen({ notes = true, answer = details } = {}) {
  const nodes = {}, asked = [], alerts = [], sent = [], exported = [];
  const node = (id) => (nodes[id] ||= new Node("div"));
  for (const [id, value] of Object.entries({ search_name: "Example Customer", sale_date: "2026-12-23", current_sale_id: "1042" })) node(id).value = value;
  node("totalAmount").textContent = "653000.00";
  node("totalQtyCount").textContent = "3";
  node("invoice-notes-data").textContent = JSON.stringify(settings);
  const page = { rows: [] };
  const document = { cookie: "", documentElement: { lang: "en", dir: "ltr", dataset: { timeZone: "Asia/Karachi" } }, getElementById: node,
    createElement: (tag) => new Node(tag), querySelector: () => null, addEventListener() {},
    querySelectorAll: (selector) => (selector === ".item-row" ? page.rows : []) };
  const window = { document, addEventListener() {}, jspdf: { jsPDF: Pdf }, FINANCEE_CURRENCY: "AED",
    fetch: async (url) => { asked.push(url); if (answer instanceof Error) throw answer; return { ok: true, json: async () => answer }; },
    gettext: (text) => text, financeeGettext: (text) => text, financeeHtml: (text) => text,
    financeeFormat: (text, values) => text.replace(/%\((\w+)\)s/g, (whole, name) => values[name] ?? whole),
    FinanceeActivity: { exported: (kind) => exported.push(kind) },
    SaveOnce: { fetch: (url, options) => { sent.push(JSON.parse(options.body)); return new Promise(() => {}); } },
    Alerts: Object.fromEntries(["warning", "error", "success"].map((kind) => [kind, (text) => { alerts.push([kind, text]); }])),
    console: { error() {} }, $: () => ({ ready() {}, on() {} }) };
  window.window = window;
  const context = vm.createContext(window);
  for (const name of ["locale_ui.js", "sale_invoice_pdf.js", ...(notes ? ["invoice_notes.js"] : []), "sales_script.js"]) {
    vm.runInContext(read("static", "js", name), context);
  }
  const print = async () => { Pdf.last = null; await vm.runInContext("downloadInvoicePDF()", context); return Pdf.last; };
  return { nodes, asked, alerts, sent, exported, page, context, print, run: (code) => vm.runInContext(code, context),
    boxes: () => nodes.invoiceNoteList.querySelectorAll("input") };
}
const row = (name, price, serials) => ({
  querySelector: (selector) => ({ "input.item_name": { value: name }, ".unit_price": { value: String(price) }, ".qty-box": { value: String(serials.length) } })[selector],
  querySelectorAll: (selector) => (selector.includes("input") ? serials.map((value) => ({ value })) : []),
});
const many = (count) => Array.from({ length: count }, (_, index) => `S${index}X`);
const words = (pdf) => pdf.texts.map((text) => text.text);

async function main() {
  // ── What is printed ─────────────────────────────────────────────────────────
  let sale = screen();
  sale.page.rows = [row("PHONE", 118500, ["A1", "A2"]), row("", 0, []), row("CHARGER", 4250.5, ["B1"])];
  let pdf = await sale.print();
  assert.deepEqual(sale.asked, ["/sale/invoice-pdf/?party=Example%20Customer"]);
  assert.equal(pdf.name, "Sale_Invoice_1042.pdf");
  assert.deepEqual([pdf.pages, sale.exported, sale.alerts], [1, ["pdf"], []]);
  for (const line of ["INVOICE", "Example Mobiles", "Shop 12", "Main Market", "0300 0000000", "BILL TO", "Example Customer", "0321 0000000",
    "Hall Road", "Invoice No.", "1042", "Date", "23 Dec 2026", "Total quantity", "3", "#", "ITEM", "QTY", "UNIT PRICE", "AMOUNT",
    "PHONE", "A1   A2", "2", "118,500.00", "237,000.00", "CHARGER", "B1", "4,250.50", "Total (AED)", "653,000.00",
    "Authorised signature", "Generated by Financee · Developed by Maaz Rehan", "Page 1 of 1"]) assert.ok(words(pdf).includes(line), line);
  assert.ok(!words(pdf).some((text) => /PKR|NOTES|PAID IN FULL|undefined|NaN/.test(text)));
  assert.ok(pdf.texts.filter((text) => /\d,\d{3}\.\d\d$|^4,250\.50$/.test(text.text)).every((text) => [155.5, 191.5].includes(Math.round(text.right * 10) / 10)),
    "amounts stand under each other");
  // The items are numbered as printed: an empty row on the screen is not one.
  assert.deepEqual(pdf.texts.filter((text) => text.left === 18.5).map((text) => text.text), ["#", "1", "2"]);

  // The ready text that always comes ticked is printed: its title in bold, the text beside it, its second line below.
  const title = pdf.texts.find((text) => text.text === "Warranty:"), beside = pdf.texts.find((text) => text.text === "12 months.");
  assert.ok(title.bold && !beside.bold && beside.y === title.y && beside.left > title.left);
  assert.ok(words(pdf).includes("TERMS") && words(pdf).includes("Not for water damage.") && !words(pdf).includes("Returns:"));

  // An invoice that is not saved says so; empty lines of the company and a customer without details are left out.
  sale = screen({ answer: { success: true, company: { name: "Example Mobiles", address: "", phone: "", email: "" }, customer: { phone: "", address: "" } } });
  sale.nodes.current_sale_id.value = "";
  sale.page.rows = [row("PHONE", 100, ["A1"])];
  pdf = await sale.print();
  assert.match(pdf.name, /^Sale_Invoice_DRAFT_\d+\.pdf$/);
  assert.ok(words(pdf).includes("DRAFT") && words(pdf).every(Boolean));

  // ── Nothing is printed without a customer, a line or the company's details ──
  sale = screen();
  assert.equal(await sale.print(), null);
  assert.deepEqual(sale.alerts, [["warning", "Add at least one item with serials and price."]]);
  sale.nodes.search_name.value = " ";
  await sale.print();
  assert.deepEqual([sale.alerts.length, sale.asked], [2, []]);
  for (const answer of [new Error("offline"), { success: false }]) {
    sale = screen({ answer });
    sale.page.rows = [row("PHONE", 100, ["A1"])];
    assert.equal(await sale.print(), null);
    assert.deepEqual([sale.alerts, sale.exported], [[["error", "The PDF could not be made. Check your connection and try again."]], []]);
  }

  // ── How a walk-in sale was paid ─────────────────────────────────────────────
  sale = screen();
  sale.page.rows = [row("PHONE", 150, ["A1"])];
  sale.run(`savedSalePayments = [{ method: "cash", amount: "50.00" },
    { method: "bank", bank_name: "Example Bank", amount: "1100.00", reference: "BANK-TEST" }]`);
  pdf = await sale.print();
  for (const line of ["PAID IN FULL", "Cash", "50.00", "Example Bank", "BANK-TEST", "1,100.00", "Balance due", "0.00"]) assert.ok(words(pdf).includes(line), line);

  // ── Longer than a page ──────────────────────────────────────────────────────
  for (const [count, pages] of [[60, 1], [500, 1], [2500, 3], [10000, 9]]) {
    sale = screen();
    sale.nodes.invoice_note.value = "A long note to read. ".repeat(47).trim();
    sale.page.rows = [row("FIRST", 1, ["A1"]), row("BIG", 1, many(count)), ...many(12).map((name) => row(`ITEM-${name}`, 1, [`${name}-1`])), row("LAST", 1, ["B1"])];
    pdf = await sale.print();
    const label = `${count} pieces on a line`, foot = (text) => text.y > 280, head = (text) => text.y < 18 && text.page > 1;
    const body = pdf.texts.filter((text) => !foot(text) && !head(text));
    assert.ok(pdf.pages >= pages, `${label}: ${pdf.pages} pages`);
    assert.ok(body.every((text) => text.y <= 274), `${label}: nothing runs over the foot of a page`);
    assert.ok(pdf.texts.every((text) => text.left >= 15.9 && text.right <= 194.1), `${label}: nothing runs over the edge`);
    const printed = body.flatMap((text) => text.text.split(/\s+/));
    for (const serial of ["A1", "B1", ...many(count)]) assert.ok(printed.indexOf(serial) >= 0 && printed.indexOf(serial) === printed.lastIndexOf(serial), `${label}: ${serial}`);
    const named = body.filter((text) => text.text === "BIG");
    assert.equal(new Set(named.map((text) => text.page)).size, named.length, `${label}: the item is named once on each page`);
    assert.equal(body.filter((text) => text.text === String(count)).length, 1, `${label}: its quantity is printed once`);
    for (let page = 1; page <= pdf.pages; page += 1) {
      const here = pdf.texts.filter((text) => text.page === page);
      assert.ok(here.some((text) => text.text === `Page ${page} of ${pdf.pages}`));
      if (here.some((text) => /^S\d+X/.test(text.text))) assert.ok(here.some((text) => text.text === "UNIT PRICE"), `${label}: the columns are named on page ${page}`);
      if (page > 1) assert.ok(here.some((text) => text.text === "Invoice No. 1042") && here.some((text) => text.text === "Example Mobiles"));
    }
    assert.equal(pdf.texts.filter((text) => text.text === "Authorised signature").length, 1);
  }
  // Every length of a note leaves the line to sign on clear of it and of the foot of the page.
  for (let lines = 1; lines <= 60; lines += 1) {
    sale = screen();
    sale.nodes.invoice_note.value = Array(lines).fill("line").join("\n");
    sale.page.rows = [row("PHONE", 1, ["A1"])];
    pdf = await sale.print();
    const sign = pdf.texts.find((text) => text.text === "Authorised signature");
    const above = pdf.texts.filter((text) => text.page === sign.page && text.y < sign.y);
    assert.ok(sign.y < 281 && above.every((text) => sign.y - text.y > 12), `${lines} lines`);
    assert.equal(words(pdf).filter((text) => text === "line").length, lines);
  }
  // Names and serials wider than their place are broken, never cut.
  sale = screen();
  sale.nodes.search_name.value = "C".repeat(150);
  sale.page.rows = [row("N".repeat(200), 1, ["1".repeat(200), "2".repeat(200)])];
  pdf = await sale.print();
  assert.ok(pdf.texts.every((text) => text.right <= 194.1));
  for (const [letter, count] of [["C", 150], ["N", 200], ["1", 200]]) {
    assert.equal(words(pdf).filter((text) => new RegExp(`^${letter}{3,}$`).test(text)).join("").length, count, letter);
  }
  // Serials typed by a company with automatic serials are lines of their own.
  sale = screen();
  sale.page.rows = [row("PHONE", 1, ["x"])];
  sale.run('window.AutoSerials = { notes: () => ["one, two,", "three"] }');
  pdf = await sale.print();
  assert.ok(words(pdf).includes("one, two,") && words(pdf).includes("three"));

  // Text written from right to left stands at the right, marked so that its full stop stays at its end.
  sale = screen();
  sale.nodes.invoice_note.value = "شکریہ! Thank you.\nIn English: شکریہ";
  sale.page.rows = [row("PHONE", 1, ["A1"])];
  pdf = await sale.print();
  const urdu = pdf.texts.find((text) => text.text === "\u202bشکریہ! Thank you.\u202c");
  assert.ok(urdu && Math.round(urdu.right) === 194);
  assert.equal(pdf.texts.find((text) => text.text === "In English: شکریہ").left, 16);
  // So does the last line of an Urdu page, which starts with the program's name.
  sale.context.financeeGettext = (text) => (text.startsWith("Generated by") ? "Financee سے تیار کردہ" : text);
  assert.ok(words(await sale.print()).includes("\u202bFinancee سے تیار کردہ\u202c"));

  // ── The notes on the sale screen ────────────────────────────────────────────
  sale = screen();
  assert.deepEqual(sale.boxes().map((box) => [box.value, box.checked]), [[1, true], [2, false]], "a new sale: the text that always comes ticked");
  assert.equal(sale.nodes.invoiceNoteTexts.hidden, false);
  const plain = (value) => JSON.parse(JSON.stringify(value));
  assert.deepEqual(plain(sale.run("InvoiceNotes.sent()")), { note: "", text_ids: [1] });
  // A saved invoice: its own wording, also of a text that was changed or deleted since.
  sale.run(`InvoiceNotes.show({ note: "Call first", texts: [{ text_id: 2, title: "Returns", body: "Within 7 days." }, { text_id: 9, title: "Old", body: "Gone." }] })`);
  assert.deepEqual(sale.boxes().map((box) => [box.value, box.checked]), [[1, false], [2, true], [9, true]]);
  assert.deepEqual(plain(sale.run("InvoiceNotes.sent()")), { note: "Call first", text_ids: [2, 9] });
  assert.deepEqual(plain(sale.run("InvoiceNotes.printed()")), { note: "Call first",
    texts: [{ title: "Returns", body: "Within 7 days." }, { title: "Old", body: "Gone." }] });
  sale.boxes()[1].checked = false;
  assert.deepEqual(plain(sale.run("InvoiceNotes.sent()")).text_ids, [9]);
  // Opening an invoice shows its notes; an old one has none, whatever comes ticked on a new sale.
  const code = read("static", "js", "sales_script.js");
  assert.ok(code.includes('if (window.InvoiceNotes) InvoiceNotes.show(data.pdf_notes || { note: "", texts: [] });'));
  // They go with every save, also of a locked walk-in sale, and only when the page has them.
  assert.ok(code.includes("if (window.InvoiceNotes) payload.pdf_notes = InvoiceNotes.sent();"));
  for (const notes of [true, false]) {
    sale = screen({ notes });
    sale.run(`savedSalePayments = [{ method: "cash", amount: "1" }]`);
    sale.run('document.getElementById("sale_description").value = " kept "');
    sale.run(`buildAndSubmit({ preventDefault() {}, target: { querySelector: () => ({ value: "submit" }) } })`);
    assert.deepEqual(sale.sent, [{ action: "save_payment_note", sale_id: "1042", description: "kept",
      ...(notes ? { pdf_notes: { note: "", text_ids: [1] } } : {}) }]);
    sale.page.rows = [row("PHONE", 1, ["A1"])];
    assert.equal(words(await sale.print()).includes("TERMS"), notes);
  }

  // ── Every character is drawn, on this PDF only ──────────────────────────────
  const drawn = [], canvas = { measureText: () => ({ width: 40 }), scale() {}, fillText: (text) => drawn.push(text) };
  const page = { documentElement: { dir: "rtl" }, createElement: () => ({ getContext: () => canvas, toDataURL: () => "" }) };
  const locale = { window: { document: page }, document: page };
  vm.runInNewContext(read("static", "js", "locale_pdf.js"), locale);
  for (const everyCharacter of [false, true]) {
    const native = [];
    const doc = { text: (text) => native.push(text), getTextWidth: () => 1, getStringUnitWidth: () => 1, splitTextToSize: (text) => [text],
      getFont: () => ({ fontStyle: "bold" }), getFontSize: () => 10, getTextColor: () => "#000", getLineHeightFactor: () => 1.15, addImage() {}, internal: { scaleFactor: 2.83 } };
    locale.window.FinanceePdfText.attach(doc, everyCharacter);
    drawn.length = 0;
    for (const text of ["Rs 500 · “José” – 5 €", "★ new", "₨ 500", "شکریہ"]) doc.text(text, 1, 1);
    assert.deepEqual(drawn, everyCharacter ? ["★ new", "₨ 500", "شکریہ"] : ["شکریہ"]);
    assert.equal(native.length, everyCharacter ? 1 : 3);
    assert.equal(canvas.direction, everyCharacter ? "ltr" : "rtl");
  }
  for (const [name, text] of fs.readdirSync(path.join(__dirname, "..", "static", "js")).map((file) => [file, read("static", "js", file)])) {
    if (name !== "sale_invoice_pdf.js") assert.ok(!/\.attach\(\w+, true\)/.test(text), name);
  }
  console.log("The sale invoice PDF: contents, long invoices, payments, notes and ready texts are right.");
}
main().catch((error) => { console.error(error); process.exit(1); });
