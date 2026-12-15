#!/usr/bin/env node
/* Several amounts for one party: which lines count, the first one that cannot be saved, the total,
   what the save button says, and that the Receipt, Payment and Contra pages are wired to it. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");
const lines = require(path.join(root, "static", "js", "entry_lines.js"));
const line = (amount, note = "", entry_id = "") => ({ entry_id, amount, note });

// ── The lines ──────────────────────────────────────────────────────────────
assert.deepStrictEqual(lines.summary([line("20000"), line("5000", "Rent"), line("10000.5")]),
  { count: 3, total: 35000.5, problem: -1 });
assert.deepStrictEqual(lines.summary([line("5"), line("", " "), line("1e3")]), { count: 2, total: 1005, problem: -1 },
  "a new line left empty is not a line, and 1e3 is a thousand");
assert.deepStrictEqual(lines.summary([line("0.1"), line("0.2")]).total, 0.3);
assert.strictEqual(lines.summary([line("5"), line("", "Rent")]).problem, 1, "a note without an amount");
assert.strictEqual(lines.summary([line("5"), line("", "", "12")]).problem, 1, "a saved entry whose amount was cleared");
for (const bad of ["0", "-5", "0.00001", "10000000000", "abc", "1,000", "Infinity", "NaN"]) {
  assert.strictEqual(lines.summary([line("1"), line(bad)]).problem, 1, bad);
}
assert.deepStrictEqual(lines.summary([line(""), line("")]), { count: 0, total: 0, problem: -1 });

// ── What the screen says ───────────────────────────────────────────────────
assert.strictEqual(lines.money(35000), "35,000.00");
assert.strictEqual(lines.money("0.1234"), "0.1234");
assert.strictEqual(lines.saveLabel("payment", 3, false), "Save 3 Payments");
assert.strictEqual(lines.saveLabel("receipt", 10, true), "Update 10 Receipts");
assert.strictEqual(lines.saveLabel("contra", 2, false), "Save 2 Transfers");
assert.strictEqual(lines.saveLabel("contra", 1, true), "Update Contra");

// ── The limit is the database's ────────────────────────────────────────────
const sql = read("tenancy", "sql", "add_entry_groups.sql");
assert.ok(sql.includes(`> ${lines.LIMIT} THEN`) && sql.includes(`Enter ${lines.LIMIT} amounts at most in one save.`));

// ── The three pages ────────────────────────────────────────────────────────
for (const [kind, template, script, clear] of [
  ["receipt", "receipts_templates/receipt.html", "receipts_page.js", "clearReceiptForm"],
  ["payment", "payments_templates/payment.html", "payments_page.js", "clearPaymentForm"],
  ["contra", "contra_templates/contra.html", "contra_page.js", "clearContraForm"],
]) {
  const page = read("templates", ...template.split("/"));
  const code = read("static", "js", script);
  assert.ok(page.includes('{% include "components/entry_lines.html" with part="bar" %}'), kind);
  assert.ok(page.includes(`{% include "components/entry_lines.html" with kind="${kind}" %}`), kind);
  assert.strictEqual(page.split("data-entry-single").length, 3, `${kind}: the amount and the note give way to the lines`);
  assert.ok(page.indexOf(`js/${script}`) < page.indexOf("js/entry_lines.js"), `${kind}: the page's script runs first`);
  assert.ok(page.split(`function ${clear}`)[1].split("setFormMode")[0].includes("EntryLines.reset()"), kind);
  assert.ok(code.includes(`EntryLines.show(data.${kind}_id, data.entry_group_id)`), kind);
}

console.log("Entry lines: all checks passed.");
