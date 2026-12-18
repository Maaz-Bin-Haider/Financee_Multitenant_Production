#!/usr/bin/env node
/* Automatic serials in the browser: what a line of item, quantity and price
   sends, the problems it shows instead, the stock a sale line is shown, what a
   return line of invoice (or bill), item and quantity sends and what it says can
   come back, and that the purchase, opening stock, sale and return scripts call
   in only when the matching script is on the page. */
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const root = path.join(__dirname, "..");
const lines = require(path.join(root, "static", "js", "auto_serial_lines.js"));
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");

const labels = {
  choose_item: "Choose an item for every line.",
  line_problem: "Price and quantity for %(item)s.",
  line_problem_opening: "Cost and quantity for %(item)s.",
  no_items: "No lines.",
  no_items_opening: "No load lines.",
  note_problem: "Note too long.",
  serial_twice: "%(serial)s twice.",
};

// ── One line ───────────────────────────────────────────────────────────────
assert.strictEqual(lines.readLine({ name: " ", qty: "", price: "" }, false, labels), null);
assert.deepStrictEqual(lines.readLine({ name: " A10 ", qty: " 5 ", price: "30000" }, false, labels),
                       { line: { item_name: "A10", qty: 5, unit_price: 30000 } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "10000", price: "0.5" }, false, labels).line.qty, 10000);
for (const qty of ["0", "10001", "2.5", "-1", "1e3", "two", ""]) {
  assert.deepStrictEqual(lines.readLine({ name: "A10", qty, price: "10" }, false, labels),
                         { problem: "Price and quantity for A10." }, qty);
}
for (const price of ["0", "-1", "", "abc", "Infinity"]) {
  assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "1", price }, false, labels),
                         { problem: "Price and quantity for A10." }, price);
}
// An opening stock load takes a cost of zero, never a negative one.
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "0" }, true, labels),
                       { line: { item_name: "A10", qty: 2, unit_price: 0 } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "-1" }, true, labels),
                       { problem: "Cost and quantity for A10." });
assert.deepStrictEqual(lines.readLine({ name: "", qty: "2", price: "5" }, false, labels),
                       { problem: "Choose an item for every line." });

// A sale line's serials, one box for each piece, are sent trimmed in box order, without the
// empty boxes at the end, and only when one is typed.
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "3", price: "5", notes: ["  SN-77 ", "", "SN-79", " "] },
                                      false, labels),
                       { line: { item_name: "A10", qty: 3, unit_price: 5, notes: ["SN-77", "", "SN-79"] } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", notes: ["   ", ""] }, false, labels),
                       { line: { item_name: "A10", qty: 2, unit_price: 5 } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5" }, false, labels),
                       { line: { item_name: "A10", qty: 2, unit_price: 5 } });
// Boxes past the quantity (kept while it went down) are not sent.
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "1", price: "5", notes: ["SN-1", "SN-2"] }, false, labels),
                       { line: { item_name: "A10", qty: 1, unit_price: 5, notes: ["SN-1"] } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", notes: ["", "x".repeat(201)] }, false, labels),
                       { problem: "Note too long." });
assert.strictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", notes: ["x".repeat(200)] }, false, labels)
                     .line.notes[0].length, 200);
// A serial alone still needs its item.
assert.deepStrictEqual(lines.readLine({ name: "", qty: "", price: "", notes: ["", "SN-1"] }, false, labels),
                       { problem: "Choose an item for every line." });
// A serial typed twice on a sale, in any case and on any line, is shown before anything is sent.
assert.strictEqual(lines.collect([{ name: "A10", qty: "2", price: "5", notes: ["SN-1", "SN-2"] },
                                  { name: "B20", qty: "1", price: "5", notes: [" sn-2"] }], false, labels).problem,
                   "sn-2 twice.");
assert.strictEqual(lines.collect([{ name: "A10", qty: "2", price: "5", notes: ["SN-1", "SN-2"] }], false, labels).problem,
                   null);
