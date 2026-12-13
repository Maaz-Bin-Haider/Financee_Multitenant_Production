#!/usr/bin/env node
/* The attach screen's input helpers: money in whole paisa, the equal split
   offered for several serials, scanned serial lists and the change payload. */
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const lc = require(path.join(__dirname, "..", "static", "js", "landed_cost.js"));

// Money is read strictly and kept in whole paisa.
assert.strictEqual(lc.paisa("1000"), 100000);
assert.strictEqual(lc.paisa("333.34"), 33334);
assert.strictEqual(lc.paisa("0.5"), 50);
assert.strictEqual(lc.paisa(" 12.05 "), 1205);
assert.strictEqual(lc.paisa("0"), 0);
for (const bad of ["", "abc", "-1", "1.234", "1e3", ".5", "1,000", null, undefined, "1234567890123"]) {
  assert.strictEqual(lc.paisa(bad), null, `paisa(${JSON.stringify(bad)})`);
}
assert.strictEqual(lc.money(33334), "333.34");
assert.strictEqual(lc.money(5), "0.05");
assert.strictEqual(lc.money(100000), "1000.00");
assert.strictEqual(lc.shown(123456789), "1,234,567.89");
// Amounts that binary floating point cannot hold survive the round trip.
for (const text of ["0.10", "0.29", "1.15", "4.35", "1001.01", "999999999999.99"]) {
  assert.strictEqual(lc.money(lc.paisa(text)), text);
}

// One amount over several serials always adds up, and the first serials take the paisa left over.
assert.deepStrictEqual(lc.splitEqually(100000, 3), [33334, 33333, 33333]);
assert.deepStrictEqual(lc.splitEqually(300000, 2), [150000, 150000]);
assert.deepStrictEqual(lc.splitEqually(2, 3), [1, 1, 0]);
assert.deepStrictEqual(lc.splitEqually(0, 2), [0, 0]);
assert.deepStrictEqual(lc.splitEqually(100, 0), []);
assert.deepStrictEqual(lc.splitEqually(1.5, 2), []);
for (const [total, count] of [[100001, 7], [1, 9], [999999999999, 13], [12345, 1000]]) {
  const shares = lc.splitEqually(total, count);
  assert.strictEqual(shares.length, count);
  assert.strictEqual(shares.reduce((sum, share) => sum + share, 0), total);
  assert.ok(Math.max(...shares) - Math.min(...shares) <= 1);
}

// A scanner sends one serial per line; a pasted list may use commas, semicolons or tabs.
assert.deepStrictEqual(lc.parseSerials("A1\nB2\r\n\n  C3  \n"), ["A1", "B2", "C3"]);
assert.deepStrictEqual(lc.parseSerials("A1, B2;C3\tD4"), ["A1", "B2", "C3", "D4"]);
assert.deepStrictEqual(lc.parseSerials("a1\nA1\nA1 "), ["a1"], "a serial scanned twice counts once");
assert.deepStrictEqual(lc.parseSerials("IMEI 35 123"), ["IMEI 35 123"], "spaces inside a serial are kept");
assert.deepStrictEqual(lc.parseSerials(""), []);
assert.deepStrictEqual(lc.parseSerials(null), []);

// Only changed links are sent, each with the amount the screen showed.
const rows = [
  { target: "bill", id: "63", amount: "5000.00", initialAmount: "5000.00", method: "equal", initialMethod: "equal" },
  { target: "bill", id: "64", amount: "4000", initialAmount: "5000.00", method: "value", initialMethod: "equal" },
  { target: "bill", id: "65", amount: "700.00", initialAmount: "700.00", method: "value", initialMethod: "equal" },
  { target: "serial", serial: "S-1", amount: "0", initialAmount: "3000.00", method: "equal", initialMethod: "equal" },
  { target: "serial", serial: "S-2", amount: "250.5", initialAmount: "250.50", method: "equal", initialMethod: "equal" },
];
assert.deepStrictEqual(lc.changedLinks(rows), [
  { target: "bill", amount: "4000.00", expected: "5000.00", id: "64", share_method: "value" },
  { target: "bill", amount: "700.00", expected: "700.00", id: "65", share_method: "value" },
  { target: "serial", amount: "0.00", expected: "3000.00", serial: "S-1" },
]);
assert.deepStrictEqual(lc.changedLinks([rows[0]]), []);
assert.strictEqual(lc.changedLinks([{ ...rows[0], amount: "12.345" }]), null, "an unreadable amount stops the save");
assert.strictEqual(lc.changedLinks([{ ...rows[0], amount: "" }]), null);

// Attaching to a bill: one new link for the whole amount, never more than is left on the voucher.
assert.deepStrictEqual(lc.billLink({ id: 63 }, "5000", "value", 500000), {
  links: [{ target: "bill", id: 63, amount: "5000.00", share_method: "value", expected: "0.00" }] });
assert.deepStrictEqual(lc.billLink({ id: 63 }, "5000", "anything", 500000).links[0].share_method, "equal");
assert.deepStrictEqual(lc.billLink({ id: 63 }, "5000.01", "equal", 500000), { problem: "over" });
assert.deepStrictEqual(lc.billLink({ id: 63 }, "0", "equal", 500000), { problem: "enter_amount" });
assert.deepStrictEqual(lc.billLink({ id: 63 }, "abc", "equal", 500000), { problem: "enter_amount" });
assert.deepStrictEqual(lc.billLink(null, "10", "equal", 500000), { problem: "enter_amount" });

