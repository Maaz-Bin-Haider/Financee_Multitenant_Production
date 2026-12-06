/* Run the real sale PDF function against an invoice with persisted allocations. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const fields = {
  search_name: { value: "Cash Sale" },
  sale_date: { value: "2025-07-03" },
  current_sale_id: { value: "42" },
  totalAmount: { textContent: "150.00" },
  totalQtyCount: { textContent: "1" },
};
const row = {
  querySelector: selector => ({
    "input.item_name": { value: "Test phone" },
    ".unit_price": { value: "150" },
    ".qty-box": { value: "1" },
  })[selector],
  querySelectorAll: () => [{ value: "TEST-IMEI" }],
};
const recorded = [];
let filename;
const document = {
  getElementById: id => fields[id],
  querySelector: () => null,
  querySelectorAll: selector => selector === ".item-row" ? [row] : [],
};
class PDF {
  text(value) { recorded.push(value); }
  save(value) { filename = value; }
}
for (const method of ["setFillColor", "rect", "setTextColor", "setFont", "setFontSize",
  "setDrawColor", "setLineWidth", "line", "addPage"]) PDF.prototype[method] = () => {};

const context = vm.createContext({
  document,
  window: { addEventListener() {}, jspdf: { jsPDF: PDF } },
  $: () => ({ ready() {} }),
  financeeGettext: text => text,
  financeeFormat: (text, fields) => text.replace(/%\((\w+)\)s/g, (whole, name) => fields[name] ?? whole),
});
vm.runInContext(fs.readFileSync("static/js/sales_script.js", "utf8"), context);
vm.runInContext(`
  savedSalePayments = [
    {method: "cash", amount: "50.00"},
    {method: "bank", bank_name: "Meezan Bank", amount: "100.00", reference: "BANK-TEST"}
  ];
  downloadInvoicePDF();
`, context);
assert.match(filename, /42.*\.pdf$/);
for (const line of ["Paid in full", "Balance due 0.00", "Cash · 50.00",
  "Meezan Bank · 100.00 · BANK-TEST", "TEST-IMEI"]) assert.ok(recorded.includes(line), line);
recorded.length = 0;
vm.runInContext("savedSalePayments = []; downloadInvoicePDF();", context);
assert.ok(!recorded.includes("Paid in full"));
assert.ok(!recorded.includes("Balance due 0.00"));
console.log("Split invoices print both saved amounts and legacy sales keep their existing PDF.");
