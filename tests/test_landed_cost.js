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

// ── beside the reports ─────────────────────────────────────────────────────
const rp = require(path.join(__dirname, "..", "static", "js", "landed_cost_reports.js"));
const reports = fs.readFileSync(path.join(__dirname, "..", "landed_cost", "reports.py"), "utf8");
const reportsScript = fs.readFileSync(path.join(__dirname, "..", "static", "js", "landed_cost_reports.js"), "utf8");
const labels = new Proxy({}, { get: (_, key) => "<" + String(key) + ">" });

// Amounts read the same in every language; a file gets them bare.
assert.strictEqual(rp.money("1234567.5"), "1,234,567.50");
assert.strictEqual(rp.money(0), "0.00");
assert.strictEqual(rp.money("-250.129"), "-250.13");
assert.strictEqual(rp.money(null), "0.00");
assert.strictEqual(rp.money(100.005 + 0.0000001), "100.01");
assert.strictEqual(rp.plain("1234567.5"), "1234567.50");
assert.strictEqual(rp.plain("x"), "0.00");

// A bill number keeps its direction on a right-to-left page and is bare in a file.
assert.strictEqual(rp.billName(labels, 11, false), "<bill> ⁦#11⁩");
assert.strictEqual(rp.billName(labels, 11, false, true), "<bill> #11");
assert.strictEqual(rp.billName(labels, 3, true, true), "<opening> #3");

// One serial's breakdown: purchase cost, each expense, final cost, then the sale in force.
const piece = {
  serial: "S1", bill_id: 11, opening: false, purchase_cost: 100000, expense_total: 3500, final_cost: 103500,
  bill_url: "/purchase/purchasing/?landed_cost_bill=11",
  expenses: [
    { expense_party: "Shipping", reference_no: "PMT-44", posted_on: "2026-01-12", source: "manual", target: "bill",
      amount: 500, url: "/payments/payment/?landed_cost_entry=44" },
    { expense_party: "Repair", reference_no: "PMT-51", posted_on: "2026-01-20", source: "manual", target: "serial",
      amount: 3000, url: null },
  ],
  sale: { invoice_id: 9, sold_on: "2026-02-01", sold_price: 110000, margin: 10000, margin_after: 6500 },
};
const lines = rp.serialRows(labels, piece, true);
assert.deepStrictEqual(lines.map(row => [row.label, row.detail, row.amount]), [
  ["<purchase_cost>", "<bill> #11", 100000],
  ["Shipping", "PMT-44 · 2026-01-12 · <share_of_bill>", 500],
  ["Repair", "PMT-51 · 2026-01-20 · <this_serial>", 3000],
  ["<final_cost>", "", 103500],
  ["<sold_for>", "#9 · 2026-02-01", 110000],
  ["<margin>", "", 10000],
  ["<margin_after>", "", 6500],
]);
assert.deepStrictEqual(lines.map(row => row.url || null),
  ["/purchase/purchasing/?landed_cost_bill=11", "/payments/payment/?landed_cost_entry=44", null, null, null, null, null]);
assert.deepStrictEqual(lines.filter(row => row.strong).map(row => row.label), ["<final_cost>", "<margin_after>"]);
// The amounts between purchase cost and final cost are the expenses, and they add up.
assert.strictEqual(lines[0].amount + lines[1].amount + lines[2].amount, lines[3].amount);
// Without a sale, or where the report hides sale prices, there are no sale lines.
assert.strictEqual(rp.serialRows(labels, Object.assign({}, piece, { sale: null })).length, 4);
assert.strictEqual(rp.serialRows(labels, Object.assign({}, piece, { sale: null, expenses: [] })).length, 2);
assert.strictEqual(rp.expenseDetail(labels, { source: "bill", target: "bill", reference_no: null, posted_on: "2026-01-01" }),
  "2026-01-01 · <bill_shipping>");