// Attaching to serials: nothing is sent while a serial is missing or has no amount.
const scanned = [{ serial: "S-1", amount: "1500.00" }, { serial: "S-2", amount: "1500" }];
assert.deepStrictEqual(lc.serialLinks(scanned, 0, 300000), { links: [
  { target: "serial", serial: "S-1", amount: "1500.00", expected: "0.00" },
  { target: "serial", serial: "S-2", amount: "1500.00", expected: "0.00" }] });
assert.deepStrictEqual(lc.serialLinks(scanned, 1, 300000), { problem: "fix_serials" });
assert.deepStrictEqual(lc.serialLinks([], 0, 300000), { problem: "no_serials" });
assert.deepStrictEqual(lc.serialLinks(scanned, 0, 299999), { problem: "over" });
assert.deepStrictEqual(lc.serialLinks([scanned[0], { serial: "S-3", amount: "" }], 0, 300000), { problem: "enter_amount" });
assert.deepStrictEqual(lc.serialLinks([scanned[0], { serial: "S-3", amount: "0" }], 0, 300000), { problem: "enter_amount" });

// History times are shown in the reader's own time, in the page's date layout.
assert.strictEqual(lc.stamp(new Date(2026, 11, 3, 7, 5)), "2026-12-03 07:05");
assert.strictEqual(lc.stamp(new Date("nonsense")), "");
assert.strictEqual(lc.stamp("2026-12-03"), "");

// Amounts the server sends as numbers are read back into whole paisa.
assert.strictEqual(lc.fromNumber(333.34), 33334);
assert.strictEqual(lc.fromNumber(0.1 + 0.2), 30);
assert.strictEqual(lc.fromNumber(null), 0);
assert.strictEqual(lc.shown(null), "");

// The screen never decides a share itself and never talks to SweetAlert directly.
const source = fs.readFileSync(path.join(__dirname, "..", "static", "js", "landed_cost.js"), "utf8");
const shortcut = fs.readFileSync(path.join(__dirname, "..", "static", "js", "landed_cost_shortcut.js"), "utf8");
assert.ok(!/Swal\.fire/.test(source + shortcut), "alerts go through the Alerts helper");
assert.ok(source.includes("data.preview_url"), "bill shares come from the server");
assert.ok(!/innerHTML/.test(source + shortcut), "server text is written as text, never as markup");

// The script, the page it runs on and the server's labels have to agree with each other.
const root = path.join(__dirname, "..");
const page = fs.readFileSync(path.join(root, "templates", "landed_cost", "entry.html"), "utf8");
const button = fs.readFileSync(path.join(root, "templates", "landed_cost", "shortcut.html"), "utf8");
const views = fs.readFileSync(path.join(root, "landed_cost", "views.py"), "utf8");
const hooks = new Set(Array.from(source.matchAll(/\[(data-landed-cost-[a-z-]+)\]/g), match => match[1]));
assert.ok(hooks.size >= 15, "the script's hooks were found");
for (const hook of hooks) assert.ok(page.includes(hook), `the page has no ${hook}`);
for (const name of ["share_method", "serial_mode", "q", "csrfmiddlewaretoken"]) {
  assert.ok(source.includes(name), `the script reads ${name}`);
}
assert.ok(page.includes('name="share_method"') && page.includes('name="serial_mode"') && page.includes('name="q"')
          && page.includes("{% csrf_token %}"));
const declared = new Set(Array.from(views.slice(views.indexOf("LABELS = {"), views.indexOf("\n}\n", views.indexOf("LABELS = {")))
  .matchAll(/"([a-z_]+)": gettext_noop/g), match => match[1]));
const used = new Set(Array.from(source.matchAll(/labels\.([a-z_]+)/g), match => match[1]));
for (const problem of ["enter_amount", "over", "fix_serials", "no_serials"]) used.add(problem);
for (const state of ["in_stock", "sold", "returned"]) used.add(state);
for (const label of used) assert.ok(declared.has(label), `the server sends no label "${label}"`);
for (const label of declared) assert.ok(used.has(label), `the label "${label}" is never shown`);
for (const key of ["save_url", "bills_url", "preview_url", "serials_url", "request_key", "voucher", "labels"]) {
  assert.ok(source.includes("data." + key) && views.includes(`"${key}"`), `page data ${key}`);
}
const shortcutData = Array.from(shortcut.matchAll(/dataset\.landedCost([A-Z][A-Za-z]+)/g),
  match => "data-landed-cost-" + match[1].replace(/[A-Z]/g, letter => "-" + letter.toLowerCase()).replace(/^-/, ""));
assert.ok(shortcutData.length >= 10);
for (const attribute of shortcutData) {
  assert.ok(attribute === "data-landed-cost-status" || button.includes(attribute + "="), `the button has no ${attribute}`);
}
assert.ok(shortcut.includes('"landed_cost_entry"') && views.includes("?landed_cost_entry=")
          && shortcut.includes("landed_cost_offer") && views.includes("&landed_cost_offer=1"));

console.log("PASS: landed cost input helpers");
