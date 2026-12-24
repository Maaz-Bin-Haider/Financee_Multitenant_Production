/* ============================================================
   phone.js — what the phone app asks of the phone itself
   (MOBILE_APP_PLAN.md; from the single-company system's phone app)

   The camera with its barcode reader, and the PDF with the share
   window. lib/phone_web.dart calls it; everything else is Dart.

   scanner(video)  the back camera in a <video>, at once:
                     ready     "" once it shows, or why it does not:
                               refused, none, busy, failed, or reader
                               (the barcode reader could not be loaded)
                     read()    the barcodes in view: [{text, product}];
                               product: a shop's EAN or UPC, the same on
                               every box of the item, so never a serial
                     torch(on), hasTorch()
                     close()   also right while the camera is opening
   pdf(scripts, json)  a document in the website's own PDF design, ready to
                   send. scripts: the addresses of static/js/report_pdf.js and
                   of what else it takes. The json is what report_pdf.js is
                   given; {made: [script, function, [arguments]]} has one of
                   the website's own scripts say it, so that a document is the
                   same from both; {filename, drawn: [script, function,
                   [arguments]]} has one draw it that has a design of its own,
                   or one of the scripts beside this file (OWN).
                   {currency} is the company's, which the website's page names
                   to its scripts: it is never left from another company
                   Made BEFORE the user taps Share: a phone opens its share
                   window only straight after a tap
   csv(scripts, json)  the same for a list to open in Excel: {filename, made}
   xlsx(scripts, json) and for a workbook, where `made` gives an ExcelJS one
   say(scripts, json)  what one of the website's scripts says, as JSON:
                   [script, function, [arguments]]. A report is drawn from it
   choose(accept, camera)  a file of the phone's, or null when its user closes
                   the window: {name, type, bytes}. A large picture is made
                   smaller, as it is sent over a phone's signal. Only straight
                   after a tap
   prepared(name, type, bytes)  a file of the website's, ready to send
   facts()         what this phone can do, for the page that checks it
   build           which finished app this window runs (web/index.html)
   renew(build)    has the phone fetch the server's newer app (worker.js), and
                   says when it is there: the next opening is that one. False
                   when it did not come whole, and the old one goes on
   fetchAhead(addresses)  files of the website that are wanted without internet
   holdEdges()     keeps the swipe of an iPhone's own browser from the edges:
                   the page it slides in is a picture it took while the app
                   was opening. lib/screens/back_swipe.dart has the app's
   speak(language, rtl, letters, words)  the app's language, for the
                   website's scripts: their words come from its catalogue, and
                   letters are the fonts, light and bold, that they draw a
                   document with. A phone may have none for Urdu or Hindi.
                   words are what those scripts leave in English in every
                   language: {English: the app's}, or null in English
   reworded(text, dates)  a text of theirs with those words, and with dates the
                   months of a day too. Every file passes it once more

   Nothing is fetched from another site: the reader, the PDF library and
   ExcelJS are in vendor/, in the versions the website uses, beside this file.

   Dual-mode like report_pdf.js: tests/test_phone_app.js drives it
   in Node with plain objects in place of the browser's.
   ============================================================ */