// The Serial Ledger variants that show cost; the sale-only ledger and other reports get nothing.
assert.strictEqual(rp.serialReport("/accountsReports/serial-ledger/"), "serial-ledger");
assert.strictEqual(rp.serialReport("/accountsReports/serial-ledger-sold-flag/"), "serial-ledger-sold-flag");
assert.strictEqual(rp.serialReport("/accountsReports/serial-ledger-purchase-only/"), "serial-ledger-purchase-only");
assert.strictEqual(rp.serialReport("/accountsReports/serial-ledger-sale-only/"), undefined);
assert.strictEqual(rp.serialReport("/accountsReports/stock-worth-report/"), undefined);
assert.strictEqual(rp.serialReport(undefined), undefined);
// A bill line's pieces, for a company with automatic serials: only the states it has.
const states = { in_stock: "In stock", sold: "Sold", returned: "Returned to vendor" };
assert.strictEqual(rp.lineState(states, { in_stock: 7, sold: 0, returned: 3 }), "7 In stock · 3 Returned to vendor");
assert.strictEqual(rp.lineState(states, { in_stock: "0", sold: "2", returned: 0 }), "2 Sold");
assert.strictEqual(rp.lineState(states, { in_stock: 0, sold: 0, returned: 0 }), "");
// Its bill panel: the bill's sum first, the expenses with their total, each line read as a sum.
const autoLabels = Object.assign({}, states, { purchase_cost: "Purchase cost", linked_expenses: "Linked expenses",
  final_cost: "Final cost", equal: "Equally per piece", value: "By purchase value", share_of_bill: "share of the bill",
  bill_shipping: "Shipping on the bill", this_serial: "this serial" });
const oneLine = rp.autoBill(autoLabels, {
  purchase_total: "2047950.00", expense_total: "148500.00", final_total: "2196450.00",
  expenses: [{ expense_party: "CARRY", reference_no: "CON-2", voucher_id: 2, url: "/contra/?id=2", posted_on: "2026-12-16",
               amount: "148500.00", share_method: "equal", target: "bill", source: "manual" }],
  lines: [{ item_name: "IPHONE 13 PRO SIMLOCK MIX GB", qty: 27, purchase_price: "75850.00", purchase_cost: "2047950.00",
            expenses: "148500.00", final_cost: "2196450.00", final_cost_per_piece: "81350.00", in_stock: 27, sold: 0,
            returned: 0 }] });
assert.deepStrictEqual(oneLine.summary, [["Purchase cost", "2,047,950.00", ""], ["Linked expenses", "148,500.00", "(7.25%)"],
                                         ["Final cost", "2,196,450.00", ""]]);
assert.deepStrictEqual(oneLine.expenses, [{ name: "CARRY", voucher: "CON-2", url: "/contra/?id=2", date: "2026-12-16",
                                            amount: "148,500.00", shared: "Equally per piece" }]);
assert.strictEqual(oneLine.total, "148,500.00");
assert.deepStrictEqual(oneLine.lines, [{ item: "IPHONE 13 PRO SIMLOCK MIX GB", qty: "27", price: "75,850.00",
                                         per_piece: "+ 5,500.00", final: "81,350.00", state: "27 In stock", sum: "" }]);
// Several lines: each gives its own sum; a line without expenses adds nothing; a voucher with no
// reference goes by its number; an expense shared by value says so; no purchase cost, no share.
const twoLines = rp.autoBill(autoLabels, {
  purchase_total: "0", expense_total: "1300.00", final_total: "1300.00",
  expenses: [{ expense_party: "FREIGHT", reference_no: null, voucher_id: 9, posted_on: "2025-12-11", amount: "1300.00",
               share_method: "value", target: "bill", source: "manual" }],
  lines: [{ item_name: "A10", qty: 10, purchase_price: "32000.00", purchase_cost: "320000.00", expenses: "1000.00",
            final_cost: "321000.00", final_cost_per_piece: "32100.00", in_stock: 7, sold: 0, returned: 3 },
          { item_name: "COVER", qty: 3, purchase_price: "0.10", purchase_cost: "0.30", expenses: "0",
            final_cost: "0.30", final_cost_per_piece: "0.10", in_stock: 0, sold: 3, returned: 0 }] });
assert.deepStrictEqual(twoLines.summary[1], ["Linked expenses", "1,300.00", ""]);
assert.deepStrictEqual([twoLines.expenses[0].voucher, twoLines.expenses[0].shared], ["#9", "By purchase value"]);
assert.deepStrictEqual(twoLines.lines.map(row => [row.per_piece, row.final, row.state, row.sum]), [
  ["+ 100.00", "32,100.00", "7 In stock · 3 Returned to vendor", "320,000.00 + 1,000.00 = 321,000.00"],
  ["0.00", "0.10", "3 Sold", "0.30 + 0.00 = 0.30"]]);
