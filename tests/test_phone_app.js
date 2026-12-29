/* Node tests for mobile_app/web/phone.js — the phone app's camera, language, PDF
 * and share window. The browser is a handful of plain objects; the camera, the
 * reader and the share window themselves are proved on real phones
 * (MOBILE_APP_PLAN.md).   node tests/test_phone_app.js */

const assert = require("assert");
const fs = require("fs");
const path = require("path");

const FILES = "/static/financee-go/b1/", WORDS = "/i18n/catalog.js?language=en";
const WEB = path.join(__dirname, "../mobile_app/web");

let passed = 0, failed = 0;
const waiting = [];
function test(name, run) { waiting.push([name, run]); }

/* A browser as phone.js sees one, and what happened to it. */
function browser(changes = {}) {
  const log = { scripts: [], stopped: 0, asked: null, shared: null, clicked: null, broken: new Set(), fonts: [], stored: {} };
  const stream = {
    getTracks: () => [{ stop: () => log.stopped++ }],
    getVideoTracks: () => [{ getCapabilities: () => ({ torch: true }), applyConstraints: async (c) => { log.torch = c; } }],
  };
  const root = {
    navigator: {
      mediaDevices: { getUserMedia: async (asked) => { log.asked = asked; return stream; } },
      canShare: ({ files }) => files[0].type === "application/pdf",
      share: async (what) => { log.shared = what; },
    },
    document: {
      documentElement: {
        dataset: { files: "/static/financee-go/b1/", build: "b1" }, marks: {},
        getAttribute(name) { return name in this.marks ? this.marks[name] : null; },
        setAttribute(name, value) { this.marks[name] = value; },
        removeAttribute(name) { delete this.marks[name]; },
      },
      fonts: { add: (font) => log.fonts.push(font) },
      head: { append: (tag) => { log.scripts.push(tag.src); setImmediate(log.broken.has(tag.src) ? tag.onerror : tag.onload); } },
      createElement: (kind) => (kind === "canvas"
        ? { getContext: () => ({ drawImage: (...how) => { log.drawn = how; }, getImageData: (x, y, w, h) => ({ w, h }) }) }
        : { remove() {}, click() { log.clicked = this; } }),
    },
    FontFace: class { constructor(name, bytes, how) { Object.assign(this, { name, bytes, ...how }); } async load() { return this; } },
    localStorage: { setItem: (name, value) => { log.stored[name] = value; } },
    ZXingWASM: {
      prepareZXingModule: async (how) => { log.reader = how; },
      readBarcodes: async (image, how) => { log.read = { image, how }; return log.results || []; },
    },
    FinanceePdf: { build: (o) => { log.built = o; log.dir = root.document.documentElement.getAttribute("dir"); return { output: () => "%PDF" }; } },
    FinanceeEntry: { invoicePaper: (invoice) => ({ title: "Sale Invoice", filename: `Sale_Invoice_${invoice.number}.pdf`, draw() {} }) },
    jspdf: { jsPDF: function () {} },
    File: class { constructor(parts, name, { type }) { Object.assign(this, { parts, name, type }); } },
    URL: { createObjectURL: () => "blob:1", revokeObjectURL() {} },
    setTimeout() {},
    isSecureContext: true,
    matchMedia: () => ({ matches: true }),
    ...changes,
  };
  const keep = globalThis.FinanceePhone;
  const file = path.join(WEB, "phone.js");
  const make = new Function("globalThis", "module", fs.readFileSync(file, "utf8"));
  make(root, undefined);
  globalThis.FinanceePhone = keep;
  return { phone: root.FinanceePhone, log, root };
}
const video = (size = {}) => ({ videoWidth: 1920, videoHeight: 1080, clientWidth: 390, clientHeight: 400, play: async () => {}, ...size });
const refusing = (name) => ({ navigator: { mediaDevices: { getUserMedia: async () => { throw Object.assign(new Error(), { name }); } } } });

// ── The camera ──────────────────────────────────────────────

test("the back camera opens, and the reader comes from this server", async () => {
  const { phone, log } = browser();
  const scanner = phone.scanner(video());
  assert.strictEqual(await scanner.ready, "");
  assert.strictEqual(log.asked.audio, false);
  assert.deepStrictEqual(log.asked.video.facingMode, { ideal: "environment" });
  assert.deepStrictEqual(log.scripts, [FILES + "vendor/zxing-wasm-3.1.9/zxing_reader.js"]);
  assert.strictEqual(log.reader.overrides.locateFile("zxing_reader.wasm", "https://elsewhere/"), FILES + "vendor/zxing-wasm-3.1.9/zxing_reader.wasm");
});

test("each refusal has its own word", async () => {
  for (const [name, word] of [["NotAllowedError", "refused"], ["NotFoundError", "none"], ["NotReadableError", "busy"], ["TypeError", "failed"]]) {
    assert.strictEqual(await browser(refusing(name)).phone.scanner(video()).ready, word, name);
  }
  assert.strictEqual(await browser({ navigator: {} }).phone.scanner(video()).ready, "none", "no HTTPS, no camera");
});

test("a camera closed while it opens is stopped", async () => {
  const { phone, log } = browser();
  const scanner = phone.scanner(video());
  scanner.close();
  assert.strictEqual(await scanner.ready, "");
  assert.strictEqual(log.stopped, 1);
  assert.deepStrictEqual(await scanner.read(), []);
});

test("without its reader the camera does not stay on", async () => {
  const { phone, log } = browser();
  log.broken.add(FILES + "vendor/zxing-wasm-3.1.9/zxing_reader.js");
  assert.strictEqual(await phone.scanner(video()).ready, "reader");
  assert.strictEqual(log.stopped, 1);
  log.broken.clear();
  assert.strictEqual(await phone.scanner(video()).ready, "", "the next try loads it again");
});

test("only what is in the picture is read", () => {
  const { inView } = browser().phone;
  const part = inView({ width: 1920, height: 1080 }, { width: 400, height: 400 });
  assert.deepStrictEqual(part, { x: 420, y: 0, width: 1080, height: 1080, toWidth: 1080, toHeight: 1080 });
  const tall = inView({ width: 1080, height: 1920 }, { width: 400, height: 300 });
  assert.deepStrictEqual([tall.x, tall.y, tall.width, tall.height], [0, 555, 1080, 810]);
  const large = inView({ width: 3840, height: 2160 }, { width: 1600, height: 900 });
  assert.deepStrictEqual([large.toWidth, large.toHeight], [1600, 900]);
});

test("a read gives the text a hand scanner types, and marks a shop's own code", async () => {
  const { phone, log } = browser();
  const scanner = phone.scanner(video());
  await scanner.ready;
  log.results = [{ text: "\u001dSN1001 ", symbology: "Code128" }, { text: "6291041500213", symbology: "EANUPC" }, { text: "\u0000", symbology: "Code39" }];
  assert.deepStrictEqual(await scanner.read(), [{ text: "SN1001", product: false }, { text: "6291041500213", product: true }]);
  assert.strictEqual(await browser().phone.scanner(video({ videoWidth: 0 })).read().then((all) => all.length), 0, "no picture yet");
});

test("the light", async () => {
  const { phone, log } = browser();
  const scanner = phone.scanner(video());
  assert.strictEqual(scanner.hasTorch(), false, "not before the camera");
  await scanner.ready;
  assert.strictEqual(scanner.hasTorch(), true);
  assert.strictEqual(await scanner.torch(true), true);
  assert.deepStrictEqual(log.torch, { advanced: [{ torch: true }] });
});

// ── The PDF and the share window ────────────────────────────

const DESIGN = ["/static/js/report_pdf.abc.js", "/static/js/entry_page.abc.js"];
const DOCUMENT = JSON.stringify({ filename: "Sample.pdf", title: "Sample", company: "Sample Mobile Traders" });

// ── A file of the phone's ───────────────────────────────────

/* A phone whose user takes this file, or closes the window without one. */
function chooser(file, { redrawn = 1000, readable = true } = {}) {
  const made = browser(), { root, log } = made, plain = root.document.createElement;
  log.boxes = [];
  root.document.body = { append: (box) => log.boxes.push(box) };
  root.Image = class { naturalWidth = 6000; naturalHeight = 4000; async decode() { if (!readable) throw new Error("not a picture"); } };
  root.document.createElement = (kind) => (kind === "canvas"
    ? { getContext: () => ({ fillRect() {}, drawImage: (picture, ...at) => { log.drawn = at; } }),
        toBlob: (done, type) => done({ size: redrawn, type, arrayBuffer: async () => new ArrayBuffer(3) }) }
    : kind === "input" ? { style: {}, marks: {}, heard: {}, files: [file], gone: 0, remove() { this.gone++; },
        setAttribute(name, value) { this.marks[name] = value; }, addEventListener(name, tell) { this.heard[name] = tell; },
        click() { setImmediate(this.heard[file ? "change" : "cancel"]); } }
    : plain(kind));
  return made;
}
const held = (name, type, size) => ({ name, type, size, arrayBuffer: async () => new ArrayBuffer(size > 9 ? 9 : size) });

