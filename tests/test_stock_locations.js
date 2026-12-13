#!/usr/bin/env node
/* Stock locations in the browser: what the Location box on a bill shows and
   sends, what the locations list offers for each location, and that the
   screens' own scripts call in only when the box is on the page. */
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const root = path.join(__dirname, "..");
const box = require(path.join(root, "static", "js", "stock_location_bill.js"));
const list = require(path.join(root, "static", "js", "stock_locations.js"));
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");

const labels = { inactive: "%(name)s (inactive)", locked: "Serial %(serial)s of this bill has been shipped." };
const active = [{ id: 1, name: "Main warehouse" }, { id: 2, name: "Shop" }];

// ── The Location box ───────────────────────────────────────────────────────
// A new bill shows the default for new bills, free to change.
assert.deepStrictEqual(box.view(active, null, 2, labels),
                       { options: active, value: 2, locked: false, note: "" });
// Without a usable default it shows the first location; with no locations, none.
assert.strictEqual(box.view(active, null, 9, labels).value, 1);
assert.strictEqual(box.view(active, null, null, labels).value, 1);
assert.deepStrictEqual(box.view([], null, null, labels), { options: [], value: null, locked: false, note: "" });
// A saved bill shows its own location, not the default.
assert.strictEqual(box.view(active, { location_id: 1, location: "Main warehouse", locked_by: null }, 2, labels).value, 1);
// A saved bill at a location that is no longer active still shows it, marked, and the active list is not changed.
const retired = box.view(active, { location_id: 7, location: "Old depot", locked_by: null }, 2, labels);
assert.deepStrictEqual(retired.options[2], { id: 7, name: "Old depot (inactive)" });
assert.strictEqual(retired.value, 7);
assert.strictEqual(active.length, 2);
// Once one of its serials has been shipped the box is fixed and says which serial.
const fixed = box.view(active, { location_id: 2, location: "Shop", locked_by: "SN-<1>" }, 1, labels);
assert.strictEqual(fixed.locked, true);
assert.strictEqual(fixed.note, "Serial SN-<1> of this bill has been shipped.");
// What a request carries: a number when the box is ready and free, otherwise nothing, so the bill stays as it is.
assert.strictEqual(box.chosen({ ready: true, locked: false, value: "2" }), 2);
for (const state of [{ ready: false, locked: false, value: "2" }, { ready: true, locked: true, value: "2" },
                     { ready: true, locked: false, value: "" }]) {
  assert.strictEqual(box.chosen(state), null, JSON.stringify(state));
}
assert.strictEqual(box.fill("%(a)s to %(b)s, %(a)s", { a: "x", b: "y" }), "x to y, x");

// ── The locations list ─────────────────────────────────────────────────────
const place = (over) => Object.assign({ id: 1, name: "A", active: true, default: false, starting: false }, over);
assert.deepStrictEqual(list.actions(place({})), ["rename", "make_default", "deactivate"]);
// The starting location and the default for new bills cannot be deactivated.
assert.deepStrictEqual(list.actions(place({ starting: true })), ["rename", "make_default"]);
assert.deepStrictEqual(list.actions(place({ default: true })), ["rename"]);
assert.deepStrictEqual(list.actions(place({ starting: true, default: true })), ["rename"]);
// An inactive location can be renamed or activated, and cannot become the default.
assert.deepStrictEqual(list.actions(place({ active: false })), ["rename", "activate"]);
assert.deepStrictEqual(list.tags(place({ starting: true, default: true })), ["starting", "default"]);
assert.deepStrictEqual(list.tags(place({})), []);
assert.strictEqual(list.tidy("  Main   ware house \n"), "Main ware house");
assert.strictEqual(list.tidy(null), "");

// ── On the pages ───────────────────────────────────────────────────────────
const boxScript = read("static", "js", "stock_location_bill.js");
const listScript = read("static", "js", "stock_locations.js");
const purchaseScript = read("static", "js", "purchasing_script.js");
const openingScript = read("static", "js", "opening_stock_page.js");
const boxTemplate = read("templates", "stock_locations", "bill_box.html");
const pageTemplate = read("templates", "stock_locations", "page.html");
const purchaseViews = read("stock_locations", "purchase.py");
const views = read("stock_locations", "views.py");

