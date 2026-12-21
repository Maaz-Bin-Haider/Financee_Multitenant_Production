/* Shipping entered on a purchase bill. The purchase screen's own script calls
   in here; without this file on the page it posts exactly what it always did.
   What a bill's shipping is, and every refusal, is decided by the server: this
   only collects a rate per line and who pays, and says what will happen. */
(function (root) {
  "use strict";

  // Money is read strictly and kept in whole paisa: nothing, or zero or more with at most two decimals.
  function paisa(text) {
    const value = String(text == null ? "" : text).trim();
    if (value === "") return 0;
    if (!/^\d{1,10}(\.\d{1,2})?$/.test(value)) return null;
    const parts = value.split(".");
    return Number(parts[0]) * 100 + Number(((parts[1] || "") + "00").slice(0, 2));
  }
  function plain(amount) {
    return Math.floor(amount / 100) + "." + String(amount % 100).padStart(2, "0");
  }
  // 1,234.56 in every language, the way the rest of the screen's linked costs are written.
  function money(amount) {
    return Math.floor(amount / 100).toLocaleString("en-US") + "." + String(amount % 100).padStart(2, "0");
  }
  // lines: [{rate: text as typed, pieces: serials on the line}] -> each line's shipping and the bill's, in paisa.
  function totals(lines) {
    const each = lines.map(function (line) {
      const rate = paisa(line.rate);
      return rate === null ? null : rate * line.pieces;
    });
    return { lines: each, valid: each.indexOf(null) < 0,
             total: each.reduce(function (sum, value) { return sum + (value || 0); }, 0) };
  }
  function same(a, b) {
    return String(a || "").trim().toUpperCase() === String(b || "").trim().toUpperCase();
  }
  // choice: {kind: "cash" | "vendor" | "party", party} -> the account the sentence names and whether money leaves it now.
  function payer(choice, vendor, banks, labels) {
    if (choice.kind === "cash") return { account: labels.cash, taken: true, known: true };
    const name = String(choice.kind === "vendor" ? vendor : choice.party || "").trim();
    const bank = choice.kind === "party" && (banks || []).some(function (bank) { return same(bank, name); });
    return { account: name, taken: bank, known: name !== "" };
  }
  function fill(text, values) {
    return String(text).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); });
  }
  // "Shipping 500.00 will be taken from Meezan Bank." or, for a party, "… added to what you owe Ali Traders."
  // Once it is posted and unchanged, the same in the past: "… was taken from …", "… was added to …".
  function sentence(labels, total, who, posted) {
    const text = who.taken ? (posted ? labels.was_taken : labels.taken) : (posted ? labels.was_owed : labels.owed);
    return fill(text, { amount: money(total), account: who.account });
  }
  // Whether saving would post, change or remove shipping, compared with what the bill has saved.
  function change(saved, total, choice, vendor) {
    if (!saved) return total > 0 ? "new" : "none";
    if (total === 0) return "removed";
    const before = saved.paid_from || {};
    const account = choice.kind === "cash" ? "" : choice.kind === "vendor" ? vendor : choice.party;
    const unchanged = paisa(String(saved.total)) === total && before.kind === choice.kind &&
      (choice.kind === "cash" || same(before.party, account));
    return unchanged ? "none" : "changed";
  }
  // The rate a reopened line shows: its serials' saved rate, in the line's first serial's favour.
  function savedRate(rates, serials) {
    for (const serial of serials) {
      const key = Object.keys(rates || {}).find(function (name) { return same(name, serial); });
      if (key !== undefined && paisa(String(rates[key])) > 0) return plain(paisa(String(rates[key])));
    }
    return "";
  }

  const api = { paisa: paisa, plain: plain, money: money, totals: totals, payer: payer, sentence: sentence,
                change: change, savedRate: savedRate };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const holder = document.getElementById("bill-shipping-data");
  const section = document.querySelector("[data-bill-shipping]");
  if (!holder || !section) return;
  const config = JSON.parse(holder.textContent);
  const labels = config.labels;
  const select = section.querySelector("[data-bill-shipping-paid-from]");
  const search = section.querySelector("[data-bill-shipping-party]");
  const suggestions = section.querySelector("[data-bill-shipping-suggestions]");
  const notice = section.querySelector("[data-bill-shipping-notice]");
  const posted = section.querySelector("[data-bill-shipping-voucher]");
  const totalBox = section.querySelector("[data-bill-shipping-total]");
  const locked = section.querySelector("[data-bill-shipping-locked]");
  const vendorInput = document.getElementById("search_name");
  let saved = null;        // what the open bill has saved, or null
  let loadedFor = "";      // the bill number the saved shipping belongs to
  let loading = null;      // the request for the open bill's saved shipping
  let waiting = false;     // that request has not answered yet
  let failed = false;      // it could not be read: a save now could clear shipping nobody meant to clear

  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function cashPurchase() {
    return (document.querySelector('input[name="purchase_type"]:checked') || {}).value === "cash";
  }
  function vendorName() {
    return cashPurchase() ? "" : (vendorInput ? vendorInput.value.trim() : "");
  }

  // ── "Paid from" ──────────────────────────────────────────────────────────
  function option(value, text, parent) {
    const element = make("option", text);
    element.value = value;
    (parent || select).appendChild(element);
    return element;
  }
  function buildChoices() {
    select.textContent = "";
    if (config.can.cash) option("cash", labels.cash);
    if (config.banks.length) {
      const group = document.createElement("optgroup");
      group.label = labels.banks;
      config.banks.forEach(function (bank) { option("bank:" + bank, bank, group); });
      select.appendChild(group);
    }
    option("vendor", labels.vendor);
    option("party", labels.other);
  }
  function choose(choice) {
    const wanted = choice || {};
    let value = wanted.kind === "cash" ? "cash" : wanted.kind === "vendor" ? "vendor" : "party";
    let name = "";
    if (wanted.kind === "party") {
      const bank = config.banks.find(function (bank) { return same(bank, wanted.party); });
      if (bank) value = "bank:" + bank; else name = wanted.party || "";
    }
    // Cash on a bill saved by someone who may pay from Cash stays shown to a user who may not.
    if (value === "cash" && !select.querySelector('option[value="cash"]')) option("cash", labels.cash);
    select.value = value;
    search.value = name;
    reflectChoice();
  }
  function reflectChoice() {
    const vendor = select.querySelector('option[value="vendor"]');
    if (vendor) vendor.disabled = cashPurchase();
    if (select.value === "vendor" && cashPurchase()) {
      const first = Array.from(select.options).find(function (item) { return !item.disabled; });
      select.value = first ? first.value : "party";
    }
    search.parentElement.hidden = select.value !== "party";
    if (select.value !== "party") suggestions.hidden = true;
  }
  function chosen() {
    const value = select.value;
    if (value === "cash") return { kind: "cash" };
    if (value === "vendor") return { kind: "vendor" };
    if (value.indexOf("bank:") === 0) return { kind: "party", party: value.slice(5) };
    return { kind: "party", party: search.value.trim() };
  }
  function suggest() {
    const term = search.value.trim();
    suggestions.textContent = "";
    suggestions.hidden = true;
    if (!term) return;
    fetch(config.party_search_url + "?term=" + encodeURIComponent(term), { headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (names) {
        if (search.value.trim() !== term || !Array.isArray(names) || !names.length) return;
        names.forEach(function (name) {
          const item = make("div", name, "suggestion-item");
          item.addEventListener("mousedown", function (event) {
            event.preventDefault();
            search.value = name;
            suggestions.hidden = true;
            refresh();
          });
          suggestions.appendChild(item);
        });
        suggestions.hidden = false;
      })
      .catch(function () { suggestions.hidden = true; });
  }

  // ── The rate on each line ─────────────────────────────────────────────────
  function rows() {
    return Array.from(document.querySelectorAll("#items .item-row"));
  }
  function lineOf(row) {
    const input = row.querySelector(".shipping-rate");
    const named = ((row.querySelector(".item_name") || {}).value || "").trim() !== "";
    const priced = parseFloat((row.querySelector(".unit_price") || {}).value) > 0;
    // Only a line the screen will send counts: an item, a price and at least one serial.
    // A line of an item kept by quantity has a typed quantity in the place of serials.
    const byQuantity = !!window.AutoSerialItems && AutoSerialItems.counted(row);
    const pieces = !(named && priced) ? 0 : byQuantity ? AutoSerialItems.quantity(row)
      : Array.from(row.querySelectorAll(".serials .sn")).filter(function (sn) { return sn.value.trim(); }).length;
    return { rate: input ? (input.validity.badInput ? "?" : input.value) : "", pieces: pieces };
  }
  function row(element) {
    const fields = element.querySelector(".row-fields");
    if (!fields || fields.querySelector(".shipping-rate")) return;
    const input = make("input", null, "shipping-rate");
    input.type = "number";
    input.step = "0.01";
    input.min = "0";
    input.placeholder = "0.00";
    input.setAttribute("aria-label", labels.per_piece);
    input.title = labels.per_piece;
    input.disabled = readOnly();
    input.addEventListener("input", refresh);
    fields.insertBefore(input, fields.querySelector(".qty-box"));
    const head = element.querySelector(".serials-label");
    if (head) head.after(make("span", "", "shipping-line-total"));
  }
  function readOnly() {
    if (!saved) return false;
    const kind = saved.voucher.kind;
    return (kind === "payment" && !config.can.cash) || (kind === "contra" && !config.can.bank);
  }

  // ── What will happen ──────────────────────────────────────────────────────
  function state() {
    const lines = rows().map(lineOf);
    const sums = totals(lines);
    const choice = chosen();
    const vendor = vendorName();
    const who = payer(choice, vendor, config.banks, labels);
    return { lines: lines, sums: sums, choice: choice, vendor: vendor, who: who,
             change: sums.valid ? change(saved, sums.total, choice, vendor) : "invalid" };
  }
  function refresh() {
    const now = state();
    rows().forEach(function (element, index) {
      const box = element.querySelector(".shipping-line-total");
      const amount = now.sums.lines[index];
      if (box) box.textContent = amount ? labels.line_total + " " + money(amount) : "";
      const input = element.querySelector(".shipping-rate");
      if (input) input.classList.toggle("shipping-rate-invalid", amount === null);
    });
    totalBox.textContent = money(now.sums.total);
    section.classList.toggle("bill-shipping-idle", now.sums.total === 0 && !saved);
    notice.textContent = "";
    posted.hidden = true;
    if (!now.sums.valid) {
      notice.textContent = labels.invalid;
    } else if (now.sums.total > 0) {
      if (!now.who.known) {
        notice.textContent = now.choice.kind === "vendor" ? labels.choose_vendor : labels.choose;
      } else {
        const posted = !!saved && now.change === "none";
        notice.textContent = sentence(labels, now.sums.total, now.who, posted) +
          (posted ? "" : " " + fill(labels.posts_to, { account: saved ? saved.shipping_party : config.shipping_party }));
      }
    } else if (saved) {
      notice.textContent = labels.confirm_remove;
    }
    if (saved && now.change === "none") {
      posted.hidden = false;
      posted.textContent = fill(labels.voucher, { reference: saved.voucher.reference_no });
      if (saved.voucher.url) posted.href = saved.voucher.url; else posted.removeAttribute("href");
    }
    return now;
  }

  // ── A reopened bill ───────────────────────────────────────────────────────
  function apply() {
    const off = readOnly();
    locked.hidden = !off;
    select.disabled = off;
    search.disabled = off;
    rows().forEach(function (element) {
      const input = element.querySelector(".shipping-rate");
      if (!input) return;
      const serials = Array.from(element.querySelectorAll(".serials .sn")).map(function (sn) { return sn.value.trim(); });
      input.value = saved ? savedRate(saved.rates, serials.filter(Boolean)) : "";
      // A reopened line of an item kept by quantity: its rate comes by line, not by serial.
      if (saved && window.AutoSerialItems && AutoSerialItems.counted(element)) {
        input.value = AutoSerialItems.savedRate(saved, element, rows().indexOf(element));
      }
      input.disabled = off;
    });
    choose(saved ? saved.paid_from : config.default);
    refresh();
  }
  function load(billId) {
    const id = String(billId || "");
    loadedFor = id;
    saved = null;
    failed = false;
    waiting = false;
    if (!/^[1-9]\d*$/.test(id)) { loading = null; apply(); return Promise.resolve(); }
    waiting = true;
    const mine = loading = fetch(config.saved_url.replace(/0\/$/, id + "/"), { headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
      .then(function (data) {
        if (loading !== mine) return;
        waiting = false;
        saved = data.saved || null;
        apply();
      })
      .catch(function () {
        if (loading !== mine) return;
        waiting = false;
        failed = true;
        apply();
        notice.textContent = labels.load_failed;
      });
    return mine;
  }

  // ── Saving ────────────────────────────────────────────────────────────────
  function line(element, entry) {
    const input = element.querySelector(".shipping-rate");
    entry.shipping = input ? (input.validity.badInput ? "?" : input.value.trim()) : "";
  }
  // Adds who pays to the request. False when the bill cannot be sent as it stands; the reason is on screen.
  function attach(payload) {
    if (waiting) { root.Alerts.warning(labels.loading); return false; }
    if (failed) { root.Alerts.error(labels.load_failed); return false; }
    const now = refresh();
    if (!now.sums.valid) { root.Alerts.warning(labels.invalid); return false; }
    if (now.sums.total > 0 && !now.who.known) {
      root.Alerts.warning(now.choice.kind === "vendor" ? labels.choose_vendor : labels.choose);
      return false;
    }
    payload.shipping = { paid_from: now.choice };
    return true;
  }
  // One question before new or changed shipping is posted, in the notice's own words.
  function confirm() {
    const now = state();
    if (now.change === "none" || now.change === "invalid") return Promise.resolve(true);
    const text = now.change === "removed" ? labels.confirm_remove
      : sentence(labels, now.sums.total, now.who) + " " +
        fill(labels.posts_to, { account: saved ? saved.shipping_party : config.shipping_party });
    return root.Alerts.confirm({ icon: "question", title: labels.confirm_title, text: text,
                                 confirmText: labels.confirm_yes });
  }
  // Added to the question asked before a bill is deleted.
  function deleteNote() {
    const current = String((document.getElementById("current_purchase_id") || {}).value || "");
    return saved && current === loadedFor ? " " + fill(labels.delete_note, { reference: saved.voucher.reference_no }) : "";
  }
  // The printed bill: shipping on its own labelled line under the vendor total. Returns the next free line.
  function print(doc, y, page) {
    const now = state();
    if (!now.sums.valid || now.sums.total === 0 || !now.who.known) return y;
    doc.setTextColor(20, 20, 20);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(9);
    doc.text(fill(now.who.taken ? labels.printed_taken : labels.printed_owed, { account: now.who.account }) +
             "  " + (root.FINANCEE_CURRENCY || "PKR") + " " + money(now.sums.total), page.right, y + 17, { align: "right" });
    doc.setFontSize(7.5);
    doc.setTextColor(110, 110, 110);
    doc.text(labels.printed_note, page.right, y + 22, { align: "right" });
    return y + 24;
  }

  // ── On the page ───────────────────────────────────────────────────────────
  const headers = document.querySelector(".items-col-headers.purchase-col-headers");
  if (headers && headers.children.length >= 3) {
    headers.insertBefore(make("span", labels.per_piece, "col-header"), headers.children[2]);
  }
  document.body.classList.add("has-bill-shipping");
  buildChoices();
  choose(config.default);
  section.hidden = false;
  select.addEventListener("change", function () { reflectChoice(); refresh(); if (select.value === "party") search.focus(); });
  search.addEventListener("input", function () { suggest(); refresh(); });
  search.addEventListener("blur", function () { suggestions.hidden = true; });
  document.addEventListener("change", function (event) {
    if (event.target && event.target.name === "purchase_type") { reflectChoice(); refresh(); }
  });
  if (vendorInput) {
    ["input", "change", "blur"].forEach(function (name) { vendorInput.addEventListener(name, refresh); });
    const vendorList = document.getElementById("suggestions");
    if (vendorList) vendorList.addEventListener("click", function () { root.setTimeout(refresh, 0); });
  }

  root.BillShipping = { row: row, totals: refresh, load: load, line: line, attach: attach, confirm: confirm,
                        deleteNote: deleteNote, print: print };
})(typeof window !== "undefined" ? window : globalThis);