// Its Linked Expenses report has no serial filter, and its bill panel shows lines.
assert.ok(reportsScript.includes("const serial = list.no_serials ? null : entry(\"text\", \"serial\");")
          && reportsScript.includes("].filter(Boolean).forEach(function (part) { form.appendChild(part); });")
          && reportsScript.includes("if (input && input.value)") && reportsScript.includes("if (found.lines) {")
          && reportsScript.includes("autoPanel(panel, autoBill(labels, found));")
          && reportsScript.includes('const extra = make("span", row.per_piece);\n      extra.dir = "ltr";')
          && !reportsScript.includes("labels.line_costs"));
// The attach preview reads a bill's lines as well as its serials.
assert.ok(fs.readFileSync(path.join(__dirname, "..", "static", "js", "landed_cost.js"), "utf8")
          .includes("result.lines || result.shares"));
for (const name of ["serial-ledger", "serial-ledger-sold-flag", "serial-ledger-purchase-only"]) {
  assert.ok(reports.includes(`"${name}": (`), `the server knows the ${name} report`);
}
assert.ok(!reports.includes('"serial-ledger-sale-only"'));

// The Linked Expenses report: one voucher is one row, the same for the screen, the PDF and the CSV.
const voucher = {
  kind: "contra", id: 17, reference_no: "CON-17", posted_on: "2026-01-20", expense_party: "Repair, Lahore",
  paid_from: "Bank", amount: 3000, attached: 1000, remaining: 2000, status: "partial", source: "manual",
  eligible: true, targets: 7, in_hand: 0, on_sold: 1000, on_returned: 0,
  shown: [{ target: "serial", serial: "S1", bill_id: 11, opening: false, amount: 1000 },
          { target: "bill", serial: null, bill_id: 12, opening: true, amount: 0.5 }],
};
assert.strictEqual(rp.REPORT_COLUMNS.length, 13);
assert.deepStrictEqual(rp.reportCells(labels, voucher, true), [
  "2026-01-20", "CON-17", "Repair, Lahore", "Bank", "3000.00", "1000.00", "2000.00", "<status_partial>", "<manual>",
  "<serial> S1 (1,000.00); <opening> #12 (0.50); +5 <more>", "0.00", "1000.00", "0.00"]);
assert.strictEqual(rp.reportCells(labels, voucher)[4], "3,000.00");
assert.ok(rp.reportCells(labels, voucher)[9].includes("⁦#12⁩"));
assert.strictEqual(rp.reportCells(labels, Object.assign({}, voucher, { reference_no: null }))[1], "#17");
assert.strictEqual(rp.statusText(labels, Object.assign({}, voucher, { eligible: false })),
  "<status_partial> · <not_expense>");
assert.strictEqual(rp.sourceText(labels, { source: "bill" }), "<bill_shipping>");
assert.strictEqual(rp.sourceText(labels, { source: null }), "");
assert.strictEqual(rp.targetsText(labels, { targets: 0, shown: [] }), "");
const totals = { vouchers: 2, amount: 7000, attached: 5000, remaining: 2000, in_hand: 3000, on_sold: 2000, on_returned: 0 };
assert.deepStrictEqual(rp.reportTotals(labels, totals, true),
  ["<total>", "2", "", "", "7000.00", "5000.00", "2000.00", "", "", "", "3000.00", "2000.00", "0.00"]);
assert.strictEqual(rp.reportTotals(labels, totals).length, rp.REPORT_COLUMNS.length);
assert.strictEqual(rp.reportCells(labels, voucher).length, rp.REPORT_COLUMNS.length);

// The same report for a company with automatic serials: seven columns. The voucher says its kind,
// the expense who paid it, each bill its vendor (and its share when there are several), "where it
// is now" only its parts that are not zero, and the status what is left to attach.
const autoVoucher = Object.assign({}, voucher, {
  targets: 2, shown: [{ target: "bill", bill_id: 11, opening: false, amount: 600 },
                      { target: "bill", bill_id: 12, opening: true, amount: 400 }],
  bills: [{ bill_id: 11, vendor: "TALHA DUBAI", lines: [] }, { bill_id: 12, vendor: null, lines: [] }],
});
assert.deepStrictEqual(rp.autoCells(labels, autoVoucher, true), [
  "2026-01-20", "<contra> CON-17", "Repair, Lahore (<paid_from>: Bank)", "3000.00",
  "<bill> #11 · TALHA DUBAI (600.00); <opening> #12 (400.00)", "<sold> 1000.00",
  "<status_partial> · <remaining>: 2000.00"]);
