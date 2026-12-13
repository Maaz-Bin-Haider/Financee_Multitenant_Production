/* Stock locations beside the stock reports: a Location column on the serial
   lists, a quantity per location on the Stock Report, a piece's moves under
   its Serial Ledger and the Stock Transfers report. Everything here only
   reads; the figures come from the server as they are. */
(function (root) {
  "use strict";

  function fill(text, values) {
    return String(text).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); });
  }
  // A sentence as its plain words and the values put into it. On screen each value keeps its own
  // direction, so a name or a number reads correctly inside a right-to-left sentence.
  function parts(text, values) {
    return String(text).split(/%\((\w+)\)s/).map(function (piece, index) {
      return index % 2 ? { value: String(values[piece]) } : { text: piece };
    }).filter(function (part) { return part.value != null || part.text; });
  }
  function plain(list) {
    return list.map(function (part) { return part.value != null ? part.value : part.text; }).join("");
  }
  // Which report an address belongs to; undefined for the reports that show nothing about locations.
  function stockReport(url) {
    const match = /\/(stock-report|stock-summary|item-detail)\/$/.exec(String(url || ""));
    return match ? match[1] : undefined;
  }
  function serialReport(url) {
    const match = /\/(serial-ledger(?:-sold-flag|-purchase-only|-sale-only)?)\/$/.exec(String(url || ""));
    return match ? match[1] : undefined;
  }

  /* ── Serial lists: Stock Serial Wise and Item Detail ─────────────────── */
  // The server names each piece in stock as [serial, location, destination, transfer number].
  function bySerial(found) {
    const pieces = new Map();
    (found.serials || []).forEach(function (piece) { pieces.set(String(piece[0]), piece); });
    return pieces;
  }
  // What the Location cell says: the location, or where the piece is heading and on which transfer.
  function place(labels, names, piece) {
    if (!piece) return [];
    if (piece[2] == null) return [{ value: names[piece[1]] || "" }];
    const moving = parts(labels.in_shipping_to, { location: names[piece[2]] || "" });
    return piece[3] ? moving.concat([{ text: " · " }, { value: piece[3] }]) : moving;
  }

  /* ── Stock Report: one quantity per location, then In shipping ──────── */
  function summaryColumns(labels, found) {
    return (found.locations || []).map(function (location) {
      return { key: String(location.id), name: location.name };
    }).concat([{ key: "moving", name: labels.in_shipping }]);
  }
  function summaryCells(columns, counts) {
    return columns.map(function (column) { return String(Number((counts || {})[column.key]) || 0); });
  }

  /* ── One piece's moves, under a Serial Ledger ───────────────────────── */
  function stateText(labels, line) {
    const name = labels[line.state] || line.state;
    return line.sold ? name + " · " + labels.sold : name;
  }
  const MOVE_COLUMNS = ["transfer", "ship_date", "from", "to", "status", "received_on"];
  function moveCells(labels, move) {
    return [move.transfer_no, move.ship_date || "", move.from, move.to, stateText(labels, move),
            move.received_on || ""];
  }
  // Where it was bought into and where it is now; "last" once it is sold or returned.
  function facts(labels, history) {
    const now = history.in_shipping
      ? parts(labels.in_shipping_to, { location: history.to_location || "" })
          .concat([{ text: " · " }, { value: history.transfer_no }])
      : [{ value: history.location || "" }];
    return [[labels.bought_into, [{ value: history.bill_location || "" }]],
            [history.state === "in_stock" ? labels.now_at : labels.last_at, now]];
  }

  /* ── The Stock Transfers report ─────────────────────────────────────── */
  const REPORT_COLUMNS = ["transfer", "ship_date", "from", "to", "item", "serial", "status", "received_on", "days"];
  function reportCells(labels, row) {
    return [row.transfer_no, row.ship_date || "", row.from, row.to, row.item_name, row.serial,
            stateText(labels, row), row.received_on || "", row.days == null ? "" : String(row.days)];
  }
  function reportChips(labels, totals) {
    const chips = [[labels.pieces, totals.pieces], [labels.transfers, totals.transfers],
                   [labels.in_shipping, totals.in_shipping], [labels.received, totals.received],
                   [labels.cancelled, totals.cancelled]];
    if (Number(totals.dropped) > 0) chips.push([labels.dropped, totals.dropped]);
    return chips.map(function (chip) { return [chip[0], String(Number(chip[1]) || 0)]; });
  }
  function csvCell(value) {
    const text = String(value == null ? "" : value);
    return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
  }

  const helpers = { fill: fill, parts: parts, plain: plain, stockReport: stockReport, serialReport: serialReport,
                    bySerial: bySerial, place: place, summaryColumns: summaryColumns, summaryCells: summaryCells,
                    stateText: stateText, MOVE_COLUMNS: MOVE_COLUMNS, moveCells: moveCells, facts: facts,
                    REPORT_COLUMNS: REPORT_COLUMNS, reportCells: reportCells, reportChips: reportChips,
                    csvCell: csvCell };
  if (typeof module !== "undefined" && module.exports) { module.exports = helpers; return; }

  const document = root.document;
  const holder = document.getElementById("stock-location-reports-data");
  if (!holder) return;
  const config = JSON.parse(holder.textContent);
  const labels = config.labels;
  const say = typeof root.gettext === "function" ? root.gettext : function (message) { return message; };

  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function spread(list) {
    const built = document.createDocumentFragment();
    list.forEach(function (part) {
      built.appendChild(part.value != null ? make("bdi", part.value) : document.createTextNode(part.text));
    });
    return built;
  }
  function transferLink(number, id) {
    if (!config.transfer_url || !id) return make("bdi", number);
    const link = make("a");
    link.href = config.transfer_url + encodeURIComponent(id);
    link.appendChild(make("bdi", number));
    return link;
  }
  function insert(row, at, content, heading) {
    const cell = document.createElement(heading ? "th" : "td");
    if (content instanceof root.Node) cell.appendChild(content);
    else cell.textContent = content == null ? "" : content;
    row.insertBefore(cell, row.cells[at] || null);
    return cell;
  }
  function line(section, cells) {
    const row = section.insertRow();
    cells.forEach(function (content) { insert(row, -1, content); });
    return row;
  }
  async function read(url) {
    try {
      const response = await root.fetch(url, { headers: { Accept: "application/json" } });
      const data = await response.json().catch(function () { return {}; });
      return response.ok && data.ok ? data : null;
    } catch (error) { return null; }
  }
  function note(text) {
    const frame = document.querySelector(".table-container");
    if (!frame) return;
    const shown = make("p", text, "stock-locations-muted");
    shown.id = "stockLocationReportNote";
    (document.getElementById("stockLocationHistory") || document.getElementById("landedCostBreakdown") || frame)
      .insertAdjacentElement("afterend", shown);
  }

  let loaded = null;        // the locations fetched for the rows about to be drawn
  let shownHistory = null;  // what the exports add to a Serial Ledger
  let asked = 0;

  const api = root.FinanceeStockLocationReports = {
    // Called whenever the page shows another report: nothing of the last one is left behind.
    clear: function () {
      asked += 1;
      shownHistory = null;
      ["stockLocationHistory", "stockLocationSummary", "stockLocationReportNote"].forEach(function (id) {
        const old = document.getElementById(id);
        if (old) old.remove();
      });
      const sheet = document.getElementById("reportTable");
      if (sheet) sheet.classList.remove("stock-locations-report-table");
    },

    // Before a stock report is drawn: fetch where its pieces are. It always hands the rows back,
    // so a report is never held up by its locations.
    load: async function (url, data, sent) {
      loaded = null;
      const report = stockReport(url);
      if (!report || !config.stock_url || config.stock_reports.indexOf(report) < 0) return data;
      if (!Array.isArray(data) || !data.length) return data;
      let address = config.stock_url + "?report=" + encodeURIComponent(report);
      if (report === "item-detail") address += "&item=" + encodeURIComponent((sent && sent.item_name) || "");
      const found = await read(address);
      loaded = { data: data, report: report, found: found };
      return data;
    },

    // Right after those rows are drawn: add the columns to the page's own table, so its search box,
    // PDF and CSV take them as they take every other column.
    columns: function (data) {
      const mine = loaded;
      loaded = null;
      const sheet = document.getElementById("reportTable");
      if (!mine || mine.data !== data || !sheet || !sheet.tHead || !sheet.tHead.rows.length) return;
      if (!mine.found) return note(labels.locations_failed);
      const titles = sheet.tHead.rows[0], rows = sheet.tBodies[0].rows, keys = Object.keys(data[0]);
      if (rows.length !== data.length) return;
      if (mine.report === "stock-summary") {
        const at = keys.indexOf("quantity_in_stock") + 1 || keys.length;
        const extra = summaryColumns(labels, mine.found);
        extra.forEach(function (column, index) {
          insert(titles, at + index, make("bdi", column.name), true);
        });
        data.forEach(function (item, index) {
          summaryCells(extra, (mine.found.items || {})[String(item.item_id)]).forEach(function (text, offset) {
            insert(rows[index], at + offset, text).className = "stock-locations-number";
          });
        });
        return;
      }
      const key = keys.indexOf("serial_number") < 0 ? "serial_number_out" : "serial_number";
      const at = keys.indexOf(key) + 1 || keys.length;
      const pieces = bySerial(mine.found), names = mine.found.locations || {};
      insert(titles, at, labels.location, true);
      data.forEach(function (row, index) {
        insert(rows[index], at, spread(place(labels, names, pieces.get(String(row[key])))))
          .className = "stock-locations-place";
      });
    },

    serial: async function (url, serial) {
      const report = serialReport(url);
      const frame = document.querySelector(".table-container");
      if (!report || !frame || !config.serial_url || config.serial_reports.indexOf(report) < 0) return;
      const mine = ++asked;
      const found = await read(config.serial_url + "?report=" + encodeURIComponent(report) +
                               "&serial=" + encodeURIComponent(serial));
      if (mine !== asked || !found || !found.history) return;
      const history = shownHistory = found.history;
      const section = make("section", null, "stock-locations-history");
      section.id = "stockLocationHistory";
      const title = make("h3", labels.history_title + " · ");
      title.appendChild(make("bdi", history.serial));
      section.appendChild(title);
      const list = make("dl", null, "stock-locations-facts");
      facts(labels, history).forEach(function (fact) {
        const entry = make("div");
        entry.appendChild(make("dt", fact[0]));
        entry.appendChild(make("dd")).appendChild(spread(fact[1]));
        list.appendChild(entry);
      });
      section.appendChild(list);
      if (history.moves.length) {
        const wrapper = make("div", null, "stock-locations-table-wrapper");
        const built = make("table");
        const head = built.createTHead().insertRow();
        MOVE_COLUMNS.forEach(function (name) { head.appendChild(make("th", labels[name])); });
        const body = built.createTBody();
        history.moves.forEach(function (move) {
          const cells = moveCells(labels, move);
          cells[0] = transferLink(move.transfer_no, move.transfer_id);
          cells[2] = make("bdi", move.from);
          cells[3] = make("bdi", move.to);
          line(body, cells);
        });
        wrapper.appendChild(built);
        section.appendChild(wrapper);
      } else {
        section.appendChild(make("p", labels.not_shipped, "stock-locations-muted"));
      }
      // Under the cost of the piece when the company also attaches expenses to stock, whichever arrives first.
      (document.getElementById("landedCostBreakdown") || frame).insertAdjacentElement("afterend", section);
    },

    pdf: function (doc) {
      if (!shownHistory || !doc.lastAutoTable) return;
      const look = {
        margin: { left: 28, right: 28, top: 72, bottom: 32 },
        theme: "grid",
        headStyles: { fillColor: [4, 120, 87], textColor: [255, 255, 255], fontStyle: "bold", fontSize: 7.5, cellPadding: 5 },
        bodyStyles: { fontSize: 7.5, textColor: [30, 41, 59], cellPadding: 4, lineColor: [226, 232, 240] },
      };
      doc.autoTable(Object.assign({
        head: [[labels.history_title + " · " + shownHistory.serial, ""]],
        body: facts(labels, shownHistory).map(function (fact) { return [fact[0], plain(fact[1])]; }),
        startY: doc.lastAutoTable.finalY + 18,
        columnStyles: { 0: { cellWidth: 150 } },
      }, look));
      if (!shownHistory.moves.length) return;
      doc.autoTable(Object.assign({
        head: [MOVE_COLUMNS.map(function (name) { return labels[name]; })],
        body: shownHistory.moves.map(function (move) { return moveCells(labels, move); }),
        startY: doc.lastAutoTable.finalY + 8,
      }, look));
    },

    csv: function (rows) {
      if (!shownHistory) return;
      rows.push([]);
      rows.push([csvCell(labels.history_title + " · " + shownHistory.serial)]);
      facts(labels, shownHistory).forEach(function (fact) {
        rows.push([csvCell(fact[0]), csvCell(plain(fact[1]))]);
      });
      if (!shownHistory.moves.length) return;
      rows.push(MOVE_COLUMNS.map(function (name) { return csvCell(labels[name]); }));
      shownHistory.moves.forEach(function (move) { rows.push(moveCells(labels, move).map(csvCell)); });
    },

    report: transfersReport,
  };

  /* ── The Stock Transfers report, one of the stock reports ───────────── */
  // Its filters go in the page's form card and its rows in the page's table, so the search box,
  // the row count, PDF and CSV work on it as on every other stock report.
  function control(tag, name) {
    const built = make(tag);
    built.name = name;
    built.id = "stock_location_" + name;
    return built;
  }
  function entry(type, name, value) {
    const input = control("input", name);
    input.type = type;
    input.autocomplete = "off";
    if (value) input.value = value;
    return input;
  }
  function choice(name, options) {
    const select = control("select", name);
    options.forEach(function (option) {
      const item = make("option", option[1]);
      item.value = option[0];
      select.appendChild(item);
    });
    return select;
  }
  function field(name, icon, input) {
    const group = make("div", null, "filter-field");
    const label = make("label");
    label.htmlFor = input.id;
    label.appendChild(make("i", null, icon));
    label.appendChild(document.createTextNode(" " + name));
    group.appendChild(label);
    group.appendChild(input);
    return group;
  }
  function transfersReport(setMeta) {
    const list = config.report;
    const card = document.getElementById("report-form-container");
    const sheet = document.getElementById("reportTable");
    if (!list || !card || !sheet) return;
    const head = sheet.tHead, body = sheet.tBodies[0];
    const all = [["", labels.all]];

    const form = make("form", null, "filter-form stock-locations-filter");
    form.noValidate = true;
    const serial = entry("text", "serial");
    serial.maxLength = 100;
    serial.dir = "ltr";
    const button = make("button", null, "generate-btn");
    button.type = "submit";
    button.appendChild(make("i", null, "fa-solid fa-bolt"));
    button.appendChild(document.createTextNode(" " + say("Generate")));
    [field(say("From Date"), "fa-regular fa-calendar", entry("date", "from", list.start)),
     field(say("To Date"), "fa-regular fa-calendar", entry("date", "to", list.end)),
     field(labels.location, "fa-solid fa-location-dot",
           choice("location", all.concat(list.locations.map(function (place) { return [place.id, place.name]; })))),
     field(labels.status, "fa-solid fa-truck-fast",
           choice("state", all.concat(list.states.map(function (name) { return [name, labels[name]]; })))),
     field(labels.serial, "fa-solid fa-barcode", serial),
     button].forEach(function (part) { form.appendChild(part); });
    card.replaceChildren(form);

    // What was asked for, for the heading of a PDF or CSV.
    const asking = function (found) {
      const used = {};
      const day = typeof root.fmt === "function" ? root.fmt : String;
      used[say("From Date")] = day(found.from);
      used[say("To Date")] = day(found.to);
      [["location", labels.location], ["state", labels.status], ["serial", labels.serial]].forEach(function (pair) {
        const input = form.elements[pair[0]];
        if (input.value) used[pair[1]] = input.selectedOptions ? input.selectedOptions[0].textContent : input.value;
      });
      return used;
    };
    const nothing = function (message) {
      head.replaceChildren();
      body.replaceChildren();
      const cell = body.insertRow().insertCell();
      cell.className = "no-data";
      cell.textContent = message;
    };
    const show = function (found) {
      api.clear();
      setMeta({ title: labels.title, subtitle: "", filters: asking(found), pdfOrientation: "l" });
      if (!found.rows.length) {
        nothing(say("No records found"));
        return root.injectToolbar(0);
      }
      const chips = make("dl", null, "stock-locations-summary");
      chips.id = "stockLocationSummary";
      reportChips(labels, found.totals).forEach(function (pair) {
        const chip = make("div");
        chip.appendChild(make("dt", pair[0]));
        chip.appendChild(make("dd", pair[1]));
        chips.appendChild(chip);
      });
      card.insertAdjacentElement("afterend", chips);

      sheet.classList.add("stock-locations-report-table");
      head.replaceChildren();
      const titles = head.insertRow();
      REPORT_COLUMNS.forEach(function (name) { titles.appendChild(make("th", labels[name])); });
      body.replaceChildren();
      found.rows.forEach(function (row) {
        const cells = reportCells(labels, row);
        cells[0] = transferLink(row.transfer_no, row.transfer_id);
        [2, 3, 4, 5].forEach(function (index) { cells[index] = make("bdi", cells[index]); });
        line(body, cells);
      });
      root.injectToolbar(found.rows.length);
      if (Number(found.totals.pieces) > found.rows.length) {
        note(fill(labels.more_rows, { shown: found.rows.length, total: found.totals.pieces }));
      }
    };
    const load = async function () {
      const query = new URLSearchParams(new FormData(form));
      if (!query.get("from") || !query.get("to") || query.get("from") > query.get("to")) {
        return root.Alerts.warning(labels.bad_dates);
      }
      const mine = ++asked;
      root.Alerts.loading(typeof root.financeeFormat === "function"
        ? root.financeeFormat("Loading %(value0)s…", { value0: labels.title }) : labels.title);
      let found = null, message = labels.lookup_failed;
      try {
        const response = await root.fetch(list.data_url + "?" + query, { headers: { Accept: "application/json" } });
        const data = await response.json().catch(function () { return {}; });
        if (response.ok && data.ok) found = data; else if (data.message) message = data.message;
      } catch (error) { /* the message above stands */ }
      root.Alerts.close();
      if (mine !== asked) return;   // another report was chosen meanwhile
      if (found) return show(found);
      if (!sheet.classList.contains("stock-locations-report-table")) nothing(message);
      root.Alerts.error(message);
    };
    form.addEventListener("submit", function (event) { event.preventDefault(); load(); });
    load();
  }
})(typeof window !== "undefined" ? window : globalThis);
