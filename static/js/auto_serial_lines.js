/* Item lines of a company with automatic serials: item, quantity and price, and on a
   sale an optional serial note. Loaded only for such a company, by {% auto_serials_lines %}
   on the purchase, opening stock and sale screens. Their scripts call in where they would
   add, count or send serials. The database makes a serial number for every piece and picks
   the pieces a sale takes; no screen shows one. */
(function (root) {
  "use strict";

  const MAX_QTY = 10000;
  const NOTE_LENGTH = 200;
  // Characters of a serial note on one line of the sale PDF.
  const NOTE_LINE = 90;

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
  // One row as typed: the line it sends, nothing for an empty row, or the problem to show.
  // A bill or a sale needs a price above zero; an opening stock load takes a cost of zero or more.
  // A sale line may carry a serial note, sent only when one is typed.
  function readLine(typed, opening, labels) {
    const name = String(typed.name || "").trim();
    const qtyRaw = String(typed.qty == null ? "" : typed.qty).trim();
    const priceRaw = String(typed.price == null ? "" : typed.price).trim();
    const note = String(typed.note == null ? "" : typed.note).trim();
    if (!name && !qtyRaw && !priceRaw && !note) return null;
    if (!name) return { problem: fill(labels.choose_item) };
    const qty = wholeQuantity(qtyRaw);
    const price = priceRaw === "" ? NaN : Number(priceRaw);
    const priceOk = Number.isFinite(price) && (opening ? price >= 0 : price > 0);
    if (qty < 1 || qty > MAX_QTY || !priceOk) {
      return { problem: fill(opening ? labels.line_problem_opening : labels.line_problem, { item: name }) };
    }
    if (note.length > NOTE_LENGTH) return { problem: fill(labels.note_problem, { item: name }) };
    const line = { item_name: name, qty: qty, unit_price: price };
    if (note) line.note = note;
    return { line: line };
  }
  // Every row: the lines to send, or the first problem.
  function collect(rows, opening, labels) {
    const items = [];
    let problem = null;
    rows.forEach(function (typed) {
      const read = readLine(typed, opening, labels);
      if (!read) return;
      if (read.problem) problem = problem || read.problem;
      else items.push(read.line);
    });
    if (!problem && !items.length) problem = fill(opening ? labels.no_items_opening : labels.no_items);
    return { items: items, problem: problem };
  }
  // What each sale row says about stock. `rows` are {name, qty}. `stock` maps an item's name in
  // capitals to the pieces in stock, and `held` to the pieces a reopened invoice already holds: it
  // may keep them on top of what is in stock, even on a line typed again after its own was removed.
  // Gives, per row, nothing for a row without an item, or the label to show, its count and whether
  // the rows ask for too many.
  function stockHints(rows, stock, held) {
    const wanted = {};
    held = held || {};
    rows.forEach(function (row) {
      const name = String(row.name || "").trim().toUpperCase();
      if (name) wanted[name] = (wanted[name] || 0) + wholeQuantity(row.qty);
    });
    return rows.map(function (row) {
      const name = String(row.name || "").trim().toUpperCase();
      if (!name) return null;
      const free = stock[name] || 0;
      const mine = held[name] || 0;
      // A name still being typed, or an item with nothing in stock, says nothing until a quantity is typed.
      if (!free && !mine && !wanted[name]) return null;
      if (wanted[name] > free + mine) return { key: "over_stock", count: free + mine, short: true };
      return { key: mine ? "more_in_stock" : "in_stock", count: free, short: false };
    });
  }
  // A serial note as lines of the sale PDF, broken between words where it can be.
  function noteLines(note, width) {
    const words = String(note == null ? "" : note).trim().split(/\s+/).filter(Boolean);
    const out = [];
    let current = "";
    words.forEach(function (word) {
      while (word.length > width) {
        if (current) { out.push(current); current = ""; }
        out.push(word.slice(0, width));
        word = word.slice(width);
      }
      if (!word) return;
      if (current && (current + " " + word).length > width) { out.push(current); current = word; }
      else current = current ? current + " " + word : word;
    });
    if (current) out.push(current);
    return out;
  }

  const api = { fill: fill, wholeQuantity: wholeQuantity, readLine: readLine, collect: collect,
                stockHints: stockHints, noteLines: noteLines, MAX_QTY: MAX_QTY, NOTE_LINE: NOTE_LINE };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const node = document.getElementById("auto-serials-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const opening = data.screen === "opening";
  const sale = data.screen === "sale";
  const labels = data.labels || {};
  // A sale's items in stock: name as stored and the pieces in stock, as the page was opened.
  const stockList = Array.isArray(data.stock) ? data.stock : [];
  const stock = {};
  stockList.forEach(function (entry) { stock[String(entry.item_name).toUpperCase()] = Number(entry.in_stock) || 0; });
  // What the reopened sale holds, by item, and which sale that is: a new sale holds nothing.
  let held = { invoice: "", items: {}, names: {} };
  function currentInvoice() {
    const el = document.getElementById("current_sale_id");
    return el ? String(el.value || "") : "";
  }
  function heldNow() {
    return held.invoice && held.invoice === currentInvoice() ? held : { items: {}, names: {} };
  }

  function text(key, values) {
    return fill(labels[key], values);
  }

  // A row as the company enters it: the quantity is typed and there are no serial controls.
  function row(rowEl, line, onChange) {
    rowEl.classList.add("auto-serial-row");
    const remove = rowEl.querySelector(".remove-item");
    if (remove) remove.remove();
    rowEl.querySelectorAll(".row-serials-block, .serials, .row-actions").forEach(function (el) { el.remove(); });
    const actions = document.createElement("div");
    actions.className = "auto-serial-actions";
    if (remove) actions.appendChild(remove);
    (rowEl.querySelector(".row-fields") || rowEl).appendChild(actions);

    const qty = rowEl.querySelector(".qty-box");
    qty.readOnly = false;
    qty.removeAttribute("readonly");
    qty.min = "1";
    qty.max = String(MAX_QTY);
    qty.step = "1";
    qty.inputMode = "numeric";
    qty.placeholder = "0";
    qty.setAttribute("aria-label", text("quantity"));
    qty.value = line && line.qty ? String(line.qty) : "";
    qty.addEventListener("input", function () {
      if (typeof onChange === "function") onChange();
      refreshStock();
    });
    // Enter stays in the line instead of sending the form.
    qty.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });
    if (sale) saleRow(rowEl, line, actions);
  }

  // A sale row: the item is chosen from the items in stock, and a serial note may be typed.
  function saleRow(rowEl, line, actions) {
    rowEl.classList.add("auto-serial-sale");
    Array.from(rowEl.children).forEach(function (el) {
      // The empty column that sat between the quantity and the serials.
      if (el.tagName === "DIV" && !el.className && !el.children.length && !el.textContent.trim()) el.remove();
    });
    const field = rowEl.querySelector(".item_name_field");
    const display = field.querySelector(".item-name-display");
    if (display) display.remove();
    const item = field.querySelector("input.item_name");
    item.removeAttribute("style");
    item.classList.add("auto-serial-item");
    item.placeholder = text("search_item");
    item.setAttribute("aria-label", text("item_header"));
    item.autocomplete = "off";
    if (line) item.value = line.item_name || "";
    const box = document.createElement("div");
    box.className = "items_suggestions";
    const hint = document.createElement("div");
    hint.className = "auto-serial-stock";
    hint.setAttribute("aria-live", "polite");
    field.appendChild(box);
    field.appendChild(hint);
    suggest(item, box);

    const note = document.createElement("input");
    note.type = "text";
    note.className = "auto-serial-note";
    note.maxLength = NOTE_LENGTH;
    note.placeholder = text("note");
    note.setAttribute("aria-label", text("note"));
    note.value = line && line.note ? line.note : "";
    note.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });
    rowEl.insertBefore(note, actions);

    if (line && line.item_name) {
      const invoice = currentInvoice();
      if (held.invoice !== invoice) held = { invoice: invoice, items: {}, names: {} };
      const key = String(line.item_name).trim().toUpperCase();
      held.items[key] = (held.items[key] || 0) + wholeQuantity(line.qty);
      held.names[key] = String(line.item_name).trim();
    }
    refreshStock();
  }

  // Suggestions under an item box: the items in stock whose name holds what was typed.
  function suggest(input, box) {
    let index = -1;
    function close() { box.style.display = "none"; box.textContent = ""; index = -1; }
    function choose(name) { input.value = name; close(); refreshStock(); }
    function open() {
      const typed = input.value.trim().toUpperCase();
      // Items in stock, and the items a reopened sale holds even when none are left in stock.
      const own = heldNow();
      const offered = stockList.slice();
      Object.keys(own.items).forEach(function (key) {
        if (!(key in stock)) offered.push({ item_name: own.names[key], in_stock: 0 });
      });
      offered.sort(function (a, b) { return String(a.item_name).localeCompare(String(b.item_name)); });
      const found = offered.filter(function (entry) {
        return !typed || String(entry.item_name).toUpperCase().includes(typed);
      }).slice(0, 20);
      box.textContent = "";
      index = -1;
      if (!found.length) { close(); return; }
      found.forEach(function (entry) {
        const option = document.createElement("div");
        option.className = "suggestion-item auto-serial-option";
        const name = document.createElement("span");
        name.textContent = entry.item_name;
        const count = document.createElement("span");
        count.className = "auto-serial-option-stock";
        const mine = own.items[String(entry.item_name).toUpperCase()];
        count.textContent = text(mine ? "more_in_stock" : "in_stock", { count: entry.in_stock });
        option.appendChild(name);
        option.appendChild(count);
        // Chosen before the box loses focus and closes the list.
        option.addEventListener("mousedown", function (e) { e.preventDefault(); choose(entry.item_name); });
        box.appendChild(option);
      });
      box.style.display = "block";
    }
    input.addEventListener("input", function () { open(); refreshStock(); });
    input.addEventListener("focus", open);
    input.addEventListener("blur", function () { setTimeout(close, 150); });
    input.addEventListener("keydown", function (e) {
      const options = box.querySelectorAll(".suggestion-item");
      if (e.key === "Escape") { close(); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!options.length) return;
        e.preventDefault();
        index = (index + (e.key === "ArrowDown" ? 1 : options.length - 1)) % options.length;
        options.forEach(function (option, i) { option.classList.toggle("highlight", i === index); });
        options[index].scrollIntoView({ block: "nearest" });
        return;
      }
      if (e.key === "Enter") {
        // Enter picks an item and never sends the form.
        e.preventDefault();
        if (index >= 0 && options[index]) choose(options[index].firstChild.textContent);
        else if (options.length === 1) choose(options[0].firstChild.textContent);
        else close();
      }
    });
  }

  // How many pieces a row holds: its typed quantity.
  function quantity(rowEl) {
    const box = rowEl.querySelector(".qty-box");
    return wholeQuantity(box ? box.value : "");
  }

  function typedRows() {
    return Array.from(document.querySelectorAll("#items .item-row")).map(function (rowEl) {
      const value = function (selector) { const el = rowEl.querySelector(selector); return el ? el.value : ""; };
      return { el: rowEl, name: value(".item_name"), qty: value(".qty-box"), price: value(".unit_price"),
               note: value(".auto-serial-note") };
    });
  }

  // The stock left under each sale row's item, marked when the rows ask for more than there is.
  function refreshStock() {
    if (!sale) return;
    const rows = typedRows();
    stockHints(rows, stock, heldNow().items).forEach(function (hint, i) {
      const el = rows[i].el.querySelector(".auto-serial-stock");
      if (!el) return;
      let shown = "";
      if (hint && hint.key === "over_stock") shown = text("over_stock", { count: hint.count });
      else if (hint && hint.key === "more_in_stock") shown = text("more_in_stock", { count: hint.count });
      else if (hint) shown = text("in_stock", { count: hint.count });
      el.textContent = shown;
      el.classList.toggle("auto-serial-short", Boolean(hint && hint.short));
    });
  }

  // The lines to send, item, quantity and price, with a sale's notes; or the first problem to show.
  function lines() {
    return collect(typedRows(), opening, labels);
  }

  // A sale row's serial note as lines of the PDF; none when the row has no note.
  function notes(rowEl) {
    const note = rowEl.querySelector(".auto-serial-note");
    return noteLines(note ? note.value : "", NOTE_LINE);
  }

  // A saved opening stock line: how many of its pieces are still in stock.
  function stockLine(item) {
    const qty = Number(item.qty) || 0;
    const inStock = Number(item.in_stock) || 0;
    const span = document.createElement("span");
    span.className = "auto-serial-stock";
    span.textContent = text("stock", { in_stock: inStock, sold: Math.max(qty - inStock, 0) });
    return span.outerHTML;
  }

  // The column headers, the hint above the lines and, for opening stock, the page's introduction.
  function shapePage() {
    const hint = sale ? document.querySelector(".items-col-headers + p") : document.querySelector(".bulk-hint");
    if (hint) {
      const icon = hint.querySelector("i");
      hint.textContent = " " + (sale ? text("hint_sale") : text("hint"));
      if (icon) hint.prepend(icon);
    }
    const headers = document.querySelector(".items-col-headers");
    if (headers) {
      headers.classList.add("auto-serial-headers");
      headers.style.gridTemplateColumns = "";
      const spans = headers.querySelectorAll(".col-header");
      if (opening && spans.length === 5) spans[3].remove();
      if (sale && spans.length === 6) {
        headers.classList.add("auto-serial-sale-headers");
        spans[0].textContent = text("item_header");
        spans[3].remove();
        spans[4].textContent = text("note");
      }
      if (!opening && !sale) headers.appendChild(document.createElement("span"));
    }
    if (opening) {
      const intro = document.querySelector(".os-titlebar p");
      if (intro) intro.textContent = text("intro");
    }
    if (sale) {
      // Serials are not typed, so there is nothing to paste.
      document.querySelectorAll(".btn-bulk").forEach(function (button) { button.remove(); });
    }
  }

  root.AutoSerials = { row: row, quantity: quantity, lines: lines, notes: notes, stockLine: stockLine, text: text };
  shapePage();
})(typeof window !== "undefined" ? window : this);
