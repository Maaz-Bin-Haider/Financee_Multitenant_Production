#!/usr/bin/env node
/* Items kept by quantity in the browser, for a company that keeps the rest by serial number: what a
   line by quantity sends and the problems it shows instead, which typed serials are kept for the
   system, the stock a sale line is shown, and that the item, purchase, opening stock and shipping
   scripts call in only when the matching script is on the page. */
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const root = path.join(__dirname, "..");
const lines = require(path.join(root, "static", "js", "auto_serial_items.js"));
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");
const count = (text, part) => text.split(part).length - 1;

const labels = {
  quantity_problem: "Whole quantity for %(item)s.",
  price_problem: "Price for %(item)s.",
  cost_problem: "Cost for %(item)s.",
};

// ── One line by quantity ───────────────────────────────────────────────────
assert.strictEqual(lines.readLine({ name: "CABLE", qty: "", price: " " }, false, labels), null);
assert.deepStrictEqual(lines.readLine({ name: " CABLE ", qty: " 50 ", price: "300" }, false, labels),
                       { line: { item_name: "CABLE", qty: 50, unit_price: 300, serials: [] } });
assert.strictEqual(lines.readLine({ name: "CABLE", qty: "10000", price: "0.5" }, false, labels).line.qty, 10000);
for (const qty of ["0", "10001", "2.5", "-1", "1e3", "two", ""]) {
  assert.deepStrictEqual(lines.readLine({ name: "CABLE", qty, price: "10" }, false, labels),
                         { problem: "Whole quantity for CABLE.", box: "qty" }, qty);
}
for (const price of ["0", "-1", "", "abc", "Infinity"]) {
  assert.deepStrictEqual(lines.readLine({ name: "CABLE", qty: "1", price }, false, labels),
                         { problem: "Price for CABLE.", box: "price" }, price);
}
// An opening stock load takes a cost of zero, never a negative one.
assert.deepStrictEqual(lines.readLine({ name: "CABLE", qty: "2", price: "0" }, true, labels),
                       { line: { item_name: "CABLE", qty: 2, unit_price: 0, serials: [] } });
assert.deepStrictEqual(lines.readLine({ name: "CABLE", qty: "2", price: "-1" }, true, labels),
                       { problem: "Cost for CABLE.", box: "price" });
assert.strictEqual(lines.fill("%(in_stock)s in stock, %(sold)s sold", { in_stock: 3, sold: 1 }), "3 in stock, 1 sold");
assert.strictEqual(lines.fill("%(missing)s", {}), "%(missing)s");
assert.strictEqual(lines.nameKey("  usb Cable "), "USB CABLE");
assert.deepStrictEqual(["12", " 7 ", "0", "1.5", "-3", "x", "", null].map(lines.wholeQuantity), [12, 7, 0, 0, 0, 0, 0, 0]);
assert.strictEqual(lines.MAX_QTY, 10000);

// ── Serials kept for the system ────────────────────────────────────────────
for (const typed of ["AS-0000000001", " as-1234567890 ", "As-9999999999"]) assert.strictEqual(lines.reserved(typed), true, typed);
for (const typed of ["AS-123456789", "AS-12345678901", "XAS-0000000001", "AS 0000000001", "IMEI-1", "", null]) {
  assert.strictEqual(lines.reserved(typed), false, String(typed));
}

// ── Stock shown under a sale line by quantity ──────────────────────────────
const stock = { CABLE: 5, CASE: 1, GLASS: 0 };
assert.deepStrictEqual(lines.stockHints([{ name: "cable", qty: "3" }, { name: "", qty: "" }], stock),
                       [{ key: "in_stock", count: 5, short: false }, null]);
// Two lines of one item are counted together.
assert.deepStrictEqual(lines.stockHints([{ name: "CABLE", qty: "3" }, { name: "cable ", qty: "3" }], stock),
                       [{ key: "over_stock", count: 5, short: true }, { key: "over_stock", count: 5, short: true }]);
// An item kept by serial number, or not known, says nothing here.
assert.deepStrictEqual(lines.stockHints([{ name: "PHONE", qty: "1" }], stock), [null]);
// A known item with none in stock says so as soon as it is chosen.
assert.deepStrictEqual(lines.stockHints([{ name: "glass", qty: "" }], stock), [{ key: "in_stock", count: 0, short: true }]);
// A reopened invoice may keep what it holds on top of what is in stock.
assert.deepStrictEqual(lines.stockHints([{ name: "CABLE", qty: "7" }], stock, { CABLE: 4 }),
                       [{ key: "more_in_stock", count: 5, short: false }]);