test("a file is taken as it is, the camera opens when it is asked for, and closing is no choice", async () => {
  const { phone, log } = chooser(held("bill.pdf", "application/pdf", 5));
  assert.deepStrictEqual(await phone.choose("application/pdf", false), { name: "bill.pdf", type: "application/pdf", bytes: new Uint8Array(5) });
  assert.deepStrictEqual([log.boxes[0].accept, log.boxes[0].marks, log.boxes[0].gone], ["application/pdf", {}, 1]);
  await phone.choose("image/png", true);
  assert.deepStrictEqual(log.boxes[1].marks, { capture: "environment" });
  assert.strictEqual(await chooser(null).phone.choose("image/png", false), null);
});

test("a large picture, and one the website does not take, is sent as a smaller JPEG", async () => {
  const mega = 1024 * 1024, chosen = async (file, how) => {
    const { phone, log } = chooser(file, how), { name, type } = await phone.choose("image/png", false);
    return [name, type, log.drawn && log.drawn.slice(2)];
  };
  assert.deepStrictEqual(await chosen(held("IMG.PNG", "image/png", 3 * mega)), ["IMG.jpg", "image/jpeg", [3000, 2000]]);
  assert.deepStrictEqual(await chosen(held("a.heic", "image/heic", 5000), { redrawn: 9000 }), ["a.jpg", "image/jpeg", [3000, 2000]]);
  assert.deepStrictEqual(await chosen(held("a.png", "image/png", 3 * mega), { redrawn: 4 * mega }), ["a.png", "image/png", [3000, 2000]], "no smaller");
  assert.deepStrictEqual(await chosen(held("a.png", "image/png", 2 * mega)), ["a.png", "image/png", undefined], "small enough");
  assert.deepStrictEqual(await chosen(held("a.gif", "image/gif", 9 * mega)), ["a.gif", "image/gif", undefined], "it may move");
  assert.deepStrictEqual(await chosen(held("a.heic", "image/heic", 9), { readable: false }), ["a.heic", "image/heic", undefined], "the website refuses it");
  // Some phones give no ending, or no type.
  assert.deepStrictEqual(await chosen(held("1000012", "image/jpeg", 9)), ["1000012.jpg", "image/jpeg", undefined]);
  assert.deepStrictEqual(await chosen(held("a.JPEG", "", 9)), ["a.JPEG", "image/jpeg", undefined]);
});

test("a file of the website's is shared under its own name", async () => {
  const { phone, log } = browser(), file = phone.prepared("old.pdf", "application/pdf", new Uint8Array(3));
  assert.deepStrictEqual([file.name, file.canShare, await file.share()], ["old.pdf", true, "shared"]);
  assert.strictEqual(log.shared.files[0].parts[0].length, 3);
});

test("a PDF is drawn by the website's own design, and shared alone", async () => {
  const { phone, log, root } = browser();
  const file = await phone.pdf(DESIGN, DOCUMENT);
  assert.deepStrictEqual(log.scripts, [FILES + "vendor/jspdf-2.5.1/jspdf.umd.min.js",
    FILES + "vendor/jspdf-autotable-3.5.31/jspdf.plugin.autotable.min.js", WORDS, ...DESIGN]);
  assert.strictEqual(log.built.jsPDF, root.jspdf.jsPDF);
  assert.strictEqual(log.built.company, "Sample Mobile Traders");
  assert.ok(!("filename" in log.built));
  assert.strictEqual(file.canShare, true);
  assert.strictEqual(await file.share(), "shared");
  assert.deepStrictEqual(Object.keys(log.shared), ["files"]);
  assert.deepStrictEqual([log.shared.files[0].name, log.shared.files[0].type], ["Sample.pdf", "application/pdf"]);
  await phone.pdf(DESIGN, DOCUMENT);
  assert.strictEqual(log.scripts.length, 5, "each script once");
});

test("an invoice is drawn by the website's own hand, under the company's name", async () => {
  const { phone, log } = browser();
  const file = await phone.pdf(DESIGN, JSON.stringify({
    made: ["FinanceeEntry", "invoicePaper", [{ number: 41 }]], company: "Sample Mobile Traders" }));
  assert.strictEqual(file.name, "Sale_Invoice_41.pdf");
  assert.deepStrictEqual([log.built.title, log.built.company, typeof log.built.draw], ["Sale Invoice", "Sample Mobile Traders", "function"]);
});

test("a document with a design of its own is drawn by it, with the words it asks for", async () => {
  const { phone, log, root } = browser();
  let given;
  root.gettext = (text) => (text === "Sale Invoice" ? "سیل انوائس" : text);
  root.SaleInvoicePdf = { build: (...what) => { given = what; log.dir = root.document.documentElement.getAttribute("dir"); return { output: () => "%PDF" }; } };
  await phone.speak("ur", true, []);
  const file = await phone.pdf(DESIGN, JSON.stringify({
    filename: "Sale_Invoice_41.pdf", drawn: ["SaleInvoicePdf", "build", [{ id: 41, note: "\u2066A-1\u2069" }]] }));
  assert.strictEqual(file.name, "Sale_Invoice_41.pdf");
  assert.deepStrictEqual(given, [root.jspdf.jsPDF, { id: 41, note: "A-1" }]);
  assert.strictEqual(log.dir, "rtl");
  assert.strictEqual(log.built, undefined, "and not by the design of the reports");
  assert.strictEqual(root.financeeGettext("Sale Invoice"), "سیل انوائس");
  // As static/js/locale_ui.js has it on the website's own page.
  const site = fs.readFileSync(path.join(__dirname, "../static/js/locale_ui.js"), "utf8");
  const [, words] = site.match(/financeeDisplayLocale = function \(\) \{([\s\S]*?)\n  \};/);
  for (const language of ["en", "ur", "ar"]) {
    await phone.speak(language, language !== "en", []);
    await phone.pdf(DESIGN, DOCUMENT);
    assert.strictEqual(root.financeeDisplayLocale(), new Function("document", words)({ documentElement: { lang: language } }));
  }
});

/* Every call that writes on a document, in order. */
function pen(calls) {
  return class {
    constructor(...how) { calls.push(["new", ...how]); return new Proxy(this, { get: (_, name) => (...given) => { calls.push([name, ...given]); } }); }
  };
}

/* One function of a script of the website, as it stands there: up to the line that closes it. */
function theirs(script, name) {
  const source = fs.readFileSync(path.join(__dirname, "../static/js", script), "utf8");
  const found = source.match(new RegExp(`^( *)function ${name}\\([\\s\\S]*?\\n\\1\\}\\n`, "m"));
  assert.ok(found, `${name} in ${script}`);
  return found[0];
}

/* The website's downloadReturnPDF, on a page with this return on it. */
function websiteReturn(side, stock, paper) {
  const calls = [], say = (text) => `~${text}`;
  const box = (value) => ({ value, textContent: value });
  const boxes = { current_return_id: box(String(paper.number)), search_name: box(paper.party), return_date: box(paper.date),
    totalQty: box(String(paper.pieces)), totalReturnAmount: box(paper.total) };
  const rows = paper.serials.map((one) => ({ querySelector: (name) => box({ ".serial-input": one.serial, ".item-name-input": one.item,
    ".item-price-input": one.price }[name]) }));
  const lines = paper.lines.map((one) => ({ number: one.number, item: one.item, qty: String(one.qty), savedQty: String(one.qty), savedAmount: one.amount }));
  const module = stock === "serial" ? null : stock === "quantity" ? "auto_serial_returns.js" : "auto_serial_items_returns.js";
  const table = module && new Function("rowsNow", "text", "only", `${["wholeQuantity", "money", "lineAmount", "pdfTable"]
    .map((name) => theirs(module, name)).join("")} return pdfTable;`)(() => lines, (name) => paper.words[name.replace("pdf_", "")],
    () => lines.length > 0 && !rows.length);
  const parts = table && { pdfTable: table, text: (name) => paper.words[name.replace("pdf_", "")], only: () => lines.length > 0 && !rows.length };
  const window = { jspdf: { jsPDF: pen(calls) }, FINANCEE_CURRENCY: paper.currency,
    ...(stock === "quantity" && { AutoSerialReturns: parts }), ...(stock === "mixed" && { AutoSerialItemReturns: parts }) };
  const script = side === "sale" ? "sale_return_script.js" : "purchase_return_script.js";
  new Function("window", "document", "financeeGettext", "financeeFormat", "Alerts", "postedWalkInRefunds", "AutoSerialReturns",
    "AutoSerialItemReturns", `${theirs(script, "downloadReturnPDF")} downloadReturnPDF();`)(window,
    { getElementById: (id) => boxes[id], querySelectorAll: () => rows }, say, (text, values) => `~${text} ${values.value0}`, {},
    paper.refunds.map((one) => ({ method: "bank", bank_name: one.to, amount: one.amount })), parts, parts);
  const [, filename] = calls.pop();
  return { calls, filename };
}