const oneBill = Object.assign({}, autoVoucher, {
  kind: "payment", reference_no: null, paid_from: null, targets: 1, status: "attached", remaining: 0,
  in_hand: 148500, on_sold: 0, shown: [autoVoucher.shown[0]] });
assert.deepStrictEqual(rp.autoCells(labels, oneBill), [
  "2026-01-20", "<payment> #17", "Repair, Lahore", "3,000.00", "<bill> ⁦#11⁩ · TALHA DUBAI",
  "<in_stock> 148,500.00", "<status_attached>"]);
assert.strictEqual(rp.autoCells(labels, Object.assign({}, oneBill, { kind: "charge" }))[1], "<bill_shipping> #17");
assert.deepStrictEqual(rp.autoCells(labels, Object.assign({}, voucher, { bills: undefined, targets: 7 }), true)[4],
  "<bill> #11 (1000.00); <opening> #12 (0.50); +5 <more>");
assert.deepStrictEqual(rp.autoCells(labels, Object.assign({}, oneBill, { status: "unattached", targets: 0, shown: [],
  in_hand: 0, remaining: 3000 })).slice(4), ["", "", "<status_unattached>"]);
assert.deepStrictEqual(rp.autoTotals(labels, totals, true),
  ["<total>", "2", "", "7000.00", "", "<in_stock> 3000.00 · <sold> 2000.00", "<remaining>: 2000.00"]);
assert.deepStrictEqual(rp.autoTotals(labels, Object.assign({}, totals, { remaining: 0, in_hand: 0, on_sold: 0 })),
  ["<total>", "2", "", "7,000.00", "", "", ""]);
// Drawn on the page: links to the voucher, each bill and the attach screen; a row of the bills' items
// opened under its row, which the page's search, row count, PDF and CSV leave aside.
for (const used of ["autoRow(body, row, columns)", "linked(row.reference_no || \"#\" + row.id, row.url)", "link.href = target.bill_url;",
                    "attach.href = row.attach_url;", "open.href = bill.url;", 'detail.dataset.detailRow = "";',
                    'toggle.setAttribute("aria-expanded", "false");', "cell.dataset.pdf = shown[index].replace(",
                    "cell.dataset.csv = bare[index];", 'shown[index].replace(/[\\u2066-\\u2069]/g, "")', 'sheet.classList.add("landed-cost-auto-report");',
                    "const auto = Boolean(list.no_serials);", 'items.setAttribute("role", "table");']) {
  assert.ok(reportsScript.includes(used), `the Linked Expenses report of automatic serials no longer uses ${used}`);
}
// The opened items are no table: the page's PDF and CSV read every table row inside the report.
assert.ok(!reportsScript.slice(reportsScript.indexOf("function billsRow(")).split("function linkedExpenses(")[0].includes("table("));
const ownStock = fs.readFileSync(path.join(__dirname, "..", "static", "js", "stock_reports.js"), "utf8");
assert.ok(ownStock.includes('$("#reportBody tr:not([data-detail-row])").each(')
          && ownStock.includes('"#reportBody tr:not(.filtered-out):not([data-zero-stock]):not([data-detail-row])"')
          && ownStock.includes("td.dataset.pdf != null ? td.dataset.pdf : td.textContent.trim()")
          && ownStock.includes('tbl.querySelectorAll("tbody tr:not(.filtered-out):not([data-detail-row])")'));
// Its labels go to that company only; the report of a serial company keeps its own.
assert.ok(reports.includes('labels.update({key: _(text) for key, text in AUTO_LIST_LABELS.items()})'));
assert.ok(reports.includes("if auto_serials_enabled(request):\n        _auto_rows(request, found[\"rows\"])"));
// A CSV cell with a comma, a quote or a line break is quoted; direction marks never reach a file.
assert.strictEqual(rp.csvCell("Repair, Lahore"), '"Repair, Lahore"');
assert.strictEqual(rp.csvCell('say "hi"'), '"say ""hi"""');
assert.strictEqual(rp.csvCell("a\nb"), '"a\nb"');
assert.strictEqual(rp.csvCell("⁦#11⁩"), "#11");
assert.strictEqual(rp.csvCell(null), "");