assert.deepStrictEqual(lines.stockHints([{ name: "CABLE", qty: "10" }], stock, { CABLE: 4 }),
                       [{ key: "over_stock", count: 9, short: true }]);
const list = [{ item_name: "GLASS", in_stock: 0 }, { item_name: "CABLE", in_stock: 5 }, { item_name: "CASE", in_stock: 1 }];
const offered = (typed, held) => lines.stockOffers(list, typed, held)
  .map((o) => `${o.item_name}: ${o.key} ${o.count}${o.none ? " none" : ""}`);
assert.deepStrictEqual(offered(""), ["CABLE: in_stock 5", "CASE: in_stock 1", "GLASS: in_stock 0 none"]);
assert.deepStrictEqual(offered(" ca "), ["CABLE: in_stock 5", "CASE: in_stock 1"]);
assert.deepStrictEqual(offered("zzz"), []);
assert.deepStrictEqual(offered("gl", { GLASS: 2 }), ["GLASS: more_in_stock 0"]);

// ── The screens call in only when the script is on the page ────────────────
const script = read("static", "js", "auto_serial_items.js");
// Outside a page with the company's data the script adds nothing to the window.
assert.ok(script.includes('const node = document.getElementById("auto-serial-items-data");\n  if (!node) return;'));
assert.ok(script.includes("root.AutoSerialItems = {"));
// The only serial pattern it holds is the look it refuses to take as a typed serial.
assert.strictEqual(count(script, "AS-"), 2);

const purchase = read("static", "js", "purchasing_script.js");
for (const hook of [
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) { calculateTotal(); return; }",
  "if (window.AutoSerialItems) AutoSerialItems.row(row, null, calculateTotal);",
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) {\n      // A line of an item kept by quantity sends its quantity",
  "if (window.AutoSerialItems) AutoSerialItems.row(row, item, calculateTotal);",
  'if (window.AutoSerialItems && AutoSerialItems.reserved(snInput.value)) status = "not_allowed";',
]) assert.strictEqual(count(purchase, hook), 1, hook);
// Every other mention of the script stands behind one of those checks: inside the branch of a line
// by quantity, and where the status only the script sets is drawn.
const unchecked = (text) => text.split("\n").filter((line) => line.includes("AutoSerialItems") && !line.includes("window.AutoSerialItems")
                                                             && !line.trim().startsWith("//")).map((line) => line.trim());
assert.deepStrictEqual(unchecked(purchase), ['tagEl.textContent = AutoSerialItems.text("not_allowed");',
                                             "const counted = AutoSerialItems.line(row);"]);

const opening = read("static", "js", "opening_stock_page.js");
for (const hook of [
  ": (window.AutoSerialItems && AutoSerialItems.counted(row)) ? AutoSerialItems.quantity(row)",
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) { calculateTotal(); return; }",
  "if (window.AutoSerialItems) AutoSerialItems.row(row, null, calculateTotal);",
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) {\n        // A line of an item kept by quantity sends its quantity",
  ": (window.AutoSerialItems && it.by_quantity) ? AutoSerialItems.stockLine(it)",
  'if (window.AutoSerialItems && AutoSerialItems.reserved(snInput.value)) status = "not_allowed";',
]) assert.strictEqual(count(opening, hook), 1, hook);

assert.deepStrictEqual(unchecked(opening), [
  'case "not_allowed": snInput.classList.add("dup-self"); tagEl.textContent = AutoSerialItems.text("not_allowed"); tagEl.classList.add("tag-dup"); break;',
  "const counted = AutoSerialItems.line(row);"]);

const shipping = read("static", "js", "landed_cost_purchase.js");
assert.ok(shipping.includes("const byQuantity = !!window.AutoSerialItems && AutoSerialItems.counted(row);")
          && shipping.includes("if (saved && window.AutoSerialItems && AutoSerialItems.counted(element)) {"));
assert.deepStrictEqual(unchecked(shipping), ["const pieces = !(named && priced) ? 0 : byQuantity ? AutoSerialItems.quantity(row)",
                                             "input.value = AutoSerialItems.savedRate(saved, element, rows().indexOf(element));"]);

