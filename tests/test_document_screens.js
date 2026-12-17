#!/usr/bin/env node
/* The screens of sales, purchases, returns, drafts and money entries:
   Enter in a box of a line goes to the next box, a document that fails to load leaves the screen on
   the document it shows, a saved document takes its own pieces back when they are typed again, and a
   barcode scanner, which ends every serial with Enter, goes from one serial box to the next. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const script = (name) => fs.readFileSync(path.join(root, "static", "js", name), "utf8").replace(/\r\n/g, "\n");

/* The live version of a function; some scripts keep an older one, commented out, above it. */
function body(code, head) {
  const start = code.lastIndexOf(`\n${head}`);
  assert.ok(start >= 0, head);
  return code.slice(start, code.indexOf("\n}\n", start) + 2);
}

async function main() {
  // ── Enter in a box of a line ─────────────────────────────────────────────
  class Element {
    constructor(name, options = {}) { Object.assign(this, { name, line: true, offsetParent: {} }, options); }
    matches() { return this.line; }
    focus() { focused = this.name; }
  }
  let focused = null;
  const listeners = {};
  const boxes = [new Element("date", { line: false }), new Element("item"), new Element("hidden item", { offsetParent: null }),
    new Element("price"), new Element("quantity", { readOnly: true }), new Element("serial"), new Element("serial 2", { disabled: true })];
  const document = { addEventListener() {}, querySelectorAll: () => boxes };
  const window = { document, addEventListener(type, run) { listeners[type] = run; } };
  new Function("window", "document", "Element", "module", script("save_once.js"))(window, document, Element, undefined);
  const enter = (name, extra) => {
    const event = { key: "Enter", target: boxes.find((box) => box.name === name), stopped: false,
      preventDefault() { this.stopped = true; }, ...extra };
    focused = null;
    listeners.keydown(event);
    return [event.stopped, focused];
  };
  assert.deepStrictEqual(enter("price"), [true, "serial"], "Enter in the price goes on and does not save");
  assert.deepStrictEqual(enter("item"), [true, "price"], "a box nobody sees is skipped");
  assert.deepStrictEqual(enter("serial"), [true, "serial"], "the last box stays");
  assert.deepStrictEqual(enter("price", { defaultPrevented: true }), [false, null], "a box with its own use of Enter keeps it");
  assert.deepStrictEqual(enter("price", { key: "5" }), [false, null]);
  assert.deepStrictEqual(enter("date"), [false, null], "only the boxes of a line");
  for (const line of ["sales_script.js", "purchasing_script.js", "draft_script.js", "opening_stock_page.js"]) {
    assert.ok(/className\s*=\s*"item-row/.test(script(line)), line);
  }
  for (const line of ["sale_return_script.js", "purchase_return_script.js"]) {
    assert.ok(script(line).includes('"return-serial-row'), line);
  }

  // ── A document that does not load ────────────────────────────────────────
  for (const [name, load, field, open] of [
    ["sales_script.js", "navigateSale", "current_sale_id", "viewSaleDetails"],
    ["purchasing_script.js", "navigatePurchase", "current_purchase_id", "viewPurchaseDetails"],
    ["sale_return_script.js", "navigateSaleReturn", "current_return_id", "viewSaleReturnDetails"],
    ["purchase_return_script.js", "navigatePurchaseReturn", "current_return_id", "viewPurchaseReturnDetails"],
    ["payments_page.js", "navigatePayment", "current_payment_id"],
    ["receipts_page.js", "navigateReceipt", "current_receipt_id"],
    ["contra_page.js", "navigateContra", "current_contra_id"],
  ]) {
    const code = script(name);
    const plain = ["payments_page.js", "receipts_page.js", "contra_page.js"].includes(name);
    const asked = [];
    const shown = { value: "5" };
    const quiet = () => {};
    const run = new Function("document", "fetch", "Alerts", "Swal", "financeeGettext", "console",
      body(code, `${plain ? "" : "async "}function ${load}(`) + (open ? body(code, `function ${open}(`) : "")
      + `; return ${open || `(id) => ${load}("current", id)`};`)(
      { getElementById: (id) => { assert.strictEqual(id, field, name); return shown; } },
      (url) => { asked.push(url); return Promise.reject(new Error("no connection")); },
      { error: quiet, notify: quiet }, { close: quiet }, (text) => text, { error: quiet });
    run(8);
    await new Promise((resolve) => setTimeout(resolve, 0));
    assert.ok(asked[0].includes("action=current&current_id=8"), `${name}: ${asked[0]}`);
    assert.strictEqual(shown.value, "5", `${name}: the screen still shows 5, so Save must correct 5`);
  }
  // The links of invoice allocation and linked expenses open a document the same way.
  for (const name of ["invoice_allocation_shortcut.js", "landed_cost_shortcut.js", "landed_cost_reports.js"]) {
    assert.ok(/navigate\("current", (selected|wanted)\)/.test(script(name)), name);
    assert.ok(!/input\.value = (selected|wanted)/.test(script(name)), name);
  }

  // ── A document takes its own pieces back ─────────────────────────────────
  const sale = script("sales_script.js");
  const cache = new Map();
  const urls = [];
  const look = new Function("_serialLookupCache", "_norm", "fetch", "document", "financeeGettext",
    `${body(sale, "function fetchItemBySerial(")}; return fetchItemBySerial;`)(
    cache, (text) => String(text).trim(), (url) => { urls.push(url); return Promise.resolve({ json: () => ({ success: true }) }); },
    { getElementById: () => ({ value: "31" }) }, (text) => text);
  await look("A/1");
  await look("A/1");
  assert.deepStrictEqual(urls, ["/sale/lookup/A%2F1/?sale_id=31"], "the sale on the screen is named, and asked once");
  assert.ok(body(sale, "function renderSaleData(").includes("_serialLookupCache.clear()"), "another sale asks again");
  assert.ok(body(sale, "function processBulkSerialsText(").includes("sale_id: document.getElementById(\"current_sale_id\").value"));
  for (const name of ["sale_return_script.js", "purchase_return_script.js"]) {
    const render = script(name).slice(script(name).lastIndexOf("  savedPieces.clear();"));
    assert.ok(render.includes("savedPieces.set(item.serial_number, piece)"), name);
    assert.ok(body(script(name), "function addSerialRow(").includes("const own = savedPieces.get(val);"), name);
  }
  const draft = script("draft_script.js");
  assert.ok(body(draft, "async function commitSerial(").includes("savedPieces.has(serial)"));
  assert.ok(body(draft, "function newDraft(").includes("savedPieces.clear()"), "a new draft holds nothing");
  const draftReturn = script("draft_return_script.js");
  assert.ok(body(draftReturn, "async function lookupSerial(").includes("savedPieces.get(serial) ||"));
  assert.ok(body(draftReturn, "function newReturn(").includes("savedPieces.clear()"));

  // ── A barcode scanner on Purchase and Opening Stock ──────────────────────
  for (const name of ["purchasing_script.js", "opening_stock_page.js"]) {
    const code = script(name);
    const indent = name.startsWith("opening") ? "  " : "";
    const part = (head) => {
      const start = code.lastIndexOf(`\n${indent}function ${head}(`);
      assert.ok(start >= 0, `${name}: ${head}`);
      return code.slice(start, code.indexOf(`\n${indent}}\n`, start) + indent.length + 3);
    };
    let at = null;
    class Box {
      constructor() { Object.assign(this, { className: "", value: "", children: [], listeners: {}, style: {}, parent: null }); }
      addEventListener(type, run) { (this.listeners[type] ??= []).push(run); }
      appendChild(child) { child.parent = this; this.children.push(child); }
      focus() { at = this; }
      querySelectorAll(selector) {
        const wanted = selector.split(" ").pop().slice(1);
        return this.children.flatMap((child) => [...(child.className === wanted ? [child] : []), ...child.querySelectorAll(selector)]);
      }
      querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    }
    const row = new Box(), serials = new Box();
    serials.className = "serials";
    row.appendChild(serials);
    const add = new Function("document", "window", "_norm", "financeeGettext", "updateQty", "revalidateRowSerials", "openBulkForRow", "SERIAL_SEP_RE",
      `${part("addSerialPair")}${part("focusNextSerial")}; return addSerialPair;`)(
      { createElement: () => new Box() }, {}, (text) => String(text || "").trim(), (text) => text, () => {}, () => {}, () => {}, /[\n,]/);
    const key = (extra) => {
      const event = { key: "Enter", stopped: false, preventDefault() { this.stopped = true; }, ...extra };
      at.listeners.keydown.forEach((run) => run(event));
      return event.stopped;
    };
    const typed = () => row.querySelectorAll(".sn").map((box) => box.value);
    add(row);
    for (const serial of ["A1", "A2", "A3", "A4"]) {
      assert.strictEqual(at.className, "sn", `${name}: ${serial} is scanned into a serial box`);
      at.value = serial;
      assert.ok(key(), `${name}: Enter does not save the form`);
    }
    assert.deepStrictEqual(typed(), ["A1", "A2", "A3", "A4", ""], `${name}: four scans, four serials`);
    assert.ok(row.querySelectorAll(".cmt").every((box) => box.value === "All Ok"), `${name}: no serial in a comment`);
    key();
    assert.strictEqual(typed().length, 5, `${name}: Enter in an empty box makes no more boxes`);
    const boxes = row.querySelectorAll(".sn");
    Object.assign(boxes[1], { value: "" });
    boxes[0].focus();
    key();
    assert.strictEqual(at, boxes[1], `${name}: an empty box in between is filled first`);
    at.value = "A2";
    row.querySelectorAll(".cmt")[1].focus();
    key();
    assert.strictEqual(at, boxes[4], `${name}: from a comment, Enter goes to the next empty serial box`);
    boxes[0].focus();
    assert.ok(!key({ isComposing: true }) && at === boxes[0], `${name}: Enter that ends a typed character stays`);
    assert.ok(!key({ key: "Tab" }), `${name}: Tab reaches the comment as before`);
  }

  console.log("PASS document screens: Enter, a failed load, a piece typed again, a barcode scanner");
}

main().catch((error) => { console.error(error); process.exit(1); });