// Every call into the box is behind its own check that the box is on the page, and a delete sends no location.
assert.strictEqual((purchaseScript.match(/BillLocation\./g) || []).length, 2);
assert.strictEqual((purchaseScript.match(/window\.BillLocation/g) || []).length, 2);
assert.ok(purchaseScript.includes('if (window.BillLocation && action !== "delete") BillLocation.attach(payload);'));
assert.ok(purchaseScript.includes('if (window.BillLocation) BillLocation.load(data.purchase_invoice_id || "");'));
assert.strictEqual((openingScript.match(/BillLocation\./g) || []).length, 2);
assert.strictEqual((openingScript.match(/window\.BillLocation/g) || []).length, 2);
// The box renders in one place on each screen, on its neighbour's line, and brings its own script.
for (const template of [read("templates", "purchase_templates", "purchasing_template.html"),
                        read("templates", "opening_stock_templates", "opening_stock_template.html")]) {
  assert.strictEqual((template.match(/{% stock_location_bill_box /g) || []).length, 1);
  assert.ok(/<\/div>{% stock_location_bill_box "(purchase|opening)" %}\n/.test(template));
}
assert.ok(boxTemplate.includes("js/stock_location_bill.js") && boxTemplate.includes('json_script:"stock-location-bill-data"')
          && boxScript.includes('getElementById("stock-location-bill-data")'));
for (const hook of ["data-stock-location-bill", "data-stock-location-select", "data-stock-location-note"]) {
  assert.ok(boxTemplate.includes(hook) && boxScript.includes(hook), `the box has no ${hook}`);
}
for (const key of ["locations", "default_id", "lookup_url", "change_url", "labels"]) {
  assert.ok(boxScript.includes("config." + key) && purchaseViews.includes(`"${key}"`), `box data ${key}`);
}
for (const label of boxScript.match(/labels\.\w+/g)) {
  assert.ok(purchaseViews.includes(`"${label.slice(7)}": gettext_noop(`), `the server sends no ${label}`);
}
// The locations screen: the script reads what the page and the server give it.
for (const hook of ["data-stock-locations", "data-stock-location-rows", "data-stock-location-add"]) {
  assert.ok(pageTemplate.includes(hook) && listScript.includes(hook), `the screen has no ${hook}`);
}
assert.ok(pageTemplate.includes('json_script:"stock-locations-data"') && pageTemplate.includes("{% csrf_token %}")
          && listScript.includes('getElementById("stock-locations-data")'));
for (const key of ["locations", "can_manage", "save_url", "labels"]) {
  assert.ok(listScript.includes("config." + key) && views.includes(`"${key}"`), `screen data ${key}`);
}
for (const label of listScript.match(/labels\.\w+/g)) {
  assert.ok(views.includes(`"${label.slice(7)}": gettext_noop(`), `the server sends no ${label}`);
}
assert.ok(listScript.includes("labels[tag]"));

// ── Transfers ──────────────────────────────────────────────────────────────
const transfers = require(path.join(root, "static", "js", "stock_location_transfers.js"));
const transferScript = read("static", "js", "stock_location_transfers.js");
const transferViews = read("stock_locations", "transfers.py");

assert.strictEqual(transfers.fill("%(count)s of %(total)s %(missing)s", { count: 2, total: 0 }), "2 of 0 ");
// A sentence keeps its values apart from its words, whatever the language puts first.
assert.deepStrictEqual(transfers.phrase("%(date)s by %(user)s", { date: "2026-01-05", user: "amna" }),
                       [{ value: "2026-01-05" }, { text: " by " }, { value: "amna" }]);
assert.deepStrictEqual(transfers.phrase("Serial %(serial)s is at %(location)s.", { serial: "S1" }),
                       [{ text: "Serial " }, { value: "S1" }, { text: " is at " }, { value: "" }, { text: "." }]);
// A scanner sends a line per serial, a pasted list commas or tabs; a serial entered twice counts once, as first typed.
assert.deepStrictEqual(transfers.parseSerials(" A1 \r\nb2,B2;\tC3\n\n a1\n"), ["A1", "b2", "C3"]);
assert.deepStrictEqual(transfers.parseSerials(""), []);
assert.deepStrictEqual(transfers.parseSerials(null), []);
assert.deepStrictEqual(transfers.grouped([{ item_name: "B", serial: "1" }, { item_name: "A", serial: "2" },
                                          { item_name: "B", serial: "3" }]).map((group) => [group.item, group.lines.length]),
                       [["B", 2], ["A", 1]]);

// What stops a serial from shipping, in the order the server checks.
const here = { found: true, serial: "S1", item_name: "Phone", state: "in_stock", in_shipping: false, location_id: 1 };
assert.strictEqual(transfers.problem(here, 1), null);
assert.strictEqual(transfers.problem({ found: false, entered: "X" }, 1), "missing");
assert.strictEqual(transfers.problem({ ...here, state: "sold", in_shipping: true, location_id: 2 }, 1), "not_in_stock");
assert.strictEqual(transfers.problem({ ...here, in_shipping: true, location_id: 2 }, 1), "already_shipping");
assert.strictEqual(transfers.problem({ ...here, location_id: 2 }, 1), "elsewhere");
const sorted = transfers.checked([here, { ...here, serial: "S2" }, { ...here, serial: "S3", item_name: "Case" },
                                  { found: false, entered: "X" }, { ...here, serial: "S4", location_id: 2 }], 1);
assert.deepStrictEqual(sorted.ready.map((entry) => entry.serial), ["S1", "S2", "S3"]);
assert.deepStrictEqual(sorted.items, [{ item: "Phone", count: 2 }, { item: "Case", count: 1 }]);
assert.deepStrictEqual(sorted.problems.map((found) => found.code), ["missing", "elsewhere"]);
// Changing the From location re-sorts the same answer without asking again.
assert.deepStrictEqual(transfers.checked([here, { ...here, serial: "S4", location_id: 2 }], 2).ready.map((entry) => entry.serial),
                       ["S4"]);

// What one transfer offers, by what is left on it and what the user may do.
const moving = { waiting: 2, received: 0, dropped: 0, cancelled: 0, can_add: true };
const everything = { ship: true, receive: true };
assert.deepStrictEqual(transfers.steps(moving, everything), { receive: true, undo: false, cancel: true, add: true, edit: true });
assert.deepStrictEqual(transfers.steps(moving, { ship: false, receive: true }),
                       { receive: true, undo: false, cancel: false, add: false, edit: false });
assert.deepStrictEqual(transfers.steps(moving, { ship: true, receive: false }),
                       { receive: false, undo: false, cancel: true, add: true, edit: true });
assert.deepStrictEqual(transfers.steps(moving, {}), { receive: false, undo: false, cancel: false, add: false, edit: false });
assert.deepStrictEqual(transfers.steps({ waiting: 0, received: 3, dropped: 0, cancelled: 1, can_add: false }, everything),
                       { receive: false, undo: true, cancel: false, add: false, edit: true });
// A piece that left stock while in shipping can still be taken off its transfer.
assert.strictEqual(transfers.steps({ waiting: 0, received: 1, dropped: 1, can_add: false }, everything).cancel, true);
// The list says how many pieces are in each state only when they are not all in one.
assert.deepStrictEqual(transfers.mixed({ waiting: 4, received: 0, cancelled: 0, dropped: 0 }), []);
assert.deepStrictEqual(transfers.mixed({ waiting: 2, received: 1, cancelled: 1, dropped: 0 }),
                       [{ state: "in_shipping", count: 2 }, { state: "received", count: 1 }, { state: "cancelled", count: 1 }]);

const pieces = [{ serial: "A", state: "in_shipping" }, { serial: "B", state: "received" }, { serial: "C", state: "cancelled" },
                { serial: "D", state: "removed" }, { serial: "E", state: "returned" }];
const offered = transfers.steps({ waiting: 1, received: 1, dropped: 2, can_add: false }, everything);
assert.deepStrictEqual(pieces.map((line) => transfers.tickable(line, offered)), [true, true, false, true, true]);
assert.deepStrictEqual(pieces.map((line) => transfers.tickable(line, transfers.steps({ waiting: 1, received: 1, dropped: 2 },
                                                                                  { receive: true }))),
                       [true, true, false, false, false]);
const ticks = new Set(["A", "B", "C", "D"]);
assert.deepStrictEqual(transfers.picked(pieces, ticks, "receive"), ["A"]);
assert.deepStrictEqual(transfers.picked(pieces, ticks, "undo"), ["B"]);
assert.deepStrictEqual(transfers.picked(pieces, ticks, "cancel"), ["A", "D"]);

// A request sent again unchanged keeps its key; any change, or another transfer, gets a new one.
let made = 0;
const fresh = () => "key-" + (++made);
const firstSend = transfers.keyed(null, "/create/", { serials: ["A"] }, fresh);
assert.strictEqual(transfers.keyed(firstSend, "/create/", { serials: ["A"] }, fresh).key, "key-1");
assert.strictEqual(transfers.keyed(firstSend, "/create/", { serials: ["A", "B"] }, fresh).key, "key-2");
assert.strictEqual(transfers.keyed(firstSend, "/other/", { serials: ["A"] }, fresh).key, "key-3");
const uuid = transfers.newKey(Uint8Array.from({ length: 16 }, (_, index) => index * 17));
assert.strictEqual(uuid, "00112233-4455-4677-8899-aabbccddeeff");
assert.match(transfers.newKey(new Uint8Array(16).fill(255)), /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
// The receive date starts at today where the user is, not in UTC.
assert.strictEqual(transfers.localDay(new Date(2026, 0, 5, 23, 30)), "2026-01-05");

// The slip: who ships what to where, every serial that travels, and no price.
function paper() {
  const sheet = { texts: [], pages: 1 };
  for (const name of ["setFillColor", "rect", "setTextColor", "setFont", "setFontSize", "setDrawColor", "line"]) {
    sheet[name] = () => sheet;
  }
  sheet.splitTextToSize = (text) => [String(text)];
  sheet.addPage = () => { sheet.pages += 1; return sheet; };
  sheet.text = (text, x, y) => {
    for (const part of [].concat(text)) sheet.texts.push({ text: String(part), x: x, y: y, page: sheet.pages });
    return sheet;
  };
  return sheet;
}
const slipLabels = { slip_title: "STOCK TRANSFER SLIP", transfer: "Transfer", ship_date: "Ship date", from: "From location",
                     to: "To location", note: "Transfer note", slip_item: "ITEM", slip_serials: "SERIALS", slip_quantity: "QTY",
                     slip_total: "Total pieces: %(count)s", slip_sender: "Sent by", slip_receiver: "Received by" };
const sent = { transfer_no: "TR-7", ship_date: "2026-01-05", from: "Main warehouse", to: "Shop", note: "Weekly run",
               lines: [{ item_name: "Phone", serial: "P-1", state: "received" }, { item_name: "Phone", serial: "P-2", state: "in_shipping" },
                       { item_name: "Phone", serial: "P-3", state: "cancelled" }, { item_name: "Case", serial: "C-1", state: "in_shipping" }] };
assert.deepStrictEqual(transfers.slipItems(sent.lines), [{ item: "Phone", count: 2, serials: ["P-1", "P-2"] },
                                                         { item: "Case", count: 1, serials: ["C-1"] }]);
const slip = transfers.drawSlip(paper(), sent, slipLabels, "Review Beta").texts.map((entry) => entry.text);
for (const wanted of ["STOCK TRANSFER SLIP", "Review Beta", "Transfer: TR-7", "Ship date: 2026-01-05", "From location: Main warehouse",
                      "To location: Shop", "Transfer note: Weekly run", "Phone", "Case", "P-1", "P-2", "C-1", "Total pieces: 3",
                      "Sent by", "Received by"]) {
  assert.ok(slip.includes(wanted), `the slip has no "${wanted}"`);
}
assert.ok(!slip.includes("P-3"), "a cancelled piece is on the slip");
assert.ok(!slip.some((text) => /price|cost|amount|value/i.test(text)), "the slip names a price");
// After a right-to-left label the value is kept as written; a left-to-right label is left alone.
assert.strictEqual(transfers.labelled("Ship date", "2026-01-05"), "Ship date: 2026-01-05");
assert.strictEqual(transfers.labelled("भेजने की तारीख", "2026-01-05"), "भेजने की तारीख: 2026-01-05");
assert.strictEqual(transfers.labelled("بھیجنے کی تاریخ", "2026-01-05"), "بھیجنے کی تاریخ: \u200e2026-01-05");
// A long transfer runs over pages: every serial is printed once, inside the page.
const long = { ...sent, note: "", lines: Array.from({ length: 400 }, (_, index) => (
  { item_name: index < 250 ? "Phone" : "Case", serial: "LONG-SERIAL-NUMBER-" + String(index).padStart(4, "0"), state: "in_shipping" })) };
const longSlip = transfers.drawSlip(paper(), long, slipLabels, "");
assert.ok(longSlip.pages > 1);
assert.ok(longSlip.texts.every((entry) => entry.y > 0 && entry.y <= 290 && entry.x >= 0 && entry.x <= 210));
assert.strictEqual(new Set(longSlip.texts.filter((entry) => entry.text.startsWith("LONG-")).map((entry) => entry.text)).size, 400);
assert.ok(longSlip.texts.some((entry) => entry.text === "Total pieces: 400" && entry.page === longSlip.pages));
// The widest serials get a line each, so none is printed over its neighbour.
const wide = transfers.drawSlip(paper(), { ...sent, lines: [1, 2].map((n) => (
  { item_name: "Phone", serial: "W".repeat(60) + n, state: "in_shipping" })) }, slipLabels, "").texts
  .filter((entry) => entry.text.startsWith("W"));
assert.ok(wide[0].y !== wide[1].y && wide[0].x === wide[1].x);

// The transfers script reads what the page and the server give it.
for (const hook of ["data-stock-transfers", "data-stock-transfer-tabs", "data-stock-transfer-rows", "data-stock-transfer-more",
                    "data-stock-transfer-detail", "data-stock-transfer-new", "data-stock-transfer-form", "data-stock-transfer-check",
                    "data-stock-transfer-ship", "data-stock-transfer-start", "data-stock-transfer-stop"]) {
  assert.ok(pageTemplate.includes(hook) && transferScript.includes(hook), `the screen has no ${hook}`);
}
for (const field of ["from_id", "to_id", "ship_date", "note", "serials"]) {
  assert.ok(pageTemplate.includes(`name="${field}"`) && transferScript.includes("form.elements." + field), `form field ${field}`);
}
assert.ok(pageTemplate.includes("js/stock_location_transfers.js") && views.includes('"transfers": transfers'));
for (const key of new Set(transferScript.match(/\bdata\.\w+/g))) {
  assert.ok(transferViews.includes(`"${key.slice(5)}": `), `the page sends no ${key}`);
}
for (const label of new Set(transferScript.match(/labels\.\w+/g))) {
  assert.ok(transferViews.includes(`"${label.slice(7)}": `), `the server sends no ${label}`);
}
// Labels the script picks by a piece's state, a transfer's status or a serial's problem.
for (const label of ["in_shipping", "received", "cancelled", "removed", "returned", "sold", "dropped",
                     "missing", "not_in_stock", "already_shipping", "elsewhere"]) {
  assert.ok(transferViews.includes(`"${label}": gettext_noop(`), `the server sends no label ${label}`);
}
// The slip is offered only where the page loaded the PDF library, which it does only with the documents PDF switch.
assert.ok(/\{% if features\.pdf_export\.subs\.documents %\}<script src="[^"]+jspdf/.test(pageTemplate)
          && transferScript.includes("root.jspdf && root.jspdf.jsPDF"));
// Each write names its transfer in the address and carries a request key, except the date-and-note correction.
assert.ok(transferScript.includes('step !== "update"') && transferViews.includes('"update": (can_ship'));

// Alerts go through the shared helper, and nothing is written into the page as markup.
for (const script of [boxScript, listScript, transferScript]) {
  assert.ok(!script.includes("Swal.") && !script.includes("innerHTML") && !script.includes("alert("));
}

console.log("PASS: stock locations browser helpers");
