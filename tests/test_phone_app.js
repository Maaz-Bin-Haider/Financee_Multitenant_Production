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
  const file = await phone.csv(["/static/js/lists.js"], JSON.stringify({ filename: "list.csv", made: ["Lists", "csv", [["a,b", "1,2"]]] }));
  assert.deepStrictEqual(log.scripts, [WORDS, "/static/js/lists.js"], "and no PDF library");
  await file.share();
  const [sent] = log.shared.files;
  assert.deepStrictEqual([sent.name, sent.type, sent.parts], ["list.csv", "text/csv", ["\uFEFFa,b\n1,2"]]);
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

test("nothing the app loads is on another site", () => {
  for (const name of ["phone.js", "return_pdf.js", "transfer_pdf.js", "flutter_bootstrap.js", "index.html", "manifest.json"]) {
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

(async () => {
  for (const [name, run] of waiting) {
    try { await run(); passed++; }
    catch (error) { failed++; console.error(`  FAIL: ${name}\n    ${error.message}`); }
  }
  console.log(`phone app script: ${passed} passed, ${failed} failed`);
  if (failed) process.exit(1);
})();
