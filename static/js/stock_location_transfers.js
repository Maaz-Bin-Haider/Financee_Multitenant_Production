/* Stock transfers on the Stock Locations screen: the list, a new transfer whose
   serials are checked as they are entered, and one transfer with its receiving
   and corrections. Every rule is the server's; this draws what it returns and
   sends what the user chose. Nothing here posts or changes stock. */
(function (root) {
  "use strict";

  // The states of a transfer's pieces that each step acts on.
  const STEP_STATES = { receive: ["in_shipping"], cancel: ["in_shipping", "removed", "returned"], undo: ["received"] };

  function fill(text, values) {
    return String(text).replace(/%\((\w+)\)s/g, function (_, name) {
      return values[name] === undefined || values[name] === null ? "" : String(values[name]);
    });
  }
  // The same sentence as its words and its values in order, so a page can keep each value's own direction.
  function phrase(text, values) {
    const parts = [];
    String(text).split(/%\((\w+)\)s/).forEach(function (part, index) {
      if (index % 2) parts.push({ value: values[part] === undefined || values[part] === null ? "" : String(values[part]) });
      else if (part) parts.push({ text: part });
    });
    return parts;
  }
  // A scanner sends one serial per line; a pasted list may use commas or tabs.
  function parseSerials(text) {
    const seen = new Set(), serials = [];
    for (const part of String(text || "").split(/[\n\r,;\t]+/)) {
      const serial = part.trim();
      if (!serial || seen.has(serial.toUpperCase())) continue;
      seen.add(serial.toUpperCase());
      serials.push(serial);
    }
    return serials;
  }
  // Pieces under their item, items in the order they first appear.
  function grouped(lines) {
    const groups = [], byItem = new Map();
    for (const line of lines) {
      const name = line.item_name || "";
      if (!byItem.has(name)) {
        byItem.set(name, { item: name, lines: [] });
        groups.push(byItem.get(name));
      }
      byItem.get(name).lines.push(line);
    }
    return groups;
  }
  // Why an entered serial cannot be shipped from a location, in the order the server checks; null when it can.
  function problem(entry, fromId) {
    if (!entry.found) return "missing";
    if (entry.state !== "in_stock") return "not_in_stock";
    if (entry.in_shipping) return "already_shipping";
    if (entry.location_id !== fromId) return "elsewhere";
    return null;
  }
  // The entered serials split into those that can be shipped, with a count per item, and those that cannot.
  function checked(entries, fromId) {
    const ready = [], problems = [];
    for (const entry of entries) {
      const code = problem(entry, fromId);
      if (code) problems.push({ code: code, entry: entry });
      else ready.push(entry);
    }
    return {
      ready: ready,
      problems: problems,
      items: grouped(ready).map(function (group) { return { item: group.item, count: group.lines.length }; }),
    };
  }
  // What a transfer offers a user with these rights.
  function steps(transfer, rights) {
    return {
      receive: !!rights.receive && transfer.waiting > 0,
      undo: !!rights.receive && transfer.received > 0,
      cancel: !!rights.ship && transfer.waiting + transfer.dropped > 0,
      add: !!rights.ship && !!transfer.can_add,
      edit: !!rights.ship,
    };
  }
  // A transfer whose pieces are not all in one state: how many are in each. Empty when they all are.
  function mixed(entry) {
    const parts = [["in_shipping", entry.waiting], ["received", entry.received], ["cancelled", entry.cancelled],
                   ["dropped", entry.dropped]].filter(function (part) { return part[1] > 0; });
    return parts.length > 1 ? parts.map(function (part) { return { state: part[0], count: part[1] }; }) : [];
  }
  function tickable(line, offered) {
    return Object.keys(STEP_STATES).some(function (step) {
      return offered[step] && STEP_STATES[step].includes(line.state);
    });
  }
  // The serials of the ticked pieces that a step can act on.
  function picked(lines, ticked, step) {
    return lines.filter(function (line) { return ticked.has(line.serial) && STEP_STATES[step].includes(line.state); })
      .map(function (line) { return line.serial; });
  }
  // The slip lists what travels: every piece except those taken off the transfer.
  function slipItems(lines) {
    return grouped(lines.filter(function (line) { return line.state !== "cancelled"; })).map(function (group) {
      return { item: group.item, count: group.lines.length,
               serials: group.lines.map(function (line) { return line.serial; }) };
    });
  }
  // Sixteen random bytes as the text of a version 4 UUID.
  function newKey(bytes) {
    const values = Array.from(bytes);
    values[6] = (values[6] & 0x0f) | 0x40;
    values[8] = (values[8] & 0x3f) | 0x80;
    const hex = values.map(function (value) { return (value + 256).toString(16).slice(1); }).join("");
    return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
  }
  // A request sent again unchanged keeps its key, so the server does the work once; a changed one gets a new key.
  function keyed(pending, url, payload, make) {
    const signature = url + "\n" + JSON.stringify(payload);
    return pending && pending.signature === signature ? pending : { signature: signature, key: make() };
  }
  function localDay(now) {
    const two = function (value) { return String(value).padStart(2, "0"); };
    return now.getFullYear() + "-" + two(now.getMonth() + 1) + "-" + two(now.getDate());
  }
  // A label with its value. After right-to-left words the digits of a date would be shown in reverse order;
  // a left-to-right mark keeps the value as it is written. Left-to-right labels need none.
  function labelled(label, value) {
    return label + ": " + (/[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]/.test(label) ? "\u200e" : "") + value;
  }
  // The transfer slip on any jsPDF-like document: who ships what to where, and no price anywhere.
  function drawSlip(doc, transfer, labels, company) {
    const WIDTH = 210, LEFT = 14, RIGHT = 196, BOTTOM = 282;
    let y = 56, total = 0;
    doc.setFillColor(15, 40, 80);
    doc.rect(0, 0, WIDTH, 44, "F");
    doc.setTextColor(255, 255, 255);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(20);
    doc.text(labels.slip_title, LEFT, 18);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(11);
    if (company) doc.text(company, LEFT, 27);
    doc.setFontSize(9);
    doc.text(labelled(labels.transfer, transfer.transfer_no), RIGHT, 14, { align: "right" });
    doc.text(labelled(labels.ship_date, transfer.ship_date), RIGHT, 22, { align: "right" });

    doc.setTextColor(15, 40, 80);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(11);
    doc.text(labelled(labels.from, transfer.from), LEFT, y);
    doc.text(labelled(labels.to, transfer.to), 110, y);
    y += 8;
    if (transfer.note) {
      doc.setFont("helvetica", "normal");
      doc.setFontSize(9);
      doc.setTextColor(60, 60, 60);
      const note = doc.splitTextToSize(labelled(labels.note, transfer.note), RIGHT - LEFT);
      doc.text(note, LEFT, y);
      y += note.length * 4.5 + 3;
    }
    doc.setFillColor(15, 40, 80);
    doc.rect(LEFT - 2, y, WIDTH - (LEFT - 2) * 2, 8, "F");
    doc.setTextColor(255, 255, 255);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(8);
    doc.text("#", LEFT, y + 5.5);
    doc.text(labels.slip_item + " / " + labels.slip_serials, LEFT + 10, y + 5.5);
    doc.text(labels.slip_quantity, RIGHT, y + 5.5, { align: "right" });
    y += 14;

    slipItems(transfer.lines).forEach(function (item, index) {
      const longest = item.serials.reduce(function (most, serial) { return Math.max(most, serial.length); }, 0);
      const perLine = longest <= 30 ? 3 : longest <= 48 ? 2 : 1;
      const name = doc.splitTextToSize(item.item, 150);
      if (y + name.length * 4.5 + 6 > BOTTOM) { doc.addPage(); y = 20; }
      doc.setFont("helvetica", "bold");
      doc.setFontSize(9);
      doc.setTextColor(20, 20, 20);
      doc.text(String(index + 1), LEFT, y);
      doc.text(name, LEFT + 10, y);
      doc.text(String(item.count), RIGHT, y, { align: "right" });
      y += name.length * 4.5 + .5;
      doc.setFont("courier", "normal");
      doc.setFontSize(8);
      doc.setTextColor(70, 70, 70);
      for (let start = 0; start < item.serials.length; start += perLine) {
        if (y > BOTTOM) { doc.addPage(); y = 20; }
        item.serials.slice(start, start + perLine).forEach(function (serial, column) {
          doc.text(serial, LEFT + 10 + column * (172 / perLine), y);
        });
        y += 4.5;
      }
      y += 3;
      total += item.count;
    });

    if (y + 42 > BOTTOM) { doc.addPage(); y = 20; }
    doc.setDrawColor(15, 40, 80);
    doc.line(LEFT - 2, y, RIGHT + 2, y);
    y += 7;
    doc.setFont("helvetica", "bold");
    doc.setFontSize(10);
    doc.setTextColor(15, 40, 80);
    doc.text(fill(labels.slip_total, { count: total }), LEFT, y);
    y += 26;
    doc.setDrawColor(120, 120, 120);
    doc.line(LEFT, y, LEFT + 75, y);
    doc.line(RIGHT - 75, y, RIGHT, y);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(90, 90, 90);
    doc.text(labels.slip_sender, LEFT, y + 5);
    doc.text(labels.slip_receiver, RIGHT - 75, y + 5);
    return doc;
  }

  const api = { fill: fill, phrase: phrase, parseSerials: parseSerials, grouped: grouped, problem: problem, checked: checked,
                steps: steps, mixed: mixed, tickable: tickable, picked: picked, slipItems: slipItems, newKey: newKey,
                keyed: keyed, localDay: localDay, labelled: labelled, drawSlip: drawSlip };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const holder = document.getElementById("stock-locations-data");
  const card = document.querySelector("[data-stock-transfers]");
  if (!holder || !card) return;
  const config = JSON.parse(holder.textContent);
  const data = config.transfers;
  if (!data) return;
  const labels = data.labels;
  const rights = { ship: data.can_ship, receive: data.can_receive };
  const tabs = card.querySelector("[data-stock-transfer-tabs]");
  const rows = card.querySelector("[data-stock-transfer-rows]");
  const more = card.querySelector("[data-stock-transfer-more]");
  const detail = document.querySelector("[data-stock-transfer-detail]");
  const creator = document.querySelector("[data-stock-transfer-new]");
  const ticked = new Set();
  let locations = config.locations;
  let status = "in_shipping";
  let listed = [];
  let opened = null;
  let pending = null;
  let busy = false;
  let refill = function () {};

  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined && text !== null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  // Names, numbers and serials keep their own direction inside right-to-left text.
  function own(text) { return make("bdi", text); }
  function sentence(text, values) {
    return phrase(text, values).map(function (part) { return part.text === undefined ? own(part.value) : part.text; });
  }
  function button(text, className, onClick) {
    const element = make("button", text, "btn stock-locations-button stock-locations-button-small" +
                         (className ? " " + className : ""));
    element.type = "button";
    element.addEventListener("click", onClick);
    return element;
  }
  function tag(text, kind) {
    return make("span", text, "stock-locations-tag stock-locations-tag-" + kind);
  }
  function token() {
    const field = document.querySelector("input[name=csrfmiddlewaretoken]");
    return field ? field.value : "";
  }
  function randomKey() {
    const bytes = new Uint8Array(16);
    root.crypto.getRandomValues(bytes);
    return newKey(bytes);
  }
  function answer(response) {
    return response.json().then(function (result) {
      if (!result.ok) throw new Error(result.message || labels.failed);
      return result;
    });
  }
  function read(url) {
    return fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" } }).then(answer);
  }
  function post(url, body) {
    return fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": token() },
      body: JSON.stringify(body),
    });
  }
  // One change at a time. A request the server answered is finished, whatever it said; one that got no answer
  // keeps its key, so sending it again cannot do the work twice.
  function write(url, payload, withKey) {
    if (busy) return Promise.reject(null);
    busy = true;
    const body = Object.assign({}, payload);
    if (withKey) {
      pending = keyed(pending, url, payload, randomKey);
      body.request_key = pending.key;
    }
    let answered = false;
    return post(url, body).then(function (response) {
      answered = response.status < 500;
      return answer(response);
    }).finally(function () {
      if (answered) pending = null;
      busy = false;
    });
  }
  function failed(error) {
    if (error) root.Alerts.error(error.message || labels.failed);
  }
  function applied(result, message) {
    opened = result.transfer;
    ticked.clear();
    locations = result.locations;
    refill();
    document.dispatchEvent(new CustomEvent("stock-locations:changed",
                                           { detail: { locations: result.locations, by: "transfers" } }));
    drawDetail();
    load();
    root.Alerts.success(message);
  }

  // ── The list ─────────────────────────────────────────────────────────
  function drawTabs() {
    const choices = [["in_shipping", labels.in_shipping], ["received", labels.received],
                     ["cancelled", labels.cancelled], ["", labels.all]];
    tabs.replaceChildren.apply(tabs, choices.map(function (choice) {
      const element = button(choice[1], status === choice[0] ? "stock-locations-tab-on" : "", function () {
        status = choice[0];
        drawTabs();
        load();
      });
      element.setAttribute("aria-pressed", String(status === choice[0]));
      return element;
    }));
  }
  function drawList(list) {
    listed = list;
    more.hidden = list.length < data.limit;
    more.textContent = fill(labels.newest, { count: data.limit });
    if (!list.length) {
      const empty = make("td", labels.none, "stock-locations-empty");
      empty.colSpan = 7;
      const line = make("tr");
      line.append(empty);
      rows.replaceChildren(line);
      return;
    }
    rows.replaceChildren.apply(rows, list.map(function (entry) {
      const line = make("tr", null, opened && opened.id === entry.id ? "stock-locations-current" : "");
      const number = make("td"), from = make("td"), to = make("td"), state = make("td", null, "stock-locations-mix");
      const name = make("strong");
      name.append(own(entry.transfer_no));
      number.append(name);
      from.append(own(entry.from));
      to.append(own(entry.to));
      state.append(tag(labels[entry.status], entry.status));
      const parts = mixed(entry).map(function (part) { return labels[part.state] + ": " + part.count; });
      if (parts.length) state.append(make("small", parts.join(" · "), "stock-locations-muted"));
      const actions = make("td", null, "stock-locations-row-actions");
      actions.append(button(labels.open, "", function () { openTransfer(entry.id); }));
      line.append(number, make("td", entry.ship_date), from, to,
                  make("td", String(entry.pieces), "stock-locations-number"), state, actions);
      return line;
    }));
  }
  function load() {
    return read(data.list_url + (status ? "?status=" + encodeURIComponent(status) : "")).then(function (result) {
      drawList(result.transfers);
    }).catch(function (error) { root.Alerts.error(error.message || labels.load_failed); });
  }
  function openTransfer(id) {
    return read(data.detail_url.replace("/0/", "/" + id + "/")).then(function (result) {
      opened = result.transfer;
      ticked.clear();
      drawDetail();
      drawList(listed);
      detail.scrollIntoView({ block: "nearest" });
    }).catch(function (error) { root.Alerts.error(error.message || labels.load_failed); });
  }

  // ── One transfer ─────────────────────────────────────────────────────
  function send(step, payload, done) {
    write(data.step_url.replace("/0/step/", "/" + opened.id + "/" + step + "/"), payload, step !== "update")
      .then(function (result) { applied(result, done); }).catch(failed);
  }
  function field(text, control) {
    const label = make("label", text);
    label.append(control);
    return label;
  }
  function drawDetail() {
    if (!opened) {
      detail.hidden = true;
      detail.replaceChildren();
      return;
    }
    const transfer = opened, offered = steps(transfer, rights), updates = [];
    const sync = function () { updates.forEach(function (update) { update(); }); };
    const notReceived = transfer.waiting + transfer.dropped;

    const head = make("div", null, "stock-locations-card-head");
    const title = make("h2");
    title.append(labels.transfer + " ", own(transfer.transfer_no), " ", tag(labels[transfer.status], transfer.status));
    const headButtons = make("div", null, "stock-locations-head-buttons");
    if (root.jspdf && root.jspdf.jsPDF) {
      headButtons.append(button(labels.slip, "", function () {
        const doc = new root.jspdf.jsPDF({ orientation: "portrait", unit: "mm", format: "a4" });
        if (root.FinanceePdfText) root.FinanceePdfText.attach(doc);
        drawSlip(doc, transfer, labels, data.company).save("transfer-" + transfer.transfer_no + ".pdf");
      }));
    }
    headButtons.append(button(labels.close, "", function () {
      opened = null;
      drawDetail();
      drawList(listed);
    }));
    head.append(title, headButtons);

    const facts = make("dl", null, "stock-locations-facts");
    [[labels.from, transfer.from], [labels.to, transfer.to], [labels.ship_date, transfer.ship_date],
     [labels.shipped_by, transfer.created_by], [labels.note, transfer.note]].forEach(function (fact) {
      if (!fact[1]) return;
      const group = make("div"), value = make("dd");
      value.append(own(fact[1]));
      group.append(make("dt", fact[0]), value);
      facts.append(group);
    });

    const canTick = transfer.lines.some(function (line) { return tickable(line, offered); });
    const table = make("table"), top = make("tr"), body = make("tbody");
    if (canTick) {
      const everything = make("input"), cell = make("th", null, "stock-locations-tick");
      everything.type = "checkbox";
      everything.setAttribute("aria-label", labels.tick_all);
      everything.addEventListener("change", function () {
        transfer.lines.forEach(function (line) {
          if (!tickable(line, offered)) return;
          if (everything.checked) ticked.add(line.serial);
          else ticked.delete(line.serial);
        });
        body.querySelectorAll("input[type=checkbox]").forEach(function (box) { box.checked = everything.checked; });
        sync();
      });
      cell.append(everything);
      top.append(cell);
    }
    top.append(make("th", labels.serial), make("th", labels.status), make("th", labels.received_on));
    const tableHead = make("thead");
    tableHead.append(top);
    grouped(transfer.lines).forEach(function (group) {
      const heading = make("tr", null, "stock-locations-group"), name = make("th");
      name.colSpan = canTick ? 4 : 3;
      name.append(own(group.item), " · " + fill(labels.pieces, { count: group.lines.length }));
      heading.append(name);
      body.append(heading);
      group.lines.forEach(function (line) {
        const row = make("tr"), serial = make("td", null, "stock-locations-serial"), state = make("td");
        const code = make("code");
        if (canTick) {
          const cell = make("td", null, "stock-locations-tick");
          if (tickable(line, offered)) {
            const box = make("input");
            box.type = "checkbox";
            box.checked = ticked.has(line.serial);
            box.setAttribute("aria-label", fill(labels.tick, { serial: line.serial }));
            box.addEventListener("change", function () {
              if (box.checked) ticked.add(line.serial);
              else ticked.delete(line.serial);
              sync();
            });
            cell.append(box);
          }
          row.append(cell);
        }
        code.append(own(line.serial));
        serial.append(code);
        state.append(tag(labels[line.state], line.state));
        if (line.sold) state.append(" ", tag(labels.sold, "sold"));
        const when = make("td");
        if (line.received_on && line.received_by) {
          when.append.apply(when, sentence(labels.received_line, { date: line.received_on, user: line.received_by }));
        } else if (line.received_on) when.append(own(line.received_on));
        row.append(serial, state, when);
        body.append(row);
      });
    });
    table.append(tableHead, body);
    const wrapper = make("div", null, "stock-locations-table-wrapper");
    wrapper.append(table);
    detail.replaceChildren(head, facts, wrapper);

    if (offered.receive) {
      const block = make("div", null, "stock-locations-step"), when = make("input");
      const today = localDay(new Date());
      when.type = "date";
      when.min = transfer.ship_date;
      when.value = today < transfer.ship_date ? transfer.ship_date : today;
      when.required = true;
      const some = button("", "btn-primary", function () {
        send("receive", { serials: picked(transfer.lines, ticked, "receive"), received_on: when.value },
             labels.received_done);
      });
      const all = button(fill(labels.receive_all, { count: transfer.waiting }), "", function () {
        send("receive", { serials: null, received_on: when.value }, labels.received_done);
      });
      updates.push(function () {
        const count = picked(transfer.lines, ticked, "receive").length;
        some.textContent = fill(labels.receive_ticked, { count: count });
        some.disabled = !count;
      });
      block.append(field(labels.received_on, when), some, all);
      detail.append(block);
    }
    if (offered.cancel || offered.undo) {
      const block = make("div", null, "stock-locations-step"), reason = make("input");
      reason.maxLength = 500;
      reason.autocomplete = "off";
      const correct = function (step, serials) {
        const why = reason.value.trim();
        if (!why) {
          root.Alerts.warning(labels.reason_needed);
          reason.focus();
          return;
        }
        const count = serials ? serials.length : notReceived;
        const ask = step === "cancel"
          ? { title: labels.cancel_title, text: fill(labels.cancel_text, { count: count, location: transfer.from }),
              confirmText: labels.cancel_confirm, cancelText: labels.keep, danger: true }
          : { title: labels.undo_title, text: fill(labels.undo_text, { count: count }),
              confirmText: labels.undo_confirm, cancelText: labels.keep };
        root.Alerts.confirm(ask).then(function (confirmed) {
          if (confirmed) send(step, { serials: serials, reason: why }, labels.saved);
        });
      };
      block.append(field(labels.reason, reason));
      if (offered.cancel) {
        const some = button("", "", function () { correct("cancel", picked(transfer.lines, ticked, "cancel")); });
        updates.push(function () {
          const count = picked(transfer.lines, ticked, "cancel").length;
          some.textContent = fill(labels.cancel_ticked, { count: count });
          some.disabled = !count;
        });
        block.append(some, button(fill(labels.cancel_all, { count: notReceived }), "", function () { correct("cancel", null); }));
      }
      if (offered.undo) {
        const undo = button("", "", function () { correct("undo", picked(transfer.lines, ticked, "undo")); });
        updates.push(function () {
          const count = picked(transfer.lines, ticked, "undo").length;
          undo.textContent = fill(labels.undo_ticked, { count: count });
          undo.disabled = !count;
        });
        block.append(undo);
      }
      detail.append(block);
    }
    if (offered.add) {
      const block = make("div", null, "stock-locations-step"), box = make("textarea");
      box.rows = 2;
      box.dir = "auto";
      box.spellcheck = false;
      box.placeholder = labels.serials_hint;
      block.append(field(labels.add_serials, box), button(labels.add, "", function () {
        const serials = parseSerials(box.value);
        if (!serials.length) {
          root.Alerts.warning(labels.serials_hint);
          box.focus();
          return;
        }
        send("add", { serials: serials }, labels.saved);
      }), make("small", labels.add_hint, "stock-locations-muted"));
      detail.append(block);
    }
    if (offered.edit) {
      const block = make("div", null, "stock-locations-step"), day = make("input"), note = make("input");
      day.type = "date";
      day.value = transfer.ship_date;
      day.required = true;
      day.disabled = transfer.received > 0;
      if (day.disabled) day.title = labels.date_fixed;
      note.maxLength = 500;
      note.value = transfer.note || "";
      note.autocomplete = "off";
      const noteField = field(labels.note, note);
      noteField.className = "stock-locations-wide";
      block.append(field(labels.ship_date, day), noteField, button(labels.save_changes, "", function () {
        send("update", { ship_date: day.value, note: note.value.trim() }, labels.saved);
      }));
      detail.append(block);
    }
    sync();
    detail.hidden = false;
  }

  // ── A new transfer ───────────────────────────────────────────────────
  if (creator) {
    const form = creator.querySelector("[data-stock-transfer-form]");
    const from = form.elements.from_id, to = form.elements.to_id, day = form.elements.ship_date;
    const note = form.elements.note, box = form.elements.serials;
    const report = creator.querySelector("[data-stock-transfer-check]");
    const ship = creator.querySelector("[data-stock-transfer-ship]");
    let entries = [], asked = 0, timer = null, checking = false, refusal = "";

    const active = function () { return locations.filter(function (location) { return location.active; }); };
    const choices = function (select, list, wanted) {
      select.replaceChildren.apply(select, list.map(function (location) {
        const option = make("option", location.name);
        option.value = String(location.id);
        return option;
      }));
      if (list.some(function (location) { return String(location.id) === String(wanted); })) select.value = String(wanted);
    };
    // From starts at the starting location; To never offers the From location.
    refill = function () {
      const list = active();
      const main = list.find(function (location) { return location.starting; });
      choices(from, list, from.value || (main ? main.id : ""));
      choices(to, list.filter(function (location) { return String(location.id) !== from.value; }), to.value);
      drawCheck();
    };
    function drawCheck() {
      const result = checked(entries, Number(from.value));
      report.replaceChildren();
      if (checking) report.append(make("p", labels.checking, "stock-locations-muted"));
      if (refusal) report.append(make("p", refusal, "stock-locations-problems"));
      if (result.ready.length) {
        const list = make("ul");
        result.items.forEach(function (item) {
          const line = make("li");
          line.append(own(item.item), " · " + fill(labels.pieces, { count: item.count }));
          list.append(line);
        });
        report.append(make("p", fill(labels.ready, { count: result.ready.length }), "stock-locations-ready"), list);
      }
      if (result.problems.length) {
        const list = make("ul", null, "stock-locations-problem-list");
        result.problems.forEach(function (found) {
          const line = make("li");
          line.append.apply(line, sentence(labels[found.code], {
            serial: found.entry.serial || found.entry.entered, transfer: found.entry.transfer_no,
            location: found.entry.location }));
          list.append(line);
        });
        report.append(make("p", fill(labels.problems, { count: result.problems.length }), "stock-locations-problems"),
                      list);
      }
      ship.textContent = fill(labels.ship, { count: result.ready.length });
      ship.disabled = checking || !result.ready.length || result.problems.length > 0 || !from.value || !to.value;
    }
    // Each change of the list is checked once typing pauses; an answer to an older list is dropped.
    function check() {
      const serials = parseSerials(box.value), mine = ++asked;
      root.clearTimeout(timer);
      refusal = "";
      checking = serials.length > 0;
      if (!checking) entries = [];
      drawCheck();
      if (!checking) return;
      timer = root.setTimeout(function () {
        post(data.check_url, { serials: serials }).then(answer).then(function (result) {
          if (mine !== asked) return;
          entries = result.serials;
        }).catch(function (error) {
          if (mine !== asked) return;
          entries = [];
          refusal = error.message || labels.failed;
        }).finally(function () {
          if (mine !== asked) return;
          checking = false;
          drawCheck();
        });
      }, 350);
    }
    box.addEventListener("input", check);
    from.addEventListener("change", refill);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const serials = checked(entries, Number(from.value)).ready.map(function (entry) { return entry.serial; });
      write(data.create_url, { from_id: Number(from.value), to_id: Number(to.value), ship_date: day.value,
                               note: note.value.trim(), serials: serials }, true).then(function (result) {
        box.value = "";
        note.value = "";
        entries = [];
        creator.hidden = true;
        status = "in_shipping";
        drawTabs();
        applied(result, fill(labels.shipped, { transfer: result.transfer.transfer_no }));
      }).catch(failed);
    });
    card.querySelector("[data-stock-transfer-start]").addEventListener("click", function () {
      if (active().length < 2) {
        root.Alerts.warning(labels.two_needed);
        return;
      }
      if (!day.value) day.value = localDay(new Date());
      refill();
      creator.hidden = false;
      creator.scrollIntoView({ block: "nearest" });
      box.focus();
    });
    creator.querySelector("[data-stock-transfer-stop]").addEventListener("click", function () { creator.hidden = true; });
  }

  // The list of locations changed on this page: offer the new list in From and To.
  document.addEventListener("stock-locations:changed", function (event) {
    if (event.detail.by === "transfers") return;
    locations = event.detail.locations;
    refill();
  });

  drawTabs();
  load();
  // A link from elsewhere may name the transfer to open.
  const wanted = new URLSearchParams(root.location.search).get("transfer");
  if (/^[1-9]\d{0,17}$/.test(wanted || "")) openTransfer(Number(wanted));
})(typeof window !== "undefined" ? window : globalThis);