// The sale screen: a line by quantity is added with a button of its own, counted by what is typed,
// sent as item, quantity and price, and drawn again when its invoice is reopened.
const sales = read("static", "js", "sales_script.js");
for (const hook of [
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) { calculateTotal(); return; }",
  "if (window.AutoSerialItems && AutoSerialItems.counted(row)) {\n      // An item kept by quantity: item, quantity and price",
  "      else updateQty(row);\n      // A reopened line of an item kept by quantity is drawn as one, with its quantity.\n"
  + "      if (window.AutoSerialItems && item.by_quantity) AutoSerialItems.row(row, item, calculateTotal);",
  'if (window.AutoSerialItems) AutoSerialItems.saleButton(document.querySelector(".btn-add-item"), () => addItemRow(false));',
]) assert.strictEqual(count(sales, hook), 1, hook);
assert.deepStrictEqual(unchecked(sales), ["const typed = AutoSerialItems.line(row);"]);
// A new line of the sale screen stays a line that waits for a serial: only the button makes one by quantity.
assert.ok(!sales.includes("AutoSerialItems.row(row, null"));
assert.ok(script.includes("function saleRow(rowEl, saved, onChange) {\n    if (saved && !saved.by_quantity) return;")
          && script.includes('button.id = "autoSerialItemsAdd";'));
const salePage = read("templates", "sale_templates", "sale_template.html");
assert.ok(salePage.includes('        {% auto_serial_items_lines "sale" %}<div id="items"></div>{% auto_serials_lines "sale" %}')
          && count(salePage, "{% auto_serial_items_lines ") === 1
          && salePage.includes("auto_serials_ui auto_serial_items_ui %}"));

// The return screens: lines of invoice (or bill), item and quantity under the screens' serial rows.
const returns = require(path.join(root, "static", "js", "auto_serial_items_returns.js"));
const returnLabels = { choose_line: "Choose a sale invoice and item for every line.",
                       line_problem: "Enter a whole quantity from 1 to 10,000 for %(item)s." };
const typedRows = [{ number: "7", item: "CABLE", qty: "2" }, { number: "", item: "", qty: "" },
                   { number: "9", item: "CASE", qty: "1" }];
assert.deepStrictEqual(returns.collectReturn(typedRows, returnLabels, "invoice_id"),
                       { items: [{ item_name: "CABLE", qty: 2, invoice_id: 7 }, { item_name: "CASE", qty: 1, invoice_id: 9 }],
                         problem: null });
// A return may have no line by quantity at all: its typed serials are the screen's own.
assert.deepStrictEqual(returns.collectReturn([{ number: "", item: "", qty: "" }], returnLabels, "bill_id"),
                       { items: [], problem: null });
assert.strictEqual(returns.collectReturn([{ number: "", item: "", qty: "3" }], returnLabels, "invoice_id").problem,
                   returnLabels.choose_line);
for (const qty of ["0", "1.5", "-2", "abc", "10001", ""]) {
  assert.strictEqual(returns.collectReturn([{ number: "7", item: "CABLE", qty }], returnLabels, "invoice_id").problem,
                     "Enter a whole quantity from 1 to 10,000 for CABLE.", qty);
}
// Two rows of one invoice and item are counted together against what can come back.
const canReturn = [{ number: 7, item_name: "CABLE", returnable: 4 }, { number: 9, item_name: "CASE", returnable: 2 }];
assert.deepStrictEqual(returns.returnHints([{ number: "7", item: "cable", qty: "3" }, { number: "7", item: "CABLE", qty: "2" },
                                            { number: "9", item: "CASE", qty: "2" }, { number: "", item: "", qty: "" }], canReturn),
                       [{ key: "over_returnable", count: 4, short: true }, { key: "over_returnable", count: 4, short: true },
                        { key: "returnable", count: 2, short: false }, null]);
// A line comes to its quantity at its price; a reopened line at several prices keeps what it came to
// while its quantity is unchanged.
assert.strictEqual(returns.lineAmount({ qty: "3", price: "450" }), 1350);
assert.strictEqual(returns.lineAmount({ qty: "3", price: "", savedQty: "3", savedAmount: "1370" }), 1370);
assert.strictEqual(returns.lineAmount({ qty: "2", price: "", savedQty: "3", savedAmount: "1370" }), 0);
assert.deepStrictEqual(returns.matchChoices([{ number: 7, date: "2025-12-10", item_name: "CABLE", label: "Invoice #7" },
                                             { number: 9, date: "2025-12-11", item_name: "CASE", label: "Invoice #9" }],
                                            "#9 case").map((choice) => choice.number), [9]);