assert.deepStrictEqual([...lines.twiceKeys(["SN-1", " sn-1", "", " ", "SN-2"])], ["SN-1"]);
assert.strictEqual(lines.serialKey("  ab-1 "), "AB-1");
// Serials pasted one to a line (or cell) fill the boxes; a single one is pasted as it is.
assert.deepStrictEqual(lines.pastedSerials("SN-1\r\nSN-2\n\nSN-3\tSN-4\n"), ["SN-1", "SN-2", "SN-3", "SN-4"]);
assert.strictEqual(lines.pastedSerials("SN-1\n"), null);
assert.strictEqual(lines.pastedSerials(""), null);

// ── Every line ─────────────────────────────────────────────────────────────
assert.deepStrictEqual(lines.collect([{ name: "", qty: "", price: "" }, { name: "A10", qty: "3", price: "9" },
                                      { name: "B20", qty: "1", price: "4" }], false, labels),
                       { items: [{ item_name: "A10", qty: 3, unit_price: 9 }, { item_name: "B20", qty: 1, unit_price: 4 }],
                         problem: null });
// The first problem is shown, and nothing is sent.
assert.strictEqual(lines.collect([{ name: "A10", qty: "0", price: "9" }, { name: "", qty: "1", price: "1" }],
                                 false, labels).problem, "Price and quantity for A10.");
assert.strictEqual(lines.collect([{ name: "", qty: "", price: "" }], false, labels).problem, "No lines.");
assert.strictEqual(lines.collect([], true, labels).problem, "No load lines.");
assert.strictEqual(lines.fill("%(in_stock)s in stock, %(sold)s sold", { in_stock: 3, sold: 1 }), "3 in stock, 1 sold");
assert.strictEqual(lines.fill("%(missing)s", {}), "%(missing)s");

// ── Stock shown under a sale line ─────────────────────────────────────────
const stock = { A10: 5, COVER: 1 };
assert.deepStrictEqual(lines.stockHints([{ name: "a10", qty: "3" }, { name: "", qty: "" }], stock),
                       [{ key: "in_stock", count: 5, short: false }, null]);
// Two lines of one item are counted together.
assert.deepStrictEqual(lines.stockHints([{ name: "A10", qty: "3" }, { name: "A10 ", qty: "3" }], stock),
                       [{ key: "over_stock", count: 5, short: true }, { key: "over_stock", count: 5, short: true }]);
assert.deepStrictEqual(lines.stockHints([{ name: "B20", qty: "1" }], stock), [{ key: "over_stock", count: 0, short: true }]);
// A part-typed or unknown name says nothing until a quantity is typed.
assert.deepStrictEqual(lines.stockHints([{ name: "A1", qty: "" }, { name: "B20", qty: "0" }], stock), [null, null]);
// A reopened invoice may keep what it holds on top of what is in stock.
assert.deepStrictEqual(lines.stockHints([{ name: "A10", qty: "7" }], stock, { A10: 4 }),
                       [{ key: "more_in_stock", count: 5, short: false }]);
assert.deepStrictEqual(lines.stockHints([{ name: "A10", qty: "10" }], stock, { A10: 4 }),
                       [{ key: "over_stock", count: 9, short: true }]);
// Changing a reopened line's item leaves the pieces it held to their own item.
assert.deepStrictEqual(lines.stockHints([{ name: "COVER", qty: "2" }], stock, { A10: 4 }),
                       [{ key: "over_stock", count: 1, short: true }]);
// An item the invoice holds keeps its count with none left in stock, on any of its lines.
assert.deepStrictEqual(lines.stockHints([{ name: "B20", qty: "" }, { name: "b20", qty: "2" }], stock, { B20: 2 }),
                       [{ key: "more_in_stock", count: 0, short: false }, { key: "more_in_stock", count: 0, short: false }]);
assert.deepStrictEqual(lines.stockHints([{ name: "B20", qty: "3" }], stock, { B20: 2 }),
                       [{ key: "over_stock", count: 2, short: true }]);
// A known item with none in stock says so as soon as it is chosen, before a quantity is typed.
assert.deepStrictEqual(lines.stockHints([{ name: "b20", qty: "" }, { name: "B2", qty: "" }], { A10: 5, B20: 0 }),
                       [{ key: "in_stock", count: 0, short: true }, null]);
assert.deepStrictEqual(lines.stockHints([{ name: "B20", qty: "1" }], { A10: 5, B20: 0 }),
                       [{ key: "over_stock", count: 0, short: true }]);
