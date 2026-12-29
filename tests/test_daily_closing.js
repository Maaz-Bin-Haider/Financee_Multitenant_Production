#!/usr/bin/env node
/* The Daily Closing page: the server's figures as lines, how a day stands, what is short or extra, and the
   PDF and the CSV, which say what the page says. Nothing is worked out here but the difference while the
   cash is being typed. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");

const page = path.join(__dirname, "..", "static", "js", "daily_closing.js");
if (!fs.existsSync(page)) { console.log("Daily closing: this build has none."); process.exit(0); }
global.financeeDisplayLocale = () => "en-GB";
const { cents, exact, full, parts, moved, standing, statement, sheet, csv, pdf, gap } = require(page);
const same = assert.deepStrictEqual;

// ── Amounts ──
for (const [text, hundredths, short, long] of [
  ["0.00", 0, "0", "0.00"], ["1056500.00", 105650000, "1,056,500", "1,056,500.00"], ["-219250.5", -21925050, "−219,250.50", "-219,250.50"],
  ["0.1", 10, "0.10", "0.10"], ["-0.07", -7, "−0.07", "-0.07"], ["1234", 123400, "1,234", "1,234.00"],
  ["999999999999.99", 99999999999999, "999,999,999,999.99", "999,999,999,999.99"],
]) {
  assert.strictEqual(cents(text), hundredths, text);
  assert.strictEqual(exact(hundredths).replace("-", "−"), short, text);
  assert.strictEqual(full(hundredths), long, text);
}
same([0, -50000, 20].map((left) => [gap(left).name, gap(left).cents, gap(left).tone]),
  [["The cash is right", 0, "good"], ["Cash short", 50000, "bad"], ["Cash extra", 20, "warn"]]);

// ── A day, as the server says it ──
const day = {
  date: "2026-12-28", today: "2026-12-29", state: "open", may_close: true,
  cash: { opening: "95000.00", in: [{ kind: "customers", amount: "65000.00" }, { kind: "later_kind", amount: "1.00" }],
    out: [{ kind: "expenses", amount: "3500.00" }, { kind: "banks", amount: "71500.00" }],
    total_in: "65001.00", total_out: "75000.00", expected: "85001.00" },
  sales: { invoices: 1, cash: "10.00", into_bank: "0.00", credit: "87000.00", returns: "5.00", net: "87005.00" },
  profit: { cost: "75500.00", gross: "11505.00", expenses: "3500.00", profit: "8005.00" },
  balances: { banks: "1056500.00", customers: "4664261.00", vendors: "5858900.00", stock: "1530779.00" },
  closing: null, changes: [], moved: [], earlier_counts: [],
};
const said = (part) => part.lines.map((line) => [line.name, line.cents]);
const [cash, sales, balances] = parts(day);
same(said(cash), [["Cash in the morning", 9500000], ["Money in", 6500100], ["Received from customers", 6500000], ["Other", 100],
  ["Money out", -7500000], ["Expenses", -350000], ["Put into the bank", -7150000], ["Cash should be", 8500100],
  ["This day is not closed yet", null]]);
same(said(sales), [["Cash sales", 1000], ["Credit sales", 8700000], ["Returns", -500], ["Net sales", 8700500],
  ["Cost of the goods sold", -7550000], ["Expenses", -350000], ["Profit of the day", 800500]]);
same(said(balances), [["In the banks", 105650000], ["Customers owe you", 466426100], ["You owe vendors", 585890000], ["Stock at cost", 153077900]]);
assert.ok(said(parts({ ...day, sales: { ...day.sales, into_bank: "4.00" } })[1]).some(([name, amount]) => name.includes("paid into the bank") && amount === 400));

// Who may not see profit or balances is sent none, and the page says nothing of them.
const { profit, ...withheld } = { ...day, balances: {} };
same(parts(withheld).map((part) => part.title), ["Cash drawer", "Sales"]);
assert.ok(!/profit|cost|owe|stock/i.test(JSON.stringify([parts(withheld), statement(withheld), sheet(withheld)])));

// ── Closed, changed, and an earlier day changed ──
const closing = { by: "sara", at: "2026-12-28T21:20:00+05:00", note: "=1+1", counted: "88500.00", expected: "88501.00",
  difference: "-1.00", difference_now: "3499.00" };
same(standing(day).title, "This day is not closed yet");
const closed = { ...day, state: "closed", closing: { ...closing, difference_now: "-1.00" } };
assert.match(standing(closed).title, /^Closed by sara · 28 Dec/);
same([standing(closed).tone, standing(closed).text], ["good", "=1+1"]);
same(said(parts(closed)[0]).slice(-4), [["Cash should be", 8500100], ["Counted cash", 8850000], ["Cash short", 100], ["Note: =1+1", null]]);
same(moved(closed), []);
const changed = { ...day, state: "changed", closing,
  changes: [{ change: "added", kind: "payment", number: 31, what: null, party: "=TEA", before: null, now: "3500.00", url: null },
    { change: "changed", kind: "other", number: null, what: "Opening", party: null, before: "1.00", now: "2.00", url: null }],
  moved: [{ figure: "expected", before: "88501.00", now: "85001.00" }] };
same(moved(changed), [["Cash should be", 8850100, 8500100], ["Short or extra", -100, 349900]]);
same(standing(changed).tone, "warn");
assert.match(standing(changed).text, /^2 entries of this day were saved.*Closed by sara/);
assert.match(standing({ ...changed, changes: changed.changes.slice(1) }).text, /^One entry of this day/);
assert.match(standing({ ...changed, state: "earlier", changes: [] }).title, /cash in the morning has changed/);

// ── The files ──
const { title, tables } = statement(changed);
assert.strictEqual(title, "Daily Closing");
const words = (rows) => rows.map((row) => row.map((cell) => cell.content ?? cell));
same(tables.map((table) => words([table.head])[0]), [["Cash drawer", "Amount"], ["Sales and profit", "Amount"],
  ["At the end of the day", "Amount"], ["Changed after closing", "At closing", "Now"]]);
same(words(tables[3].rows), [["Payment 31 · =TEA · Added later", "", "3,500.00"], ["Opening · Changed", "1.00", "2.00"],
  ["Cash should be", "88,501.00", "85,001.00"], ["Short or extra", "-1.00", "3,499.00"]]);
assert.ok(words(tables[0].rows).some(([name, amount]) => /^Counted cash \(Closed by sara · 28 Dec/.test(name) && amount === "88,500.00"));
assert.strictEqual(statement(closed).tables.length, 3);

const rows = sheet(changed);
same(rows[0], ["Daily Closing", "2026-12-28"]);
for (const one of [["Cash should be", "85001.00"], ["Expenses", "-3500.00"], ["Cash extra", "3499.00"], ["Short or extra", "-1.00", "3499.00"]]) {
  assert.ok(rows.some((row) => JSON.stringify(row) === JSON.stringify(one)), one.join());
}
assert.ok(rows.at(-1).length, "no empty line at the end");
assert.strictEqual(sheet({ ...changed, changes: [{ ...changed.changes[1], what: "=cmd()" }] }).filter((row) => row[0]?.startsWith("=")).length, 0,
  "a name a spreadsheet would take for a formula is a text");
assert.strictEqual(csv([['a "b"', "1"], []]), '"a ""b""","1"\n');

const calls = [];
class Fake {
  setFontSize(size) { calls.push(["size", size]); }
  text(...given) { calls.push(["text", ...given]); }
  getTextWidth() { return 40; }
  splitTextToSize(text, room) { calls.push(["room", room]); return [text, "more"]; }
  autoTable(options) { calls.push(["table", options.startY, options.head[0].length]); this.lastAutoTable = { finalY: options.startY + 50 }; }
}
pdf(Fake, statement(changed), "Sample Traders");
same(calls.filter(([what]) => what === "table"), [["table", 31, 2], ["table", 86, 2], ["table", 141, 2], ["table", 196, 3]]);
assert.ok(calls.some((call) => call[1] === "Sample Traders") && calls.some((call) => call[1] === "28 Dec 2026"));
console.log("Daily closing: all checks passed.");
