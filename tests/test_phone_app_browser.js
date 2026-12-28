/* The finished phone app (mobile_dist/, made by scripts/build_mobile_app.sh) in
 * a real browser, once in each language, against a made-up server. Flutter's
 * own tests run outside a browser; this one proves that the built app starts,
 * says its words in the right letters, shows the day's figures, reads a barcode
 * through the camera, opens, prints and deletes a saved sale with what the
 * headers of an answer say, saves a purchase typed into its boxes with a picture
 * made smaller, opens with a PIN and shows what it kept while its server is gone,
 * keeps an iPhone's browser from the edge its swipe back starts at, and asks no
 * other site for anything.
 *
 *   node tests/test_phone_app_browser.js      (Chrome; CHROME names another one)
 */

const { spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");

const DIST = path.join(__dirname, "../mobile_dist"), APP = path.join(__dirname, "../mobile_app");
const CHROME = process.env.CHROME || ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome", "/usr/bin/chromium"].find(fs.existsSync);
const TYPES = { ".js": "text/javascript", ".json": "application/json", ".wasm": "application/wasm", ".svg": "image/svg+xml", ".html": "text/html" };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

if (!CHROME || !fs.existsSync(path.join(DIST, "index.html"))) {
  console.error(CHROME ? "There is no finished app: run scripts/build_mobile_app.sh first." : "There is no Chrome here.");
  process.exit(1);
}
const build = fs.readFileSync(path.join(DIST, "build.txt"), "utf8").trim();

/* What the camera sees: SN1001 as a barcode (Code 39), one picture again and again. */
function film(file) {
  const bars = { "*": "010010100", S: "001000110", N: "000010011", 1: "100100001", 0: "000110100" };
  const row = Buffer.alloc(640, 235), [narrow, wide] = [2, 5];
  let x = 204; // in the middle: the app reads only what the user sees of the picture
  for (const letter of "*SN1001*") {
    [...bars[letter]].forEach((one, n) => {
      const width = one === "1" ? wide : narrow;
      if (n % 2 === 0) row.fill(16, x, x + width);
      x += width;
    });
    x += narrow;
  }
  const white = Buffer.alloc(640, 235);
  const picture = Buffer.concat(Array.from({ length: 480 }, (_, y) => (y > 160 && y < 320 ? row : white)));
  fs.writeFileSync(file, Buffer.concat([Buffer.from("YUV4MPEG2 W640 H480 F10:1 Ip A1:1 C420jpeg\nFRAME\n"), picture, Buffer.alloc(640 * 480 / 2, 128)]));
}

/* Someone signed in: "scan" may only open the app, "home" also sees the sales of
 * the made-up shop the app's own tests use. */
const shop = JSON.parse(fs.readFileSync(path.join(APP, "test/website_cases.json"), "utf8")).books[0];
const person = (all) => ({
  status: "ok", language: "en", build, name: "sara", company: "Sample Mobile Traders",
  currency: { code: shop.currency, decimals: 2 }, today: shop.today, subscription: null, stock: "serial",
  features: all ? { dashboard: true, "dashboard.sales_overview": true } : {},
  rights: ["use_mobile_app", ...(all ? ["view_dash_sales_profit"] : [])],
  pages: {}, read_only: false, scope: "a", owner: "b", scripts: { pdf: [] },
});

/* The same person sells: one saved sale, which only its own version may delete. */
const seller = () => ({
  ...person(false), features: { sales: true, "pdf_export.documents": true }, pages: { sale: "/sale/sales/" },
  rights: ["use_mobile_app", "view_sale", "delete_sale"],
  scripts: { pdf: ["locale_pdf", "report_pdf", "sale_invoice_pdf", "purchase_invoice_pdf"].map((name) => `/static/js/${name}.js`) },
});
const sale = { sales_invoice_id: 41, Party: "AL NOOR MOBILE", invoice_date: "2026-12-20", total_amount: 2901, description: null, created_by: "sara",
  items: [{ item_name: "PHONE X", qty: 2, unit_price: 1450.5, serials: ["A1", "A2"] }], walk_in_payments: [], pdf_notes: { note: "", texts: [] } };
const got = {}; // what was sent to save and to record
const sales = {
  "/sale/get-sale-summary/": () => [got.save ? [] : [{ sales_invoice_id: 41, invoice_date: "2026-12-20", customer: "AL NOOR MOBILE", total_amount: 2901 }]],
  "/sale/get-sale/": () => [sale, { "X-Financee-Go-Version": "v1", "X-Activity-Export": "ticket-41" }],
  "/sale/invoice-pdf/": () => [{ success: true, company: { name: "Sample Mobile Traders", address: "", phone: "", email: "" }, customer: { phone: "", address: "" } }],
  "/mobile/api/screen/sale/": () => [{ status: "success", parties: null, items: [], banks: [], texts: null, allocates: false }],
  "/activity/record/": (request, body) => { got.record = body; return [{ success: true }]; },
  "/sale/sales/": (request, body) => {
    got.save = [body, request.headers["x-financee-go-version"], (request.headers["x-financee-go-key"] || "").length];
    return [{ success: true, message: "Deleted", entry: { id: 41, document: null, version: null } }];
  },
};

/* And one who buys, for a company that keeps its stock by quantity. */
const buyer = () => ({
  ...person(false), stock: "quantity", features: { purchases: true, "pdf_export.documents": true, attachments: true }, pages: { purchase: "/purchase/purchasing/" },
  rights: ["use_mobile_app", "view_party", "view_purchase", "create_purchase"], scripts: seller().scripts,
});
const purchases = {
  "/mobile/api/screen/purchase/": () => [{ status: "success", parties: ["PRIME WHOLESALE"], names: ["CABLE"], items: [], location: null, shipping: null }],
  "/purchase/purchasing/": (request, body) => {
    const { photo, ...deal } = body;
    got.photo = photo && { name: photo.name, type: photo.type, bytes: photo.bytes };
    body = JSON.parse(deal.payload);
    got.bought = [body.party_name, body.purchase_type, body.items];
    const document = { purchase_invoice_id: 7, Party: body.party_name, invoice_date: body.purchase_date, total_amount: 5406, description: "",
      created_by: "sara", items: [{ item_name: "CABLE", qty: 12, unit_price: 450.5 }] };
    return [{ success: true, message: "Saved", purchase_id: 7, entry: { id: 7, document, version: "v1" } }];
  },
  "/attachments/purchase/7/": () => [{ success: true, attachments: { image: { file_name: got.photo.name, content_type: got.photo.type, file_size: got.photo.bytes.length } } }],
  "/attachments/purchase/7/image/download/": () => [got.photo.bytes],
};

/* And one who pays two amounts of rent in one go, and ties one to a piece. */
const payer = () => ({
  ...person(false), features: { payments: true, landed_cost: true }, pages: { payment: "/payments/payment/" },
  rights: ["use_mobile_app", "view_party", "view_payment", "create_payment"],
});
const rent = { payment_id: 27, payment_date: "2026-12-23", party_name: "RENT", amount: "60.0000", description: "", reference_no: "PMT-27",
  created_by: "sara", entry_group_id: null };
const tied = (attached) => ({ status: "success", enabled: true, can_edit: true, can_remove: false, can_add: true, fully_attached: false, history: [],
  voucher: { eligible: true, expense_party: "RENT", posted_on: "2026-12-23", paid_from: "Cash", reference_no: "PMT-27", amount: 60, attached,
    remaining: `${60 - attached}`, from_bill: false, shipping_bill_id: null, links: [] } });
const payments = {
  "/mobile/api/screen/payment/": () => [{ status: "success", parties: ["RENT"], allocates: false, attaches: true }],
  "/payments/party-balance/": () => [{ found: true, balance: "0" }],
  "/payments/payment/": (request, body) => {
    got.paid = [body.search_name, body.line_amount, body.line_note];
    return [{ success: true, status: "success", message: "Paid", entry: { id: 27, document: rent, version: "v1" } }];
  },
  "/payments/payment/get/": () => [rent, { "X-Financee-Go-Version": "v1" }],
  "/payments/payment/group/": () => [{ group: { kind: "payment", entry_date: "2026-12-23", party_name: "RENT", to_party_name: null, count: 2,
    total: "100", version: "g1", entries: [{ entry_id: 27, amount: "60", note: "" }, { entry_id: 28, amount: "40", note: "" }] } }],
  "/landed-cost/payment/27/": (request, body) => {
    if (request.method === "GET") return [request.url.includes("availability") ? { available: true, editable: true, status: got.tied ? "partial" : "unattached" } : tied(0)];
    got.tied = body.links;
    // Its status is how much of the expense is attached, and not that it was saved.
    return [{ ok: true, status: "partial", message: "Tied", voucher: {}, entry: { id: 27, document: null, version: null } }];
  },
  "/landed-cost/payment/27/lookup/serials/": () => [{ ok: true, serials: [{ entered: "P1", found: true, serial: "P1", item_name: "PHONE X", bill_id: 7, opening: false, state: "in_stock" }] }],
};

/* And one who receives stock in the second shop, and prints its slip. */
const shipper = () => ({
  ...person(false), features: { "pdf_export.documents": true }, pages: { stock_locations: "/stock-locations/" },
  rights: ["use_mobile_app", "view_stock_transfer", "receive_stock_transfer"], scripts: seller().scripts,
});
const places = [[1, "Main Shop"], [2, "Second Shop"]].map(([id, name]) => ({ id, name, active: true, default: id === 1, starting: id === 1,
  pieces: 4, leaving: 0, arriving: 0 }));
const shipped = (state) => ({ id: 5, transfer_no: "TR-12", from_id: 1, from: "Main Shop", to_id: 2, to: "Second Shop", ship_date: "2026-12-18",
  note: "", created_by: "sara", created_at: "2026-12-18T10:00:00", status: state, pieces: 2, waiting: state === "received" ? 0 : 2,
  received: state === "received" ? 2 : 0, cancelled: 0, dropped: 0, can_add: false,
  lines: ["A1", "A2"].map((serial) => ({ serial, item_name: "PHONE X", state, sold: false, received_on: null, received_by: null })) });
const transfers = {
  "/mobile/api/screen/transfer/": () => [{ status: "success", enabled: true, manages: false, locations: places,
    transfers: { can_ship: false, can_receive: true, company: "Sample Mobile Traders", limit: 200 } }],
  "/stock-locations/lookup/transfers/": () => [{ ok: true, transfers: [shipped("in_shipping")] }],
  "/stock-locations/lookup/transfer/5/": () => [{ ok: true, transfer: shipped("in_shipping") }, { "X-Financee-Go-Version": "v1" }],
  "/stock-locations/transfers/5/receive/": (request, body) => {
    got.received = [body.serials, body.received_on, request.headers["x-financee-go-version"]];
    return [{ ok: true, transfer: shipped("received"), locations: places, entry: { id: 5, document: shipped("received"), version: "v2" } }];
  },
};

/* And one who adds a customer and looks at what they owe, on paper as well. */
const keeper = () => ({
  ...person(false), features: { "pdf_export.reports": true, excel_export: true },
  pages: { party: "/parties/parties-list/", add_party: "/parties/add-new-party/", ledger2: "/accountsReports/detailed-ledger2/", receivable: "/accountsReports/accounts-receivable/" },
  rights: ["use_mobile_app", "view_party", "create_party", "view_reports"],
  scripts: { pdf: [], table: ["/static/js/locale_pdf.js", "/static/js/locale_ui.js"], ledger: ["/static/js/locale_pdf.js", "/static/js/detailed_ledger2.js"] },
});
const customer = { party_id: 9, party_name: "CITY PHONES", party_type: "Both", contact_info: "", address: "", opening_balance: 0,
  balance_type: "Debit", created_by_username: "sara", secondary_account_type: null };
const books = {
  "/parties/parties-list/": () => [{ status: "success", count: 1, parties: [customer] }],
  "/parties/update-party/": () => [{ status: "found", party: customer }, { "X-Financee-Go-Version": "v1" }],
  "/parties/add-new-party/": (request, body) => {
    got.added = [body.party_name, body.party_type];
    return [{ status: "success", message: "Party added", entry: { id: 9, document: customer, version: "v1" } }];
  },
  "/mobile/api/screen/ledger2/": () => [{ status: "success", parties: ["CITY PHONES"] }],
  "/accountsReports/detailed-ledger2/": (request, body) => {
    got.asked = [body.party_name, body.from_date, body.to_date];
    return [[{ entry_date: "2026-12-01", journal_id: null, type: "", description: "Opening Balance", debit: "500.00", credit: "0.00", running_balance: "500.00", invoice_details: null },
      { entry_date: "2026-12-05", journal_id: 7, type: "Accounts Receivable", description: "Sale Invoice 3", debit: "2901.00", credit: "0.00", running_balance: "3401.00",
        invoice_details: { type: "Sale Invoice", sales_invoice_id: 3, customer: "CITY PHONES", invoice_date: "2026-12-05", total_amount: 2901,
          items: [{ item_name: "PHONE X", qty: 2, sold_price: 1450.5, line_total: 2901, serials: [{ serial: "A1" }, { serial: "A2" }] }] } }], { "X-Activity-Export": "ticket-9" }];
  },
  "/accountsReports/accounts-receivable/": () => [[{ name: "CITY PHONES", balance: 3401 }]],
  "/activity/record/": (request, body) => { (got.records ??= []).push(body.format); return [{ success: true }]; },
};

/* And one who counts the stock, and sends the count and the sales of the month. */
const counter = () => ({
  ...person(false), features: { "pdf_export.reports": true, stock_reports: true, sales_reports: true },
  pages: { stock: "/accountsReports/stock-summary/", trend: "/sales-reports/" },
  rights: ["use_mobile_app", "view_reports", "view_stock_summary", "view_sales_trend"], scripts: keeper().scripts,
});
const counts = {
  "/mobile/api/screen/stock/": () => [{ status: "success", places: false, costs: false }],
  "/accountsReports/stock-summary/": () => [[{ item_id: 1, item_name: "PHONE X", category: "Phones", brand: "Nova", quantity_in_stock: 3, reserved_on_drafts: 1 },
    { item_id: 4, item_name: "OLD MODEL", category: "Phones", brand: "Nova", quantity_in_stock: 0, reserved_on_drafts: 0 }], { "X-Activity-Export": "ticket-10" }],
  "/sales-reports/api/trend/": () => [{ success: true, granularity: "month", rows: [{ period: "2026-12-01", units: 4, invoices: 2, revenue: 5000, profit: 1000 }] },
    { "X-Activity-Export": "ticket-11" }],
  "/activity/record/": (request, body) => { (got.counted ??= []).push([body.format, body.token]); return [{ success: true }]; },
};
/* And one who looks at what the people of the company did. */
const manager = () => ({
  ...person(false), features: { "pdf_export.reports": true }, pages: { team_activity: "/activity/" },
  rights: ["use_mobile_app"], scripts: seller().scripts,
});
const worked = JSON.parse(fs.readFileSync(path.join(APP, "test/website_cases.json"), "utf8")).activity;
const deeds = {
  "/mobile/api/screen/team_activity/": () => [{ status: "ok", ...worked.carried }],
  ...Object.fromEntries(["year", "team", "watch"].map((part) => [`/activity/api/${part}/`, () => [worked.answers[part]]])),
  "/activity/api/day/": (request) => {
    const day = new URL(request.url, "http://localhost").searchParams.get("date");
    return [day === worked.answers.day.day ? worked.answers.day : { ...worked.answers.day, day, work: [], sessions: [], first: null, last: null, approximate: false }, { "X-Activity-Export": "ticket-12" }];
  },
  "/activity/record/": (request, body) => { (got.told ??= []).push([body.format, body.token]); return [{ success: true }]; },
};
/* And one who gives the phone a PIN, and then has no internet. */
const secret = "274961";
let gone = false; // their server
const walker = () => ({
  ...keeper(), features: { "pdf_export.reports": true, dashboard: true, "dashboard.sales_overview": true },
  rights: ["use_mobile_app", "view_party", "view_reports", "view_dash_sales_profit"],
  pin: Boolean(got.pin), offline_until: new Date(Date.now() + 7 * 864e5).toISOString(),
});
const figures = { "dash/sales/today/": { sales_today: "125360.40", profit_today: "8560.35", invoice_count: 3 }, ...shop.answers };
const road = {
  ...Object.fromEntries(Object.entries(figures).map(([name, answer]) => [`/home/api/${name}`, () => [answer]])),
  "/mobile/api/screen/ledger2/": books["/mobile/api/screen/ledger2/"],
  "/accountsReports/detailed-ledger2/": books["/accountsReports/detailed-ledger2/"],
  "/accountsReports/trial-balance/": () => [{ rows: [{ party_name: "CITY PHONES", balance: "3401.00" }] }],
  "/mobile/api/pin/": (request, body) => { got.pin = body.pin; return [{ status: "success" }]; },
  "/mobile/api/ahead/": (request, body) => {
    got.ahead = Date.now();
    return [{ status: "success", answers: body.asks.map(({ path: at, send }) => {
      const answer = road[at.split("?")[0]];
      return answer ? { code: 200, json: answer(request, send || {})[0] } : { code: 404 };
    }) }];
  },
};
const people = { offline: walker, sale: seller, purchase: buyer, payment: payer, transfer: shipper, report: keeper, figures: counter, activity: manager };
const sites = { offline: road, sale: sales, purchase: purchases, payment: payments, transfer: transfers, report: books, figures: counts, activity: deeds }; // whose server answers more
/* What a page sends: JSON, or a form in which a field may come many times. */
async function read(request, body) {
  const type = request.headers["content-type"] || "";
  if (!body.length) return "";
  if (type.includes("json")) return JSON.parse(body);
  if (type.startsWith("multipart/")) {
    const form = await new Response(body, { headers: { "Content-Type": type } }).formData(), photo = form.get("attachment_image");
    return { payload: form.get("payload"), photo: photo && { name: photo.name, type: photo.type, bytes: Buffer.from(await photo.arrayBuffer()) } };
  }
  return [...new URLSearchParams(body.toString())].reduce((all, [name, value]) => ({ ...all, [name]: name in all ? [all[name], value].flat() : value }), {});
}

/* A picture of 3200 × 300 points that no two of are alike, as a phone's camera may give it: some 3 MB, of a kind the website does not take. */
function snapshot(file) {
  const [width, height] = [3200, 300], points = require("crypto").randomBytes(width * height * 3), head = Buffer.alloc(54);
  head.write("BM");
  for (const [at, value] of [[2, 54 + points.length], [10, 54], [14, 40], [18, width], [22, height], [34, points.length]]) head.writeUInt32LE(value, at);
  head.writeUInt16LE(1, 26);
  head.writeUInt16LE(24, 28);
  fs.writeFileSync(file, Buffer.concat([head, points]));
}

/* How large a JPEG is, as it says itself. */
function sizeOf(jpeg) {
  for (let at = 2; at < jpeg.length; at += 2 + jpeg.readUInt16BE(at + 2)) {
    if (jpeg[at + 1] >= 0xc0 && jpeg[at + 1] <= 0xc2) return [jpeg.readUInt16BE(at + 7), jpeg.readUInt16BE(at + 5)];
  }
}

/* The server. The language, or who is signed in, is the first part of the host:
 * ur.localhost. */
const asked = {}; // by language
const server = http.createServer(async (request, response) => {
  const language = request.headers.host.split(".")[0], url = new URL(request.url, "http://localhost").pathname;
  const send = (code, type, body, more = {}) => { response.writeHead(code, { "Content-Type": type, ...more }); response.end(body); };
  if (language === "offline" && gone) return request.destroy();
  (asked[language] ??= []).push(url);
  if (url === "/mobile/") {
    // The browser itself refuses, and reports, whatever is not from here.
    return send(200, "text/html", fs.readFileSync(path.join(DIST, "index.html")), {
      "Content-Security-Policy": "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:" });
  }
  if (url === "/mobile/worker") return send(200, TYPES[".js"], fs.readFileSync(path.join(DIST, "worker.js")));
  if (url === "/mobile/manifest.json") return send(200, "application/json", fs.readFileSync(path.join(DIST, "manifest.json")));
  if (url === "/mobile/api/start/") {
    return send(200, "application/json", JSON.stringify(people[language] ? people[language]()
      : ["scan", "home"].includes(language) ? person(language === "home") : { status: "signed_out", language, build }));
  }
  if (sites[language]?.[url]) {
    const parts = [];
    for await (const part of request) parts.push(part);
    const [answer, headers] = sites[language][url](request, await read(request, Buffer.concat(parts)));
    if (Buffer.isBuffer(answer)) return send(200, "image/jpeg", answer);
    return send(200, "application/json", JSON.stringify(answer), headers);
  }
  if (sites[language] && url === "/i18n/catalog.js") return send(200, TYPES[".js"], "globalThis.gettext = (text) => text;");
  if (sites[language] && url.startsWith("/static/js/")) return send(200, TYPES[".js"], fs.readFileSync(path.join(__dirname, "..", url)));
  const figure = language === "home" && figures[url.replace("/home/api/", "")];
  if (figure) return send(200, "application/json", JSON.stringify(figure));
  const file = path.join(DIST, "files", decodeURIComponent(url.replace("/static/financee-go/", "")));
  if (url.startsWith("/static/financee-go/") && fs.existsSync(file)) {
    return send(200, TYPES[path.extname(file)] || "application/octet-stream", fs.readFileSync(file));
  }
  return send(404, "text/plain", "");
});

/* Chrome, spoken to over its own socket. */
async function browser() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "financee-go-"));
  film(path.join(profile, "camera.y4m"));
  snapshot(path.join(profile, "IMG_1.bmp"));
  const chrome = spawn(CHROME, ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
    `--use-file-for-fake-video-capture=${path.join(profile, "camera.y4m")}`,
    "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-background-timer-throttling",
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
    "--no-default-browser-check", "--disable-background-networking", "--enable-unsafe-swiftshader", ...(process.env.CI ? ["--no-sandbox"] : []),
    "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const address = await new Promise((found, failed) => {
    let said = "";
    chrome.stderr.on("data", (part) => { said += part; const at = said.match(/ws:\/\/\S+/); if (at) found(at[0]); });
    chrome.on("exit", () => failed(new Error(`Chrome stopped: ${said.slice(-400)}`)));
  });
  const socket = new WebSocket(address);
  await new Promise((open, failed) => { socket.onopen = open; socket.onerror = failed; });
  let last = 0;
  const answers = new Map(), heard = [];
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.id) {
      const { done, failed } = answers.get(message.id);
      answers.delete(message.id);
      if (message.error) failed(new Error(message.error.message)); else done(message.result);
    } else heard.forEach((listen) => listen(message));
  };
  const ask = (method, params = {}, sessionId) => new Promise((done, failed) => {
    answers.set(++last, { done, failed });
    socket.send(JSON.stringify({ id: last, method, params, sessionId }));
  });
  const close = async () => {
    const gone = new Promise((done) => { chrome.removeAllListeners("exit"); chrome.once("exit", done); });
    ask("Browser.close").catch(() => {}); // it may close before it answers
    await Promise.race([gone, wait(5000)]);
    chrome.kill();
    fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
  };
  return { ask, heard, close, photo: path.join(profile, "IMG_1.bmp") };
}

