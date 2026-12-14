/* Item lines of a company with automatic serials: item, quantity and price.
   Loaded only for such a company, by {% auto_serials_lines %} on the purchase and
   opening stock screens. Their scripts call in where they would add, count or send
   serials. The database makes a serial number for every piece; no screen shows one. */
(function (root) {
  "use strict";

  const MAX_QTY = 10000;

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
  // A bill needs a price above zero; an opening stock load takes a cost of zero or more.
  function readLine(typed, opening, labels) {
    const name = String(typed.name || "").trim();
    const qtyRaw = String(typed.qty == null ? "" : typed.qty).trim();
    const priceRaw = String(typed.price == null ? "" : typed.price).trim();
    if (!name && !qtyRaw && !priceRaw) return null;
    if (!name) return { problem: fill(labels.choose_item) };
    const qty = wholeQuantity(qtyRaw);
    const price = priceRaw === "" ? NaN : Number(priceRaw);
    const priceOk = Number.isFinite(price) && (opening ? price >= 0 : price > 0);
    if (qty < 1 || qty > MAX_QTY || !priceOk) {
      return { problem: fill(opening ? labels.line_problem_opening : labels.line_problem, { item: name }) };
    }
    return { line: { item_name: name, qty: qty, unit_price: price } };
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

  const api = { fill: fill, wholeQuantity: wholeQuantity, readLine: readLine, collect: collect, MAX_QTY: MAX_QTY };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const node = document.getElementById("auto-serials-data");
  if (!node) return;
  const data = JSON.parse(node.textContent);
  const opening = data.screen === "opening";
  const labels = data.labels || {};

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
    qty.addEventListener("input", function () { if (typeof onChange === "function") onChange(); });
    // Enter stays in the line instead of sending the form.
    qty.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });
  }

  // How many pieces a row holds: its typed quantity.
  function quantity(rowEl) {
    const box = rowEl.querySelector(".qty-box");
    return wholeQuantity(box ? box.value : "");
  }

  // The lines to send, item, quantity and price; or the first problem to show.
  function lines() {
    const rows = Array.from(document.querySelectorAll("#items .item-row")).map(function (rowEl) {
      const value = function (selector) { const el = rowEl.querySelector(selector); return el ? el.value : ""; };
      return { name: value(".item_name"), qty: value(".qty-box"), price: value(".unit_price") };
    });
    return collect(rows, opening, labels);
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
    const hint = document.querySelector(".bulk-hint");
    if (hint) {
      const icon = hint.querySelector("i");
      hint.textContent = " " + text("hint");
      if (icon) hint.prepend(icon);
    }
    const headers = document.querySelector(".items-col-headers");
    if (headers) {
      headers.classList.add("auto-serial-headers");
      headers.style.gridTemplateColumns = "";
      const spans = headers.querySelectorAll(".col-header");
      if (opening && spans.length === 5) spans[3].remove();
      if (!opening) headers.appendChild(document.createElement("span"));
    }
    if (opening) {
      const intro = document.querySelector(".os-titlebar p");
      if (intro) intro.textContent = text("intro");
    }
  }

  root.AutoSerials = { row: row, quantity: quantity, lines: lines, stockLine: stockLine, text: text };
  shapePage();
})(typeof window !== "undefined" ? window : this);
