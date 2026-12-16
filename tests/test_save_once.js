#!/usr/bin/env node
/* One press of Save: which save gets which key, that every screen that saves money or stock uses it,
   and that a line with a piece but no price or item is never left out of a save. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8").replace(/\r\n/g, "\n");
const { contentOf, keyring } = require(path.join(root, "static", "js", "save_once.js"));

// ── The keys ───────────────────────────────────────────────────────────────
let made = 0;
const keys = keyring(() => `key ${++made}`);
const first = keys.keyFor("500 to Ali");
assert.strictEqual(keys.keyFor("500 to Ali"), first, "a save without an answer keeps its key");
assert.notStrictEqual(keys.keyFor("600 to Ali"), first, "a changed save is another save");
const answered = keys.keyFor("600 to Ali");
keys.answered();
assert.notStrictEqual(keys.keyFor("600 to Ali"), answered, "after an answer the same content is a second save");

const form = (fields) => { const data = new FormData(); fields.forEach(([name, value]) => data.append(name, value)); return data; };
const bill = (name, time) => new File(["x"], name, { lastModified: time });
assert.strictEqual(contentOf("/a/", "{}"), contentOf("/a/", "{}"));
assert.notStrictEqual(contentOf("/a/", "{}"), contentOf("/b/", "{}"));
assert.strictEqual(contentOf("submit", form([["amount", "5"], ["save_key", "1"]])),
  contentOf("submit", form([["amount", "5"], ["save_key", "2"]])), "the key itself is not part of the save");
assert.notStrictEqual(contentOf("submit", form([["amount", "5"]])), contentOf("delete", form([["amount", "5"]])));
assert.notStrictEqual(contentOf("submit", form([["file", bill("a.png", 1)]])), contentOf("submit", form([["file", bill("a.png", 2)]])),
  "another file is another save");

// ── The screens ────────────────────────────────────────────────────────────
assert.ok(read("templates", "base", "base.html").includes("js/save_once.js"));
for (const [script, url] of [
  ["sales_script.js", '"/sale/sales/"'], ["purchasing_script.js", '"/purchase/purchasing/"'],
  ["sale_return_script.js", '"/saleReturn/create-sale-return/"'],
  ["purchase_return_script.js", '"/purchaseReturn/create-purchase-return/"'], ["owner_equity.js", "OE_API.add"],
]) {
  const active = read("static", "js", script).split("\n").filter((line) => !/^\s*\/\//.test(line)).join("\n");
  assert.ok(active.includes(`SaveOnce.fetch(${url}`), script);
  const plain = active.split(`fetch(${url}`).length - active.split(`SaveOnce.fetch(${url}`).length;
  assert.strictEqual(plain, script === "sale_return_script.js" ? 1 : 0, `${script}: only the refund preview is not a save`);
}
assert.ok(read("static", "js", "opening_stock_page.js").includes("postJSON(U.create, payload, SaveOnce.fetch)"));
assert.ok(read("static", "js", "entry_lines.js").includes("root.SaveOnce.sign(form)"));
for (const [folder, page] of [["payments", "payment"], ["receipts", "receipt"], ["contra", "contra"]]) {
  const template = read("templates", `${folder}_templates`, `${page}.html`);
  assert.ok(new RegExp(`<form method="post" id="${page}Form"[^>]* data-save-once>`).test(template), page);
}
for (const view of ["sale", "purchase", "saleReturn", "purchaseReturn", "payments", "receipts", "contra", "opening_stock", "owner_equity"]) {
  assert.strictEqual(read(view, "views.py").split("\n@save_once\n").length, 2, view);
}

// ── A line with a piece but no price ───────────────────────────────────────
for (const [script, empty] of [["sales_script.js", ".serials input"], ["purchasing_script.js", ".item_name"]]) {
  const code = read("static", "js", script);
  const body = code.slice(code.indexOf("\nfunction lineProblem("), code.indexOf("\n}\n", code.indexOf("\nfunction lineProblem(")) + 2);
  const lineProblem = new Function("financeeGettext", "financeeFormat", `${body}; return lineProblem;`)(
    (text) => text, (text, values) => text.replace("%(item)s", values.item));
  const marked = new Set();
  const row = {
    querySelector: (selector) => ({ selector, addEventListener() {}, classList: { add: () => marked.add(selector), remove() {} } }),
    querySelectorAll: () => [],
  };
  assert.strictEqual(lineProblem(row, "IPHONE", 100), null, `${script}: a complete line`);
  for (const price of [0, -5, NaN]) {
    assert.strictEqual(lineProblem(row, "IPHONE", price).text, "IPHONE: enter a price above zero, or remove the line.", script);
  }
  assert.strictEqual(lineProblem(row, "", 100).field.selector, empty, script);
  assert.deepStrictEqual([...marked], [".unit_price", empty], `${script}: the box that needs something is marked`);
  assert.ok(code.includes("if (!serials.length) return; // an empty line is not a line")
    || code.includes("if (!qty) return; // an empty line is not a line"), script);
}

console.log("Saving once: all checks passed.");
