#!/usr/bin/env node
/* Automatic serials in the browser: what a line of item, quantity and price
   sends, the problems it shows instead, the stock a sale line is shown, and that
   the purchase, opening stock and sale scripts call in only when the item lines'
   script is on the page. */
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

// A sale line's serial note is sent trimmed, and only when one is typed.
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", note: "  SN-77 " }, false, labels),
                       { line: { item_name: "A10", qty: 2, unit_price: 5, note: "SN-77" } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", note: "   " }, false, labels),
                       { line: { item_name: "A10", qty: 2, unit_price: 5 } });
assert.deepStrictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", note: "x".repeat(201) }, false, labels),
                       { problem: "Note too long." });
assert.strictEqual(lines.readLine({ name: "A10", qty: "2", price: "5", note: "x".repeat(200) }, false, labels).line.note.length, 200);
// A note alone still needs its item.
assert.deepStrictEqual(lines.readLine({ name: "", qty: "", price: "", note: "SN-1" }, false, labels),
                       { problem: "Choose an item for every line." });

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

// ── A serial note on the sale PDF ─────────────────────────────────────────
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

console.log("automatic serials browser checks passed");
