#!/usr/bin/env node
/* Older entries and the locked party: a History popup adds the 20 documents before the ones it shows,
   Recent Transactions asks for the latest of the pressed kind, a saved return keeps its party, and who
   may only look at opening stock still gets its list. A link to a load opens it. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const script = (name) => fs.readFileSync(path.join(root, "static", "js", name), "utf8").replace(/\r\n/g, "\n");
const settled = () => new Promise((resolve) => setTimeout(resolve, 0));

/* The live version of a function; some scripts keep an older one, commented out, above it. */
function body(code, head) {
  const start = code.lastIndexOf(`\n${head}`);
  assert.ok(start >= 0, head);
  return code.slice(start, code.indexOf("\n}\n", start) + 2);
}

async function main() {
  // ── The History popups ───────────────────────────────────────────────────
  const window = {};
  let answer;
  const asked = [];
  new Function("window", "gettext", "fetch", "Event", script("older_history.js"))(window, (text) => text,
    (url) => { asked.push(url); return answer(); }, class { constructor(type) { this.type = type; } });
  const { button, attach } = window.OlderHistory;
  const twenty = Array.from({ length: 20 }, (_, n) => ({ id: n }));
  assert.ok(button(twenty, false).includes("Show older"));
  assert.strictEqual(button(twenty, true), "", "a popup of chosen dates lists everything");
  assert.strictEqual(button(twenty.slice(1), false), "", "fewer than 20 are all there are");
  assert.strictEqual(button({ success: false }, false), "");

  const more = { addEventListener(_, run) { this.press = run; }, textContent: "Show older", hidden: false, disabled: false };
  const table = { rows: "", insertAdjacentHTML(_, html) { this.rows += html; } };
  const filtered = [];
  const popup = { querySelector: (what) => what === "[data-older-history]" ? more : table };
  attach(popup, "/sale/get-sale-summary/", "tbody", (entry, at) => `${entry.id}@${at} `, { value: "ali", dispatchEvent: (event) => filtered.push(event.type) });
  answer = () => Promise.resolve({ json: () => twenty.map(({ id }) => ({ id: id + 20 })) });
  await more.press(); await settled();
  assert.strictEqual(asked[0], "/sale/get-sale-summary/?skip=20");
  assert.ok(table.rows.startsWith("20@20 21@21 ") && table.rows.endsWith("39@39 "), "the next 20 follow, counted on");
  assert.deepStrictEqual(filtered, ["keyup"], "and follow what is typed in the filter box");
  assert.strictEqual(more.hidden, false);
  answer = () => Promise.reject(new Error("no connection"));
  await more.press(); await settled();
  assert.ok(/try again/.test(more.textContent) && !more.disabled && !more.hidden, "a failed load can be tried again");
  answer = () => Promise.resolve({ json: () => ({ success: false, message: "No" }) });
  await more.press(); await settled();
  assert.ok(!more.hidden && table.rows.endsWith("39@39 "));
  answer = () => Promise.resolve({ json: () => [] });
  await more.press(); await settled();
  assert.deepStrictEqual(asked.slice(1), Array(3).fill("/sale/get-sale-summary/?skip=40"), "a failed load skips nothing");
  assert.strictEqual(more.hidden, true, "an exact number of pages ends quietly");
  for (const [name, template] of [["sales_script.js", "sale_templates/sale_template.html"],
    ["purchasing_script.js", "purchase_templates/purchasing_template.html"],
    ["sale_return_script.js", "sale_return_templates/sale_return_template.html"],
    ["purchase_return_script.js", "purchase_return_templates/purchase_return_template.html"]]) {
    assert.ok(script(name).includes("OlderHistory.button(") && script(name).includes("OlderHistory.attach("), name);
    const page = fs.readFileSync(path.join(root, "templates", template), "utf8");
    assert.ok(page.indexOf("js/older_history.js") >= 0 && page.indexOf("js/older_history.js") < page.indexOf(`js/${name}`), template);
  }

  // ── Recent Transactions ──────────────────────────────────────────────────
  // The earlier Dashboard and the new one each load the list the same way.
  for (const home of [script("home_script.js"), script("home_dashboard.js")]) {
    const calls = [];
    const drawn = [];
    const boxes = { "txn-search": { value: "" }, "txn-feed": { innerHTML: "" } };
    const waiting = [];
    const dash = new Function("$", "apiFetch", "API", "renderTxns",
      `let allTxns = [], txnType = "all"; ${body(home, "async function loadRecentTransactions(")} ${body(home, "function searchTxns(")};
       return { load: loadRecentTransactions, kind: (type) => { txnType = type; } };`)(
      (id) => boxes[id] ??= { innerHTML: "", value: "", classList: { add() {}, remove() {} } },
      (_, params) => { calls.push(params); return new Promise((done) => waiting.push(done)); },
      { recentTransactions: "/recent/" }, (rows) => drawn.push(rows.map((row) => row.type).join()));
    const mixed = [{ type: "Sale", party_name: "ALI" }, { type: "Payment", party_name: "BILAL" }];
    dash.load(); waiting.shift()(mixed); await settled();
    assert.deepStrictEqual([calls[0], drawn.pop()], [{ limit: 20 }, "Sale,Payment"]);
    dash.kind("Payment"); dash.load();
    dash.kind("Receipt"); dash.load();
    waiting.pop()([{ type: "Receipt", party_name: "ALI" }]); await settled();
    waiting.pop()([{ type: "Payment", party_name: "BILAL" }]); await settled();
    assert.deepStrictEqual(calls.slice(1), [{ limit: 20, type: "Payment" }, { limit: 20, type: "Receipt" }]);
    assert.strictEqual(drawn.pop(), "Receipt", "a late answer of another button changes nothing");
    boxes["txn-search"].value = "nobody";
    dash.load(); waiting.pop()([{ type: "Receipt", party_name: "ALI" }]); await settled();
    assert.strictEqual(drawn.pop(), "", "the search box still filters");
  }

  // ── A saved return keeps its party ───────────────────────────────────────
  for (const [name, cash, render] of [["sale_return_script.js", "Cash Sale", "function renderSaleReturnData("],
    ["purchase_return_script.js", "Cash Purchase", "function renderPurchaseReturnData("]]) {
    const code = script(name);
    const party = { value: "ALI", style: {} }, badge = { style: {} };
    const types = { cash: { value: "cash" }, credit: { value: "credit", checked: true } };
    const lock = new Function("document", "financeeGettext", `${body(code, "function lockParty(")}; return lockParty;`)({
      getElementById: (id) => ({ search_name: party, cashReturnBadge: badge })[id],
      querySelector: (what) => types[/value="(\w+)"/.exec(what)[1]],
      querySelectorAll: () => Object.values(types),
    }, (text) => text);
    lock(true);
    assert.ok(party.readOnly && types.cash.disabled && types.credit.checked && /cannot be changed/.test(party.title), name);
    party.value = cash;
    lock(true);
    assert.ok(types.cash.checked && badge.style.display === "inline", `${name}: a cash return shows as one`);
    party.value = "ALI";
    lock(false);
    assert.ok(!party.readOnly && !types.cash.disabled && party.title === "", `${name}: a new return is free`);
    assert.ok(body(code, render).includes("lockParty("), name);
  }

  // ── Opening Stock without its form ───────────────────────────────────────
  const loaded = [];
  let start;
  const list = { innerHTML: "", dataset: {}, querySelectorAll: () => [], addEventListener() {}, style: {} };
  new Function("window", "document", "fetch", "financeeGettext", "Alerts", "Swal", script("opening_stock_page.js"))(
    { OS_URLS: { list: "/opening-stock/api/list/" } }, {
      addEventListener: (type, run) => { if (type === "DOMContentLoaded") start = run; }, cookie: "",
      getElementById: (id) => id === "loads-body" ? list : null, querySelectorAll: () => [], querySelector: () => null,
    }, (url) => { loaded.push(url); return new Promise(() => {}); }, (text) => text, {}, {});
  start();
  assert.ok(loaded.length >= 1, "who may not load stock still gets the list");

  // ── An opening stock load found by Search everything ─────────────────────
  for (const [search, asked] of [["?open=12", ["/opening-stock/api/details/?id=12"]], ["?open=12x", []], ["", []]]) {
    const urls = [];
    const window = { OS_URLS: { list: "/opening-stock/api/list/", details: "/opening-stock/api/details/" } };
    const root = { location: { search, pathname: "/opening-stock/", hash: "" }, history: { state: null, replaceState() {} } };
    new Function("globalThis", "module", script("record_link.js"))(root, undefined);
    new Function("window", "document", "fetch", "financeeGettext", "Alerts", "Swal", script("opening_stock_page.js"))(
      window, {
        addEventListener: (type, run) => { if (type === "DOMContentLoaded") start = run; }, cookie: "",
        getElementById: (id) => ["loads-body", "details-modal", "details-close"].includes(id) ? list : null,
        querySelectorAll: () => [], querySelector: () => null,
      }, (url) => { urls.push(url); return new Promise(() => {}); }, (text) => text, {}, {});
    window.FinanceeRecordLink = root.FinanceeRecordLink; // base.html loads it after the page's own script
    start();
    assert.deepStrictEqual(urls.filter((url) => String(url).includes("details")), asked, `a link to a load: ${search}`);
  }

  console.log("PASS older entries: history pages, recent transactions by kind, a saved return's party, opening stock's list and links to a load");
}

main().catch((error) => { console.error(error); process.exit(1); });