// A request gains the lines and the party only when the return has lines by quantity.
assert.deepStrictEqual(returns.withLines({ serials: ["A"], return_id: "" }, [], "X"), { serials: ["A"], return_id: "" });
assert.deepStrictEqual(returns.withLines({ serials: [], return_id: "" }, [{ invoice_id: 7, item_name: "CABLE", qty: 1 }], "X"),
                       { serials: [], return_id: "", lines: [{ invoice_id: 7, item_name: "CABLE", qty: 1 }], party_name: "X" });

const returnScript = read("static", "js", "auto_serial_items_returns.js");
// Outside a return page with the company's data the script adds nothing to the window, and it never
// holds a serial pattern: no piece by quantity reaches a return screen.
assert.ok(returnScript.includes('const node = document.getElementById("auto-serial-items-return-data");')
          && returnScript.includes("if (!node || !serials) return;")
          && returnScript.includes("root.AutoSerialItemReturns = {") && count(returnScript, "AS-") === 0);
const returnHooks = [
  "  if (window.AutoSerialItemReturns) AutoSerialItemReturns.totals(total);\n}",
  "  for (let i = 0; i < 3; i++) addSerial(false);\n  if (window.AutoSerialItemReturns) AutoSerialItemReturns.start(updateCount);",
  "const byQuantity = window.AutoSerialItemReturns ? AutoSerialItemReturns.lines() : null;",
  'if (byQuantity && byQuantity.items.length && action !== "delete") payload.lines = byQuantity.items;',
  "(!window.AutoSerialItemReturns || AutoSerialItemReturns.same(payload.lines)) &&",
  'doc.text(window.AutoSerialReturns ? AutoSerialReturns.text("pdf_total") : window.AutoSerialItemReturns ? AutoSerialItemReturns.text("pdf_total") : financeeGettext("Total Serials:"), margin, y);',
  "  else {\n    // A return of lines by quantity alone has no typed serial to list.\n"
  + "    if (!(window.AutoSerialItemReturns && AutoSerialItemReturns.only())) {",
  "if (window.AutoSerialItemReturns) y = AutoSerialItemReturns.pdfTable(doc, margin, W, y);",
];
const uncheckedReturns = (text) => text.split("\n").filter((line) => line.includes("AutoSerialItemReturns")
  && !line.includes("window.AutoSerialItemReturns") && !line.trim().startsWith("//")).map((line) => line.trim());
const saleReturn = read("static", "js", "sale_return_script.js");
for (const hook of returnHooks.concat([
  "if (window.AutoSerialItemReturns) AutoSerialItemReturns.render(data, postedWalkInRefunds.length > 0);",
  "|| (window.AutoSerialItemReturns && !AutoSerialItemReturns.same(payload.lines))",
  "if (payload.lines) { preview.lines = payload.lines; preview.party_name = payload.party_name; }",
  "if (serials.length === 0 && !(byQuantity && byQuantity.items.length)) {",
])) assert.strictEqual(count(saleReturn, hook), 1, hook);
assert.deepStrictEqual(uncheckedReturns(saleReturn), []);
const purchaseReturn = read("static", "js", "purchase_return_script.js");
for (const hook of returnHooks.concat([
  "if (window.AutoSerialItemReturns) AutoSerialItemReturns.render(data, false);",
  "if (!autoLines && serials.length === 0 && !(byQuantity && byQuantity.items.length)) {",
])) assert.strictEqual(count(purchaseReturn, hook), 1, hook);
assert.deepStrictEqual(uncheckedReturns(purchaseReturn), []);
// The list of payments a return releases is asked for with the lines by quantity too.
const releases = read("static", "js", "invoice_allocation_return.js");
assert.ok(releases.includes("body: JSON.stringify(window.AutoSerialItemReturns\n"
  + "                    ? AutoSerialItemReturns.withLines({serials, return_id: returnId}) : {serials, return_id: returnId}),"));
for (const [folder, file, screen] of [["sale_return_templates", "sale_return_template.html", "sale_return"],
                                      ["purchase_return_templates", "purchase_return_template.html", "purchase_return"]]) {
  const page = read("templates", folder, file);
  // After the serial rows, at the end of the card's body, in front of its closing tag on that line.
  assert.ok(page.includes('<div class="return-serial-section" id="serials"></div>{% auto_serials_lines "' + screen
                          + '" %}\n\n      {% load auto_serial_items_ui %}{% auto_serial_items_lines "' + screen
                          + '" %}</div><!-- /.sale-card-body -->\n')
            && count(page, "{% auto_serial_items_lines ") === 1, file);
}