// Every label the script reads is one the server sends, and every column has its label.
const sent = new Set(Array.from(reports.matchAll(/^    "([a-z_]+)": gettext_noop\(/gm), match => match[1]));
const read = new Set(Array.from(reportsScript.matchAll(/labels\.([a-z_]+)/g), match => match[1]));
assert.ok(read.size >= 30);
for (const key of read) assert.ok(sent.has(key), `the server sends no ${key} label`);
for (const key of rp.REPORT_COLUMNS) assert.ok(sent.has(key), `the server sends no ${key} column label`);
for (const key of ["status_unattached", "status_partial", "status_attached", "in_stock", "sold", "returned",
                   "equal", "value"]) {
  assert.ok(sent.has(key), `the server sends no ${key} label`);
}
// The stock reports script hands over where the breakdown and the Linked Expenses report need it, and nowhere else:
// it clears what they added whenever another report is chosen or drawn.
const stockReports = fs.readFileSync(path.join(__dirname, "..", "static", "js", "stock_reports.js"), "utf8");
assert.deepStrictEqual(Array.from(stockReports.matchAll(/FinanceeLandedCostReports\.([a-z]+)\(/g), match => match[1]).sort(),
  ["clear", "clear", "csv", "pdf", "report", "serial"]);
const chooser = stockReports.slice(stockReports.indexOf("function selectReport(type) {"), stockReports.indexOf("const map = {"));
assert.ok(chooser.includes("FinanceeLandedCostReports.clear();"),
  "choosing another report must clear what linked expenses added under the last one");
assert.ok(stockReports.includes('"linked-expenses":            () => FinanceeLandedCostReports.report('));
// The page's own exports serve the report: a plain number for a spreadsheet, and the totals row while no row is hidden.
assert.ok(stockReports.includes("td.dataset.csv != null ? td.dataset.csv : td.textContent.trim()"));
assert.ok(stockReports.includes('if (document.querySelector("#reportBody tr.filtered-out")) return [];'));
// The report draws into the page's form card and table, and marks no text with direction characters there.
for (const used of ['getElementById("report-form-container")', 'getElementById("reportTable")', "root.injectToolbar(",
                    "isolated(shown[9])", '"filter-form landed-cost-filter"', '"generate-btn"']) {
  assert.ok(reportsScript.includes(used), `the Linked Expenses report no longer uses ${used}`);
}
assert.ok(reportsScript.includes('"landed_cost_bill"') && views.includes("?landed_cost_bill="));

const template = name => fs.readFileSync(path.join(__dirname, "..", "templates", name), "utf8");
// Linked Expenses is a tab of Invoices & Bills (the owner, 2026-12-23), no longer a button of the stock reports.
// Its page has the form, the table and the script of the stock reports, and names its one report.
assert.ok(!template("landed_cost/reports_include.html").includes("report-btn"));
const linkedPage = template("invoices/linked_expenses.html");
for (const part of ['data-single-report="linked-expenses"', 'id="report-form-container"', 'class="table-container"',
                    'id="reportTable"', 'id="reportHeader"', 'id="reportBody"', "{% landed_cost_linked_expenses %}",
                    "js/stock_reports.js", '{% invoices_header "linked_expenses" %}']) {
  assert.ok(linkedPage.includes(part), `the Linked Expenses page has no ${part}`);
}
assert.ok(linkedPage.indexOf("{% landed_cost_linked_expenses %}") < linkedPage.indexOf("js/stock_reports.js"));
assert.ok(stockReports.includes('document.querySelector("[data-single-report]")')
  && stockReports.includes("return selectReport(single.dataset.singleReport)"));
assert.ok(!fs.existsSync(path.join(__dirname, "..", "templates", "landed_cost", "report.html")));
assert.ok(/^var financeeFormat = /m.test(reportsScript) && /^var financeeGettext = /m.test(reportsScript),
  "the report's form and loading message use the page's script catalogue");

// Each tag sits on its neighbour's line: on a line of its own it would leave that line's
// indentation behind, and a company that does not use the feature would get a different page.
// The stock locations tag follows on the same line, for the same reason (tests/test_stock_locations.js).
assert.ok(/\{% endif %\}\{% landed_cost_reports %\}(\{% [a-z_]+ %\})*\n/
  .test(template("display_report_templates/stock_reports_template.html")));
assert.ok(template("purchase_templates/purchasing_template.html")
  .includes('</div><!-- /.sale-card -->{% landed_cost_bill_panel "current_purchase_id" "navigatePurchase" %}\n'));
assert.ok(template("purchase_templates/purchasing_template.html").includes("        </div>{% landed_cost_bill_shipping %}\n"));
for (const page of ["payments_templates/payment.html", "contra_templates/contra.html"]) {
  assert.ok(!/^\s*{% landed_cost_shortcut [^%]*%}\s*$/m.test(template(page)), `${page} gives the tag a line of its own`);
}

// Confirm Draft compares the final cost where the server sends one, and the server sends it under that name.
const convert = fs.readFileSync(path.join(__dirname, "..", "static", "js", "draft_convert.js"), "utf8");
const selling = fs.readFileSync(path.join(__dirname, "..", "landed_cost", "selling.py"), "utf8");
assert.ok(convert.includes("detail.final_cost != null ? detail.final_cost : detail.unit_cost"));
assert.ok(selling.includes('detail["final_cost"] = '));

// ── Shipping entered on a purchase bill ──────────────────────────────────────
const ship = require(path.join(__dirname, "..", "static", "js", "landed_cost_purchase.js"));
// A rate is nothing, or zero or more with at most two decimals, kept in whole paisa.
assert.strictEqual(ship.paisa(""), 0);
assert.strictEqual(ship.paisa(null), 0);
assert.strictEqual(ship.paisa("100"), 10000);
assert.strictEqual(ship.paisa(" 0.5 "), 50);
assert.strictEqual(ship.paisa("19.99"), 1999);
for (const bad of ["abc", "-1", "1.234", "1e3", ".5", "1,000", "12345678901", "?"]) {
  assert.strictEqual(ship.paisa(bad), null, `paisa(${JSON.stringify(bad)})`);
}
for (const text of ["0.10", "0.29", "1.15", "4.35", "1001.01"]) assert.strictEqual(ship.plain(ship.paisa(text)), text);
assert.strictEqual(ship.money(123456789), "1,234,567.89");
// The plan's example: five phones at 100 a piece are 500; each line is its own rate times its own pieces.
assert.deepStrictEqual(ship.totals([{ rate: "100", pieces: 5 }]), { lines: [50000], valid: true, total: 50000 });
assert.deepStrictEqual(ship.totals([{ rate: "120", pieces: 4 }, { rate: "", pieces: 2 }, { rate: "0.35", pieces: 3 }]),
  { lines: [48000, 0, 105], valid: true, total: 48105 });
assert.deepStrictEqual(ship.totals([{ rate: "10", pieces: 0 }]), { lines: [0], valid: true, total: 0 });
assert.deepStrictEqual(ship.totals([{ rate: "10", pieces: 2 }, { rate: "x", pieces: 1 }]),
  { lines: [2000, null], valid: false, total: 2000 });
assert.deepStrictEqual(ship.totals([]), { lines: [], valid: true, total: 0 });
// The notice names the amount and the account: money leaves Cash or a bank now, a party is owed it.
const shipLabels = { cash: "Cash", taken: "Shipping %(amount)s will be taken from %(account)s.",
                     owed: "Shipping %(amount)s will be added to what you owe %(account)s." };
const banks = ["Meezan Bank"];
const said = (choice, vendor) => ship.sentence(shipLabels, 50000, ship.payer(choice, vendor, banks, shipLabels));
assert.strictEqual(said({ kind: "cash" }, "Ali Traders"), "Shipping 500.00 will be taken from Cash.");
assert.strictEqual(said({ kind: "party", party: "meezan bank" }, "Ali Traders"),
  "Shipping 500.00 will be taken from meezan bank.");
assert.strictEqual(said({ kind: "vendor" }, " Ali Traders "), "Shipping 500.00 will be added to what you owe Ali Traders.");
assert.strictEqual(said({ kind: "party", party: "Fast Cargo" }, "Ali Traders"),
  "Shipping 500.00 will be added to what you owe Fast Cargo.");
const posted = { was_taken: "Shipping %(amount)s was taken from %(account)s.",
                 was_owed: "Shipping %(amount)s was added to what you owe %(account)s." };
assert.strictEqual(ship.sentence(posted, 50000, ship.payer({ kind: "cash" }, "", banks, shipLabels), true),
  "Shipping 500.00 was taken from Cash.");
assert.strictEqual(ship.sentence(posted, 50000, ship.payer({ kind: "vendor" }, "Ali Traders", banks, shipLabels), true),
  "Shipping 500.00 was added to what you owe Ali Traders.");
assert.strictEqual(ship.payer({ kind: "vendor" }, "", banks, shipLabels).known, false);
assert.strictEqual(ship.payer({ kind: "party", party: "  " }, "Ali Traders", banks, shipLabels).known, false);
assert.strictEqual(ship.payer({ kind: "cash" }, "", banks, shipLabels).known, true);
// The confirmation is asked only when saving would post, change or remove shipping.
const kept = { total: "500.00", paid_from: { kind: "party", party: "Meezan Bank" } };
assert.strictEqual(ship.change(null, 0, { kind: "cash" }, "Ali"), "none");
assert.strictEqual(ship.change(null, 50000, { kind: "cash" }, "Ali"), "new");
assert.strictEqual(ship.change(kept, 50000, { kind: "party", party: "MEEZAN BANK" }, "Ali"), "none");
assert.strictEqual(ship.change(kept, 48000, { kind: "party", party: "Meezan Bank" }, "Ali"), "changed");
assert.strictEqual(ship.change(kept, 50000, { kind: "cash" }, "Ali"), "changed");
assert.strictEqual(ship.change(kept, 50000, { kind: "party", party: "Other Bank" }, "Ali"), "changed");
assert.strictEqual(ship.change(kept, 0, { kind: "party", party: "Meezan Bank" }, "Ali"), "removed");
const charged = { total: 500, paid_from: { kind: "vendor", party: "Ali Traders" } };
assert.strictEqual(ship.change(charged, 50000, { kind: "vendor" }, "ali traders"), "none");
assert.strictEqual(ship.change(charged, 50000, { kind: "vendor" }, "Bilal Mobiles"), "changed");
assert.strictEqual(ship.change({ total: "20.00", paid_from: { kind: "cash", party: null } }, 2000, { kind: "cash" }, ""), "none");
// A reopened line shows its serials' saved rate.
const rates = { "SN-1": 100, "SN-2": "100.00", "SN-9": 12.5 };
assert.strictEqual(ship.savedRate(rates, ["sn-1", "SN-2"]), "100.00");
assert.strictEqual(ship.savedRate(rates, ["SN-9"]), "12.50");
assert.strictEqual(ship.savedRate(rates, ["SN-3"]), "");
assert.strictEqual(ship.savedRate({}, ["SN-1"]), "");
// Every label the script reads is one the server sends, and the purchase screen calls in only through the hooks.
const shipScript = fs.readFileSync(path.join(__dirname, "..", "static", "js", "landed_cost_purchase.js"), "utf8");
const shipServer = fs.readFileSync(path.join(__dirname, "..", "landed_cost", "purchase.py"), "utf8");
const shipSent = new Set(Array.from(shipServer.matchAll(/^    "([a-z_]+)": gettext_noop\(/gm), match => match[1]));
shipSent.add("cash");
const shipRead = new Set(Array.from(shipScript.matchAll(/labels\.([a-z_]+)/g), match => match[1]));
assert.ok(shipRead.size >= 15);
for (const key of shipRead) assert.ok(shipSent.has(key), `the server sends no ${key} label`);
for (const key of shipSent) assert.ok(shipRead.has(key), `the script never shows the ${key} label`);
const purchaseScript = fs.readFileSync(path.join(__dirname, "..", "static", "js", "purchasing_script.js"), "utf8");
assert.deepStrictEqual(Array.from(new Set(Array.from(purchaseScript.matchAll(/BillShipping\.([a-zA-Z]+)\(/g), match => match[1]))).sort(),
  ["attach", "confirm", "deleteNote", "line", "load", "printed", "row", "totals"]);
assert.strictEqual((purchaseScript.match(/BillShipping\./g) || []).length,
  (purchaseScript.match(/window\.BillShipping/g) || []).length + 1,
  "every call is behind its own check that the script is on the page; saving checks once for its two calls");
// The box and the printed bill name the company's own currency, not one fixed for all.
assert.ok(template("landed_cost/bill_shipping.html").includes('<strong>{{ company_currency|default:"PKR" }} <span data-bill-shipping-total>'));
assert.ok(shipScript.includes('(root.FINANCEE_CURRENCY || "PKR") + " " + money(now.sums.total)') && !/["' ]PKR /.test(shipScript));
// The shipping block renders in one place, on its neighbour's line, and brings its own script.
assert.ok(template("landed_cost/bill_shipping.html").includes("js/landed_cost_purchase.js"));

console.log("PASS: landed cost input helpers");
