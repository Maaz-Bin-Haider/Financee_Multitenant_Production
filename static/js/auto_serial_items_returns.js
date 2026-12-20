/* Return lines by quantity, for a company that keeps some items by quantity and the rest by serial
   number. Loaded only for such a company, by {% auto_serial_items_lines %} on the Sale Return and
   Purchase Return screens. The screen's serial rows stay as they are; under them this script adds
   lines of sale invoice (or purchase bill), item and quantity for the items kept by quantity. The
   screens' scripts call in where they count, send, show and print a return. Which pieces come back
   is the database's choice; no screen shows one. */
(function (root) {
  "use strict";

  const MAX_QTY = 10000;
  // Most choices the list shows at once; typing narrows them.
  const MAX_SHOWN = 30;

  function fill(text, values) {
    return String(text || "").replace(/%\((\w+)\)s/g, function (match, name) {
      return values && Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match;
    });
  }
  // A typed quantity: a whole number, or 0 for anything else.
  function wholeQuantity(raw) {
    const text = String(raw == null ? "" : raw).trim();
    return /^\d+$/.test(text) ? Number(text) : 0;
  }
  // One invoice (or bill) and item, whatever case the item was typed in.
  function lineKey(number, item) {
    return String(number) + "\u0000" + String(item || "").trim().toUpperCase();
  }
  // What each row says about what can come back. `rows` are {number, item, qty}; `choices` are
  // {number, item_name, returnable}, counting the pieces already on a reopened return. Two rows of
  // one invoice and item are counted together.
  function returnHints(rows, choices) {
    const can = {};
    choices.forEach(function (choice) { can[lineKey(choice.number, choice.item_name)] = Number(choice.returnable) || 0; });
    const wanted = {};
    rows.forEach(function (row) {
      if (!row.number || !row.item) return;
      const key = lineKey(row.number, row.item);
      wanted[key] = (wanted[key] || 0) + wholeQuantity(row.qty);
    });
    return rows.map(function (row) {
      if (!row.number || !row.item) return null;
      const key = lineKey(row.number, row.item);
      const count = can[key] || 0;
      if (wanted[key] > count) return { key: "over_returnable", count: count, short: true };
      return { key: "returnable", count: count, short: false };
    });
  }
  // One row as typed: the line it sends, nothing for an empty row, or the problem to show.
  function readReturnLine(row, labels) {
    const qtyText = String(row.qty == null ? "" : row.qty).trim();
    if (!row.number && !row.item && !qtyText) return { empty: true };
    if (!row.number || !row.item) return { problem: labels.choose_line };
    const qty = wholeQuantity(qtyText);
    if (qty < 1 || qty > MAX_QTY) return { problem: fill(labels.line_problem, { item: row.item }) };
    return { line: { number: Number(row.number), item_name: row.item, qty: qty } };
  }
  // Every row as the request sends it, keyed by `documentKey` (invoice_id or bill_id), or the first
  // problem. A return may have no line by quantity at all: its typed serials are the screen's own.
  function collectReturn(rows, labels, documentKey) {
    const items = [];
    for (let i = 0; i < rows.length; i++) {
      const read = readReturnLine(rows[i], labels);
      if (read.empty) continue;
      if (read.problem) return { items: [], problem: read.problem };
      const item = { item_name: read.line.item_name, qty: read.line.qty };
      item[documentKey] = read.line.number;
      items.push(item);
    }
    return { items: items, problem: null };
  }
  // What a line comes to: its quantity at its price, or, for a reopened line whose pieces came back
  // at several prices, what it came to while its quantity is unchanged.
  function lineAmount(row) {
    const qty = wholeQuantity(row.qty);
    if (row.price !== undefined && row.price !== null && row.price !== "") return qty * Number(row.price);
    if (row.savedAmount !== undefined && row.savedAmount !== "" && qty === Number(row.savedQty)) {
      return Number(row.savedAmount);
    }
    return 0;
  }
  // The choices whose number (typed with or without #), date, item or shown wording contain every
  // word typed, newest first as given.
  function matchChoices(choices, typed, limit) {
    const words = String(typed || "").trim().toUpperCase().split(/\s+/).filter(Boolean);
    return choices.filter(function (choice) {
      const haystack = ("#" + String(choice.number) + " " + String(choice.date || "") + " " +
                        String(choice.item_name || "") + " " + String(choice.label || "")).toUpperCase();
      return words.every(function (word) { return haystack.indexOf(word) !== -1; });
    }).slice(0, limit || MAX_SHOWN);
  }
  // The body of a request with the return's lines by quantity and its party added, when it has any.
  function withLines(body, items, party) {
    if (!items || !items.length) return body;
    body.lines = items;
    body.party_name = party;
    return body;
  }

  const api = { fill: fill, wholeQuantity: wholeQuantity, returnHints: returnHints, readReturnLine: readReturnLine,
                collectReturn: collectReturn, lineAmount: lineAmount, matchChoices: matchChoices,
                withLines: withLines, MAX_QTY: MAX_QTY };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const node = document.getElementById("auto-serial-items-return-data");
  const serials = document.getElementById("serials");
  if (!node || !serials) return;
  const data = JSON.parse(node.textContent);
  const sale = data.screen === "sale_return";
  const documentKey = sale ? "invoice_id" : "bill_id";
  const dateKey = sale ? "invoice_date" : "bill_date";
  const endpoint = sale ? "/saleReturn/create-sale-return/" : "/purchaseReturn/create-purchase-return/";
  const labels = data.labels || {};
  // The screen's own count of its serial rows, called when a line by quantity changes.
  let recount = function () {};
  let locked = false;

  function text(key, values) {
    return fill(labels[key], values);
  }
  function csrfToken() {
    const found = document.cookie.split(";").map(function (part) { return part.trim(); })
      .find(function (part) { return part.indexOf("csrftoken=") === 0; });
    return found ? decodeURIComponent(found.slice(10)) : "";
  }
  function partyName() {
    const el = document.getElementById("search_name");
    return el ? el.value.trim() : "";
  }
  function currentReturn() {
    const el = document.getElementById("current_return_id");
    return el ? String(el.value || "") : "";
  }
  function money(value) {
    return Number(value).toFixed(2);
  }

  // The section under the screen's serial rows: a title with its button, the column names and the lines.
  const section = document.createElement("div");
  section.id = "autoSerialItemsReturn";
  section.className = "auto-serial-items-return";
  const head = document.createElement("div");
  head.className = "items-section-header";
  const title = document.createElement("div");
  title.className = "items-section-title";
  const icon = document.createElement("div");
  icon.className = "title-icon";
  icon.textContent = "📦";
  title.appendChild(icon);
  title.appendChild(document.createTextNode(" " + text("section")));
  const bar = document.createElement("div");
  bar.className = "items-action-bar";
  const addButton = document.createElement("button");
  addButton.type = "button";
  addButton.id = "autoSerialItemsReturnAdd";
  addButton.className = "custom-btn btn-add-item";
  const plus = document.createElement("i");
  plus.className = "fa-solid fa-plus";
  addButton.appendChild(plus);
  addButton.appendChild(document.createTextNode(" " + text("add_line")));
  bar.appendChild(addButton);
  head.appendChild(title);
  head.appendChild(bar);
  const columns = document.createElement("div");
  columns.className = "return-col-headers auto-serial-items-return-headers";
  ["document_item", "quantity", "price", ""].forEach(function (key) {
    const span = document.createElement("span");
    span.className = "return-col-label";
    span.textContent = key ? text(key) : "";
    columns.appendChild(span);
  });
  const hintLine = document.createElement("p");
  hintLine.className = "auto-serial-items-return-hint";
  hintLine.textContent = text("hint");
  const container = document.createElement("div");
  container.className = "return-serial-section";
  container.id = "autoSerialItemsReturnLines";
  section.appendChild(head);
  section.appendChild(columns);
  section.appendChild(hintLine);
  section.appendChild(container);
  serials.insertAdjacentElement("afterend", section);
  // The column names and the hint show once there is a line.
  function shape() {
    const any = container.children.length > 0;
    columns.hidden = !any;
    hintLine.hidden = !any;
  }

  // What the chosen customer (or vendor) can return, for the party and return they were asked for.
  let choices = [];
  let loadedFor = null;
  let readyFor = null;
  let pending = null;
  function partyKey() {
    return partyName().toUpperCase() + "\u0000" + currentReturn();
  }
  // Whether the choices shown are those of the party and return on the screen now.
  function ready() {
    return readyFor !== null && readyFor === partyKey();
  }
  function normalize(entry) {
    return { number: entry[documentKey], date: entry[dateKey], item_name: entry.item_name,
             unit_price: entry.unit_price, returnable: entry.returnable,
             label: text("option", { number: entry[documentKey], date: entry[dateKey] || "" }) + " · " + entry.item_name };
  }
  function load() {
    const key = partyKey();
    if (key === loadedFor) return pending || Promise.resolve();
    loadedFor = key;
    readyFor = null;
    if (!partyName()) {
      choices = [];
      readyFor = key;
      refresh();
      return Promise.resolve();
    }
    pending = fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify({ action: "returnable", party_name: partyName(), return_id: currentReturn() }),
    }).then(function (response) { return response.json(); })
      .then(function (answer) {
        // A later party or return asked again; its answer wins.
        if (key !== loadedFor) return;
        choices = answer && answer.success && Array.isArray(answer.lines) ? answer.lines.map(normalize) : [];
        readyFor = key;
        refresh();
      })
      .catch(function () { if (key === loadedFor) loadedFor = null; })
      .then(function () { if (key === loadedFor || loadedFor === null) pending = null; });
    return pending;
  }

  function rowsNow() {
    return Array.from(container.querySelectorAll(".auto-serial-items-return-row")).map(function (rowEl) {
      const qty = rowEl.querySelector(".auto-serial-items-return-qty");
      return { el: rowEl, number: rowEl.dataset.number || "", item: rowEl.dataset.item || "",
               qty: qty ? qty.value : "", price: rowEl.dataset.price, savedQty: rowEl.dataset.savedQty,
               savedAmount: rowEl.dataset.savedAmount };
    });
  }

  // What can come back under each row, marked when the rows ask for more than that.
  function refresh() {
    const rows = rowsNow();
    returnHints(rows, choices).forEach(function (hint, i) {
      const el = rows[i].el.querySelector(".auto-serial-items-stock");
      if (!el) return;
      el.textContent = hint && ready() && partyName() ? text(hint.key, { count: hint.count }) : "";
      el.classList.toggle("auto-serial-items-short", Boolean(hint && hint.short));
    });
  }

  // The totals under the screen: the screen's serials and what they come to, with the quantity of
  // the lines by quantity and what those come to. `serialAmount` is the screen's own sum.
  function totals(serialAmount) {
    let quantity = Array.from(serials.querySelectorAll(".serial-input"))
      .filter(function (input) { return input.value.trim() !== ""; }).length;
    let amount = Number(serialAmount) || 0;
    rowsNow().forEach(function (row) {
      if (!row.number || !row.item) return;
      quantity += wholeQuantity(row.qty);
      amount += lineAmount(row);
    });
    const qtyEl = document.getElementById("totalQty");
    if (qtyEl) qtyEl.textContent = String(quantity);
    const amountEl = document.getElementById("totalReturnAmount");
    if (amountEl) amountEl.textContent = money(amount);
    refresh();
  }

  // A row's invoice (or bill) and item, shown as one choice; the price is the one its pieces come
  // back at, or none when they came at several prices.
  function choose(rowEl, choice) {
    rowEl.dataset.number = String(choice.number);
    rowEl.dataset.item = String(choice.item_name);
    const known = choice.unit_price !== undefined && choice.unit_price !== null;
    rowEl.dataset.price = known ? String(choice.unit_price) : "";
    rowEl.querySelector(".auto-serial-items-pick").value = text("chosen", { number: choice.number, item: choice.item_name });
    rowEl.querySelector(".auto-serial-items-return-price").value = known ? money(choice.unit_price) : "—";
  }
  function forget(rowEl) {
    delete rowEl.dataset.number;
    delete rowEl.dataset.item;
    delete rowEl.dataset.price;
    delete rowEl.dataset.savedQty;
    delete rowEl.dataset.savedAmount;
    rowEl.querySelector(".auto-serial-items-return-price").value = "";
  }

  function options(rowEl, pick, box) {
    let index = -1;
    function close() { box.style.display = "none"; box.textContent = ""; index = -1; }
    function open() {
      // Once a line is chosen its text is the choice itself, so the whole list is offered.
      const typed = rowEl.dataset.number ? "" : pick.value;
      const found = matchChoices(choices, typed);
      box.textContent = "";
      index = -1;
      if (!found.length) {
        if (!partyName() || !ready()) { close(); return; }
        const none = document.createElement("div");
        none.className = "auto-serial-items-option auto-serial-items-option-empty";
        none.textContent = text("nothing");
        box.appendChild(none);
        box.style.display = "block";
        return;
      }
      found.forEach(function (choice) {
        const option = document.createElement("div");
        option.className = "suggestion-item auto-serial-items-option";
        const name = document.createElement("span");
        name.textContent = choice.label;
        const left = document.createElement("span");
        left.className = "auto-serial-items-option-stock";
        left.textContent = text("returnable", { count: choice.returnable });
        option.appendChild(name);
        option.appendChild(left);
        // Chosen before the box loses focus and closes the list.
        option.addEventListener("mousedown", function (e) {
          e.preventDefault();
          choose(rowEl, choice);
          close();
          recount();
          rowEl.querySelector(".auto-serial-items-return-qty").focus();
        });
        box.appendChild(option);
      });
      box.style.display = "block";
    }
    pick.addEventListener("focus", function () { load().then(open); open(); });
    pick.addEventListener("input", function () {
      if (rowEl.dataset.number) forget(rowEl);
      open();
      recount();
    });
    pick.addEventListener("blur", function () { setTimeout(close, 150); });
    pick.addEventListener("keydown", function (e) {
      const shown = box.querySelectorAll(".suggestion-item");
      if (e.key === "Escape") { close(); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!shown.length) return;
        e.preventDefault();
        index = (index + (e.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length;
        shown.forEach(function (option, i) { option.classList.toggle("highlight", i === index); });
        shown[index].scrollIntoView({ block: "nearest" });
        return;
      }
      if (e.key === "Enter") {
        // Enter picks the highlighted choice, or the only one; it never sends the form.
        e.preventDefault();
        const target = index >= 0 ? shown[index] : (shown.length === 1 ? shown[0] : null);
        if (target) target.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
      }
    });
  }

  // A new row, empty or holding a line of a reopened return.
  function add(autoFocus, line) {
    const rowEl = document.createElement("div");
    rowEl.className = "return-serial-row auto-serial-items-return-row";

    const field = document.createElement("div");
    field.className = "auto-serial-items-return-field";
    const pick = document.createElement("input");
    pick.type = "text";
    pick.className = "auto-serial-items-pick";
    pick.placeholder = text("search");
    pick.autocomplete = "off";
    pick.setAttribute("aria-label", text("document_item"));
    const box = document.createElement("div");
    box.className = "items_suggestions auto-serial-items-return-options";
    const hint = document.createElement("div");
    hint.className = "auto-serial-items-stock";
    hint.setAttribute("aria-live", "polite");
    field.appendChild(pick);
    field.appendChild(box);
    field.appendChild(hint);

    const qty = document.createElement("input");
    qty.type = "number";
    qty.className = "auto-serial-items-return-qty";
    qty.min = "1";
    qty.max = String(MAX_QTY);
    qty.step = "1";
    qty.inputMode = "numeric";
    qty.placeholder = "0";
    qty.setAttribute("aria-label", text("quantity"));
    qty.addEventListener("input", function () { recount(); });
    qty.addEventListener("keydown", function (e) {
      if (e.key !== "Enter") return;
      // Enter moves to the next line, adding one at the end; it never sends the form.
      e.preventDefault();
      const rows = Array.from(container.querySelectorAll(".auto-serial-items-return-row"));
      const next = rows[rows.indexOf(rowEl) + 1];
      if (next) next.querySelector(".auto-serial-items-pick").focus();
      else add(true);
    });

    const price = document.createElement("input");
    price.type = "text";
    price.className = "auto-serial-items-return-price";
    price.readOnly = true;
    price.tabIndex = -1;
    price.placeholder = text("price");
    price.setAttribute("aria-label", text("price"));

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "return-row-remove";
    remove.textContent = "×";
    remove.addEventListener("click", function () { rowEl.remove(); shape(); recount(); });

    rowEl.appendChild(field);
    rowEl.appendChild(qty);
    rowEl.appendChild(price);
    rowEl.appendChild(remove);
    container.appendChild(rowEl);
    options(rowEl, pick, box);

    if (line) {
      choose(rowEl, { number: line[documentKey], item_name: line.item_name, unit_price: line.unit_price });
      qty.value = String(line.qty);
      rowEl.dataset.savedQty = String(line.qty);
      rowEl.dataset.savedAmount = line.amount === undefined || line.amount === null ? "" : String(line.amount);
    }
    shape();
    if (autoFocus) pick.focus();
    return rowEl;
  }

  // The lines by quantity of a reopened return, or none for one without any. A return paid back
  // through the bank keeps its lines as they are.
  function render(saved, isLocked) {
    container.textContent = "";
    locked = Boolean(isLocked);
    const lines = saved && Array.isArray(saved.lines) ? saved.lines : [];
    lines.forEach(function (line) { add(false, line); });
    section.querySelectorAll("input, button").forEach(function (field) { field.disabled = locked; });
    shape();
    load();
  }

  function lines() {
    return collectReturn(rowsNow(), labels, documentKey);
  }
  // Whether the lines on the screen are still the ones a request was made with.
  function same(items) {
    return JSON.stringify(lines().items) === JSON.stringify(items || []);
  }
  // Whether the return on the screen has lines by quantity and no typed serial.
  function only() {
    return lines().items.length > 0 && !Array.from(serials.querySelectorAll(".serial-input"))
      .some(function (input) { return input.value.trim() !== ""; });
  }

  // The return's lines by quantity as a table of the PDF, in the screens' own style; gives the next y.
  function pdfTable(doc, margin, width, y) {
    const shownRows = rowsNow().filter(function (row) { return row.number && row.item && wholeQuantity(row.qty); });
    if (!shownRows.length) return y;
    if (!only()) y += 4;
    doc.setFillColor(243, 244, 246);
    doc.rect(margin, y, width - margin * 2, 8, "F");
    doc.setFont("helvetica", "bold");
    doc.setFontSize(9);
    doc.setTextColor(30, 30, 30);
    doc.text("#", margin + 2, y + 5.5);
    doc.text(text("pdf_document"), margin + 10, y + 5.5);
    doc.text(text("pdf_item"), margin + 34, y + 5.5);
    doc.text(text("pdf_qty"), margin + 110, y + 5.5);
    doc.text(text("pdf_amount"), width - margin - 2, y + 5.5, { align: "right" });
    y += 10;
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8.5);
    shownRows.forEach(function (row, i) {
      if (i % 2 === 1) { doc.setFillColor(249, 250, 251); doc.rect(margin, y - 1, width - margin * 2, 7, "F"); }
      doc.setTextColor(30, 30, 30);
      doc.text(String(i + 1), margin + 2, y + 4);
      doc.text("#" + row.number, margin + 10, y + 4);
      doc.text(row.item, margin + 34, y + 4, { maxWidth: 72 });
      doc.text(String(wholeQuantity(row.qty)), margin + 110, y + 4);
      doc.text(money(lineAmount(row)), width - margin - 2, y + 4, { align: "right" });
      y += 7;
      if (y > 270) { doc.addPage(); y = 20; }
    });
    return y;
  }

  // The screen counts serials and pieces by quantity together.
  const totalLabel = document.getElementById("totalQty");
  const chip = totalLabel ? totalLabel.parentElement.querySelector(".total-chip-label") : null;
  if (chip) chip.textContent = text("total_qty");
  shape();

  addButton.addEventListener("click", function () { if (!locked) add(true); });

  root.AutoSerialItemReturns = {
    // The screen hands over its own count, which ends in `totals`.
    start: function (count) { recount = typeof count === "function" ? count : recount; },
    totals: totals, lines: lines, same: same, only: only, render: render, pdfTable: pdfTable, text: text,
    withLines: function (body) { return withLines(body, lines().items, partyName()); },
  };

  // A new customer (or vendor), typed, picked from the list or set by the return type, brings its own choices.
  const party = document.getElementById("search_name");
  if (party) {
    party.addEventListener("change", function () { load(); });
    party.addEventListener("blur", function () { setTimeout(load, 200); });
  }
  document.querySelectorAll("input[name='return_type']").forEach(function (radio) {
    radio.addEventListener("change", function () { setTimeout(load, 0); });
  });
})(typeof window !== "undefined" ? window : this);