/* The app in one language: what is wrong with it. */
async function open(chrome, language, port) {
  const wrong = [];
  const { browserContextId } = await chrome.ask("Target.createBrowserContext"); // a phone of its own
  const { targetId } = await chrome.ask("Target.createTarget", { url: "about:blank", browserContextId, newWindow: true });
  const { sessionId } = await chrome.ask("Target.attachToTarget", { targetId, flatten: true });
  const ask = (method, params) => chrome.ask(method, params, sessionId);
  const see = async (expression) => (await ask("Runtime.evaluate", { expression, returnByValue: true })).result.value;
  chrome.heard.push(({ sessionId: from, method, params }) => {
    if (from !== sessionId) return;
    if (method === "Page.fileChooserOpened") ask("DOM.setFileInputFiles", { files: [chrome.photo], backendNodeId: params.backendNodeId });
    if (method === "Runtime.exceptionThrown") wrong.push(params.exceptionDetails.exception?.description || params.exceptionDetails.text);
    if (method === "Network.requestWillBeSent" && !/^(data|blob):/.test(params.request.url) && new URL(params.request.url).port !== `${port}`) {
      wrong.push(`asked another site: ${params.request.url}`);
    }
    if (language === "offline" && gone && params.entry?.source === "network") return; // as it should be
    if (method === "Log.entryAdded" && params.entry.level === "error") wrong.push(`${params.entry.text} ${params.entry.url || ""}`);
  });
  await Promise.all(["Runtime.enable", "Network.enable", "Log.enable", "Page.enable"].map((name) => ask(name)));
  await ask("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  // Chrome has a share window on a Mac and none on Linux. The purchase is saved on
  // a phone that has one, and everything else on a phone that has not.
  await ask("Page.addScriptToEvaluateOnNewDocument", { source: language === "purchase"
    ? `window.shared = []; navigator.canShare = () => true; navigator.share = async ({ files }) => { shared.push(files[0].name + " " + files[0].type); };`
    : `navigator.canShare = navigator.share = undefined;` });
  if (language === "iphone") {
    await ask("Emulation.setUserAgentOverride", { platform: "iPhone", userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1" });
  }
  let sensor;
  if (language === "offline") {
    // A phone that knows its owner's face.
    await ask("WebAuthn.enable");
    sensor = await ask("WebAuthn.addVirtualAuthenticator", { options: { protocol: "ctap2", ctap2Version: "ctap2_1", transport: "internal",
      hasResidentKey: true, hasUserVerification: true, hasPrf: true, isUserVerified: true, automaticPresenceSimulation: true } });
    sensor = sensor.authenticatorId;
  }
  await ask("Page.navigate", { url: `http://${language}.localhost:${port}/mobile/` });

  let shown = "";
  /* Waits until the page says all of these. */
  async function says(...expected) {
    for (const end = Date.now() + 20000; Date.now() < end; await wait(100)) {
      // What a screen reader is told, once it is asked for: on an iPhone by a tap in the very middle.
      await see(`(() => {
        const one = document.querySelector("flt-semantics-placeholder"), box = one?.getBoundingClientRect();
        one?.dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: box.x + box.width / 2, clientY: box.y + box.height / 2 })); })()`);
      shown = await see(`[...document.querySelectorAll("flt-semantics-host *")].map((one) => one.getAttribute("aria-label") || (one.children.length ? "" : one.textContent)).join("\\n")`) || "";
      if (wrong.length || expected.every((text) => shown.includes(text))) break;
    }
    for (const text of expected) if (!shown.includes(text)) wrong.push(`"${text}" is not on the page: ${shown.slice(0, 200)}`);
  }
  async function press(text, still = 400) {
    await says(text);
    if (wrong.length) return;
    await wait(still); // the page has slid in
    const [x, y] = await see(`(() => {
      const all = [...document.querySelectorAll("flt-semantics-host *")].filter((one) => (one.getAttribute("aria-label") || (one.children.length ? "" : one.textContent)).split("\\n").includes(${JSON.stringify(text)}));
      const boxes = all.map((one) => one.getBoundingClientRect()).filter((one) => one.width).sort((a, b) => a.width * a.height - b.width * b.height);
      const box = boxes.find((one) => one.y >= 0 && one.bottom <= innerHeight) || boxes[0];
      return [box.x + box.width / 2, box.y + box.height / 2]; })()`);
    for (const type of ["mousePressed", "mouseReleased"]) await ask("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
  }

  /* As a finger moves the page up by so many points. */
  async function down(points) {
    await ask("Input.dispatchMouseEvent", { type: "mouseWheel", x: 195, y: 420, deltaX: 0, deltaY: points });
    await wait(600);
  }

  const typed = async (text) => { await wait(500); await ask("Input.insertText", { text }); await wait(300); };

  if (language === "scan") {
    for (const text of ["All", "Check this phone", "Scan serials", "Scan with the camera"]) await press(text);
    await says("SN1001 added.", "Serials on the list: 1");
    await press("Done");
    await says("SN1001");
    return wrong;
  }
  if (language === "home") {
    await says("Sales today", "Sale each day", "Best day");
    return wrong;
  }
  if (language === "offline") {
    // As a finger does it: the first key once the page stands still, and then one after the other.
    const digits = async (pin) => { for (const [n, one] of [...pin].entries()) await press(one, n ? 60 : 600); };
    const until = async (what, found, seconds = 20) => {
      for (const end = Date.now() + seconds * 1000; Date.now() < end && !wrong.length; await wait(200)) if (await found()) return;
      wrong.push(what);
    };
    const picture = async (name) => {
      if (!process.env.PICTURES) return;
      await wait(500);
      fs.writeFileSync(path.join(process.env.PICTURES, `offline_${name}.png`), Buffer.from((await ask("Page.captureScreenshot")).data, "base64"));
    };
    await says("Open the app with a PIN", "Sales today");
    await picture("offer");
    await press("Set up a PIN");
    await says("Choose a PIN of 6 digits");
    await picture("choose");
    await digits(secret);
    await says("Enter the same PIN once more");
    await digits(secret);
    await says("Your PIN is set. The app now opens with it.", "Open the app with your face or finger?");
    await picture("face");
    await press("Turn on");
    await says("Face ID or fingerprint is on.");
    if (got.pin !== secret) wrong.push(`it sent the PIN ${got.pin}`);
    const name = `financee-go-${build}`;
    const awaited = async (expression) => (await ask("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
    await until("the app's own files are not on the phone", () => awaited(`caches.open("${name}").then((one) => one.match("/mobile/")).then((one) => Boolean(one && navigator.serviceWorker.controller))`));
    await until("nothing was fetched ahead", () => got.ahead && Date.now() - got.ahead > 2500, 40);
    // What lies in the browser is under the PIN's lock, the names of the questions too.
    const store = await awaited(`new Promise((done) => { const open = indexedDB.open("financee-go", 1); open.onsuccess = () => {
      const all = open.result.transaction("kept").objectStore("kept"), keys = all.getAllKeys(), rows = all.getAll();
      rows.onsuccess = () => done([rows.result.length, JSON.stringify([keys.result, rows.result.map((row) => Object.values(row).map((one) =>
        one instanceof ArrayBuffer || ArrayBuffer.isView(one) ? new TextDecoder().decode(one) : String(one)))])]); }; })`);
    if (!store || store[0] < 5) wrong.push(`it kept ${store && store[0]} answers`);
    for (const text of ["CITY PHONES", "Sample Mobile Traders", "sales_today", "detailed-ledger2", secret]) if (store && store[1].includes(text)) wrong.push(`${text} lies open in the browser`);

    gone = true;
    await ask("Page.reload");
    await says("No internet. You can look, but nothing can be saved.", "Sales today"); // by the face alone
    // And now it sees a stranger. (Without a sensor of its own Chrome would ask the computer's.)
    await ask("WebAuthn.setUserVerified", { authenticatorId: sensor, isUserVerified: false });
    await ask("Page.reload");
    await says("Enter your PIN", "sara", "Face ID or fingerprint");
    if (shown.includes("Sample Mobile Traders")) wrong.push("the company is seen before the PIN");
    await picture("lock");
    await digits("111112");
    await says("Wrong PIN. Tries left: 4");
    await digits(secret);
    await says("No internet. You can look, but nothing can be saved.", "Sales today", "Best day");
    await picture("home");
    // The whole ledger was fetched ahead; this year of it is cut out of that.
    for (const text of ["Reports", "Detailed Ledger", "Party Name"]) await press(text);
    await typed("city");
    await press("CITY PHONES");
    await says("Owes you", "Rs 3,401", "Sale Invoice #3");
    await picture("ledger");
    gone = false;
    await until("it did not come back by itself", async () => !(await see(`document.querySelector("flt-semantics-host").textContent + [...document.querySelectorAll("flt-semantics-host [aria-label]")].map((one) => one.getAttribute("aria-label"))`)).includes("No internet."), 40);
    return wrong;
  }
  if (language === "sale") {
    for (const text of ["All", "Sales"]) await press(text);
    await press("#41 · 20 December 2026");
    await says("Sale Invoice #41", "PHONE X", "Ready to send");
    await press("Download");
    for (let n = 0; n < 50 && !got.record; n++) await wait(100);
    for (const text of ["Delete", "Yes, delete"]) await press(text);
    await says("Deleted Successfully");
    const sent = JSON.stringify([got.record, got.save]);
    const expected = JSON.stringify([{ format: "pdf", token: "ticket-41" }, [{ action: "delete", sale_id: 41 }, "v1", 36]]);
    if (sent !== expected) wrong.push(`it sent ${sent}`);
    return wrong;
  }
  if (language === "transfer") {
    for (const text of ["All", "Stock Locations", "Main Shop to Second Shop"]) await press(text);
    await says("Transfer TR-12", "Ready to send"); // its slip is drawn by the app's own script
    for (const text of ["Receive", "Receive (2)"]) await press(text);
    await says("Receipt saved.");
    const sent = JSON.stringify(got.received), expected = JSON.stringify([null, shop.today, "v1"]);
    if (sent !== expected) wrong.push(`it sent ${sent}`);
    return wrong;
  }
  if (language === "payment") {
    for (const text of ["New", "Pay Money", "Party Name"]) await press(text);
    await typed("ren");
    await press("RENT");
    await typed("60"); // the page goes on to the amount by itself
    await press("Add another amount");
    await typed("40");
    await press("Save 2 Payments");
    await press("Yes, save");
    for (const text of ["Payment #27", "Attach to stock", "Serials", "Type a serial, or paste a list"]) await press(text);
    await typed("P1");
    for (const text of ["Add", "All"]) await press(text);
    await press("Attach to these serials");
    await says("Tied", "Part. attached");
    const sent = JSON.stringify([got.paid, got.tied]);
    const expected = JSON.stringify([["RENT", ["60.00", "40.00"], ["", ""]], [{ target: "serial", serial: "P1", amount: "60.00", expected: "0.00" }]]);
    if (sent !== expected) wrong.push(`it sent ${sent}`);
    return wrong;
  }
  if (language === "report") {
    for (const text of ["All", "Customers & Suppliers", "Add Party", "Party Name"]) await press(text);
    await typed("City Phones");
    await press("Save Party");
    await says("Party added", "CITY PHONES");
    await press("Ledger");
    await says("Owes you", "Rs 3,401", "Sale Invoice #3");
    // Each paper is drawn by the website's own script, and the table by the app's.
    await press("Share");
    await says("With details", "Ready to send");
    await press("Download");
    for (let n = 0; n < 50 && !got.records; n++) await wait(100);
    const sent = JSON.stringify([got.added, got.asked, got.records]);
    const expected = JSON.stringify([["City Phones", "Both"], ["CITY PHONES", `${shop.today.slice(0, 4)}-01-01`, shop.today], ["pdf"]]);
    if (sent !== expected) wrong.push(`it sent ${sent}`);
    return wrong;
  }
  if (language === "figures") {
    // What is in the files is read as they are made.
    await see(`(() => { window.files = []; const url = URL.createObjectURL;
      URL.createObjectURL = (file) => { if (file.type === "application/pdf") file.text().then((text) => files.push(text)); return url.call(URL, file); }; })()`);
    for (const [report, ...seen] of [["Stock Report", "PHONE X", "OLD MODEL"], ["Sales Trend", "Total sale", "20.00%"]]) {
      if (report === "Stock Report") await press("Reports");
      await press(report);
      await says(...seen);
      await press("Share");
      await says("Ready to send");
      await press("Download");
      for (let n = 0; n < 50 && (await see("files.length")) < (report === "Stock Report" ? 1 : 2); n++) await wait(100);
      for (let n = 0; n < 2; n++) { await see("history.back()"); await wait(600); }
    }
    const [stock, trend] = (await see("files")) || [];
    const lines = (text) => ["Sample Mobile Traders", "PHONE X", "OLD MODEL", "5,000.00", "Financee"].filter((one) => (text || "").includes(`(${one})`));
    // An item that is out of stock is left out, as on the website, and the company is named.
    const sent = JSON.stringify([lines(stock), lines(trend), got.counted]);
    const expected = JSON.stringify([["Sample Mobile Traders", "PHONE X"], ["Sample Mobile Traders", "5,000.00"], [["pdf", "ticket-10"], ["pdf", "ticket-11"]]]);
    if (sent !== expected) wrong.push(`its files hold ${sent}`);
    return wrong;
  }
  if (language === "activity") {
    await see(`(() => { window.files = []; const url = URL.createObjectURL;
      URL.createObjectURL = (file) => { file.text().then((text) => files.push(text)); return url.call(URL, file); }; })()`);
    for (const text of ["All", "Team Activity"]) await press(text);
    await says("Activity by day", "Per active day");
    await down(700);
    await says("The day", "Created Sale #12");
    await press("The day before");
    await says("Sat 19 Dec 2026", "Nothing recorded on this day.");
    await press("The day after");
    await says("Created Sale #12");
    await press("Share");
    await says("Ready to send", "This phone cannot share the PDF from here.");
    await press("Download");
    let paper = "";
    for (let n = 0; n < 50 && !(got.told && paper); n++, await wait(100)) paper = (await see(`files.find((one) => one.startsWith("%PDF"))`)) || "";
    const missing = ["Activity of sara k.", "Created Sale #12", "Deleted Contra Entry #3"].filter((one) => !paper.includes(`(${one})`));
    if (missing.length || `${got.told}` !== "pdf,ticket-12") wrong.push(`its paper lacks ${missing}, and it told ${got.told}`);
    return wrong;
  }
  if (language === "purchase") {
    // Each box takes what is typed into it, and not one for the whole card.
    for (const text of ["New", "New Purchase"]) await press(text);
    for (const [box, text, chosen] of [["Vendor / Party", "prime", "PRIME WHOLESALE"], ["Item Name", "cab", "CABLE"], ["Quantity", "12"], ["Unit Price", "450.50"]]) {
      await press(box);
      await typed(text);
      if (chosen) await press(chosen);
    }
    await ask("Page.setInterceptFileChooserDialog", { enabled: true });
    for (const text of ["Photo", "Choose a picture"]) await press(text);
    await says("IMG_1.jpg");
    await press("Save Purchase");
    await says("Purchase saved successfully.", "Purchase Invoice #7", "Ready to send", "IMG_1.jpg");
    const { type, bytes } = got.photo || { bytes: [] };
    if (type !== "image/jpeg" || bytes.length > 2.8e6 || `${sizeOf(bytes)}` !== "3000,281") wrong.push(`it sent a picture of ${bytes.length} bytes, ${type}`);
    await wait(1000); // it slides away over the list
    await press("IMG_1.jpg");
    await says("Enlarge", "Share JPG");
    await press("Share JPG");
    for (let n = 0; n < 50 && !(await see("shared.length")); n++) await wait(100);
    if (`${await see("shared")}` !== "IMG_1.jpg image/jpeg") wrong.push(`it shared ${await see("shared")}`);
    const sent = JSON.stringify(got.bought), expected = JSON.stringify(["PRIME WHOLESALE", "credit", [{ item_name: "CABLE", qty: 12, unit_price: "450.50" }]]);
    if (sent !== expected) wrong.push(`it sent ${sent}`);
    return wrong;
  }
  const words = ["en", "iphone"].includes(language) ? {} : JSON.parse(fs.readFileSync(path.join(APP, "assets/words", `${language}.json`)));
  await says(...["Username", "Password", "Sign in"].map((text) => words[text] || text));
  if (await see(`!!document.getElementById("opening")`)) wrong.push("the logo is still there");
  // A finger at the left edge, and one in the middle: the first is the app's own on an iPhone.
  const held = await see(`[3, 195].map((clientX) => {
    const touch = Object.assign(new Event("touchstart", { bubbles: true, cancelable: true }), { changedTouches: [{ clientX }] });
    document.body.dispatchEvent(touch);
    return touch.defaultPrevented; }).join()`);
  if (held !== `${language === "iphone"},false`) wrong.push(`the browser is kept from the edge, and from the middle: ${held}`);
  await wait(500);
  const files = asked[language] || [];
  if (files.some((url) => url.includes("no-letters/"))) wrong.push("letters are missing from the packed fonts");
  if (!["en", "iphone"].includes(language) && !files.some((url) => url.includes(`/words/${language}.`))) wrong.push("its words were not asked for");
  if (process.env.PICTURES) {
    const { data } = await ask("Page.captureScreenshot");
    fs.writeFileSync(path.join(process.env.PICTURES, `sign_in_${language}.png`), Buffer.from(data, "base64"));
  }
  return wrong;
}

(async () => {
  await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
  const { port } = server.address(), chrome = await browser();
  let failed = 0;
  try {
    const languages = ["en", "ur", "ar", "hi", "fa", "iphone", "offline", "home", "scan", "sale", "purchase", "payment", "transfer", "report", "figures", "activity"];
    // Five at a time: more apps loading in the same moment can use up what a
    // computer has for its network, and a file is then cut off on its way.
    const found = [], left = [...languages.keys()];
    await Promise.all(Array.from({ length: 5 }, async () => {
      for (let n; (n = left.shift()) !== undefined;) found[n] = await open(chrome, languages[n], port);
    }));
    languages.forEach((language, n) => {
      if (found[n].length) { failed++; console.error(`  FAIL: ${language}\n    ${[...new Set(found[n])].join("\n    ")}`); }
    });
    console.log(`phone app in a browser: ${languages.length - failed} passed, ${failed} failed`);
  } finally {
    await chrome.close();
    server.close();
    server.closeAllConnections();
  }
  process.exit(failed ? 1 : 0);
})().catch((error) => { console.error(error); process.exit(1); });