// The tags stand on the pages once each, in front of the lines, on their line.
const purchasePage = read("templates", "purchase_templates", "purchasing_template.html");
assert.ok(purchasePage.includes('        {% auto_serial_items_lines "purchase" %}<div id="items"></div>{% auto_serials_lines "purchase" %}\n')
          && count(purchasePage, "{% auto_serial_items_lines ") === 1
          && purchasePage.includes("auto_serials_ui auto_serial_items_ui %}"));
const openingPage = read("templates", "opening_stock_templates", "opening_stock_template.html");
assert.ok(openingPage.includes('      {% auto_serial_items_lines "opening" %}<div id="items"></div>{% auto_serials_lines "opening" %}\n')
          && count(openingPage, "{% auto_serial_items_lines ") === 1
          && openingPage.includes("auto_serials_ui auto_serial_items_ui %}"));
const itemsPage = read("templates", "items_templates", "items.html");
assert.ok(itemsPage.includes('{% auto_serial_items_choice "add" %}') && itemsPage.includes('{% auto_serial_items_choice "update" %}')
          // The page's own script is written to only for such a company: for any other it is what it was.
          && itemsPage.includes('document.getElementById("upd_brand").value = item.brand || "";{% auto_serial_items_script "fill" %}\n')
          && itemsPage.includes('"<td><strong>" + esc(it.item_name) + "</strong>{% auto_serial_items_script "badge" %}</td>" +')
          && !itemsPage.includes("AutoSerialItemChoice"));
const tags = read("auto_serial_items", "templatetags", "auto_serial_items_ui.py");
assert.ok(tags.includes('"fill": "\\n    if (window.AutoSerialItemChoice) AutoSerialItemChoice.fill(item);"')
          && tags.includes(`"badge": '" + (window.AutoSerialItemChoice ? AutoSerialItemChoice.badge(it) : "") + "'`));
// On a line of the form that is there for every company, so no line is added for the others.
assert.ok(read("templates", "items_templates", "add_new_item.html").includes('">{% auto_serial_items_choice "page" %}\n')
          && read("templates", "items_templates", "update_item.html").includes('">{% auto_serial_items_choice "page" item %}\n'));
// The choice in a form: two radios under one name, by serial number first.
const choice = read("templates", "auto_serial_items", "choice.html");
assert.ok(choice.indexOf('value="serial"') < choice.indexOf('value="quantity"') && count(choice, 'name="stock_kept"') === 2);

// ── Reports ────────────────────────────────────────────────────────
// Each report page loads the tag once, on the line before the page ends, after the tag of the
// reports by item. For any other company both render nothing, but on the monthly page the first
// one brings every company its Income Statement by cost of goods sold, and the second nothing.
for (const [file, page, script] of [
  [["templates", "display_report_templates", "stock_reports_template.html"], "stock", "stock_reports.js"],
  [["templates", "sales_reports_templates", "sales_reports_template.html"], "sales", "sales_reports.js"],
  [["templates", "display_report_templates", "monthly_reports_template.html"], "monthly", "monthly_reports.js"],
]) {
  const text = read(...file);
  assert.ok(text.includes(`<script src="{% static 'js/${script}' %}"></script>{% auto_serials_reports "${page}" %}\n\n`
                          + `{% load auto_serial_items_ui %}{% auto_serial_items_reports "${page}" %}{% endblock body %}`)
            && count(text, "{% auto_serial_items_reports ") === 1, page);
}
// The tag draws with the script and the column names of the reports by item and line.
assert.ok(tags.includes('render_to_string("auto_serials/reports.html", {"page_data": page_data}, request=request)')
          && tags.includes("if request is None or page not in REPORT_PAGES or page == \"monthly\" or not auto_serial_items_enabled(request):"));
// A share of a bill's expense: a serial for a piece kept by serial number, a quantity for a line.
const attach = read("static", "js", "landed_cost.js");
assert.ok(attach.includes('else { cell(row, share.serial || (share.qty ? "× " + share.qty : "")); cell(row, share.item_name); }'));
const attachPage = read("templates", "landed_cost", "entry.html");
assert.strictEqual(count(attachPage, "{% if auto_serials or auto_serial_items %}"), 3);
assert.ok(attachPage.includes('{% if auto_serials %}{% translate "Bill number, vendor or date" %}')
          && attachPage.includes("{% if not auto_serials %}<section"));

console.log("items kept by quantity browser checks passed");