assert.deepStrictEqual(lines.stockHints([{ name: "B20", qty: "" }], { A10: 5, B20: 0 }, { B20: 2 }),
                       [{ key: "more_in_stock", count: 0, short: false }]);

// ── The items a sale line offers ──────────────────────────────────────────
const items = [{ item_name: "A10 Case", in_stock: 0 }, { item_name: "A10", in_stock: 5 },
               { item_name: "Cover", in_stock: 1 }, { item_name: "B20", in_stock: 0 }];
const offered = (typed, held) => lines.stockOffers(items, typed, held)
  .map((o) => `${o.item_name}: ${o.key} ${o.count}${o.none ? " none" : ""}`);
// Items in stock come first, then those with none, each marked so.
assert.deepStrictEqual(offered(""), ["A10: in_stock 5", "Cover: in_stock 1", "A10 Case: in_stock 0 none",
                                     "B20: in_stock 0 none"]);
assert.deepStrictEqual(offered(" a10 "), ["A10: in_stock 5", "A10 Case: in_stock 0 none"]);
assert.deepStrictEqual(offered("b2"), ["B20: in_stock 0 none"]);
assert.deepStrictEqual(offered("zzz"), []);
// A company without any stock still sees its items.
assert.deepStrictEqual(lines.stockOffers([{ item_name: "PIXEL 9", in_stock: 0 }], "pix").map((o) => [o.item_name, o.none]),
                       [["PIXEL 9", true]]);
// What a reopened sale holds is not out of stock for it, and is offered even if the list lacks it.
assert.deepStrictEqual(offered("", { items: { B20: 2, OLD: 1 }, names: { B20: "B20", OLD: "Old" } }),
                       ["A10: in_stock 5", "B20: more_in_stock 0", "Cover: in_stock 1", "Old: more_in_stock 0",
                        "A10 Case: in_stock 0 none"]);
// At most 20, and an item in stock is never pushed out by those without.
const many = Array.from({ length: 30 }, (_, i) => ({ item_name: `A${100 + i}`, in_stock: 0 })).concat({ item_name: "Z", in_stock: 1 });
assert.strictEqual(lines.stockOffers(many, "").length, 20);
assert.strictEqual(lines.stockOffers(many, "")[0].item_name, "Z");

// ── A line's typed serials on the sale PDF ────────────────────────────────
assert.deepStrictEqual(lines.noteLines("", 10), []);
assert.deepStrictEqual(lines.noteLines("  SN-77  ", 10), ["SN-77"]);
assert.deepStrictEqual(lines.noteLines("one two three four", 9), ["one two", "three", "four"]);
assert.deepStrictEqual(lines.noteLines("abcdefghijkl mn", 5), ["abcde", "fghij", "kl mn"]);
const long = Array.from({ length: 40 }, (_, i) => "word" + i).join(" ");
for (const line of lines.noteLines(long, lines.NOTE_LINE)) assert.ok(line.length <= lines.NOTE_LINE);
assert.strictEqual(lines.noteLines(long, lines.NOTE_LINE).join(" "), long);

// ── On the pages ───────────────────────────────────────────────────────────
const script = read("static", "js", "auto_serial_lines.js");
const purchaseScript = read("static", "js", "purchasing_script.js");
const openingScript = read("static", "js", "opening_stock_page.js");
const saleScript = read("static", "js", "sales_script.js");
const include = read("templates", "auto_serials", "lines.html");
const tags = read("auto_serials", "templatetags", "auto_serials_ui.py");