test("a return is drawn as the website draws it, for every way of keeping stock", async () => {
  const words = { total: "Total Quantity:", document: "Invoice", item: "Item", qty: "Qty", amount: "Amount" };
  const serials = (count) => Array.from({ length: count }, (_, n) => ({ serial: `SN-${n}`, item: n % 9 ? "PHONE X" : "", price: n % 7 ? "1450.5" : "" }));
  const lines = (count) => Array.from({ length: count }, (_, n) => ({ number: 40 + n, item: `CABLE ${n}`, qty: n + 1, amount: `${n + 1}50.00` }));
  const refunds = [{ to: "Cash", amount: "400.00" }, { to: "HBL", amount: "600.00" }];
  const paper = { number: 7, party: "AL NOOR", date: "2026-12-20", currency: "AED", pieces: 3, total: "4351.50", serials: [], lines: [], refunds: [], words };
  const cases = [
    ["serial", { serials: serials(3) }], ["serial", { serials: serials(70), refunds }], ["serial", { serials: serials(23), refunds }],
    ["quantity", { lines: lines(2) }], ["quantity", { lines: lines(65) }],
    ["mixed", { serials: serials(2), lines: lines(2), refunds }], ["mixed", { lines: lines(3) }], ["mixed", { serials: serials(4) }]];
  let compared = 0;
  for (const side of ["sale", "purchase"]) {
    for (const [stock, more] of cases) {
      if (side === "purchase") delete more.refunds;
      const said = { ...paper, ...more, side, words: stock === "serial" ? { ...words, total: "" } : words }, calls = [];
      const site = websiteReturn(side, stock, said);
      globalThis.financeeGettext = (text) => `~${text}`;
      globalThis.financeeFormat = (text, values) => `~${text} ${values.value0}`;
      require(path.join(WEB, "return_pdf.js")).build(pen(calls), said);
      delete globalThis.financeeGettext; delete globalThis.financeeFormat;
      // The website sets a colour or a size again here and there, which draws nothing, and doubles a word in one place.
      const drawing = (all) => {
        const now = {}, done = [];
        for (const [name, ...given] of all) {
          if (/^set/.test(name)) now[name] = given;
          else done.push([name, ...given.filter((one) => one !== undefined), { ...now }]);
        }
        return JSON.stringify(done, null, 1).replace("Generated Generated", "Generated");
      };
      assert.strictEqual(drawing(calls), drawing(site.calls), `${side}, ${stock}`);
      assert.strictEqual(site.filename, `${side === "sale" ? "SaleReturn" : "PurchaseReturn"}_7.pdf`);
      compared++;
    }
  }
  assert.strictEqual(compared, 16);
});

test("the app's own drawing of a return is asked for beside phone.js", async () => {
  const { phone, log, root } = browser();
  root.FinanceeReturnPdf = { build: () => ({ output: () => "%PDF" }) };
  await phone.pdf(DESIGN, JSON.stringify({ filename: "SaleReturn_7.pdf", drawn: ["FinanceeReturnPdf", "build", [{}]] }));
  assert.ok(log.scripts.includes(`${FILES}return_pdf.js`), log.scripts.join());
  await phone.pdf(DESIGN, JSON.stringify({ filename: "SaleReturn_7.pdf", drawn: ["FinanceeReturnPdf", "build", [{}]] }));
  assert.strictEqual(log.scripts.filter((one) => one.endsWith("return_pdf.js")).length, 1, "once");
});

