/* Lines of items kept by quantity, for a company that keeps some items by quantity and the rest by
   serial number. Loaded only for such a company, by {% auto_serial_items_lines %} on the purchase,
   opening stock and sale screens. A line of an item kept by serial number is untouched: its serials
   are typed and counted as always. A line of an item kept by quantity has no serial controls: its
   quantity is typed, and the database makes a serial number for every piece, which no screen shows.
   The screens' own scripts call in where they count, send or draw a line. */
(function (root) {
  "use strict";

  const MAX_QTY = 10000;

  function fill(text, values) {
    return String(text || "").replace(/%\((\w+)\)s/g, function (match, name) {
      return values && Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match;
    });
  }
  // An item's name as the lists compare it: trimmed, in capitals.
  function nameKey(name) {
    return String(name == null ? "" : name).trim().toUpperCase();
  }
  // Whether a typed serial has the look kept for the numbers the system makes: AS- and ten digits.
  function reserved(serial) {
    return /^AS-\d{10}$/i.test(String(serial == null ? "" : serial).trim());
  }
  // A typed quantity: a whole number, or 0 for anything else.
  function wholeQuantity(raw) {
    const text = String(raw == null ? "" : raw).trim();
    return /^\d+$/.test(text) ? Number(text) : 0;
  }
  // One line by quantity as typed: nothing for an empty line, the line to send, or what is wrong with
  // it and in which box ("qty" or "price"). A bill or a sale needs a price above zero; an opening
  // stock load takes a cost of zero or more.
  function readLine(typed, opening, labels) {
    const name = String(typed.name || "").trim();
    const qtyRaw = String(typed.qty == null ? "" : typed.qty).trim();
    const priceRaw = String(typed.price == null ? "" : typed.price).trim();
    if (!qtyRaw && !priceRaw) return null;
    const qty = wholeQuantity(qtyRaw);
    if (qty < 1 || qty > MAX_QTY) return { problem: fill(labels.quantity_problem, { item: name }), box: "qty" };
    const price = priceRaw === "" ? NaN : Number(priceRaw);
    if (!Number.isFinite(price) || (opening ? price < 0 : price <= 0)) {
      return { problem: fill(opening ? labels.cost_problem : labels.price_problem, { item: name }), box: "price" };
    }
    return { line: { item_name: name, qty: qty, unit_price: price, serials: [] } };
  }
  // What each sale line by quantity says about stock. `rows` are {name, qty}; `stock` maps an item's
  // name in capitals to its pieces in stock, `held` to the pieces the reopened invoice already holds,
  // which it may keep on top of what is in stock. Gives, per row, the words to show, their count and
  // whether the rows ask for more than there is.
  function stockHints(rows, stock, held) {
    const wanted = {};
    held = held || {};
    rows.forEach(function (row) {
      const key = nameKey(row.name);
      if (key) wanted[key] = (wanted[key] || 0) + wholeQuantity(row.qty);
    });
    return rows.map(function (row) {
      const key = nameKey(row.name);
      if (!key || !Object.prototype.hasOwnProperty.call(stock, key)) return null;
      const free = stock[key] || 0;
      const mine = held[key] || 0;
      if (wanted[key] > free + mine) return { key: "over_stock", count: free + mine, short: true };
      return { key: mine ? "more_in_stock" : "in_stock", count: free, short: !free && !mine };
    });
  }
  // The items offered under a sale line by quantity whose name holds what was typed, at most 20:
  // those in stock or held by the reopened invoice first, then those with none.
  function stockOffers(list, typed, held) {
    const part = nameKey(typed);
    held = held || {};
    return list.map(function (entry) {
      const key = nameKey(entry.item_name);
      const count = Number(entry.in_stock) || 0;
      return { item_name: entry.item_name, key: held[key] ? "more_in_stock" : "in_stock", count: count,
               none: !count && !held[key] };
    }).filter(function (offer) {
      return !part || nameKey(offer.item_name).includes(part);
    }).sort(function (a, b) {
      return a.none - b.none || String(a.item_name).localeCompare(String(b.item_name));
    }).slice(0, 20);
  }

  const api = { fill: fill, nameKey: nameKey, wholeQuantity: wholeQuantity, readLine: readLine, reserved: reserved,
                stockHints: stockHints, stockOffers: stockOffers, MAX_QTY: MAX_QTY };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const node = document.getElementById("auto-serial-items-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const screen = data.screen;
  const opening = screen === "opening";
  const sale = screen === "sale";
  const labels = data.labels || {};
  // The company's items kept by quantity as the page was opened: name as stored, and pieces in stock.
  const list = Array.isArray(data.items) ? data.items : [];
  const stock = {};
  const names = {};
  list.forEach(function (entry) {
    stock[nameKey(entry.item_name)] = Number(entry.in_stock) || 0;
    names[nameKey(entry.item_name)] = entry.item_name;
  });

  function text(key, values) {
    return fill(labels[key], values);
  }
  // Whether an item with this name is kept by quantity.
  function isQuantity(name) {
    return Object.prototype.hasOwnProperty.call(stock, nameKey(name));
  }
  function nameOf(rowEl) {
    const input = rowEl.querySelector(".item_name");
    return input ? input.value : "";
  }
  function quantity(rowEl) {
    const box = rowEl.querySelector(".qty-box");
    return wholeQuantity(box ? box.value : "");
  }
  const changed = new WeakMap();
  function tell(rowEl) {
    const onChange = changed.get(rowEl);
    if (typeof onChange === "function") onChange();
  }

  // ── A bill's or a load's line: shaped by the item chosen on it ─────────────
  // By quantity: the quantity is typed and the serial controls step aside. By serial number: the
  // line is as it always was, and its quantity counts its serials again.
  function shape(rowEl, line) {
    const now = isQuantity(nameOf(rowEl));
    const was = rowEl.classList.contains("auto-serial-items-row");
    const qty = rowEl.querySelector(".qty-box");
    if (!qty || (now === was && !line)) return now;
    rowEl.classList.toggle("auto-serial-items-row", now);
    // The few words that stand where the serials would be: in the line's heading where it has one.
    const hint = rowEl.querySelector(".serials-head") || rowEl.querySelector(".serials");
    if (now) {
      qty.readOnly = false;
      qty.min = "1";
      qty.max = String(MAX_QTY);
      qty.step = "1";
      qty.inputMode = "numeric";
      qty.placeholder = "0";
      qty.setAttribute("aria-label", text("quantity"));
      qty.value = line && line.qty ? String(line.qty) : "";
      // Serials typed before the item was chosen do not belong to this line.
      rowEl.querySelectorAll(".serials .sn").forEach(function (sn) { sn.value = ""; });
      if (hint) hint.setAttribute("data-auto-serial-items-hint", text("hint"));
    } else {
      qty.readOnly = true;
      qty.removeAttribute("min");
      qty.removeAttribute("max");
      qty.removeAttribute("placeholder");
      qty.value = String(Array.from(rowEl.querySelectorAll(".serials .sn")).filter(function (sn) {
        return sn.value.trim();
      }).length);
      if (hint) hint.removeAttribute("data-auto-serial-items-hint");
    }
    tell(rowEl);
    return now;
  }

  // Called for every line the screen builds, new or reopened (`line` is the saved line).
  function row(rowEl, line, onChange) {
    if (sale) { saleRow(rowEl, line, onChange); return; }
    changed.set(rowEl, onChange);
    const item = rowEl.querySelector(".item_name");
    const qty = rowEl.querySelector(".qty-box");
    if (!item || !qty) return;
    const again = function () { shape(rowEl, null); };
    ["input", "change", "blur"].forEach(function (name) { item.addEventListener(name, again); });
    // An item picked from the suggestions is written into the box without an event.
    rowEl.addEventListener("mousedown", function () { setTimeout(again, 0); setTimeout(again, 250); });
    rowEl.addEventListener("keyup", function (e) { if (e.key === "Enter" || e.key === "Tab") setTimeout(again, 0); });
    qty.addEventListener("input", function () { if (counted(rowEl)) tell(rowEl); });
    qty.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && counted(rowEl)) e.preventDefault();
    });
    shape(rowEl, line && line.by_quantity ? line : null);
  }

  // Whether the line is one by quantity, by the item it names now.
  function counted(rowEl) {
    if (sale) return rowEl.classList.contains("auto-serial-items-row");
    return shape(rowEl, null);
  }

  // The line to send: null for an empty line, {line}, or {problem: {field, text}}.
  function line(rowEl) {
    const price = rowEl.querySelector(".unit_price");
    const qty = rowEl.querySelector(".qty-box");
    const item = rowEl.querySelector(".item_name");
    const name = names[nameKey(nameOf(rowEl))] || nameOf(rowEl).trim();
    if (sale && !name) {
      if (!qty.value.trim() && !price.value.trim()) return null;
      return { problem: { field: item, text: text("choose_item") } };
    }
    const read = readLine({ name: name, qty: qty ? qty.value : "", price: price ? price.value : "" }, opening, labels);
    if (!read || read.line) return read;
    return { problem: { field: read.box === "qty" ? qty : price, text: read.problem } };
  }

  // The shipping per piece saved on a reopened bill's line by quantity. The bill's lines come back in
  // the order they are drawn, each line by quantity with its rate; "" when the line is not that one.
  function savedRate(saved, rowEl, index) {
    const rates = saved && Array.isArray(saved.line_rates) ? saved.line_rates : [];
    const mine = rates[index];
    return mine && nameKey(mine.item_name) === nameKey(nameOf(rowEl)) ? String(mine.rate || "") : "";
  }

  // A saved opening stock line by quantity: how many of its pieces are still in stock.
  function stockLine(item) {
    const qty = Number(item.qty) || 0;
    const inStock = Number(item.in_stock) || 0;
    const span = document.createElement("span");
    span.className = "auto-serial-items-stock";
    span.textContent = text("stock", { in_stock: inStock, sold: Math.max(qty - inStock, 0) });
    return span.outerHTML;
  }

  // ── A sale's line by quantity ─────────────────────────────────────────────
  // What the reopened sale holds, by item, and which sale that is: a new sale holds nothing.
  let held = { invoice: "", items: {} };
  function currentInvoice() {
    const el = document.getElementById("current_sale_id");
    return el ? String(el.value || "") : "";
  }
  function heldNow() {
    return held.invoice && held.invoice === currentInvoice() ? held.items : {};
  }
  function saleRows() {
    return Array.from(document.querySelectorAll("#items .item-row.auto-serial-items-row"));
  }
  // The stock left under each line by quantity, marked when the lines ask for more than there is.
  function refreshStock() {
    const rows = saleRows();
    const typed = rows.map(function (rowEl) { return { name: nameOf(rowEl), qty: rowEl.querySelector(".qty-box").value }; });
    stockHints(typed, stock, heldNow()).forEach(function (hint, i) {
      const el = rows[i].querySelector(".auto-serial-items-stock");
      if (!el) return;
      el.textContent = hint ? text(hint.key, { count: hint.count }) : "";
      el.classList.toggle("auto-serial-items-short", Boolean(hint && hint.short));
    });
  }
  // Suggestions under the item box: the items kept by quantity whose name holds what was typed.
  function suggest(input, box) {
    let index = -1;
    function close() { box.style.display = "none"; box.textContent = ""; index = -1; }
    function choose(name) { input.value = name; close(); refreshStock(); }
    function open() {
      const found = stockOffers(list, input.value, heldNow());
      box.textContent = "";
      index = -1;
      if (!found.length) { close(); return; }
      found.forEach(function (entry) {
        const option = document.createElement("div");
        option.className = "suggestion-item auto-serial-items-option" + (entry.none ? " auto-serial-items-option-empty" : "");
        const name = document.createElement("span");
        name.textContent = entry.item_name;
        const count = document.createElement("span");
        count.className = "auto-serial-items-option-stock";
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
  // A sale's line by quantity is built here, in the place of the line the screen made: the item is
  // chosen from the items kept by quantity, with the stock left under it, then price and quantity.
  // A reopened line of an item kept by serial number is left as the screen drew it.
  function saleRow(rowEl, saved, onChange) {
    if (saved && !saved.by_quantity) return;
    changed.set(rowEl, onChange);
    rowEl.classList.add("auto-serial-items-row");
    const remove = rowEl.querySelector(".remove-item");
    rowEl.querySelectorAll(".serials, .row-actions").forEach(function (el) { el.remove(); });
    Array.from(rowEl.children).forEach(function (el) {
      // The empty column that sat between the quantity and the serials.
      if (el.tagName === "DIV" && !el.className && !el.children.length && !el.textContent.trim()) el.remove();
    });
    const field = rowEl.querySelector(".item_name_field");
    const display = field.querySelector(".item-name-display");
    if (display) display.remove();
    const item = field.querySelector("input.item_name");
    item.removeAttribute("style");
    item.classList.add("auto-serial-items-item");
    item.placeholder = text("search_item");
    item.setAttribute("aria-label", text("item_header"));
    item.autocomplete = "off";
    item.value = saved ? saved.item_name || "" : "";
    const box = document.createElement("div");
    box.className = "items_suggestions";
    const hint = document.createElement("div");
    hint.className = "auto-serial-items-stock";
    hint.setAttribute("aria-live", "polite");
    field.appendChild(box);
    field.appendChild(hint);
    suggest(item, box);

    const qty = rowEl.querySelector(".qty-box");
    qty.readOnly = false;
    qty.min = "1";
    qty.max = String(MAX_QTY);
    qty.step = "1";
    qty.inputMode = "numeric";
    qty.placeholder = "0";
    qty.setAttribute("aria-label", text("quantity"));
    qty.value = saved && saved.qty ? String(saved.qty) : "";
    qty.addEventListener("input", function () { tell(rowEl); refreshStock(); });
    qty.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });

    const note = document.createElement("div");
    note.className = "auto-serial-items-note";
    note.textContent = text("hint");
    rowEl.appendChild(note);
    const actions = document.createElement("div");
    actions.className = "row-actions auto-serial-items-actions";
    if (remove) {
      actions.appendChild(remove);
      remove.addEventListener("click", function () { setTimeout(refreshStock, 0); });
    }
    rowEl.appendChild(actions);

    if (saved && saved.item_name) {
      const invoice = currentInvoice();
      if (held.invoice !== invoice) held = { invoice: invoice, items: {} };
      const key = nameKey(saved.item_name);
      held.items[key] = (held.items[key] || 0) + wholeQuantity(saved.qty);
    }
    refreshStock();
  }

  // The sale screen's own "add a line", then shaped as a line by quantity.
  let addSaleLine = null;
  function addLine() {
    if (typeof addSaleLine !== "function") return;
    const before = new Set(document.querySelectorAll("#items .item-row"));
    addSaleLine();
    const added = Array.from(document.querySelectorAll("#items .item-row")).find(function (el) { return !before.has(el); });
    if (!added) return;
    saleRow(added, null, typeof root.calculateTotal === "function" ? root.calculateTotal : null);
    const item = added.querySelector(".auto-serial-items-item");
    if (item) item.focus();
  }
  // The button that adds a line by quantity, beside the screen's own "Add Item".
  function saleButton(addItem, addRow) {
    if (!addItem || document.getElementById("autoSerialItemsAdd")) return;
    addSaleLine = addRow;
    const button = document.createElement("button");
    button.type = "button";
    button.id = "autoSerialItemsAdd";
    button.className = addItem.className;
    button.textContent = text("add_line");
    button.addEventListener("click", addLine);
    addItem.after(button);
  }

  root.AutoSerialItems = { row: row, counted: counted, quantity: quantity, line: line, stockLine: stockLine,
                           savedRate: savedRate, reserved: reserved,
                           isQuantity: isQuantity, saleButton: saleButton, refreshStock: refreshStock, text: text };
})(typeof window !== "undefined" ? window : this);