(function (root, factory) {
  const api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.FinanceePhone = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const page = root.document && root.document.documentElement;
  const FILES = (page && page.dataset && page.dataset.files) || "";
  const VENDOR = FILES + "vendor/";
  const READER = VENDOR + "zxing-wasm-3.1.9/";
  const PDF = [VENDOR + "jspdf-2.5.1/jspdf.umd.min.js",
               VENDOR + "jspdf-autotable-3.5.31/jspdf.plugin.autotable.min.js"];
  const EXCEL = VENDOR + "exceljs-4.3.0/exceljs.min.js";
  // What the website has no script of its own for.
  const OWN = { FinanceeReturnPdf: FILES + "return_pdf.js", FinanceeTransferPdf: FILES + "transfer_pdf.js",
                FinanceeReportTable: FILES + "report_table.js", FinanceeLedgerFiles: FILES + "ledger_files.js",
                FinanceeFigureFiles: FILES + "figure_files.js" };
  const MISSED = "financee-go-missed"; // the newer app that did not come whole, and how often
  const LONGEST = 1600;   // pixels of a frame the reader looks at: small print needs many, each costs time
  const READING = { formats: ["AllIndustrial", "EANUPC", "QRCode", "DataMatrix"], maxNumberOfSymbols: 8 };

  // ── Scripts, each loaded when first needed, once ──────────

  const scripts = new Map();
  function load(address) {
    if (!scripts.has(address)) {
      scripts.set(address, new Promise((resolve, reject) => {
        const tag = root.document.createElement("script");
        tag.src = address;
        tag.onload = () => resolve();
        tag.onerror = () => {
          scripts.delete(address);   // the next try asks again
          tag.remove();
          reject(new Error(`could not load ${address}`));
        };
        root.document.head.append(tag);
      }));
    }
    return scripts.get(address);
  }

  // ── The language ──────────────────────────────────────────

  /* The website's PDF scripts draw what is not Latin with the browser, in a
     font of this name (static/js/locale_pdf.js). Latin letters and figures
     beside it stay the phone's own. */
  const LETTERS = "Tahoma";
  const NOT_LATIN = "U+0600-08FF, U+0900-097F, U+200C-200F, U+25CC, U+A8E0-A8FF, U+FB50-FDFF, U+FE70-FEFF";
  let spoken = "en", rightToLeft = false, left = null;

  async function speak(language, rtl, letters, words = null) {
    spoken = language;
    rightToLeft = rtl;
    left = words && { ...words };
    page.lang = language;
    try { root.localStorage.setItem("financee-go-language", language); } catch { /* only for the opening page */ }
    await Promise.all(letters.map(async (bytes, n) => {
      const font = new root.FontFace(LETTERS, bytes, { weight: n ? "600 900" : "100 500", unicodeRange: NOT_LATIN });
      root.document.fonts.add(await font.load());
    }));
  }

  /* The website's scripts, with what its own page gives them: the words of its
     catalogue, the function that puts values into a sentence, and how a day is
     written (static/js/locale_ui.js). */
  async function website(scripts) {
    await load(`/i18n/catalog.js?language=${spoken}`);
    root.financeeGettext = (message) => (root.gettext ? root.gettext(message) : message);
    root.financeeFormat = (message, values) => root.financeeGettext(message)
      .replace(/%\((\w+)\)s/g, (_, name) => (values[name] == null ? "" : values[name]));
    root.financeeDisplayLocale = () => `${spoken === "en" ? "en-GB" : spoken}-u-ca-gregory-nu-latn`;
    for (const script of scripts) await load(script);
    readAgain();
  }

  /* What is left in English stands alone, between the marks of a line, or with
     its number or its currency: "Draft #9", "Dr: 500.00", "Amount (PKR)". Only a
     whole word is one: "Total" in the name of a party stays. */
  const BETWEEN = /(\s+[|\u00b7\u2013\u2014]\s+|:\s+|\s{2,})/;
  const PART = /^([\u2022\u2190-\u2bff]\ufe0f?\s+)?(.*?)(\s?#?\d+|\s\([A-Z]{3}\))?$/s;
  const MONTHS = "JanFebMarAprMayJunJulAugSepOctNovDec";
  const DAY = "(\\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\\d{4})";
  // The website puts this one together from three pieces, and translates two.
  const PROFORMA = ["PROFORMA ONLY - this is not a tax invoice and no payment is due ",
    "against it. These goods are reserved; a sale invoice is raised when the ", "rate is agreed."];

  function part(text) {
    const side = /^(|.*\s)([\d,]+\.\d\d) (Dr|Cr)$/s.exec(text);
    if (side) return `${side[1]}${side[2]} ${left[side[3]] || side[3]}`;
    const [, , word, more = ""] = PART.exec(text);
    return Object.hasOwn(left, word) ? left[word] + more : text;
  }

  function reworded(text, dates = true) {
    if (!left) return text;
    if (Array.isArray(text)) return text.map((one) => reworded(one, dates));
    if (typeof text !== "string") return text;
    const [begins, middle, ends] = PROFORMA;
    let said = text.replace(root.financeeGettext(begins) + middle + root.financeeGettext(ends), left[begins + middle + ends] || "$&");
    if (dates) {
      // The mark keeps a day together that follows a name in our letters.
      const day = (n, month, year) => (rightToLeft ? "\u200f" : "") + new Date(Date.UTC(year, MONTHS.indexOf(month) / 3, n))
        .toLocaleDateString(root.financeeDisplayLocale(), { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
      said = said
        .replace(new RegExp(`${DAY} to ${DAY}`, "g"), (_, a, b, c, d, e, f) => root.financeeFormat("%(value0)s to %(value1)s", { value0: day(a, b, c), value1: day(d, e, f) }))
        .replace(new RegExp(`${DAY}(?: at (?=\\d))?`, "g"), (all, a, b, c) => day(a, b, c) + (all.endsWith(" ") ? " " : ""));
    }
    return said.split(BETWEEN).map((one, n) => (n % 2 ? one : part(one))).join("");
  }

  /* Every script draws on a document that static/js/locale_pdf.js was given
     first, so there its words are read once more. A table keeps the cells it was
     given, which its script may ask about, and shows them in the app's words. */
  function readAgain() {
    const theirs = root.FinanceePdfText;
    if (!theirs || theirs.readAgain) return;
    const { attach } = theirs;
    theirs.readAgain = true;
    theirs.attach = (doc, ...how) => {
      const made = attach(doc, ...how);
      if (!left || !doc || doc.readAgain) return made;
      doc.readAgain = true;
      for (const name of ["text", "getTextWidth", "getStringUnitWidth", "splitTextToSize"]) {
        const before = doc[name];
        doc[name] = (text, ...rest) => before.call(doc, reworded(text), ...rest);
      }
      // Labels are printed in small capitals. Names are typed in capitals too, in
      // a table or larger, so only the look tells one from the other.
      const { text: write, autoTable: table } = doc;
      const capitals = Object.fromEntries(Object.entries(left).map(([word, own]) => [word.toUpperCase(), own]));
      let inTable = false;
      doc.text = (text, ...rest) => {
        const [, label, more = ""] = (!inTable && typeof text === "string" && doc.getFontSize() === 6.5 && /^([A-Z/ ]+?)( \([A-Z]{3}\))?$/.exec(text)) || [];
        return write.call(doc, label && Object.hasOwn(capitals, label) ? capitals[label] + more : text, ...rest);
      };
      if (table) doc.autoTable = (given) => {
        inTable = true;
        try {
          return table.call(doc, { ...given, didParseCell(data) {
            if (given.didParseCell) given.didParseCell(data);
            data.cell.text = reworded(data.cell.text);
          } });
        } finally {
          inTable = false;
        }
      };
      return made;
    };
  }

  /* A list for Excel: the days in it stay as they are, so that Excel knows them. */
  const listed = (text) => (left ? text.replace(/"((?:[^"]|"")*)"|[^",\n]+/g, (cell, quoted) => {
    const before = quoted === undefined ? cell : quoted.replace(/""/g, '"'), after = reworded(before, false);
    return after === before ? cell : quoted === undefined && !/[",\n]/.test(after) ? after : `"${after.replace(/"/g, '""')}"`;
  }) : text);

  /* The page itself never turns round: Flutter places everything in it. Only
     the scripts that draw a document look here for its direction. */
  function drawn(draw) {
    const before = page.getAttribute("dir");
    page.setAttribute("dir", rightToLeft ? "rtl" : "ltr");
    try { return draw(); } finally {
      if (before === null) page.removeAttribute("dir"); else page.setAttribute("dir", before);
    }
  }

  // ── The camera ────────────────────────────────────────────

  function trouble(error) {
    switch (error && error.name) {
      case "NotAllowedError": case "SecurityError": return "refused";
      case "NotFoundError": case "OverconstrainedError": return "none";
      case "NotReadableError": case "AbortError": return "busy";
      default: return "failed";
    }
  }

  /* The part of a frame the user sees: the video fills its box and is cut to
     it, and a barcode beside the picture must not be read. */
  function inView(frame, box) {
    const scale = Math.max(box.width / frame.width, box.height / frame.height) || 1;
    const width = Math.min(frame.width, box.width / scale || frame.width);
    const height = Math.min(frame.height, box.height / scale || frame.height);
    const smaller = Math.min(1, LONGEST / Math.max(width, height));
    return {
      x: Math.round((frame.width - width) / 2), y: Math.round((frame.height - height) / 2),
      width: Math.round(width), height: Math.round(height),
      toWidth: Math.round(width * smaller), toHeight: Math.round(height * smaller),
    };
  }

  /* As a hand scanner would type it: without the marks between its parts. */
  const printed = (text) => String(text || "").replace(/[\u0000-\u001f\u007f]/g, "").trim();

  const codes = (results) => results
    .map((one) => ({ text: printed(one.text), product: one.symbology === "EANUPC" }))
    .filter((one) => one.text);

  async function reader() {
    await load(READER + "zxing_reader.js");
    await root.ZXingWASM.prepareZXingModule({
      overrides: { locateFile: (name, folder) => (name.endsWith(".wasm") ? READER + name : folder + name) },
      fireImmediately: true,
    });
  }

  function scanner(video) {
    let stream = null, closed = false, canvas = null;
    const track = () => stream && stream.getVideoTracks()[0];
    const stop = () => { if (stream) stream.getTracks().forEach((one) => one.stop()); };

    async function open() {
      const media = root.navigator.mediaDevices;
      if (!media || !media.getUserMedia) return "none";
      const reading = reader().then(() => "", () => "reader");
      try {
        stream = await media.getUserMedia({
          audio: false,
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        });
        if (closed) { stop(); return ""; }
        video.srcObject = stream;
        await video.play();
      } catch (error) {
        stop();
        return closed ? "" : trouble(error);
      }
      const failed = await reading;
      if (failed) stop();
      return failed;
    }

    return {
      ready: open(),
      hasTorch: () => {
        const one = track();
        return !!(one && one.getCapabilities && one.getCapabilities().torch);
      },
      torch: (on) => track().applyConstraints({ advanced: [{ torch: on }] }).then(() => on, () => false),
      async read() {
        if (closed || !video.videoWidth) return [];
        const part = inView({ width: video.videoWidth, height: video.videoHeight },
                            { width: video.clientWidth, height: video.clientHeight });
        canvas = canvas || root.document.createElement("canvas");
        canvas.width = part.toWidth;
        canvas.height = part.toHeight;
        const pen = canvas.getContext("2d", { willReadFrequently: true });
        pen.drawImage(video, part.x, part.y, part.width, part.height, 0, 0, part.toWidth, part.toHeight);
        const seen = await root.ZXingWASM.readBarcodes(pen.getImageData(0, 0, part.toWidth, part.toHeight), READING);
        return closed ? [] : codes(seen);
      },
      close() {
        closed = true;
        stop();
        video.srcObject = null;
      },
    };
  }

  // ── The PDF and the share window ──────────────────────────

  /* Chrome on Android says it can share a workbook, and then refuses: it
     lets a page share only some kinds of files. */
  function canShare(file) {
    const phone = root.navigator;
    if (/Android/.test(phone.userAgent) && /\.xlsx$/.test(file.name)) return false;
    return !!(phone.share && phone.canShare && phone.canShare({ files: [file] }));
  }

  const asFile = (content, name, type) => new root.File([content], name, { type });
  const made = ([script, name, given]) => root[script][name](...given);
  const ours = (by) => by && OWN[by[0]] && load(OWN[by[0]]);

  /* What Dart sends. The marks that keep a figure in order on a page written
     from right to left (lib/language.dart) are no letters of the PDF's own font:
     they stay only beside letters that need them, and never in a spreadsheet,
     where a search would not find what holds them. */
  function given(json, sheet) {
    return JSON.parse(json, (_, value) => (typeof value === "string" && (sheet || !/[\u0600-\u08ff\ufb50-\ufdff\ufe70-\ufeff]/.test(value))
      ? value.replace(/[\u2066-\u2069]/g, "") : value));
  }

  /* A PDF of the app names its company. The app's own drawings ask for it:
     financeeCompany(doc, room) is as much of the name as the room holds, in the
     letters the document is set to. The website's bill has room under its heading. */
  function onBill(doc) {
    doc.setPage(1);
    doc.setFont("helvetica", "bold"); doc.setFontSize(11); doc.setTextColor(255, 255, 255);
    doc.text(root.financeeCompany(doc, 110), 14, 37);
    return doc;
  }

  async function pdf(scripts, json) {
    const { made: by, drawn: own, currency, ...rest } = given(json), { company } = rest;
    for (const script of PDF) await load(script);
    await ours(own);
    await website(scripts);
    root.FINANCEE_CURRENCY = currency;
    root.financeeCompany = company && ((doc, room) => doc.splitTextToSize(company, room)[0]);
    const { filename, ...document } = { ...rest, ...(by && made(by)) };
    if (by && company) document.context = [company, document.context].filter(Boolean).join("   ·   ");
    const library = root.jspdf.jsPDF;
    const file = drawn(() => {
      if (!own) return root.FinanceePdf.build({ ...document, jsPDF: library });
      const doc = made([own[0], own[1], [library, ...own[2]]]);
      return company && own[0] === "PurchaseInvoicePdf" ? onBill(doc) : doc;
    });
    return ready(asFile(file.output("blob"), filename, "application/pdf"));
  }

  async function csv(scripts, json) {
    const { filename, made: by, currency } = given(json, true);
    await ours(by);
    await website(scripts);
    root.FINANCEE_CURRENCY = currency;
    // The mark in front tells Excel that it is UTF-8.
    return ready(asFile("\uFEFF" + listed(made(by)), filename, "text/csv"));
  }

  async function xlsx(scripts, json) {
    await load(EXCEL);
    await website(scripts);
    const { filename, made: by, currency } = given(json, true);
    root.FINANCEE_CURRENCY = currency;
    return ready(asFile(await made(by).xlsx.writeBuffer(), filename, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"));
  }

  async function say(scripts, json) {
    await website(scripts);
    return JSON.stringify(made(given(json)));
  }

  function ready(file) {
    return {
      name: file.name,
      canShare: canShare(file),
      /* The file alone: with a text beside it, WhatsApp may send the text
         and leave the file. "shared", "closed" by the user, or "failed". */
      share: () => root.navigator.share({ files: [file] })
        .then(() => "shared", (error) => (error && error.name === "AbortError" ? "closed" : "failed")),
      download() {
        const link = root.document.createElement("a");
        link.href = root.URL.createObjectURL(file);
        link.download = file.name;
        link.click();
        root.setTimeout(() => root.URL.revokeObjectURL(link.href), 60000);
      },
    };
  }

  // ── A file of the phone's ─────────────────────────────────

  const ENDS = { "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "application/pdf": ".pdf" };
  const HEAVY = 2 * 1024 * 1024, WIDEST = 3000;   // small print of a bill stays readable
  let chooser = null;

  /* Some phones give a picture without an ending or a type; the website asks for both. */
  function whole({ name, type }) {
    const end = (/\.\w+$/.exec(name.toLowerCase()) || [""])[0].replace(".jpeg", ".jpg");
    const known = type || Object.keys(ENDS).find((one) => ENDS[one] === end) || "";
    return { name: ENDS[known] && end !== ENDS[known] ? name + ENDS[known] : name, type: known };
  }

  /* What is no picture to this browser goes as it is: the website says what it takes. */
  async function lighter(file) {
    const { name, type } = whole(file);
    const taken = !!ENDS[type];
    if (!/^image\//.test(type) || type === "image/gif" || (taken && file.size <= HEAVY)) return { name, type, content: file };
    const address = root.URL.createObjectURL(file), picture = new root.Image();
    try {
      picture.src = address;
      await picture.decode();
      const { naturalWidth: width, naturalHeight: height } = picture, by = Math.min(1, WIDEST / Math.max(width, height));
      const canvas = root.document.createElement("canvas");
      canvas.width = Math.round(width * by);
      canvas.height = Math.round(height * by);
      const pen = canvas.getContext("2d");
      pen.fillStyle = "#fff";   // a JPEG has no clear parts
      pen.fillRect(0, 0, canvas.width, canvas.height);
      pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
      const made = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.85));
      if (made && (made.size < file.size || !taken)) return { name: name.replace(/\.\w+$/, "") + ".jpg", type: "image/jpeg", content: made };
    } catch { /* as it is */ } finally { root.URL.revokeObjectURL(address); }
    return { name, type, content: file };
  }

  async function choose(accept, camera) {
    if (chooser) chooser.remove();   // one that said nothing when it was closed
    const box = chooser = root.document.createElement("input");
    box.type = "file";
    box.accept = accept;
    if (camera) box.setAttribute("capture", "environment");
    box.style.display = "none";
    root.document.body.append(box);   // an iPhone says nothing of one that is not on the page
    const file = await new Promise((resolve) => {
      box.addEventListener("change", () => resolve(box.files[0]));
      box.addEventListener("cancel", () => resolve(null));
      box.click();
    });
    box.remove();
    if (!file) return null;
    const { name, type, content } = await lighter(file);
    return { name, type, bytes: new Uint8Array(await content.arrayBuffer()) };
  }

  const prepared = (name, type, bytes) => ready(asFile(bytes, name, type));

  // ── What this phone can do ────────────────────────────────

  function facts() {
    const phone = root.navigator;
    return {
      homeScreen: phone.standalone === true
        || !!(root.matchMedia && root.matchMedia("(display-mode: standalone)").matches),
      secure: root.isSecureContext === true,
      camera: !!(phone.mediaDevices && phone.mediaDevices.getUserMedia),
      sharing: canShare(asFile("", "test.pdf", "application/pdf")),
    };
  }

  const build = (page && page.dataset && page.dataset.build) || "";

  async function renew(wanted) {
    const helper = await root.navigator.serviceWorker?.getRegistration("/mobile/");
    if (!helper) return true; // the server's page is asked for each time
    // The page is the last thing the helper puts away: with it, all is there.
    const ready = async () => helper.active && await (await root.caches.open(`financee-go-${wanted}`)).match("/mobile/");
    if (await ready()) return true;
    let missed = 1;
    try {
      await helper.update();
    } catch (error) {
      // Without internet the app stays. A server that has gone back to a release
      // from before the helper takes it along.
      const answer = await root.fetch("/mobile/worker", { cache: "no-store" });
      if (answer.ok ? /javascript/.test(answer.headers.get("Content-Type")) : answer.status !== 404) throw error;
      missed = 3;
    }
    const next = helper.installing || helper.waiting;
    if (next) {
      await new Promise((resolve) => {
        const look = () => { if (["activated", "redundant"].includes(next.state)) resolve(); };
        next.addEventListener("statechange", look);
        look();
      });
    }
    if (await ready()) return true;
    // It could not be fetched whole. Over a weak line the old one goes on, and
    // the next opening tries again; but it must not stay for good.
    try {
      const [build, times] = JSON.parse(root.localStorage.getItem(MISSED) || "[]");
      if (build === wanted) missed = Math.max(missed, times + 1);
      root.localStorage.setItem(MISSED, JSON.stringify([wanted, missed]));
    } catch (error) { missed = 3; } // it could not be counted
    if (missed < 3) return false;
    for (const name of await root.caches.keys()) {
      if (name.startsWith("financee-go-")) await root.caches.delete(name);
    }
    await helper.unregister();
    return true;
  }

  async function fetchAhead(addresses) {
    if (!root.navigator.serviceWorker?.controller) return;
    for (const address of [...addresses, `/i18n/catalog.js?language=${spoken}`]) await root.fetch(address).catch(() => {});
  }

  // ── The swipe back ────────────────────────────────────────

  /* A touch that begins there is the page's own. Flutter hears of it all the
     same, by the pointer events, which go on. No wider than it has to be: a box
     of the browser's own would not take a tap there. */
  const EDGE = 24;

  function holdEdges() {
    root.addEventListener("touchstart", (event) => {
      const x = event.changedTouches[0].clientX;
      if (event.cancelable && (x <= EDGE || (rightToLeft && x >= root.innerWidth - EDGE))) event.preventDefault();
    }, { capture: true, passive: false });
  }

  return { scanner, pdf, csv, xlsx, say, choose, prepared, facts, speak, reworded, build, renew, fetchAhead, holdEdges,
           trouble, inView, codes };
});
