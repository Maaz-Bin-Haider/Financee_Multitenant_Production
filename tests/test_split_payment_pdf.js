/* Run the real PDF functions of a purchase and of both returns: a line whose serial numbers are longer
   than a page, and every paper in the company's own currency. The sale invoice has a drawing of its own:
   tests/test_sale_invoice_pdf.js. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const fields = {
  search_name: { value: "A vendor" },
  totalAmount: { textContent: "150.00" },
  totalQtyCount: { textContent: "1" },
};
let page, drawn, rows = [];
const document = {
  getElementById: id => fields[id],
  querySelector: () => null,
  querySelectorAll: selector => selector === ".item-row" ? rows : [],
};
class PDF {
  constructor() { page = 1; drawn = []; }
  text(value, x, y) { drawn.push({ value, x, y, page }); }
  save() {}
  addPage() { page += 1; }
  getTextWidth(value) { return value.length * 1.3; }
  splitTextToSize(value, width) { return value.match(new RegExp(`.{1,${Math.floor(width / 1.3)}}`, "g")); }
}
for (const method of ["setFillColor", "rect", "setTextColor", "setFont", "setFontSize",
  "setDrawColor", "setLineWidth", "line"]) PDF.prototype[method] = () => {};

const format = (text, fields) => text.replace(/%\((\w+)\)s/g, (whole, name) => fields[name] ?? whole);

// ── A line with more serial numbers than a page holds ────────────────────────
fields.purchase_date = { value: "2025-07-03" };
fields.current_purchase_id = { value: "42" };
const purchase = vm.createContext({
  document: { ...document, addEventListener() {} }, setTimeout() {},
  window: { addEventListener() {}, jspdf: { jsPDF: PDF } },
  $: () => ({ ready() {}, on() {} }),
  financeeGettext: text => text, financeeHtml: text => text,
  financeeFormat: format,
});
vm.runInContext(fs.readFileSync("static/js/purchase_invoice_pdf.js", "utf8"), purchase);
purchase.PurchaseInvoicePdf = purchase.window.PurchaseInvoicePdf;
vm.runInContext(fs.readFileSync("static/js/purchasing_script.js", "utf8"), purchase);
const line = (name, serials, comment) => ({
  querySelector: selector => ({ value: selector.includes("item_name") ? name : selector.includes("qty") ? String(serials.length) : "150" }),
  querySelectorAll: selector => selector === ".serial-pair"
    ? serials.map(serial => ({ querySelector: box => ({ value: box === ".sn" ? serial : comment }) }))
    : serials.map(value => ({ value })),
});
const many = count => Array.from({ length: count }, (_, index) => `S${index}X`);
for (const [name, screen] of [["purchase", purchase]]) {
  for (const [count, comment, pages] of [[60, "All Ok", 1], [97, "All Ok", 1], [110, "Box open", 1], [273, "All Ok", 2], [1000, "All Ok", 5]]) {
    const label = `${name} with ${count} pieces on a line`;
    rows = [line("FIRST", ["A1"], comment), line("BIG", many(count), comment), line("LAST", ["B1"], comment)];
    vm.runInContext("downloadInvoicePDF();", screen);
    const body = drawn.filter(text => !/Generated|Printed/.test(text.value));
    assert.ok(body.every(text => text.y <= 285), `${label}: nothing runs off the page or over the footer`);
    const printed = body.map(text => text.value).join(" ");
    for (const serial of ["A1", "B1", ...many(count)]) assert.equal(printed.split(serial).length, 2, `${label}: ${serial}`);
    assert.ok(page >= pages, label);
    const parts = body.filter(text => text.value === "BIG");
    assert.equal(new Set(parts.map(text => text.page)).size, parts.length, `${label}: the item is named once on each page`);
    assert.equal(body.filter(text => text.value === String(count)).length, 1, `${label}: its quantity is printed once`);
  }
  rows = [line("BIG", ["1".repeat(90), "2".repeat(90), "3".repeat(90)], "y".repeat(300))];
  vm.runInContext("downloadInvoicePDF();", screen);
  assert.ok(drawn.filter(text => text.x === 24).every(text => text.value.length * 1.3 <= 172), `${name}: a long line is broken`);
}

// ── The company's own currency ───────────────────────────────────────────────
Object.assign(fields, { current_return_id: { value: "7" }, return_date: { value: "2025-07-04" },
  totalQty: { textContent: "2" }, totalReturnAmount: { textContent: "300.00" } });
const returns = (script) => {
  const screen = vm.createContext({ document: { ...document, addEventListener() {} }, setTimeout() {},
    window: { addEventListener() {}, jspdf: { jsPDF: PDF } }, $: () => ({ ready() {}, on() {} }),
    financeeGettext: text => text, financeeHtml: text => text, financeeFormat: format });
  vm.runInContext(fs.readFileSync(`static/js/${script}`, "utf8"), screen);
  return screen;
};
rows = [line("PHONE", ["A1"], "All Ok")];
const papers = [["purchase", purchase, "downloadInvoicePDF", ["TOTAL AMOUNT:  PKR 150.00", "PKR 150.00",
    "Total Qty: 1   ·   Total Items: 1   ·   Invoice Amount: PKR 150.00"]],
  ["sale return", returns("sale_return_script.js"), "downloadReturnPDF", ["PKR 300.00"]],
  ["purchase return", returns("purchase_return_script.js"), "downloadReturnPDF", ["PKR 300.00"]]];
for (const [name, screen, print, amounts] of papers) {
  for (const code of [undefined, "PKR", "AED"]) {
    screen.window.FINANCEE_CURRENCY = code;
    vm.runInContext(`${print}();`, screen);
    const words = drawn.map(text => String(text.value));
    for (const amount of amounts) assert.ok(words.includes(amount.replace("PKR", code || "PKR")), `${name} in ${code}: ${amount}`);
    assert.equal(words.some(word => word.includes("PKR")), code !== "AED", `${name} in ${code} names no other currency`);
  }
}
console.log("Purchase and return PDFs keep long serial lists on the page and name the company's currency.");
