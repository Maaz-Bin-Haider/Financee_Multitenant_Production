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
// Alerts go through the shared helper, and nothing is written into the page as markup.
for (const script of [boxScript, listScript]) {
  assert.ok(!script.includes("Swal.") && !script.includes("innerHTML") && !script.includes("alert("));
}

console.log("PASS: stock locations browser helpers");