// Every call into the item lines is behind its own check that their script is on the page.
for (const [source, calls] of [[purchaseScript, 4], [openingScript, 4], [saleScript, 5]]) {
  assert.strictEqual((source.match(/AutoSerials\./g) || []).length, calls);
  const rows = source.split("\n");
  rows.forEach((line, index) => {
    if (/AutoSerials\./.test(line)) assert.ok(/window\.AutoSerials/.test(line + rows[index - 1]), line);
  });
}
assert.ok(purchaseScript.includes("if (window.AutoSerials) AutoSerials.row(row, null, calculateTotal);\n  else addSerialPair"));
assert.ok(purchaseScript.includes("if (window.AutoSerials) { calculateTotal(); return; }"));
assert.ok(openingScript.includes("if (window.AutoSerials) AutoSerials.row(row, null, calculateTotal);\n    else addSerialPair"));
assert.ok(saleScript.includes("if (window.AutoSerials) AutoSerials.row(row, null, calculateTotal);\n  else addSerial(row, false);"));
assert.ok(saleScript.includes("if (window.AutoSerials) AutoSerials.row(row, item, calculateTotal);\n      else updateQty(row);"));
assert.ok(saleScript.includes("if (window.AutoSerials) { calculateTotal(); return; }"));
assert.ok(saleScript.includes("const perLine = window.AutoSerials ? 1 : 4;"));
// The lines render in one place on each screen, on their neighbour's line, and bring their own script.
for (const [template, screen, after] of [
  [read("templates", "purchase_templates", "purchasing_template.html"), "purchase", "\n"],
  [read("templates", "opening_stock_templates", "opening_stock_template.html"), "opening", "\n"],
  [read("templates", "sale_templates", "sale_template.html"), "sale", '{% stock_location_sale_panel "sale" %}\n'],
]) {
  assert.strictEqual((template.match(/{% auto_serials_lines /g) || []).length, 1);
  assert.ok(template.includes(`<div id="items"></div>{% auto_serials_lines "${screen}" %}${after}`), screen);
}
assert.ok(include.includes("js/auto_serial_lines.js") && include.includes('json_script:"auto-serials-data"')
          && script.includes('getElementById("auto-serials-data")'));
// Every label the script shows is sent, translated, by the server.
for (const key of new Set((script.match(/(?:labels\.|text\(")(\w+)/g) || []).map(found => found.replace(/^(labels\.|text\(")/, "")))) {
  assert.ok(tags.includes(`"${key}": gettext_noop(`), `the server sends no label ${key}`);
}
assert.ok(!/AS-\d/.test(script), "the script names a generated serial");

// ── Return lines ───────────────────────────────────────────────────────────
const returns = require(path.join(root, "static", "js", "auto_serial_returns.js"));
const returnLabels = { choose_line: "Choose a line.", line_problem: "Quantity for %(item)s.", no_lines: "No lines." };
assert.deepStrictEqual(returns.readReturnLine({ number: "", item: "", qty: " " }, returnLabels), { empty: true });
assert.deepStrictEqual(returns.readReturnLine({ number: "12", item: "A10", qty: " 2 " }, returnLabels),
                       { line: { number: 12, item_name: "A10", qty: 2 } });
assert.deepStrictEqual(returns.readReturnLine({ number: "", item: "", qty: "2" }, returnLabels), { problem: "Choose a line." });
assert.deepStrictEqual(returns.readReturnLine({ number: "12", item: "", qty: "2" }, returnLabels), { problem: "Choose a line." });
for (const qty of ["0", "10001", "1.5", "-1", "two", ""]) {
  assert.deepStrictEqual(returns.readReturnLine({ number: "12", item: "A10", qty }, returnLabels),
                         { problem: "Quantity for A10." }, qty);
}
// The request names the invoice or the bill, and skips empty rows.
assert.deepStrictEqual(returns.collectReturn([{ number: "", item: "", qty: "" },
                                              { number: "12", item: "A10", qty: "2" }], returnLabels, "invoice_id"),
                       { items: [{ item_name: "A10", qty: 2, invoice_id: 12 }], problem: null });
assert.deepStrictEqual(returns.collectReturn([{ number: "7", item: "A10", qty: "3" }], returnLabels, "bill_id").items,
                       [{ item_name: "A10", qty: 3, bill_id: 7 }]);
assert.deepStrictEqual(returns.collectReturn([{ number: "", item: "", qty: "" }], returnLabels, "invoice_id"),
                       { items: [], problem: "No lines." });
assert.deepStrictEqual(returns.collectReturn([{ number: "12", item: "A10", qty: "2" }, { number: "", item: "", qty: "1" }],
                                             returnLabels, "invoice_id"), { items: [], problem: "Choose a line." });
// What can come back: two rows of one invoice and item count together, in any case.
const choices = [{ number: 12, item_name: "A10", returnable: 5 }, { number: 9, item_name: "COVER", returnable: 1 }];
assert.deepStrictEqual(returns.returnHints([{ number: "12", item: "a10", qty: "3" }, { number: "12", item: "A10", qty: "2" },
                                            { number: "9", item: "COVER", qty: "2" }, { number: "", item: "", qty: "" }],
                                           choices),
                       [{ key: "returnable", count: 5, short: false }, { key: "returnable", count: 5, short: false },
                        { key: "over_returnable", count: 1, short: true }, null]);
assert.deepStrictEqual(returns.returnHints([{ number: "12", item: "A10", qty: "6" }], choices),
                       [{ key: "over_returnable", count: 5, short: true }]);
// A line no longer offered (all returned elsewhere) can return none.
assert.deepStrictEqual(returns.returnHints([{ number: "3", item: "A10", qty: "1" }], choices),
                       [{ key: "over_returnable", count: 0, short: true }]);
// What a line comes to: quantity at its price, or a reopened line's saved amount while its quantity is unchanged.
assert.strictEqual(returns.lineAmount({ qty: "2", price: "32000" }), 64000);
assert.strictEqual(returns.lineAmount({ qty: "2", price: "", savedQty: "2", savedAmount: "61000" }), 61000);
assert.strictEqual(returns.lineAmount({ qty: "3", price: "", savedQty: "2", savedAmount: "61000" }), 0);
assert.strictEqual(returns.lineAmount({ qty: "x", price: "10" }), 0);
// The choices a search finds: by number (with or without #), date or item, every word.
const dated = [{ number: 12, date: "2025-12-12", item_name: "A10" }, { number: 9, date: "2025-12-10", item_name: "COVER A10" },
               { number: 21, date: "2025-11-02", item_name: "CASE" }];
assert.deepStrictEqual(returns.matchChoices(dated, "#12").map(c => c.number), [12]);
assert.deepStrictEqual(returns.matchChoices(dated, "12").map(c => c.number), [12, 9]);
// A chosen line's own wording, edited, still finds it.
assert.deepStrictEqual(returns.matchChoices([{ number: 12, item_name: "A10", label: "Invoice #12 · 2025-12-12 · A10" }],
                                            "Invoice #12 · A1").map(c => c.number), [12]);
assert.deepStrictEqual(returns.matchChoices(dated, "a10").map(c => c.number), [12, 9]);
assert.deepStrictEqual(returns.matchChoices(dated, "cover a10").map(c => c.number), [9]);
assert.deepStrictEqual(returns.matchChoices(dated, "2025-11").map(c => c.number), [21]);
assert.deepStrictEqual(returns.matchChoices(dated, "").map(c => c.number), [12, 9, 21]);
assert.strictEqual(returns.matchChoices(Array.from({ length: 50 }, (_, i) => ({ number: i, item_name: "X" })), "").length, 30);

const returnScript = read("static", "js", "auto_serial_returns.js");
const saleReturnScript = read("static", "js", "sale_return_script.js");
const purchaseReturnScript = read("static", "js", "purchase_return_script.js");
// Every call into the return lines is behind its own check that their script is on the page.
for (const [source, calls] of [[saleReturnScript, 6], [purchaseReturnScript, 6]]) {
  assert.strictEqual((source.match(/AutoSerialReturns\./g) || []).length, calls);
  const rows = source.split("\n");
  rows.forEach((line, index) => {
    if (/AutoSerialReturns\./.test(line)) {
      assert.ok(/window\.AutoSerialReturns|autoLines/.test(line + rows[index - 1] + rows[index - 2]), line);
    }
  });
}
for (const source of [saleReturnScript, purchaseReturnScript]) {
  assert.ok(source.includes("if (window.AutoSerialReturns) { AutoSerialReturns.count(); return; }"));
  assert.ok(source.includes("if (window.AutoSerialReturns) { AutoSerialReturns.add(autoFocus); return; }"));
  assert.ok(source.includes("if (window.AutoSerialReturns) AutoSerialReturns.render(data);\n  else if (Array.isArray(data.items))"));
  assert.ok(source.includes("if (window.AutoSerialReturns) y = AutoSerialReturns.pdfTable(doc, margin, W, y);\n  else {"));
}
// The return lines never ask about invoice allocation or a walk-in refund.
assert.ok(purchaseReturnScript.includes('action === "submit" && !autoLines && window.InvoiceAllocationReturn'));
const autoSubmit = saleReturnScript.slice(saleReturnScript.indexOf("if (window.AutoSerialReturns) {\n    const autoLines"),
                                          saleReturnScript.indexOf("const serials    = returnSerials();\n\n  if (serials.length"));
assert.ok(autoSubmit.includes("return postSaleReturn(") && !autoSubmit.includes("prepareWalkInRefund")
          && !autoSubmit.includes("InvoiceAllocationReturn"));
// The lines render in one place on each return screen and bring the return script.
for (const [template, screen] of [
  [read("templates", "sale_return_templates", "sale_return_template.html"), "sale_return"],
  [read("templates", "purchase_return_templates", "purchase_return_template.html"), "purchase_return"],
]) {
  assert.strictEqual((template.match(/{% auto_serials_lines /g) || []).length, 1);
  assert.ok(template.includes(`<div class="return-serial-section" id="serials"></div>{% auto_serials_lines "${screen}" %}\n`));
  assert.ok(template.includes("{% load static i18n auto_serials_ui %}"));
}
assert.ok(include.includes("{% if returns %}") && include.includes("js/auto_serial_returns.js")
          && returnScript.includes('getElementById("auto-serials-data")'));
// Every label the return script shows is sent, translated, by the server.
for (const key of new Set((returnScript.match(/text\("(\w+)"/g) || []).map(found => found.slice(6, -1)))) {
  assert.ok(tags.includes(`"${key}": gettext_noop(`), `the server sends no return label ${key}`);
}
assert.ok(!/AS-\d/.test(returnScript), "the return script names a generated serial");


// ── The reports pages ──────────────────────────────────────────────────────
const reports = require(path.join(root, "static", "js", "auto_serial_reports.js"));
const reportLabels = { bill_id: "Bill", bill_date: "Bill date", pieces: "Pieces", purchase_value: "Purchase value",
                       document_id: "Document", serial_note: "Serial", invoice_id: "Invoice", quantity: "Quantity",
                       final_cost_per_piece: "Final cost per piece" };
// The stock reports name the new columns and leave every other column to the page.
const named = reports.columnLabel(key => "page:" + key, reportLabels);
assert.deepStrictEqual(["bill_id", "bill_date", "pieces", "purchase_value", "document_id", "serial_note",
                        "final_cost_per_piece", "purchase_price", "item_name", "serial_number"].map(named),
                       ["Bill", "Bill date", "Pieces", "Purchase value", "Document", "Serial", "Final cost per piece",
                        "page:purchase_price", "page:item_name", "page:serial_number"]);
assert.strictEqual(reports.columnLabel(key => "page:" + key, {})("bill_id"), "page:bill_id");
// Sale-wise Profit by line: the page's own columns where they stay, the invoice, the typed serial and the quantity.
const saleWise = [
  { k: "sale_date", label: "Date", t: "date" }, { k: "item_name", label: "Product" },
  { k: "serial_number", label: "Serial" }, { k: "customer_name", label: "Customer" },
  { k: "sale_price", label: "Sale", t: "money" }, { k: "purchase_price", label: "Cost", t: "money" },
  { k: "profit_loss", label: "Profit", t: "profit" }, { k: "profit_loss_percent", label: "P %", t: "pct" },
  { k: "vendor_name", label: "Vendor" }];
const byLine = reports.saleWiseColumns(saleWise, reportLabels);
assert.deepStrictEqual(byLine.map(c => [c.k, c.label, c.t]), [
  ["sale_date", "Date", "date"], ["invoice_id", "Invoice", undefined], ["item_name", "Product", "text"],
  ["serial_note", "Serial", "text"], ["customer_name", "Customer", "text"], ["quantity", "Quantity", "int"],
  ["sale_price", "Sale", "money"], ["purchase_price", "Cost", "money"], ["profit_loss", "Profit", "profit"],
  ["profit_loss_percent", "P %", "pct"], ["vendor_name", "Vendor", "text"]]);
assert.ok(!byLine.some(c => c.k === "serial_number"), "Sale-wise Profit keeps a serial number column");
assert.strictEqual(saleWise[1].t, undefined, "the page's own columns were changed in place");
// A text cell is escaped; every other cell is drawn by the page.
const cell = reports.textCell((column, value) => `page:${column.k}:${value}`);
assert.strictEqual(cell({ k: "serial_note", t: "text" }, `<img src=x onerror="a('1')">&`),
                   "<td>&lt;img src=x onerror=&quot;a(&#39;1&#39;)&quot;&gt;&amp;</td>");
assert.strictEqual(cell({ k: "serial_note", t: "text" }, null), "<td>—</td>");
assert.strictEqual(cell({ k: "serial_note", t: "text" }, ""), "<td>—</td>");
assert.strictEqual(cell({ k: "quantity", t: "int" }, 5), "page:quantity:5");
// Stock Worth's totals: counts and amounts of every line added up in the table's own columns, the
// prices of one piece left blank, exact to the paisa; nothing for any other report.
const worthRows = [
  { item_name: "A10", quantity: "7", bill_id: 3, bill_date: "2025-12-10", pieces: 5, purchase_price: "32000.00",
    final_cost_per_piece: "32100.00", purchase_value: "160000.00", linked_expenses: "500.10", final_cost: "160500.10" },
  { item_name: "", quantity: "", bill_id: 4, bill_date: "2025-12-11", pieces: 2, purchase_price: "0.10",
    final_cost_per_piece: "0.30", purchase_value: "0.20", linked_expenses: "0.20", final_cost: "0.40" },
  { item_name: "COVER", quantity: "2", bill_id: 3, bill_date: "2025-12-10", pieces: 2, purchase_price: "500.00",
    final_cost_per_piece: "600.00", purchase_value: "1000.00", linked_expenses: "0", final_cost: "1000.00" }];
assert.deepStrictEqual(reports.worthTotals(worthRows, "Total"),
                       ["Total", "9", "", "", "9", "", "", "161000.20", "500.30", "161500.50"]);
assert.deepStrictEqual(reports.worthTotals(worthRows.map(r => ({ item_name: r.item_name, quantity: r.quantity,
  bill_id: r.bill_id, bill_date: r.bill_date, pieces: r.pieces, purchase_price: r.purchase_price,
  purchase_value: r.purchase_value })), "کل"), ["کل", "9", "", "", "9", "", "161000.20"]);
assert.strictEqual(reports.worthTotals([{ item_name: "A10", quantity_in_stock: 7 }], "Total"), null);
assert.strictEqual(reports.worthTotals([], "Total"), null);
// The tag sends every label the script uses, and the two pages load it once, after their own scripts.
const reportsScript = read("static", "js", "auto_serial_reports.js");
for (const key of new Set((reportsScript.match(/labels\.(\w+)/g) || []).map(found => found.slice(7)))) {
  assert.ok(tags.includes(`"${key}": gettext_noop(`), `the server sends no report label ${key}`);
}
assert.ok(read("templates", "auto_serials", "reports.html").includes("js/auto_serial_reports.js"));
assert.ok(reportsScript.includes("root.renderTable = function (rows)")
          && reportsScript.includes("root.selectReport = function () { drop();")
          && reportsScript.includes('foot.className = "auto-serial-totals"')
          && reportsScript.includes('foot.hidden = Boolean(document.querySelector("#reportBody tr.filtered-out"))'));
const stockPage = read("templates", "display_report_templates", "stock_reports_template.html");
assert.strictEqual((stockPage.match(/{% auto_serials_reports /g) || []).length, 1);
assert.ok(stockPage.includes(`<script src="{% static 'js/stock_reports.js' %}"></script>{% auto_serials_reports "stock" %}\n`));
const salesPage = read("templates", "sales_reports_templates", "sales_reports_template.html");
assert.strictEqual((salesPage.match(/{% auto_serials_reports /g) || []).length, 1);
assert.ok(salesPage.includes(`<script src="{% static 'js/sales_reports.js' %}"></script>{% auto_serials_reports "sales" %}`));
assert.ok(salesPage.includes("{% load static i18n auto_serials_ui %}"));
// The Income Statement with the cost of the goods sold, drawn as the monthly reports page draws its own.
const incomeLabels = { cogs: "Cost of Goods Sold", cogs_gross: "Cost of Pieces Sold",
                       cogs_returns: "Less: Cost of Pieces Returned", total_cogs: "Total Cost of Goods Sold",
                       profit_formula: "(Sales − Cost of Goods Sold − Expenses)" };
const income = { from_date: "2025-12-01", to_date: "2025-12-31", cost_basis: "sold", sales_gross: 280900,
                 sales_returns: 80000, total_sales: 200900, cogs_gross: 214500, cogs_returns: 64000,
                 total_cogs: 150500, gross_profit: 50400, expenses: [{ category: "Freight <b>", amount: 1300 }],
                 total_expenses: 1300, profit_loss: 49100 };
assert.deepStrictEqual(reports.incomeSections(income, incomeLabels, text => "~" + text), [
  { title: "~Sales", rows: [["~Gross Sales", 280900, ""], ["~Less: Sales Returns", 80000, "less"],
                            ["~Total Sales", 200900, "sub"]] },
  { title: "Cost of Goods Sold", rows: [["Cost of Pieces Sold", 214500, ""],
                                        ["Less: Cost of Pieces Returned", 64000, "less"],
                                        ["Total Cost of Goods Sold", 150500, "sub"], ["~Gross Profit", 50400, "sub"]] }]);
const page = { gettext: text => text, fmt: value => Number(value).toFixed(2), fmtDate: value => value, pdf: true };
const drawn = reports.incomeHtml(income, incomeLabels, page);
assert.ok(drawn.includes("<td>Less: Cost of Pieces Returned</td><td style=\"text-align:end\">(64000.00)</td>")
          && drawn.includes('<tr class="mpr-subtotal"><td>Gross Profit</td><td style="text-align:end">50400.00</td></tr>')
          && drawn.includes("<td>Freight &lt;b&gt;</td><td style=\"text-align:end\">1300.00</td>")
          && drawn.includes("Net Profit (Sales − Cost of Goods Sold − Expenses)")
          && drawn.includes('id="mpr-income-card"') && drawn.includes("mprPdfIncome()")
          && !drawn.includes("Purchases"), drawn);
assert.ok(reports.incomeHtml({ ...income, profit_loss: -5 }, incomeLabels, { ...page, pdf: false }).includes("mpr-loss")
          && !reports.incomeHtml(income, incomeLabels, { ...page, pdf: false }).includes("mprPdfIncome()"));
const monthlyPage = read("templates", "display_report_templates", "monthly_reports_template.html");
assert.strictEqual((monthlyPage.match(/{% auto_serials_reports /g) || []).length, 1);
assert.ok(monthlyPage.includes(`<script src="{% static 'js/monthly_reports.js' %}"></script>{% auto_serials_reports "monthly" %}\n`)
          && monthlyPage.includes("{% load static i18n auto_serials_ui %}"));
// The functions and value the script stands in for or reads are the monthly page's own globals.
const monthlyScript = read("static", "js", "monthly_reports.js");
for (const own of [/^function mprRenderIncome\(data\) \{/m, /^function mprPdfIncome\(\) \{/m, /^function mprFmt\(num\) \{/m,
                   /^function mprFmtDate\(str\) \{/m, /^let _mprLastData /m, /mprRenderIncome\(data\);/]) {
  assert.ok(own.test(monthlyScript), String(own));
}

// The globals the script reshapes are the sales page's own.
const salesScript = read("static", "js", "sales_reports.js");
assert.ok(/^const REPORTS = \{/m.test(salesScript) && /^function fmtCell\(c, v\) \{/m.test(salesScript)
          && /sale_wise:\s*\{/.test(salesScript));
assert.ok(!/AS-\d/.test(reportsScript), "the reports script names a generated serial");

// ── The Detailed Ledger by item ────────────────────────────────────────────
const ledgerScript = read("static", "js", "detailed_ledger2.js");
assert.ok(ledgerScript.includes('d.by_item ? "" :') && /const byItem\s+= !!inv\.by_item;/.test(ledgerScript)
          && /const isSaleRet\s+= type === "Sale Return" && !byItem;/.test(ledgerScript)
          && ledgerScript.includes("d.by_item ? invoiceItemsTable(d.items) : srItemsTable(d.items)")
          && ledgerScript.includes("d.by_item ? invoiceItemsTable(d.items) : prItemsTable(d.items)"));

console.log("automatic serials browser checks passed");
