/* Item lines of a company with automatic serials: item, quantity and price, and on a
   sale an optional serial box for each piece. Loaded only for such a company, by {% auto_serials_lines %}
   on the purchase, opening stock and sale screens. Their scripts call in where they would
   add, count or send serials. The database makes a serial number for every piece and picks
   the pieces a sale takes; no screen shows one. */
(function (root) {
  "use strict";

  const MAX_QTY = 10000;
  const NOTE_LENGTH = 200;
  // Characters of a line's typed serials on one line of the sale PDF.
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
  // A typed serial as the sale compares it with the others: trimmed, in any case.
  function serialKey(value) {
    return String(value == null ? "" : value).trim().toUpperCase();
  }
  // One row as typed: the line it sends, nothing for an empty row, or the problem to show.
  // A bill or a sale needs a price above zero; an opening stock load takes a cost of zero or more.
  // A sale line may carry a serial for each of its pieces, one box each, sent in box order with
  // the empty boxes at the end left out, and only when one is typed.
  function readLine(typed, opening, labels) {
    const name = String(typed.name || "").trim();
    const qtyRaw = String(typed.qty == null ? "" : typed.qty).trim();
    const priceRaw = String(typed.price == null ? "" : typed.price).trim();
    const typedNotes = (Array.isArray(typed.notes) ? typed.notes : []).map(function (note) {
      return String(note == null ? "" : note).trim();
    });
    if (!name && !qtyRaw && !priceRaw && !typedNotes.some(Boolean)) return null;
    if (!name) return { problem: fill(labels.choose_item) };
    const qty = wholeQuantity(qtyRaw);
    const price = priceRaw === "" ? NaN : Number(priceRaw);
    const priceOk = Number.isFinite(price) && (opening ? price >= 0 : price > 0);
    if (qty < 1 || qty > MAX_QTY || !priceOk) {
      return { problem: fill(opening ? labels.line_problem_opening : labels.line_problem, { item: name }) };
    }
    const notes = typedNotes.slice(0, qty);
    while (notes.length && !notes[notes.length - 1]) notes.pop();
    if (notes.some(function (note) { return note.length > NOTE_LENGTH; })) {
      return { problem: fill(labels.note_problem, { item: name }) };
    }
    const line = { item_name: name, qty: qty, unit_price: price };
    if (notes.length) line.notes = notes;
    return { line: line };
  }
  // The typed serials that appear more than once, as serialKey gives them.
  function twiceKeys(values) {
    const seen = new Set();
    const twice = new Set();
    values.forEach(function (value) {
      const key = serialKey(value);
      if (!key) return;
      if (seen.has(key)) twice.add(key);
      seen.add(key);
    });
    return twice;
  }
  // Every row: the lines to send, or the first problem. A serial may be typed only once on a sale.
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
    if (!problem) {
      const seen = new Set();
      items.some(function (line) {
        return (line.notes || []).some(function (note) {
          const key = serialKey(note);
          if (key && seen.has(key)) { problem = fill(labels.serial_twice, { serial: note }); return true; }
          if (key) seen.add(key);
          return false;
        });
      });
    }
    return { items: items, problem: problem };
  }
  // Serials pasted in one go, one to a line (or cell): each of them, or null for a single one.
  function pastedSerials(text) {
    const pieces = String(text == null ? "" : text).split(/\r\n|\r|\n|\t/).map(function (piece) {
      return piece.trim();
    }).filter(Boolean);
    return pieces.length > 1 ? pieces : null;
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
      // A name still being typed, or one no item has, says nothing until a quantity is typed.
      if (!free && !mine && !wanted[name] && !(name in stock)) return null;
      if (wanted[name] > free + mine) return { key: "over_stock", count: free + mine, short: true };
      return { key: mine ? "more_in_stock" : "in_stock", count: free, short: !free && !mine };
    });
  }
  // The items offered under a sale line whose name holds what was typed, at most 20: those in stock
  // or held by the reopened invoice first, then those with none, each with the label that says so.
  // `list` is every item with its pieces in stock, `held` what the invoice holds as {items, names}.
  function stockOffers(list, typed, held) {
    const items = (held && held.items) || {};
    const part = String(typed == null ? "" : typed).trim().toUpperCase();
    const seen = {};
    const offers = list.map(function (entry) {
      const key = String(entry.item_name).toUpperCase();
      const count = Number(entry.in_stock) || 0;
      seen[key] = true;
      return { item_name: entry.item_name, key: items[key] ? "more_in_stock" : "in_stock", count: count,
               none: !count && !items[key] };
    });
    Object.keys(items).forEach(function (key) {
      if (!seen[key]) offers.push({ item_name: held.names[key], key: "more_in_stock", count: 0, none: false });
    });
    return offers.filter(function (offer) {
      return !part || String(offer.item_name).toUpperCase().includes(part);
    }).sort(function (a, b) {
      return a.none - b.none || String(a.item_name).localeCompare(String(b.item_name));
    }).slice(0, 20);
  }
  // A line's typed serials, joined, as lines of the sale PDF, broken between words where it can be.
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
                stockHints: stockHints, stockOffers: stockOffers, noteLines: noteLines, serialKey: serialKey, twiceKeys: twiceKeys,
                pastedSerials: pastedSerials, MAX_QTY: MAX_QTY, NOTE_LINE: NOTE_LINE };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const node = document.getElementById("auto-serials-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const opening = data.screen === "opening";
  const sale = data.screen === "sale";
  const labels = data.labels || {};
  // A sale's items: name as stored and the pieces in stock, 0 for none, as the page was opened.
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

  // What was typed in each serial box of a sale row, kept when its quantity goes down and back up.
  const typedNotes = new WeakMap();
  function notesOf(rowEl) {
    if (!typedNotes.has(rowEl)) typedNotes.set(rowEl, []);
    return typedNotes.get(rowEl);
  }
  // The serials typed in a sale row's boxes, in box order.
  function shownNotes(rowEl) {
    return Array.from(rowEl.querySelectorAll(".auto-serial-note")).map(function (box) { return box.value; });
  }

  // One serial box: its piece number and the box. Enter goes to the next box, as a scanner sends
  // it; serials pasted one to a line fill this box and the ones after it.
  function noteBox(rowEl, index) {
    const box = document.createElement("div");
    box.className = "auto-serial-box";
    const number = document.createElement("span");
    number.className = "auto-serial-piece";
    number.setAttribute("aria-hidden", "true");
    number.textContent = String(index + 1);
    const input = document.createElement("input");
    input.type = "text";
    input.className = "auto-serial-note";
    input.maxLength = NOTE_LENGTH;
    input.autocomplete = "off";
    input.placeholder = text("note");
    input.setAttribute("aria-label", text("note") + " " + (index + 1));
    input.value = notesOf(rowEl)[index] || "";
    input.addEventListener("input", function () {
      notesOf(rowEl)[index] = input.value;
      refreshTwice();
    });
    input.addEventListener("keydown", function (e) {
      if (e.key !== "Enter") return;
      e.preventDefault();
      const next = box.nextElementSibling && box.nextElementSibling.querySelector(".auto-serial-note");
      if (next) next.focus();
    });
    input.addEventListener("paste", function (e) {
      const pieces = pastedSerials(e.clipboardData ? e.clipboardData.getData("text") : "");
      if (!pieces) return;
      e.preventDefault();
      const boxes = Array.from(rowEl.querySelectorAll(".auto-serial-note")).slice(index);
      boxes.forEach(function (el, i) {
        if (i >= pieces.length) return;
        el.value = pieces[i].slice(0, NOTE_LENGTH);
        notesOf(rowEl)[index + i] = el.value;
      });
      boxes[Math.min(pieces.length, boxes.length) - 1].focus();
      refreshTwice();
      if (pieces.length > boxes.length && typeof Alerts !== "undefined") {
        Alerts.warning(text("paste_left_out", { count: boxes.length }));
      }
    });
    box.appendChild(number);
    box.appendChild(input);
    return box;
  }

  // A box for each piece of the row's quantity (one before a quantity is typed), numbered when
  // there is more than one.
  function drawNotes(rowEl) {
    const holder = rowEl.querySelector(".auto-serial-notes");
    if (!holder) return;
    const wanted = Math.min(Math.max(quantity(rowEl), 1), MAX_QTY);
    while (holder.children.length > wanted) holder.lastElementChild.remove();
    for (let i = holder.children.length; i < wanted; i++) holder.appendChild(noteBox(rowEl, i));
    holder.classList.toggle("auto-serial-numbered", wanted > 1);
  }

  // Marks every serial typed more than once on the sale.
  function refreshTwice() {
    const boxes = Array.from(document.querySelectorAll("#items .auto-serial-note"));
    const twice = twiceKeys(boxes.map(function (box) { return box.value; }));
    boxes.forEach(function (box) { box.classList.toggle("auto-serial-twice", twice.has(serialKey(box.value))); });
  }

  // A sale row: the item is chosen from a list that says how many are in stock, and a serial may be
  // typed for each piece.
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

    const holder = document.createElement("div");
    holder.className = "auto-serial-notes";
    rowEl.insertBefore(holder, actions);
    typedNotes.set(rowEl, line && Array.isArray(line.notes) ? line.notes.slice() : []);
    drawNotes(rowEl);
    rowEl.querySelector(".qty-box").addEventListener("input", function () {
      drawNotes(rowEl);
      refreshTwice();
    });
    const remove = actions.querySelector(".remove-item");
    if (remove) remove.addEventListener("click", function () { setTimeout(refreshTwice, 0); });

    if (line && line.item_name) {
      const invoice = currentInvoice();
      if (held.invoice !== invoice) held = { invoice: invoice, items: {}, names: {} };
      const key = String(line.item_name).trim().toUpperCase();
      held.items[key] = (held.items[key] || 0) + wholeQuantity(line.qty);
      held.names[key] = String(line.item_name).trim();
    }
    refreshStock();
  }

  // Suggestions under an item box: the items whose name holds what was typed, each with its stock.
  function suggest(input, box) {
    let index = -1;
    function close() { box.style.display = "none"; box.textContent = ""; index = -1; }
    function choose(name) { input.value = name; close(); refreshStock(); }
    function open() {
      const found = stockOffers(stockList, input.value, heldNow());
      box.textContent = "";
      index = -1;
      if (!found.length) { close(); return; }
      found.forEach(function (entry) {
        const option = document.createElement("div");
        option.className = "suggestion-item auto-serial-option" + (entry.none ? " auto-serial-option-empty" : "");
        const name = document.createElement("span");
        name.textContent = entry.item_name;
        const count = document.createElement("span");
        count.className = "auto-serial-option-stock";
        count.textContent = text(entry.key, { count: entry.count });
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
               notes: shownNotes(rowEl) };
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

  // The lines to send, item, quantity and price, with a sale's typed serials; or the first problem to show.
  function lines() {
    return collect(typedRows(), opening, labels);
  }

  // A sale row's typed serials as lines of the PDF; none when the row has none.
  function notes(rowEl) {
    const typed = shownNotes(rowEl).map(function (note) { return note.trim(); }).filter(Boolean);
    return noteLines(typed.join(", "), NOTE_LINE);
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