test("a transfer's slip is drawn as the website draws it", () => {
  // The website's words for it, and the page's own script beside the app's.
  const python = fs.readFileSync(path.join(__dirname, "../stock_locations/transfers.py"), "utf8");
  const labels = Object.fromEntries([...python.matchAll(/"(\w+)": gettext_noop\("([^"]*)"\)/g)].map(([, key, text]) => [key, `~${text}`]));
  const { drawSlip } = require("../static/js/stock_location_transfers.js");
  const paper = (draw) => {
    const calls = [];
    class Page {
      constructor(how) {
        return new Proxy(this, { get: (_, name) => (name === "splitTextToSize" ? (text, width) => String(text).match(new RegExp(`.{1,${Math.floor(width / 2)}}`, "g"))
          : (...given) => { calls.push([name, ...given]); }) });
      }
    }
    draw(Page);
    const now = {}, done = [];
    for (const [name, ...given] of calls) {
      if (/^set/.test(name)) now[name] = given; else done.push([name, ...given, { ...now }]);
    }
    return done;
  };
  const lines = (count, more = {}) => Array.from({ length: count }, (_, n) => ({ item_name: `PHONE ${n % 4}`, serial: `SN${n}`, state: "in_shipping", ...more }));
  let compared = 0;
  for (const [transfer, company] of [
    [{ lines: lines(5) }, "Sample Mobile Traders"],
    [{ lines: lines(5).concat(lines(3, { state: "cancelled" }), lines(2, { state: "received", item_name: "CASE" })), note: "By van, before noon. ".repeat(12) }, ""],
    [{ lines: lines(400) }, "A"], [{ lines: lines(60, { serial: "S".repeat(40) }) }, "B"], [{ lines: lines(9, { serial: "S".repeat(60), item_name: "LONG NAME ".repeat(20) }) }, "C"],
  ]) {
    const full = { transfer_no: "TR-12", ship_date: "2026-12-20", from: "Main Shop", to: "Second Shop", note: "", ...transfer };
    for (const right of [false, true]) {
      const say = right ? (text) => `سند ${text}` : (text) => text, said = Object.fromEntries(Object.entries(labels).map(([key, text]) => [key, say(text)]));
      const count = full.lines.filter((line) => line.state !== "cancelled").length;
      const words = { title: said.slip_title, transfer: said.transfer, date: said.ship_date, from: said.from, to: said.to, note: said.note,
        item: said.slip_item, serials: said.slip_serials, quantity: said.slip_quantity, total: said.slip_total.replace("%(count)s", count),
        sender: said.slip_sender, receiver: said.slip_receiver };
      const ours = paper((Page) => require(path.join(WEB, "transfer_pdf.js")).build(Page, full, company, words));
      const site = paper((Page) => drawSlip(new Page(), full, said, company));
      assert.ok(site.length > 20);
      assert.deepStrictEqual(ours, site);
      compared++;
    }
  }
  assert.strictEqual(compared, 10);
  // The app gives it the words the website's page has.
  const dart = fs.readFileSync(path.join(__dirname, "../mobile_app/lib/transfers.dart"), "utf8");
  const keys = { title: "slip_title", transfer: "transfer", date: "ship_date", from: "from", to: "to", note: "note", item: "slip_item",
    serials: "slip_serials", quantity: "slip_quantity", total: "slip_total", sender: "slip_sender", receiver: "slip_receiver" };
  for (const [key, name] of Object.entries(keys)) assert.ok(dart.includes(`'${key}': tr('${labels[name].slice(1)}'`), key);
}); // the slip

const pages = require("../mobile_app/tool/report_page.js"), { sheet } = pages;
const caseBook = JSON.parse(fs.readFileSync(path.join(__dirname, "../mobile_app/test/website_cases.json"), "utf8"));
const vm = require("vm");

/* The app's own script beside the website's, without a page. */
function besidePhone(own, theirs, more = {}) {
  const context = vm.createContext({ console, Intl, Date, financeeGettext: (text) => text, financeeDisplayLocale: () => "en-GB", financeeColumnLabel: (name) => `[${name}]`,
    financeeFormat: (text, values) => text.replace(/%\((\w+)\)s/g, (_, key) => String(values[key])), ...more });
  context.window = context;
  for (const file of [path.join(WEB, own), ...theirs.map((name) => path.join(__dirname, "../static/js", name))]) vm.runInContext(fs.readFileSync(file, "utf8"), context);
  return context;
}
// As the app sends them: a date is a date, and the script writes it.
const dated = (filters) => filters.map(([name, value]) => [name, /^\d\d \w{3} \d{4}$/.test(value)
  ? { day: new Date(`${value} UTC`).toISOString().slice(0, 10) } : value]);
const untimed = (text) => text.replace(/^Generated: .*$/m, "Generated: now");

test("a report's PDF and its list are the ones the website makes of its table", async () => {
  const { FinanceeReportTable } = besidePhone("report_table.js", []);
  for (const { table, ...asked } of caseBook.reports) {
    const site = [], ours = [], shown = await pages.accounts(asked, { JsPDF: sheet(site) });
    shown.press("#download_pdf");
    const [, name] = site.pop();
    assert.strictEqual(name, `${table.title.replace(/\s+/g, "_")}_${asked.today}.pdf`);
    const given = { ...table, look: "accounts", filters: dated(table.filters), head: table.head.map((one) => ({ key: one.slice(1, -1) })) };
    FinanceeReportTable.pdf(sheet(ours), given);
    // A table without a foot is told so by the website, which draws nothing.
    const drawn = (calls) => calls.map(([call, first, ...rest]) => {
      if (call !== "autoTable" || first.foot?.length) return [call, first, ...rest];
      const { foot, footStyles, showFoot, ...said } = first;
      return [call, said, ...rest];
    });
    assert.ok(site.length > 60);
    assert.deepStrictEqual(drawn(ours), drawn(site), asked.report);
    assert.strictEqual(untimed(FinanceeReportTable.csv(given)), untimed(shown.press("#download_csv")), asked.report);
  }
  // In another language every word of the list is that language's; the website leaves this one in English.
  const { FinanceeReportTable: spoken } = besidePhone("report_table.js", [], { financeeGettext: (text) => `~${text}` });
  const [{ table }] = caseBook.reports;
  assert.match(spoken.csv({ ...table, look: "accounts", filters: [], head: [] }), /^~Generated: /m);
});

test("a stock report's files are the ones the website makes of its page", async () => {
  const { FinanceeReportTable, financeeColumnLabel } = besidePhone("report_table.js", ["locale_ui.js"], { gettext: (text) => text, document: { documentElement: {} } });
  let compared = 0;
  const same = async (asked, page, site) => {
    page.search(asked.search || "");
    page.press("#download_pdf");
    page.press("#download_csv");
    assert.deepStrictEqual(site.pop(), ["save", asked.name.replace(/csv$/, "pdf")]);
    const ours = [], given = { ...asked.table, filters: dated(asked.table.filters) };
    FinanceeReportTable.pdf(sheet(ours), given);
    assert.ok(site.length > 30);
    assert.deepStrictEqual(ours, site, `${asked.report} ${asked.search || ""}`);
    assert.strictEqual(untimed(FinanceeReportTable.csv(given)), untimed(page.files.at(-1)), asked.report);
    compared++;
  };
  for (const asked of caseBook.stock.reports) { const site = []; await same(asked, await pages.stock(asked, { JsPDF: sheet(site) }), site); }
  for (const asked of caseBook.transfers) { const site = []; await same(asked, await pages.transfers(asked, { JsPDF: sheet(site) }), site); }
  assert.strictEqual(compared, 26);
  for (const [key, name] of Object.entries(caseBook.stock.named)) assert.strictEqual(financeeColumnLabel(key), name);
});

test("a sales report's files are the website's", async () => {
  const { FinanceeFigureFiles } = besidePhone("figure_files.js", []);
  for (const asked of caseBook.sales) {
    const site = [], ours = [], page = await pages.sales(asked, { JsPDF: sheet(site) });
    page.run("exportPDF()");
    assert.deepStrictEqual(site.pop(), ["save", asked.name.replace(/csv$/, "pdf")]);
    FinanceeFigureFiles.sales(sheet(ours), asked.file);
    assert.ok(site.length > 30);
    assert.deepStrictEqual(ours, site, asked.report);
  }
  assert.strictEqual(FinanceeFigureFiles.csv([["a", 'b "c"'], ["1,5", ""]]), '"a","b ""c"""\n"1,5",""');
});

test("the PDF of a monthly report is the website's", () => {
  const { FinanceeFigureFiles } = besidePhone("figure_files.js", []);
  for (const { file, name, answer, ...asked } of caseBook.monthly) {
    const site = [], ours = [];
    pages.monthly({ ...asked, answer }, { JsPDF: sheet(site) });
    assert.deepStrictEqual(site.pop(), ["save", name]);
    const about = asked.report === "position" ? ["As of ", { day: answer.as_of_date }] : [{ day: answer.from_date }, " to ", { day: answer.to_date }];
    FinanceeFigureFiles.statement(sheet(ours), { ...file, about });
    assert.strictEqual(site.length, 8);
    assert.deepStrictEqual(ours, site, name);
  }
});

test("the files of the owner's entries and of the closed months are the website's", async () => {
  const { FinanceeFigureFiles } = besidePhone("figure_files.js", []);
  for (const one of caseBook.logs) {
    const site = [], ours = [], { csv, name } = await pages.log(one, { JsPDF: sheet(site) });
    // The app gives a month and a day as they are, and the script writes them.
    const dated = (rows) => rows.map((row, n) => (one.kind === "equity" || !one.answer.closed[n] ? row
      : [{ month: `${one.answer.closed[n].year}-${String(one.answer.closed[n].month).padStart(2, "0")}-01` }, ...row.slice(1, -1), { day: one.answer.closed[n].closed_at }]));
    FinanceeFigureFiles.log(sheet(ours), { ...one.pdf, rows: dated(one.pdf.rows) });
    assert.deepStrictEqual(site.pop(), ["save", name.replace(/csv$/, "pdf")]);
    assert.strictEqual(site.length, 7);
    assert.deepStrictEqual(ours, site, name);
    const [head, ...rows] = csv.split("\n").map((line) => (line ? line.slice(1, -1).split('","').map((cell) => cell.replace(/""/g, '"')) : []));
    assert.strictEqual(FinanceeFigureFiles.csv([head, ...dated(rows)]), csv);
  }
});

test("the files of the Daily Closing are made by the website's own script", async () => {
  const site = require("../static/js/daily_closing.js"), script = fs.readFileSync(path.join(__dirname, "../static/js/daily_closing.js"), "utf8");
  for (const { answer } of caseBook.closings) {
    const { phone, root } = browser(), drawn = [], made = [], filename = `daily_closing_${answer.date}`;
    root.document.addEventListener = () => {};
    new Function("window", "module", "document", script)(root, undefined, root.document);
    root.jspdf = { jsPDF: function () { return ink(drawn); } };
    root.Blob = root.File = class { constructor(parts, name) { this.name = name; made.push(parts[0]); } };
    await phone.pdf(DESIGN, JSON.stringify({ filename: `${filename}.pdf`, company: "Blue Star", drawn: ["FinanceeDailyClosing", "file", [answer, "Blue Star"]] }));
    const same = [];
    site.pdf(function () { return ink(same); }, site.statement(answer), "Blue Star");
    assert.ok(drawn.length >= 3 && drawn.some(([text]) => text === "Blue Star"));
    assert.deepStrictEqual(drawn, same);
    await phone.csv([], JSON.stringify({ filename: `${filename}.csv`, made: ["FinanceeDailyClosing", "list", [answer]] }));
    assert.strictEqual(made.at(-1), `\ufeff${site.csv(site.sheet(answer))}`);
  }
});

test("a list of stock is drawn as the website's stock reports are", () => {
  const { FinanceeReportTable } = besidePhone("report_table.js", []);
  const html = (text) => String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  for (const { head, rows, csvRows, foot, footCsv } of [caseBook.links.serial, caseBook.links.quantity]) {
    for (const total of [true, false]) {
      const site = [], ours = [];
      const shown = pages.page(["stock_reports.js"], { today: "2026-12-22", JsPDF: sheet(site), more: { FinanceeRecordLink: {} } });
      const line = (cells, plain) => `<tr>${cells.map((cell, n) => `<td data-csv="${html(plain[n])}">${html(cell)}</td>`).join("")}</tr>`;
      shown.box("reportHeader").innerHTML = `<tr>${head.map((one) => `<th>${html(one)}</th>`).join("")}</tr>`;
      shown.box("reportBody").innerHTML = rows.map((row, n) => line(row, csvRows[n]).replace(/data-csv="([^"]*)"/g, (_, text) => `data-csv="${text.replace(/&quot;/g, '"')}"`)).join("");
      shown.box("reportTotals").innerHTML = total ? line(foot, footCsv) : "";
      shown.run('_rMeta = { title: "Linked Expenses", subtitle: "", filters: { "From Date": "01 Dec 2026", Status: "Attached" }, pdfOrientation: "l" }');
      shown.press("#download_pdf");
      assert.deepStrictEqual(site.pop(), ["save", "Linked_Expenses_2026-12-22.pdf"]);
      const given = { look: "stock", title: "Linked Expenses", about: "", filters: dated([["From Date", "01 Dec 2026"], ["Status", "Attached"]]), head, rows, csvRows,
        ...(total && { foot: [foot], footCsv: [footCsv] }) };
      FinanceeReportTable.pdf(sheet(ours), given);
      assert.deepStrictEqual(ours, site);
      assert.strictEqual(untimed(FinanceeReportTable.csv(given)), untimed(shown.press("#download_csv")));
    }
  }
});

test("the lists of invoices and bills are given to the website's design as its page gives them", () => {
  const { FinanceeReportTable, ...context } = besidePhone("report_table.js", []);
  for (const { pdf, csv, name, ...asked } of caseBook.invoices) {
    const site = pages.invoices({ ...asked, statuses: {}, company: "A", today: "2026-12-22" }).given;
    let ours;
    const { FinanceeReportTable: table } = besidePhone("report_table.js", [], { FinanceePdf: { build: (options) => { ours = options; } } });
    table.list("the library", pdf);
    assert.strictEqual(ours.jsPDF, "the library");
    assert.deepStrictEqual(JSON.parse(JSON.stringify(ours.columnStyles)), site.columnStyles);
    for (const section of ["head", "body"]) {
      for (let row = 0; row < pdf.body.length; row++) {
        for (let index = 0; index < pdf.head.length; index++) {
          const [mine, its] = [ours, site].map((options) => { const cell = { section, row: { index: row }, column: { index }, cell: { styles: {} } }; options.didParseCell(cell); return cell.cell.styles; });
          assert.deepStrictEqual(mine, its, `${section} ${row} ${index}`);
        }
      }
    }
  }
  assert.strictEqual(FinanceeReportTable.cells([["=1+1", 'A "B"', 1500.5, null, "-x", "+", "@a", "a=b"]]), `"'=1+1","A ""B""","1500.5","","'-x","'+","'@a","a=b"`);
});

test("a Detailed Ledger's files are the website's own", async () => {
  const items = [{ item_name: "PHONE X", qty: 2, unit_price: 1450.5, sold_price: 1450.5, line_total: 2901, serials: [{ serial: "A1", comment: "Box open" }, { serial: "A2" }] }];
  const row = (day, journal, description, debit, credit, balance, details) => ({ entry_date: day, journal_id: journal, description, party_name: "AL NOOR", account_type: "Accounts Receivable",
    debit, credit, running_balance: balance, invoice_details: details && JSON.stringify(details), created_by: "sara" });
  const rows = [row("2026-11-30", null, "Opening Balance", "500.00", "0.00", "500.00"),
    row("2026-12-02", 71, "Sale Invoice 9", "2901.00", "0.00", "3401.00", { type: "Sale Invoice", sales_invoice_id: 9, customer: "AL NOOR", invoice_date: "2026-12-02", total_amount: 2901, items }),
    row("2026-12-03", 72, 'Paid "in part"', "0.00", "3500.50", "-99.50", { type: "Receipt", receipt_id: 4, party: "AL NOOR", receipt_date: "2026-12-03", method: "Cash", reference_no: "R-1", notes: "", description: "x", amount: 3500.5 }),
    row("2026-12-04", 73, "Sale Return 2", "0.00", "10.00", "-109.50", { type: "Sale Return", sales_return_id: 2, customer: "AL NOOR", return_date: "2026-12-04", total_amount: 10, items: [{ item_name: "PHONE X", serial_number: "A1", sold_price: 10, cost_price: 9 }] }),
    row("2026-12-05", 74, "Opening Balance", "109.50", "0.00", "0.00")];
  let compared = 0;
  for (const [shown, from] of [[rows, "2026-12-01"], [rows.slice(1), "2000-01-01"], [rows.slice(0, 1), "2026-12-01"]]) {
    const ledger = { rows: shown, party: "AL NOOR", from, to: "2026-12-22" };
    for (const details of [false, true]) {
      const site = [], ours = [];
      const page = await pages.ledger(ledger, { JsPDF: sheet(site) });
      page.run(`downloadLedger2PDF(${details})`);
      assert.deepStrictEqual(site.pop(), ["save", `Ledger_AL_NOOR_${from}_2026-12-22_${details ? "Detailed" : "Summary"}.pdf`]);
      const app = besidePhone("ledger_files.js", ["detailed_ledger2.js"], { gettext: (text) => text, FinanceeRecordLink: { url: () => "" }, document: { addEventListener() {}, getElementById: () => null },
        jspdf: { jsPDF: class {} } });
      const before = app.jspdf;
      app.FinanceeLedgerFiles.pdf(sheet(ours), ledger, details);
      assert.ok(site.length > 30);
      // The website's arrows come out of a PDF as other signs, so the app writes none.
      const readable = (text) => text.replace("  →  ", "  –  ").replace(/^[•↑↓⬆⬇↩↪⇄] +/, "");
      const signs = JSON.stringify(ours).match(/[\u2190-\u2bff]/);
      // Nor is it the same second when the second of the two is made.
      const written = (calls, as) => calls.map((call) => (call[0] === "text" && typeof call[1] === "string" ? ["text", untimed(as(call[1])), ...call.slice(2)] : call));
      assert.deepStrictEqual(written(ours, (text) => text), written(site, readable), `${from}, ${details}`);
      assert.strictEqual(signs, null);
      assert.strictEqual(app.jspdf, before, "the library is put back");
      page.run("downloadLedger2CSV()");
      assert.strictEqual(app.FinanceeLedgerFiles.csv(ledger), page.files.at(-1));
      compared++;
    }
  }
  assert.strictEqual(compared, 6);
});

test("a file names the money of the company that asks for it, and no other's", async () => {
  const { phone, log, root } = browser();
  root.DraftReports = { proformaPdfOptions: () => ({ title: "Proforma", money: root.FINANCEE_CURRENCY }), pendingCsv: () => root.FINANCEE_CURRENCY };
  const asked = (more) => JSON.stringify({ filename: "P.pdf", made: ["DraftReports", "proformaPdfOptions", [{}, {}]], ...more });
  await phone.pdf(DESIGN, asked({ currency: "AED" }));
  assert.deepStrictEqual([log.built.money, "currency" in log.built], ["AED", false]);
  await phone.pdf(DESIGN, asked({}));
  assert.strictEqual(log.built.money, undefined, "nothing is left of the last company's");
  const file = await phone.csv(["/static/js/draft_reports.js"], JSON.stringify({ filename: "P.csv", currency: "OMR", made: ["DraftReports", "pendingCsv", [{}]] }));
  await file.share();
  assert.deepStrictEqual(log.shared.files[0].parts, ["\uFEFFOMR"]);
});

test("the files of drafts are made by functions the website still has", () => {
  const { DraftReports } = { DraftReports: require("../static/js/draft_reports.js") };
  const dart = ["drafts.dart", "screens/pending.dart"].map((name) => fs.readFileSync(path.join(__dirname, "../mobile_app/lib", name), "utf8")).join("");
  const named = [...new Set([...dart.matchAll(/'((?:proforma|history|returnHistory|pending)(?:PdfOptions|Csv))'/g)].map(([, name]) => name))].sort();
  assert.deepStrictEqual(named, ["historyPdfOptions", "pendingCsv", "pendingPdfOptions", "proformaPdfOptions", "returnHistoryPdfOptions"]);
  for (const name of named) assert.strictEqual(typeof DraftReports[name], "function", name);
});

test("a list for Excel is the website's own, marked as UTF-8", async () => {
  const { phone, log, root } = browser();
  root.Lists = { csv: (rows) => rows.join("\n") };
  const file = await phone.csv(["/static/js/lists.js"], JSON.stringify({ filename: "list.csv", made: ["Lists", "csv", [["a,b", "1,2", "\u2068Godown\u2069 کی طرف · \u2066TR-1\u2069"]]] }));
  assert.deepStrictEqual(log.scripts, [WORDS, "/static/js/lists.js"], "and no PDF library");
  await file.share();
  const [sent] = log.shared.files;
  assert.deepStrictEqual([sent.name, sent.type, sent.parts], ["list.csv", "text/csv", ["\uFEFFa,b\n1,2\nGodown کی طرف · TR-1"]], "and without marks nobody sees");
});

/* A document as static/js/locale_pdf.js leaves it, that says what is drawn on it. */
function sheetOf(calls) {
  return {
    size: 9, getFontSize() { return this.size; }, text: (text) => { calls.push(text); }, getTextWidth: (text) => text.length, getStringUnitWidth: (text) => text.length, splitTextToSize: (text) => [text],
    autoTable({ body, didParseCell }) {
      for (const raw of body.flat()) {
        const data = { cell: { raw, text: [raw] } };
        if (didParseCell) didParseCell(data);
        this.text(data.cell.text[0]);
      }
    },
  };
}
const NOTICE = ["PROFORMA ONLY - this is not a tax invoice and no payment is due ",
  "against it. These goods are reserved; a sale invoice is raised when the ", "rate is agreed."];

test("what the website's scripts leave in English is said in the app's language, in every PDF", async () => {
  const words = { Customer: "گاہک", "Sale Invoice": "فروخت کی انوائس", Total: "کل", Dr: "ڈیبٹ", Draft: "مسودہ", Amount: "رقم", Open: "ابھی کھلا ہے", [NOTICE.join("")]: "صرف پروفارما۔" };
  const catalogue = { [NOTICE[0]]: "صرف پروفارما ", [NOTICE[2]]: "قیمت طے ہو جائے", "%(value0)s to %(value1)s": "%(value0)s سے %(value1)s تک" };
  const drawing = async (language, draw) => {
    const { phone, root } = browser(), calls = [];
    root.gettext = (text) => (language === "en" ? text : catalogue[text] || text);
    root.FinanceePdfText = { attach: (doc) => doc };
    root.SaleInvoicePdf = { build: () => {
      const doc = root.FinanceePdfText.attach(sheetOf(calls));
      draw(root.FinanceePdfText.attach(doc), root);
      return { output: () => "%PDF" };
    } };
    await phone.speak(language, language !== "en", [], language === "en" ? null : words);
    const file = JSON.stringify({ filename: "a.pdf", drawn: ["SaleInvoicePdf", "build", []] });
    await phone.pdf([], file);
    const [once] = [calls.splice(0)];
    await phone.pdf([], file);
    assert.deepStrictEqual(calls, once, "the same each time");
    return once;
  };
  const asked = [], widths = [];
  const lines = ["Customer", "Customer: TOTAL TRADERS   |   Total: 5.00 Dr", "Draft #9   \u00b7   Total Traders", "Amount (PKR)", "بیلنس 1,250.00 Dr", "loan 5 Dr", "\u2191 Sale Invoice \u2014 J# 4", "\u2191 up",
    "24 Dec 2026", "x 24 Dec 2026 at 04:05:06", "01 Dec 2026 to 24 Dec 2026", ["Total", "a"]];
  const draw = (doc, root) => {
    for (const line of lines) doc.text(line, 1, 1);
    doc.text(doc.splitTextToSize(`${root.financeeGettext(NOTICE[0])}${NOTICE[1]}${root.financeeGettext(NOTICE[2])} More.`, 9), 1, 1);
    widths.push(doc.getTextWidth("Total"));
    doc.text("AMOUNT", 1, 1);
    doc.size = 6.5;
    for (const label of ["AMOUNT", "AMOUNT (PKR)", "SALE INVOICE", "NOVA"]) doc.text(label, 1, 1);
    doc.autoTable({ body: [["Sale Invoice", "Open", "Sale Invoice 12", "AMOUNT"]], didParseCell: (data) => asked.push(data.cell.raw) });
  };
  assert.deepStrictEqual(await drawing("ur", draw), ["گاہک", "گاہک: TOTAL TRADERS   |   کل: 5.00 ڈیبٹ", "مسودہ #9   \u00b7   Total Traders", "رقم (PKR)", "بیلنس 1,250.00 ڈیبٹ", "loan 5 Dr", "فروخت کی انوائس \u2014 J# 4", "\u2191 up",
    "\u200f24 دسمبر، 2026", "x \u200f24 دسمبر، 2026 04:05:06", "\u200f01 دسمبر، 2026 سے \u200f24 دسمبر، 2026 تک", ["کل", "a"], ["صرف پروفارما۔ More."], "AMOUNT", "رقم", "رقم (PKR)", "فروخت کی انوائس", "NOVA",
    "فروخت کی انوائس", "ابھی کھلا ہے", "فروخت کی انوائس 12", "AMOUNT"]);
  assert.deepStrictEqual([widths[0], asked.slice(0, 4)], [2, ["Sale Invoice", "Open", "Sale Invoice 12", "AMOUNT"]], "and its script still finds its own words in a table");
  assert.deepStrictEqual(await drawing("en", draw), [...lines, [`${NOTICE.join("")} More.`], "AMOUNT", "AMOUNT", "AMOUNT (PKR)", "SALE INVOICE", "NOVA", "Sale Invoice", "Open", "Sale Invoice 12", "AMOUNT"], "nothing is touched in English");
});

test("a list for Excel says them too, and keeps its days for Excel", async () => {
  const rows = [["Date", '"Open"', "Customer"], ["24 Dec 2026", "Open", '"He said ""Total"""'], ["", "Total: 5", "TOTAL"]];
  const list = async (language) => {
    const { phone, log, root } = browser();
    root.Lists = { csv: () => rows.map((row) => row.join(",")).join("\n") };
    await phone.speak(language, language !== "en", [], language === "en" ? null : { Date: "تاریخ", Open: "ابھی, کھلا", Total: "کل" });
    await (await phone.csv([], JSON.stringify({ filename: "a.csv", made: ["Lists", "csv", []] }))).share();
    return log.shared.files[0].parts[0];
  };
  assert.strictEqual(await list("ur"), '\uFEFFتاریخ,"ابھی, کھلا",Customer\n24 Dec 2026,"ابھی, کھلا","He said ""Total"""\n,کل: 5,TOTAL');
  assert.strictEqual(await list("en"), `\uFEFF${rows.map((row) => row.join(",")).join("\n")}`);
});

test("a workbook is the website's own, made by the library it uses", async () => {
  const { phone, log, root } = browser();
  root.Books = { made: (name) => ({ xlsx: { writeBuffer: async () => `the bytes of ${name}` } }) };
  const file = await phone.xlsx(["/static/js/books.js"], JSON.stringify({ filename: "Profit.xlsx", made: ["Books", "made", ["profit"]] }));
  assert.deepStrictEqual(log.scripts, [FILES + "vendor/exceljs-4.3.0/exceljs.min.js", WORDS, "/static/js/books.js"]);
  await file.share();
  const [sent] = log.shared.files;
  assert.deepStrictEqual([sent.name, sent.type, sent.parts], ["Profit.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ["the bytes of profit"]]);
});

// ── The language ────────────────────────────────────────────

test("a document is drawn in the app's language and direction, the page stays", async () => {
  const { phone, log, root } = browser();
  const page = root.document.documentElement;
  await phone.speak("ur", true, ["light", "bold"]);
  assert.strictEqual(page.lang, "ur");
  assert.strictEqual(log.stored["financee-go-language"], "ur", "for the opening page");
  assert.deepStrictEqual(log.fonts.map((font) => [font.name, font.bytes, font.weight]), [["Tahoma", "light", "100 500"], ["Tahoma", "bold", "600 900"]]);
  assert.ok(log.fonts.every((font) => !/U\+00/.test(font.unicodeRange)), "Latin letters stay the phone's own");
  root.gettext = (text) => ({ "Page %(n)s of %(all)s": "صفحہ %(n)s از %(all)s" }[text] || text);
  await phone.pdf(DESIGN, DOCUMENT);
  assert.ok(log.scripts.includes("/i18n/catalog.js?language=ur"));
  assert.strictEqual(root.financeeFormat("Page %(n)s of %(all)s", { n: 1, all: 2 }), "صفحہ 1 از 2");
  assert.strictEqual(log.dir, "rtl", "while it is drawn");
  assert.strictEqual(page.getAttribute("dir"), null, "and not after it");
  root.FinanceePdf.build = () => { throw new Error("no"); };
  await assert.rejects(phone.pdf(DESIGN, DOCUMENT));
  assert.strictEqual(page.getAttribute("dir"), null, "nor after a failure");
});

test("the marks that keep a figure in order do not reach what cannot print them", async () => {
  const { phone, log } = browser();
  await phone.pdf(DESIGN, JSON.stringify({ filename: "a.pdf", title: "\u2066PKR 5,250.00\u2069", body: [["\u2066SN1001\u2069", "رقم \u2066SN1\u2069"]] }));
  assert.strictEqual(log.built.title, "PKR 5,250.00");
  assert.deepStrictEqual(log.built.body, [["SN1001", "رقم \u2066SN1\u2069"]]);
});

test("the letters go to the drawing of the website under the name it asks for", () => {
  const drawing = fs.readFileSync(path.join(__dirname, "../static/js/locale_pdf.js"), "utf8");
  assert.ok(drawing.includes("'px Tahoma, Arial, sans-serif'"));
});

/* What a drawing asks of its pen, where a letter is one wide and a line is cut to what holds it. */
function ink(log) {
  const doc = { internal: { pageSize: { width: 600, height: 800, getWidth: () => 210, getHeight: () => 297 }, getNumberOfPages: () => 1 },
    lastAutoTable: { finalY: 90 }, getTextWidth: (text) => String(text).length, splitTextToSize: (text, room) => [text.slice(0, room)], output: () => "%PDF" };
  return new Proxy(doc, { get: (kept, name) => kept[name] || ((...how) => {
    if (name === "text") log.push([String(how[0]), how[1], how[2]]);
    if (name === "autoTable" && how[0].didDrawPage) how[0].didDrawPage({ pageNumber: 1 });
  }) });
}

test("every PDF names the company of the one who makes it, and no other's", async () => {
  const table = { look: "accounts", title: "Trial Balance", head: ["A"], columns: ["A"], rows: [["1"]] };
  const papers = {
    FinanceeReportTable: ["pdf", [table]],
    FinanceeFigureFiles: ["sales", [{ title: "Sales Summary", sub: "", from: "a", to: "b", head: ["A"], figures: [], rows: [] }]],
    FinanceeReturnPdf: ["build", [{ side: "sale", number: 1, party: "P", date: "d", currency: "AED", pieces: 1, total: "1", serials: [], lines: [], refunds: [], words: {} }]],
  };
  for (const [name, [make, what]] of [...Object.entries(papers),
    ["FinanceeFigureFiles", ["statement", [{ title: "Company Position", about: [], tables: [] }]]], ["PurchaseInvoicePdf", ["build", []]]]) {
    const { phone, root } = browser(), written = [];
    root.jspdf = { jsPDF: function () { return ink(written); } };
    root.PurchaseInvoicePdf = { build: (JsPDF) => new JsPDF() };
    if (name !== "PurchaseInvoicePdf") {
      const file = { FinanceeReportTable: "report_table", FinanceeFigureFiles: "figure_files", FinanceeReturnPdf: "return_pdf" }[name];
      new Function("globalThis", "module", fs.readFileSync(path.join(__dirname, `../mobile_app/web/${file}.js`), "utf8"))(root, undefined);
    }
    for (const company of ["Sample Mobile Traders", "Blue Star"]) {
      written.length = 0;
      await phone.pdf(DESIGN, JSON.stringify({ filename: "a.pdf", company, drawn: [name, make, what] }));
      const named = written.map(([text]) => text).filter((text) => /^(Sample|Blue|Financee$)/.test(text));
      assert.deepStrictEqual([...new Set(named)], [company], `${name}.${make}`);
    }
  }
});

test("a PDF the website words itself has the company before what it is about", async () => {
  const { phone, log, root } = browser();
  root.DraftReports = { pendingPdfOptions: (context) => ({ title: "Pending", context }) };
  for (const [context, all] of [["All open drafts", "Blue Star   ·   All open drafts"], ["", "Blue Star"]]) {
    await phone.pdf(DESIGN, JSON.stringify({ filename: "P.pdf", company: "Blue Star", made: ["DraftReports", "pendingPdfOptions", [context]] }));
    assert.strictEqual(log.built.context, all);
  }
});

test("closing the share window is not a failure", async () => {
  for (const [name, word] of [["AbortError", "closed"], ["NotAllowedError", "failed"]]) {
    const { phone, root } = browser();
    root.navigator.share = async () => { throw Object.assign(new Error(), { name }); };
    assert.strictEqual(await (await phone.pdf(["t.js"], DOCUMENT)).share(), word);
  }
});

test("a phone that cannot share files is told so, and downloads", async () => {
  const { phone, log, root } = browser();
  root.navigator.canShare = () => false;
  const file = await phone.pdf(["t.js"], DOCUMENT);
  assert.strictEqual(file.canShare, false);
  file.download();
  assert.deepStrictEqual([log.clicked.href, log.clicked.download], ["blob:1", "Sample.pdf"]);
});

test("Android shares a CSV and a PDF, but no workbook, whatever it says", async () => {
  const { phone, root } = browser();
  Object.assign(root.navigator, { userAgent: "Mozilla/5.0 (Linux; Android 16) Chrome/149", canShare: () => true });
  Object.assign(root, { Books: { book: () => ({ xlsx: { writeBuffer: async () => "" } }), text: () => "a,b" } });
  const made = (kind, name) => phone[kind]([], JSON.stringify({ filename: `Profit.${kind}`, made: ["Books", name, []] }));
  assert.strictEqual((await made("xlsx", "book")).canShare, false);
  assert.strictEqual((await made("csv", "text")).canShare, true);
  assert.strictEqual((await phone.pdf(["t.js"], DOCUMENT)).canShare, true);
  root.navigator.userAgent = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_5 like Mac OS X)";
  assert.strictEqual((await made("xlsx", "book")).canShare, true);
});

test("what the phone can do", () => {
  assert.deepStrictEqual({ ...browser().phone.facts() }, { homeScreen: true, secure: true, camera: true, sharing: true });
  assert.deepStrictEqual({ ...browser({ navigator: {}, matchMedia: undefined, isSecureContext: false }).phone.facts() },
    { homeScreen: false, secure: false, camera: false, sharing: false });
});

// ── The files it asks for ───────────────────────────────────

test("every vendor file it names is there, in a version the website loads", () => {
  const source = fs.readFileSync(path.join(WEB, "phone.js"), "utf8");
  const names = [...source.matchAll(/VENDOR \+ "([^"]+\.js)"/g)].map((found) => found[1]);
  assert.strictEqual(names.length, 3);
  for (const name of [...names, "zxing-wasm-3.1.9/zxing_reader.js", "zxing-wasm-3.1.9/zxing_reader.wasm"]) {
    assert.ok(fs.existsSync(path.join(WEB, "vendor", name)), name);
    assert.ok(fs.existsSync(path.join(WEB, "vendor", path.dirname(name), "LICENSE.txt")), `the licence of ${name}`);
  }
  const templates = path.join(__dirname, "../templates");
  const pages = fs.readdirSync(templates, { recursive: true }).filter((name) => name.endsWith(".html"))
    .map((name) => fs.readFileSync(path.join(templates, name), "utf8")).join("");
  for (const name of names) {
    const [, library, version] = name.match(/^(.+)-([\d.]+)\//);
    assert.ok(new RegExp(`/${library}/${version.replace(/\./g, "\\.")}/`).test(pages), `${library} ${version}`);
  }
});

// ── The app's own files, for use without internet ───────────

/* A phone whose helper (worker.js) finds what the server has: the new app, or
 * nothing whole. */
function helped(comes) {
  const kept = new Map([["financee-go-b1", true], ["financee-go-b2", false], ["someone-else", true]]), log = { updates: 0, gone: 0 }, stored = {};
  const helper = {
    active: {}, installing: null, waiting: null,
    async update() {
      log.updates++;
      if (typeof comes !== "string" || comes === "no internet") throw new TypeError("Failed to fetch");
      kept.set("financee-go-b2", comes === "whole");
      this.installing = { state: comes === "whole" ? "activated" : "redundant", addEventListener() {} };
    },
    async unregister() { log.gone++; },
  };
  const { phone } = browser({
    navigator: { serviceWorker: { getRegistration: async () => helper } },
    caches: { open: async (name) => ({ match: async () => kept.get(name) }), keys: async () => [...kept.keys()], delete: async (name) => kept.delete(name) },
    localStorage: { getItem: (name) => stored[name] ?? null, setItem: (name, value) => { stored[name] = value; } },
    fetch: async () => {
      if (typeof comes === "string") throw new TypeError("Failed to fetch");
      const [status, type] = comes;
      return { ok: status === 200, status, headers: { get: () => type } };
    },
  });
  return { phone, log, kept };
}

test("a newer app is fetched beside the old one, once", async () => {
  const { phone, log, kept } = helped("whole");
  assert.strictEqual(await phone.renew("b2"), true);
  assert.strictEqual(await phone.renew("b2"), true);
  assert.deepStrictEqual([log.updates, log.gone, kept.get("financee-go-b1")], [1, 0, true], "the helper itself puts the old one away");
});

test("without a helper the server's page is the newest", async () => {
  for (const serviceWorker of [undefined, { getRegistration: async () => undefined }]) {
    assert.strictEqual(await browser({ navigator: { serviceWorker } }).phone.renew("b2"), true);
  }
});

test("over a weak line the old app stays, and is given up after the third time", async () => {
  const { phone, log, kept } = helped("in parts");
  assert.deepStrictEqual([await phone.renew("b2"), await phone.renew("b2")], [false, false]);
  assert.deepStrictEqual([log.gone, kept.has("financee-go-b1")], [0, true]);
  assert.strictEqual(await phone.renew("b2"), true);
  assert.deepStrictEqual([log.gone, [...kept.keys()]], [1, ["someone-else"]]);
});

test("without internet the old app stays, however often it is tried", async () => {
  const { phone, log, kept } = helped("no internet");
  for (let n = 0; n < 4; n++) await assert.rejects(phone.renew("b2"));
  assert.deepStrictEqual([log.gone, kept.has("financee-go-b1")], [0, true]);
});

test("a server that has gone back to a release without the helper takes it along", async () => {
  for (const [told, goes] of [[[404, "text/html"], true], [[200, "text/html"], true], [[200, "text/javascript; charset=utf-8"], false], [[502, "text/html"], false]]) {
    const { phone, log } = helped(told);
    if (goes) assert.strictEqual(await phone.renew("b0"), true, `${told}`); else await assert.rejects(phone.renew("b0"), `${told}`);
    assert.strictEqual(log.gone, goes ? 1 : 0, `${told}`);
  }
});

/* worker.js itself, with a store and a server of plain objects. */
function helper({ server, chrome = true }) {
  const heard = {}, stores = new Map(), asked = [], log = { claimed: 0 };
  const address = (one) => new URL(typeof one === "string" ? one : one.url, "https://shop.test").href;
  const fetched = async (request) => {
    asked.push(address(request));
    const told = server(new URL(address(request)));
    if (told === null) throw new TypeError("Failed to fetch");
    const made = (one) => ({ ok: one.code === 200, type: "basic", text: async () => one.text, clone: () => made(one), told: one.text });
    return made(typeof told === "string" ? { code: 200, text: told } : { code: told });
  };
  const caches = {
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      const store = stores.get(name);
      return {
        async addAll(all) { for (const one of all) { const answer = await fetched(one); if (!answer.ok) throw new TypeError("not whole"); store.set(address(one), answer); } },
        async put(one, answer) { store.set(address(one), answer); },
        async match(one) { return store.get(address(one)); },
      };
    },
    keys: async () => [...stores.keys()],
    delete: async (name) => stores.delete(name),
  };
  const self = { addEventListener: (name, run) => { heard[name] = run; }, skipWaiting: async () => {}, clients: { claim: async () => { log.claimed++; } }, location: { origin: "https://shop.test" } };
  const source = fs.readFileSync(path.join(WEB, "worker.js"), "utf8").replace('const BUILD = "", FILES = [];',
    'const BUILD = "b2", FILES = ["/static/financee-go/b2/main.js", "/static/financee-go/b2/canvaskit/canvaskit.wasm", "/static/financee-go/b2/canvaskit/chromium/canvaskit.wasm"];');
  assert.ok(source.includes('BUILD = "b2"'), "the build script finds its line");
  new Function("self", "caches", "fetch", "Intl", source)(self, caches, fetched, chrome ? { v8BreakIterator() {} } : {});
  const run = async (name) => { let work; heard[name]({ waitUntil: (one) => { work = one; } }); await work; };
  /* What it answers to a page's question, or undefined where it keeps out of it. */
  const ask = (to, request = {}) => { let answer; heard.fetch({ request: { url: address(to), method: "GET", mode: "cors", ...request }, respondWith: (one) => { answer = one; } }); return answer; };
  return { run, ask, stores, asked, log };
}
const newest = (address) => (address.pathname === "/mobile/" ? '<html data-build="b2">' : `file ${address.pathname}`);

test("the helper puts away the app whole, with the engine of this browser, and then the old one", async () => {
  for (const chrome of [true, false]) {
    const { run, stores, log } = helper({ server: newest, chrome });
    stores.set("financee-go-b1", new Map());
    stores.set("someone-else", new Map());
    await run("install");
    const names = [...stores.get("financee-go-b2").keys()].map((one) => new URL(one).pathname);
    assert.deepStrictEqual(names, ["/static/financee-go/b2/main.js", `/static/financee-go/b2/canvaskit/${chrome ? "chromium/" : ""}canvaskit.wasm`, "/mobile/"]);
    assert.ok(stores.has("financee-go-b1"), "the old one answers until then");
    await run("activate");
    assert.deepStrictEqual([[...stores.keys()], log.claimed], [["someone-else", "financee-go-b2"], 1]);
  }
});

test("the helper takes no page of another build, and no part of an app", async () => {
  await assert.rejects(helper({ server: (one) => (one.pathname === "/mobile/" ? '<html data-build="b3">' : "x") }).run("install"));
  await assert.rejects(helper({ server: (one) => (one.pathname.endsWith("main.js") ? 404 : newest(one)) }).run("install"));
});

test("without internet the helper answers for the app and its scripts, and never for the business", async () => {
  let there = true;
  const { run, ask, asked } = helper({ server: (one) => (there ? newest(one) : null) });
  await run("install");
  await ask("/static/js/report_pdf.9f8e.js");
  await ask("/i18n/catalog.js?language=ur");
  await new Promise(setImmediate);
  there = false;
  asked.length = 0;
  assert.strictEqual((await ask("/mobile/", { mode: "navigate" })).told, '<html data-build="b2">');
  assert.strictEqual((await ask("/static/financee-go/b2/main.js")).told, "file /static/financee-go/b2/main.js");
  assert.strictEqual((await ask("/static/js/report_pdf.9f8e.js")).told, "file /static/js/report_pdf.9f8e.js");
  assert.deepStrictEqual(asked, [], "none of it is asked for again");
  assert.strictEqual((await ask("/i18n/catalog.js?language=ur")).told, "file /i18n/catalog.js");
  await assert.rejects(ask("/i18n/catalog.js?language=ar"));
  for (const [to, request] of [["/mobile/api/start/"], ["/home/api/cash/"], ["/accountsReports/detailed-ledger2/", { method: "POST" }],
    ["/attachments/sale/7/image/download/"], ["/home/", { mode: "navigate" }], ["/mobile/worker"], ["https://elsewhere.test/static/x.js"]]) {
    assert.strictEqual(ask(to, request), undefined, to);
  }
});

test("only what was found is kept", async () => {
  let there = 404;
  const { run, ask } = helper({ server: (one) => (one.pathname === "/static/js/a.js" ? there : newest(one)) });
  await run("install");
  assert.strictEqual((await ask("/static/js/a.js")).ok, false);
  there = "a";
  assert.strictEqual((await ask("/static/js/a.js")).told, "a");
});

test("the website's files are fetched ahead only where a helper keeps them", async () => {
  const fetched = [], root = { fetch: async (address) => { fetched.push(address); if (address === "/a.js") throw new TypeError(); } };
  await browser({ ...root, navigator: { serviceWorker: {} } }).phone.fetchAhead(["/a.js"]);
  assert.deepStrictEqual(fetched, []);
  await browser({ ...root, navigator: { serviceWorker: { controller: {} } } }).phone.fetchAhead(["/a.js", "/b.js"]);
  assert.deepStrictEqual(fetched, ["/a.js", "/b.js", "/i18n/catalog.js?language=en"]);
});

test("nothing the app loads is on another site", () => {
  for (const name of ["phone.js", "vault.js", "worker.js", "return_pdf.js", "transfer_pdf.js", "flutter_bootstrap.js", "index.html", "manifest.json"]) {
    const source = fs.readFileSync(path.join(WEB, name), "utf8").replace(/\/\/ .*|\/\*[\s\S]*?\*\//g, "");
    assert.ok(!/https?:/.test(source), name);
  }
  const start = fs.readFileSync(path.join(WEB, "flutter_bootstrap.js"), "utf8");
  assert.ok(start.includes("fontFallbackBaseUrl: `${files}no-letters/`"), "nor the letters Flutter misses");
});

test("the figures the app is tested against are still the website's own", () => {
  const { status, stdout, stderr } = require("child_process").spawnSync(process.execPath,
    [path.join(__dirname, "../mobile_app/tool/website_cases.js"), "--check"], { encoding: "utf8" });
  assert.strictEqual(status, 0, (stdout + stderr).trim());
});

test("an iPhone's browser is kept from the edges its own swipe starts at", async () => {
  const heard = [], { phone } = browser({ innerWidth: 390, addEventListener: (...how) => heard.push(how) });
  phone.holdEdges();
  const [[name, listen, how]] = heard;
  // A listener on the whole page is passive unless it says so, and could prevent nothing.
  assert.deepStrictEqual([heard.length, name, how], [1, "touchstart", { capture: true, passive: false }]);
  const held = (x, cancelable = true) => {
    let prevented = false;
    listen({ cancelable, changedTouches: [{ clientX: x }], preventDefault: () => { prevented = true; } });
    return prevented;
  };
  assert.deepStrictEqual([-1, 0, 24, 25, 200, 389].map((x) => held(x)), [true, true, true, false, false, false]);
  assert.strictEqual(held(2, false), false, "a touch that scrolls already is left alone");
  await phone.speak("ur", true, []);
  assert.deepStrictEqual([2, 200, 365, 366, 390].map((x) => held(x)), [true, false, false, true, true]);
  const width = fs.readFileSync(path.join(__dirname, "../mobile_app/lib/screens/back_swipe.dart"), "utf8").match(/_edge = (\d+)/)[1];
  assert.ok(fs.readFileSync(path.join(WEB, "phone.js"), "utf8").includes(`const EDGE = ${width};`), "the app hears what the browser is kept from");
});

test("every image of the release holds the app that was tested", () => {
  const flow = fs.readFileSync(path.join(__dirname, "../.github/workflows/ci.yml"), "utf8");
  const jobs = flow.split(/^(?=  [a-z0-9-]+:\n    name:)/m).slice(1);
  const makes = jobs.filter((job) => /docker (buildx )?build |ci_phase27_stack\.sh|phase28_recovery_rehearsal\.sh|phase29_staging_acceptance\.sh/.test(job));
  assert.ok(makes.length >= 12, `${makes.length} jobs`);
  for (const job of makes) {
    const name = job.trim().split(":")[0];
    assert.ok(/^    needs: \[phone-app\b/m.test(job), `${name} waits for the app`);
    assert.ok(/download-artifact@v4\n        with:\n          name: phone-app\n          path: mobile_dist\n/.test(job), `${name} takes the app`);
  }
});

(async () => {
  for (const [name, run] of waiting) {
    try { await run(); passed++; }
    catch (error) { failed++; console.error(`  FAIL: ${name}\n    ${error.message}`); }
  }
  console.log(`phone app script: ${passed} passed, ${failed} failed`);
  if (failed) process.exit(1);
})();
