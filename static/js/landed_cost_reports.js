/* Linked expenses beside the reports: the breakdown under a Serial Ledger,
   the panel on a purchase bill and the Linked Expenses report in the
   Invoices & Bills page. Everything here only reads; the figures come from the server
   as they are. */
// The words every stock report's form uses ("From Date", "Generate") come from the script catalogue, as on that page.
var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeFormat = typeof financeeFormat === "function" ? financeeFormat : function (message, values) {
  return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); });
};
(function (root) {
  "use strict";

  function number(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  // 1,234.56 in every language, the way the attach screen writes amounts.
  function money(value) {
    const paisa = Math.round(number(value) * 100);
    const size = Math.abs(paisa);
    return (paisa < 0 ? "-" : "") + Math.floor(size / 100).toLocaleString("en-US") + "." +
      String(size % 100).padStart(2, "0");
  }
  // 1234.56 for a file a spreadsheet will read.
  function plain(value) {
    return (Math.round(number(value) * 100) / 100).toFixed(2);
  }
  // A number keeps its own direction on a right-to-left page; files get it bare.
  function billName(labels, id, opening, bare) {
    const name = opening ? labels.opening : labels.bill;
    return bare ? name + " #" + id : name + " ⁦#" + id + "⁩";
  }
  function how(labels, expense) {
    if (expense.source === "bill") return labels.bill_shipping;
    return expense.target === "bill" ? labels.share_of_bill : labels.this_serial;
  }
  function expenseDetail(labels, expense) {
    return [expense.reference_no, expense.posted_on, how(labels, expense)].filter(Boolean).join(" · ");
  }

  // The lines of one serial's breakdown, used for the screen, the PDF and the CSV alike.
  function serialRows(labels, cost, bare) {
    const rows = [{ label: labels.purchase_cost, detail: billName(labels, cost.bill_id, cost.opening, bare),
                    amount: cost.purchase_cost, url: cost.bill_url || null }];
    (cost.expenses || []).forEach(function (expense) {
      rows.push({ label: expense.expense_party, detail: expenseDetail(labels, expense), amount: expense.amount,
                  url: expense.url || null });
    });
    rows.push({ label: labels.final_cost, detail: "", amount: cost.final_cost, strong: true });
    if (cost.sale) {
      rows.push({ label: labels.sold_for, detail: ["#" + cost.sale.invoice_id, cost.sale.sold_on].join(" · "),
                  amount: cost.sale.sold_price });
      rows.push({ label: labels.margin, detail: "", amount: cost.sale.margin });
      rows.push({ label: labels.margin_after, detail: "", amount: cost.sale.margin_after, strong: true });
    }
    return rows;
  }

  function targetText(labels, target, bare) {
    const name = target.target === "serial" ? labels.serial + " " + target.serial
      : billName(labels, target.bill_id, target.opening, bare);
    return name + " (" + money(target.amount) + ")";
  }
  function targetsText(labels, row, bare) {
    const shown = (row.shown || []).map(function (target) { return targetText(labels, target, bare); });
    const hidden = number(row.targets) - shown.length;
    if (hidden > 0) shown.push("+" + hidden + " " + labels.more);
    return shown.join("; ");
  }
  function statusText(labels, row) {
    const name = labels["status_" + row.status] || row.status;
    return row.eligible === false ? name + " · " + labels.not_expense : name;
  }
  function sourceText(labels, row) {
    return row.source === "bill" ? labels.bill_shipping : row.source === "manual" ? labels.manual : "";
  }
  const REPORT_COLUMNS = ["date", "reference", "expense_party", "paid_from", "expense_amount", "attached",
                          "remaining", "status", "source", "attached_to", "in_hand", "on_sold", "on_returned"];
  // One voucher of the Linked Expenses report as a row of text; amounts grouped for reading or bare for a file.
  function reportCells(labels, row, bare) {
    const amount = bare ? plain : money;
    return [row.posted_on || "", row.reference_no || "#" + row.id, row.expense_party || "", row.paid_from || "",
            amount(row.amount), amount(row.attached), amount(row.remaining), statusText(labels, row),
            sourceText(labels, row), targetsText(labels, row, bare),
            amount(row.in_hand), amount(row.on_sold), amount(row.on_returned)];
  }
  // The same report for a company with automatic serials, in seven columns: date, voucher (its kind
  // and number), expense (and who paid it), amount, what it is attached to (each bill with its vendor),
  // where that is now, and its status (with what is left to attach). As text, for the PDF and the CSV.
  function voucherKind(labels, row) {
    return row.kind === "charge" ? labels.bill_shipping : labels[row.kind] || row.kind;
  }
  function voucherName(labels, row) {
    return voucherKind(labels, row) + " " + (row.reference_no || "#" + row.id);
  }
  function vendorOf(row, target) {
    const bill = (row.bills || []).filter(function (each) { return each.bill_id === target.bill_id; })[0];
    return bill && bill.vendor ? bill.vendor : "";
  }
  function autoTarget(labels, row, target, bare) {
    const amount = bare ? plain : money;
    return billName(labels, target.bill_id, target.opening, bare)
      + (vendorOf(row, target) ? " · " + vendorOf(row, target) : "")
      + (number(row.targets) > 1 ? " (" + amount(target.amount) + ")" : "");
  }
  function nowParts(labels, row, bare) {
    const amount = bare ? plain : money;
    return [["in_stock", row.in_hand], ["sold", row.on_sold], ["returned", row.on_returned]]
      .filter(function (part) { return number(part[1]) !== 0; })
      .map(function (part) { return labels[part[0]] + " " + amount(part[1]); });
  }
  function leftText(labels, row, bare) {
    return row.status === "partial" ? labels.remaining + ": " + (bare ? plain : money)(row.remaining) : "";
  }
  function autoCells(labels, row, bare) {
    const amount = bare ? plain : money;
    const shown = (row.shown || []).map(function (target) { return autoTarget(labels, row, target, bare); });
    const hidden = number(row.targets) - shown.length;
    if (hidden > 0) shown.push("+" + hidden + " " + labels.more);
    return [row.posted_on || "", voucherName(labels, row),
            (row.expense_party || "") + (row.paid_from ? " (" + labels.paid_from + ": " + row.paid_from + ")" : ""),
            amount(row.amount), shown.join("; "), nowParts(labels, row, bare).join(" · "),
            [statusText(labels, row), leftText(labels, row, bare)].filter(Boolean).join(" · ")];
  }
  function autoTotals(labels, totals, bare) {
    const amount = bare ? plain : money;
    return [labels.total, String(totals.vouchers), "", amount(totals.amount), "",
            nowParts(labels, { in_hand: totals.in_hand, on_sold: totals.on_sold, on_returned: totals.on_returned },
                     bare).join(" · "),
            number(totals.remaining) > 0 ? labels.remaining + ": " + amount(totals.remaining) : ""];
  }
  function reportTotals(labels, totals, bare) {
    const amount = bare ? plain : money;
    return [labels.total, String(totals.vouchers), "", "", amount(totals.amount), amount(totals.attached),
            amount(totals.remaining), "", "", "", amount(totals.in_hand), amount(totals.on_sold),
            amount(totals.on_returned)];
  }
  function csvCell(value) {
    const text = String(value == null ? "" : value).replace(/[⁦⁩]/g, "");
    return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
  }
  // Where a bill line's pieces are now: "7 In stock · 2 Sold", leaving out what has none.
  function lineState(labels, row) {
    return ["in_stock", "sold", "returned"].filter(function (state) { return Number(row[state]) > 0; })
      .map(function (state) { return row[state] + " " + labels[state]; }).join(" · ");
  }
  // A bill of a company with automatic serials, as its panel shows it: what the bill comes to
  // first, then its expenses alone with their total, then each line read as a sum, purchase
  // price + expense per piece = final cost per piece. The expense per piece is the difference
  // of the two figures shown, so the sum on screen always adds up. A bill with several lines
  // also gives each line's own sum; the first line of the panel is the bill's.
  function autoBill(labels, found) {
    const paisa = function (value) { return Math.round(number(value) * 100); };
    const bought = paisa(found.purchase_total);
    const several = (found.lines || []).length > 1;
    return {
      summary: [
        [labels.purchase_cost, money(found.purchase_total), ""],
        [labels.linked_expenses, money(found.expense_total),
         bought > 0 ? "(" + (paisa(found.expense_total) * 100 / bought).toFixed(2) + "%)" : ""],
        [labels.final_cost, money(found.final_total), ""],
      ],
      expenses: (found.expenses || []).map(function (expense) {
        return {
          name: expense.expense_party, voucher: expense.reference_no || "#" + expense.voucher_id, url: expense.url,
          date: expense.posted_on || "", amount: money(expense.amount),
          // A bill's own shipping is entered per piece on each line; only a hand-attached share has a method.
          shared: expense.target === "bill" && expense.source !== "bill" && labels[expense.share_method]
            ? labels[expense.share_method] : how(labels, expense),
        };
      }),
      total: money(found.expense_total),
      lines: (found.lines || []).map(function (row) {
        const extra = paisa(row.final_cost_per_piece) - paisa(row.purchase_price);
        return {
          item: row.item_name, qty: String(row.qty), price: money(row.purchase_price),
          per_piece: (extra > 0 ? "+ " : "") + money(extra / 100), final: money(row.final_cost_per_piece),
          state: lineState(labels, row),
          sum: several ? money(row.purchase_cost) + " + " + money(row.expenses) + " = " + money(row.final_cost) : "",
        };
      }),
    };
  }
  // Which Serial Ledger a report address belongs to; undefined for reports that show no purchase cost.
  function serialReport(url) {
    const match = /\/(serial-ledger(?:-sold-flag|-purchase-only)?)\/$/.exec(String(url || ""));
    return match ? match[1] : undefined;
  }

  const api = { money: money, plain: plain, billName: billName, expenseDetail: expenseDetail, serialRows: serialRows,
                targetsText: targetsText, statusText: statusText, sourceText: sourceText,
                REPORT_COLUMNS: REPORT_COLUMNS, reportCells: reportCells, reportTotals: reportTotals,
                csvCell: csvCell, serialReport: serialReport, lineState: lineState, autoBill: autoBill,
                autoCells: autoCells, autoTotals: autoTotals };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const holder = document.getElementById("landed-cost-reports-data");
  if (!holder) return;
  const config = JSON.parse(holder.textContent);
  const labels = config.labels;

  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function linked(text, url) {
    if (!url) return document.createTextNode(text);
    const link = make("a", text);
    link.href = url;
    return link;
  }
  function table(head, className) {
    const wrapper = make("div", null, "landed-cost-table-wrapper");
    const built = make("table", null, className);
    const row = built.createTHead().insertRow();
    head.forEach(function (name) { row.appendChild(make("th", name)); });
    built.createTBody();
    wrapper.appendChild(built);
    return { wrapper: wrapper, body: built.tBodies[0] };
  }
  function line(body, cells, strong) {
    const row = body.insertRow();
    if (strong) row.className = "landed-cost-total-row";
    cells.forEach(function (content) {
      const cell = row.insertCell();
      if (content instanceof root.Node) cell.appendChild(content);
      else cell.textContent = content == null ? "" : content;
    });
    return row;
  }
  async function read(url) {
    const response = await root.fetch(url, { headers: { Accept: "application/json" } });
    const data = await response.json().catch(function () { return {}; });
    return response.ok && data.ok ? data : null;
  }
  // A bill number keeps its own direction through an element, not through marks in the text,
  // so what the page's search box, PDF and CSV read from a cell is the plain text.
  function isolated(text) {
    const parts = document.createDocumentFragment();
    String(text).split(/\u2066([^\u2069]*)\u2069/).forEach(function (part, index) {
      if (part) parts.appendChild(index % 2 ? make("bdi", part) : document.createTextNode(part));
    });
    return parts;
  }

  /* ── Under a Serial Ledger ───────────────────────────────────────────── */
  let shownCost = null;   // what the exports add to the ledger
  let asked = 0;
  root.FinanceeLandedCostReports = {
    // Called whenever the page shows another report: nothing of the last one is left behind.
    clear: function () {
      asked += 1;
      shownCost = null;
      ["landedCostBreakdown", "landedCostSummary", "landedCostReportNote"].forEach(function (id) {
        const old = document.getElementById(id);
        if (old) old.remove();
      });
      const sheet = document.getElementById("reportTable");
      if (sheet) { sheet.classList.remove("landed-cost-report-table", "landed-cost-auto-report"); sheet.deleteTFoot(); }
    },
    report: linkedExpenses,
    serial: async function (url, serial) {
      const report = serialReport(url);
      const after = document.querySelector(".table-container");
      if (!report || !after || !config.serial_url) return;
      const mine = ++asked;
      const found = await read(config.serial_url + "?report=" + encodeURIComponent(report) +
                               "&serial=" + encodeURIComponent(serial)).catch(function () { return null; });
      if (mine !== asked || !found || !found.cost) return;
      shownCost = found.cost;
      const section = make("section", null, "landed-cost-breakdown");
      section.id = "landedCostBreakdown";
      section.appendChild(make("h3", labels.cost_title + " · " + found.cost.serial));
      const built = table(["", labels.detail, labels.amount], "landed-cost-breakdown-table");
      serialRows(labels, found.cost).forEach(function (row) {
        line(built.body, [row.label, linked(row.detail, row.url), money(row.amount)], row.strong);
      });
      section.appendChild(built.wrapper);
      if (!found.cost.expenses.length) section.appendChild(make("p", labels.no_expenses, "landed-cost-muted"));
      section.appendChild(make("p", labels.management, "landed-cost-muted"));
      after.insertAdjacentElement("afterend", section);
    },
    pdf: function (doc) {
      if (!shownCost || !doc.lastAutoTable) return;
      doc.autoTable({
        head: [[labels.cost_title + " · " + shownCost.serial, labels.detail, labels.amount]],
        body: serialRows(labels, shownCost, true).map(function (row) {
          return [row.label, row.detail, money(row.amount)];
        }),
        startY: doc.lastAutoTable.finalY + 18,
        margin: { left: 28, right: 28, top: 72, bottom: 32 },
        theme: "grid",
        headStyles: { fillColor: [4, 120, 87], textColor: [255, 255, 255], fontStyle: "bold", fontSize: 7.5, cellPadding: 5 },
        bodyStyles: { fontSize: 7.5, textColor: [30, 41, 59], cellPadding: 4, lineColor: [226, 232, 240] },
        columnStyles: { 2: { halign: "right" } },
      });
    },
    csv: function (rows) {
      if (!shownCost) return;
      rows.push([]);
      rows.push([csvCell(labels.cost_title + " · " + shownCost.serial), csvCell(labels.detail), csvCell(labels.amount)]);
      serialRows(labels, shownCost, true).forEach(function (row) {
        rows.push([csvCell(row.label), csvCell(row.detail), plain(row.amount)]);
      });
    },
  };

  /* ── On a purchase bill ──────────────────────────────────────────────── */
  // Each cell of a row names its column, so a phone can show the row as a small card of
  // "column: value" lines (static/css/landed_cost.css). The first cell is the card's title.
  function labelled(row, head) {
    Array.prototype.forEach.call(row.cells, function (cell, index) {
      if (index > 0 && head[index]) cell.dataset.label = head[index];
    });
    return row;
  }
  // A company with automatic serials: the bill's sum, its expenses and their total, each line
  // read as a sum and where its pieces are now, always shown, and a short note.
  function autoPanel(panel, bill) {
    const sum = make("div", null, "landed-cost-auto-summary");
    bill.summary.forEach(function (part, index) {
      if (index) sum.appendChild(make("span", index === 1 ? "+" : "=", "landed-cost-auto-sign")).setAttribute("aria-hidden", "true");
      const block = make("div", null, "landed-cost-auto-figure");
      block.appendChild(make("span", part[0], "landed-cost-auto-label"));
      const value = make("strong", part[1]);
      if (part[2]) value.appendChild(make("span", " " + part[2], "landed-cost-auto-share"));
      block.appendChild(value);
      sum.appendChild(block);
    });
    panel.appendChild(sum);

    const costs = [labels.expense, labels.voucher, labels.date, labels.shared, labels.amount];
    const expenses = table(costs, "landed-cost-auto-table landed-cost-auto-expenses");
    bill.expenses.forEach(function (expense) {
      labelled(line(expenses.body, [expense.name, linked(expense.voucher, expense.url), expense.date, expense.shared,
                                    expense.amount]), costs);
    });
    const total = line(expenses.body, [labels.total_expenses, bill.total], true);
    total.cells[0].colSpan = 4;
    panel.appendChild(expenses.wrapper);

    panel.appendChild(make("h4", labels.each_line, "landed-cost-auto-heading"));
    const heads = [labels.item, labels.quantity, labels.purchase_price, labels.expense_per_piece,
                   labels.final_cost_per_piece, labels.status];
    const lines = table(heads, "landed-cost-auto-table landed-cost-auto-lines");
    bill.lines.forEach(function (row) {
      // "+ 5,500.00" keeps its sign in front on a right-to-left page too.
      const extra = make("span", row.per_piece);
      extra.dir = "ltr";
      const shown = labelled(line(lines.body, [row.item, row.qty, row.price, extra, row.final, row.state]), heads);
      if (row.sum) {
        const own = make("span", row.sum, "landed-cost-muted landed-cost-auto-line-sum");
        own.dir = "ltr";
        shown.cells[0].appendChild(own);
      }
    });
    panel.appendChild(lines.wrapper);
    panel.appendChild(make("p", labels.auto_note, "landed-cost-muted"));
  }

  function billPanel(panel) {
    const input = document.getElementById(panel.dataset.input);
    if (!input) return;
    let request;
    const refresh = async function () {
      if (request) request.abort();
      const id = input.value;
      panel.hidden = true;
      panel.replaceChildren();
      if (!/^[1-9]\d*$/.test(id)) return;
      request = new AbortController();
      let found;
      try {
        const response = await root.fetch(panel.dataset.lookup.replace(/0\/$/, id + "/"), { signal: request.signal });
        found = response.ok ? await response.json() : null;
      } catch (error) { return; }
      if (input.value !== id || !found || !found.ok || !found.expenses.length) return;
      panel.appendChild(make("h3", labels.bill_title));
      if (found.lines) {
        autoPanel(panel, autoBill(labels, found));
        panel.hidden = false;
        return;
      }
      const expenses = table([labels.expense, labels.voucher, labels.detail, labels.amount], "landed-cost-bill-expenses");
      found.expenses.forEach(function (expense) {
        const detail = [expense.posted_on, expense.serial ? labels.serial + " " + expense.serial : how(labels, expense),
                        // A bill's own shipping is entered per piece on each line; only a hand-attached share has a method.
                        expense.target === "bill" && expense.source !== "bill" ? labels[expense.share_method] : ""]
          .filter(Boolean).join(" · ");
        line(expenses.body, [expense.expense_party, linked(expense.reference_no || "#" + expense.voucher_id, expense.url),
                             detail, money(expense.amount)]);
      });
      line(expenses.body, [labels.purchase_cost, "", "", money(found.purchase_total)]);
      line(expenses.body, [labels.linked_expenses, "", "", money(found.expense_total)]);
      line(expenses.body, [labels.final_cost, "", "", money(found.final_total)], true);
      panel.appendChild(expenses.wrapper);
      const each = make("details");
      each.appendChild(make("summary", labels.serial_costs));
      const serials = table([labels.serial, labels.item, labels.purchase_cost, labels.linked_expenses,
                             labels.final_cost, labels.status], "landed-cost-bill-serials");
      found.serials.forEach(function (serial) {
        line(serials.body, [serial.serial, serial.item_name, money(serial.purchase_cost), money(serial.expenses),
                            money(serial.final_cost), labels[serial.state] || serial.state]);
      });
      each.appendChild(serials.wrapper);
      panel.appendChild(each);
      panel.appendChild(make("p", labels.management, "landed-cost-muted"));
      panel.hidden = false;
    };
    new root.MutationObserver(refresh).observe(input, { attributes: true, attributeFilter: ["value"] });
    root.addEventListener("pageshow", function (event) { if (event.persisted) refresh(); });
    const wanted = root.FinanceeRecordLink
      ? root.FinanceeRecordLink.number(root.FinanceeRecordLink.take("landed_cost_bill").landed_cost_bill) : null;
    if (wanted) {
      const navigate = root[panel.dataset.navigate];
      if (typeof navigate === "function") navigate("current", wanted);
    }
    refresh();
  }

  /* ── The Linked Expenses report, a tab of Invoices & Bills ──────────── */
  // Its filters go in the page's form card and its rows in the page's table, so the search box,
  // the row count, PDF and CSV work on it as on every other stock report.
  function control(tag, name) {
    const built = make(tag);
    built.name = name;
    built.id = "landed_cost_" + name;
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
    const holder = make("div", null, "filter-field");
    const label = make("label");
    label.htmlFor = input.id;
    label.appendChild(make("i", null, icon));
    label.appendChild(document.createTextNode(" " + name));
    holder.appendChild(label);
    holder.appendChild(input);
    return holder;
  }
  // One row of the report for a company with automatic serials. Every cell carries its text for the
  // CSV (data-csv, plain amounts) and the PDF (data-pdf), and names its column for a phone's card.
  // A voucher with bills to show gets a button that opens a row of their items under it; that row
  // is not one of the report's rows (data-detail-row): the search, the count and the files skip it.
  function block(text, className) {
    return make("span", text, "landed-cost-auto-line" + (className ? " " + className : ""));
  }
  function autoRow(body, row, columns) {
    const row_ = body.insertRow();
    const shown = autoCells(labels, row), bare = autoCells(labels, row, true);
    const cells = columns.map(function () { return row_.insertCell(); });
    cells[0].textContent = shown[0];
    cells[1].appendChild(linked(row.reference_no || "#" + row.id, row.url));
    cells[1].appendChild(block(voucherKind(labels, row), "landed-cost-muted"));
    cells[2].appendChild(document.createTextNode(row.expense_party || ""));
    if (row.paid_from) cells[2].appendChild(block(labels.paid_from + ": " + row.paid_from, "landed-cost-muted"));
    cells[3].textContent = shown[3];
    (row.shown || []).forEach(function (target) {
      const place = block();
      const name = isolated(billName(labels, target.bill_id, target.opening));
      if (target.bill_url) {
        const link = make("a");
        link.href = target.bill_url;
        link.appendChild(name);
        place.appendChild(link);
      } else {
        place.appendChild(name);
      }
      const more = [vendorOf(row, target), number(row.targets) > 1 ? money(target.amount) : ""].filter(Boolean);
      if (more.length) place.appendChild(block(more.join(" · "), "landed-cost-muted"));
      cells[4].appendChild(place);
    });
    const hidden = number(row.targets) - (row.shown || []).length;
    if (hidden > 0) cells[4].appendChild(block("+" + hidden + " " + labels.more, "landed-cost-muted"));
    nowParts(labels, row).forEach(function (part) { cells[5].appendChild(block(part)); });
    const chip = make("span", statusText(labels, row), "landed-cost-status landed-cost-status-" + row.status);
    cells[6].appendChild(chip);
    if (leftText(labels, row)) cells[6].appendChild(block(leftText(labels, row), "landed-cost-muted"));
    if (row.attach_url) {
      const attach = make("a", row.status === "partial" ? labels.attach_rest : labels.attach_now, "landed-cost-auto-attach");
      attach.href = row.attach_url;
      cells[6].appendChild(block()).appendChild(attach);
    }
    // What a file reads from each cell, whatever the cell draws; a bill number's direction marks
    // stay on the screen.
    cells.forEach(function (cell, index) {
      cell.dataset.pdf = shown[index].replace(/[\u2066-\u2069]/g, "");
      cell.dataset.csv = bare[index];
    });
    // On a phone a cell is its column's name beside one block of lines.
    cells.forEach(function (cell, index) {
      if (!index || !cell.firstChild) return;
      const value = make("span", null, "landed-cost-auto-value");
      while (cell.firstChild) value.appendChild(cell.firstChild);
      cell.appendChild(value);
    });
    labelled(row_, columns);
    if (!(row.bills || []).length) return row_;

    const toggle = make("button", labels.items, "landed-cost-auto-toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    cells[4].firstChild.appendChild(block()).appendChild(toggle);
    let detail = null;
    toggle.addEventListener("click", function () {
      if (!detail) detail = billsRow(row_, row.bills, columns.length);
      const open = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(open));
      detail.hidden = !open || row_.classList.contains("filtered-out");
    });
    return row_;
  }
  // Under a row: each bill it is attached to, with its date, vendor and a link to it, and the
  // items this expense reached there, as the bill panel shows them. The items are a grid, not a
  // table: the page's PDF and CSV read every table row inside the report.
  function grid(cells, className, role) {
    const row = make("div", null, className);
    row.setAttribute("role", "row");
    cells.forEach(function (content) {
      const cell = make("span");
      cell.setAttribute("role", role);
      if (content instanceof root.Node) cell.appendChild(content);
      else cell.textContent = content;
      row.appendChild(cell);
    });
    return row;
  }
  function billsRow(after, bills, span) {
    const detail = document.createElement("tr");
    detail.className = "landed-cost-auto-detail";
    detail.dataset.detailRow = "";
    after.insertAdjacentElement("afterend", detail);
    const cell = detail.insertCell();
    cell.colSpan = span;
    bills.forEach(function (bill) {
      const title = make("div", null, "landed-cost-auto-bill");
      const name = make("strong");
      name.appendChild(isolated(billName(labels, bill.bill_id, bill.opening)));
      title.appendChild(name);
      title.appendChild(make("span", [bill.bill_date, bill.vendor].filter(Boolean).join(" · ")));
      const open = make("a", labels.open, "landed-cost-auto-open");
      open.href = bill.url;
      title.appendChild(open);
      cell.appendChild(title);
      const heads = [labels.item, labels.pieces, labels.expense_per_piece, labels.amount, labels.final_cost_per_piece];
      const items = make("div", null, "landed-cost-auto-items");
      items.setAttribute("role", "table");
      items.appendChild(grid(heads, "landed-cost-auto-items-head", "columnheader"));
      bill.lines.forEach(function (row) {
        const extra = make("span", "+ " + money(row.per_piece));
        extra.dir = "ltr";
        const shown = grid([row.item_name, String(row.pieces), extra, money(row.amount),
                            money(row.final_cost_per_piece)], "landed-cost-auto-items-row", "cell");
        Array.prototype.forEach.call(shown.children, function (part, index) {
          if (index > 0) part.dataset.label = heads[index];
        });
        items.appendChild(shown);
      });
      cell.appendChild(items);
    });
    return detail;
  }

  function linkedExpenses(setMeta) {
    const list = config.report;
    const holder = document.getElementById("report-form-container");
    const sheet = document.getElementById("reportTable");
    if (!list || !holder || !sheet) return;
    const head = sheet.tHead, body = sheet.tBodies[0];
    // A company with automatic serials (the same flag that leaves out the serial filter): seven columns.
    const auto = Boolean(list.no_serials);
    const columns = auto ? [labels.date, labels.voucher, labels.expense, labels.amount, labels.attached_to,
                            labels.where_now, labels.status]
      : REPORT_COLUMNS.map(function (key) { return labels[key]; });
    const all = [["", labels.all]];

    const form = make("form", null, "filter-form landed-cost-filter");
    form.noValidate = true;
    const bill = entry("text", "bill");
    bill.inputMode = "numeric";
    bill.maxLength = 9;
    // A company with automatic serials has no serial to filter by.
    const serial = list.no_serials ? null : entry("text", "serial");
    if (serial) serial.maxLength = 100;
    const button = make("button", null, "generate-btn");
    button.type = "submit";
    button.appendChild(make("i", null, "fa-solid fa-bolt"));
    button.appendChild(document.createTextNode(" " + financeeGettext("Generate")));
    [field(financeeGettext("From Date"), "fa-regular fa-calendar", entry("date", "from", list.start)),
     field(financeeGettext("To Date"), "fa-regular fa-calendar", entry("date", "to", list.end)),
     field(labels.expense_party, "fa-solid fa-receipt",
           choice("party", all.concat(list.parties.map(function (name) { return [name, name]; })))),
     field(labels.status, "fa-solid fa-link",
           choice("status", all.concat(list.statuses.map(function (name) { return [name, labels["status_" + name]]; })))),
     field(labels.bill, "fa-solid fa-file-invoice", bill),
     serial && field(labels.serial, "fa-solid fa-barcode", serial),
     button].filter(Boolean).forEach(function (part) { form.appendChild(part); });
    holder.replaceChildren(form);

    // What was asked for, for the heading of a PDF or CSV.
    const asking = function (found) {
      const used = {};
      const day = typeof root.fmt === "function" ? root.fmt : String;
      used[financeeGettext("From Date")] = day(found.from);
      used[financeeGettext("To Date")] = day(found.to);
      [["party", labels.expense_party], ["status", labels.status], ["bill", labels.bill],
       ["serial", labels.serial]].forEach(function (pair) {
        const input = form.elements[pair[0]];
        if (input && input.value) used[pair[1]] = input.selectedOptions ? input.selectedOptions[0].textContent : input.value;
      });
      return used;
    };
    // The grouped amount on screen; the plain one, where it differs, for a file a spreadsheet will read.
    const fill = function (section, shown, file) {
      const row = line(section, shown);
      file.forEach(function (text, index) {
        if (text !== row.cells[index].textContent) row.cells[index].dataset.csv = text;
      });
      return row;
    };
    const nothing = function (message) {
      head.replaceChildren();
      body.replaceChildren();
      const cell = body.insertRow().insertCell();
      cell.className = "no-data";
      cell.textContent = message;
    };
    const show = function (found) {
      root.FinanceeLandedCostReports.clear();
      setMeta({ title: labels.title, subtitle: "", filters: asking(found), pdfOrientation: "l" });
      if (!found.rows.length) {
        nothing(financeeGettext("No records found"));
        return root.injectToolbar(0);
      }
      const totals = found.totals;
      const chips = make("dl", null, "landed-cost-totals landed-cost-summary");
      chips.id = "landedCostSummary";
      [[labels.vouchers, String(totals.vouchers)], [labels.expense_amount, money(totals.amount)],
       [labels.attached, money(totals.attached)], [labels.remaining, money(totals.remaining)]].forEach(function (pair) {
        const chip = make("div");
        chip.appendChild(make("dt", pair[0]));
        chip.appendChild(make("dd", pair[1]));
        chips.appendChild(chip);
      });
      holder.insertAdjacentElement("afterend", chips);

      sheet.classList.add("landed-cost-report-table");
      head.replaceChildren();
      const titles = head.insertRow();
      columns.forEach(function (name) { titles.appendChild(make("th", name)); });
      body.replaceChildren();
      if (auto) {
        sheet.classList.add("landed-cost-auto-report");
        found.rows.forEach(function (row) { autoRow(body, row, columns); });
        const foot = fill(sheet.createTFoot(), autoTotals(labels, totals), autoTotals(labels, totals, true));
        labelled(foot, columns);
        root.injectToolbar(found.rows.length);
        const said = make("p", labels.auto_note, "landed-cost-muted");
        said.id = "landedCostReportNote";
        sheet.closest(".table-container").insertAdjacentElement("afterend", said);
        return;
      }
      found.rows.forEach(function (row) {
        const shown = reportCells(labels, row);
        shown[1] = linked(shown[1], row.url);
        shown[9] = isolated(shown[9]);
        fill(body, shown, reportCells(labels, row, true));
      });
      fill(sheet.createTFoot(), reportTotals(labels, totals), reportTotals(labels, totals, true));
      root.injectToolbar(found.rows.length);
      const note = make("p", labels.management, "landed-cost-muted");
      note.id = "landedCostReportNote";
      sheet.closest(".table-container").insertAdjacentElement("afterend", note);
    };
    const load = async function () {
      const query = new URLSearchParams(new FormData(form));
      if (!query.get("from") || !query.get("to") || query.get("from") > query.get("to")) {
        return root.Alerts.warning(labels.bad_dates);
      }
      const mine = ++asked;
      root.Alerts.loading(financeeFormat("Loading %(value0)s…", { value0: labels.title }));
      let found = null, message = labels.lookup_failed;
      try {
        const response = await root.fetch(list.data_url + "?" + query, { headers: { Accept: "application/json" } });
        const data = await response.json().catch(function () { return {}; });
        if (response.ok && data.ok) found = data; else if (data.message) message = data.message;
      } catch (error) { /* the message above stands */ }
      root.Alerts.close();
      if (mine !== asked) return;   // another report was chosen meanwhile
      if (found) return show(found);
      if (!sheet.classList.contains("landed-cost-report-table")) nothing(message);
      root.Alerts.error(message);
    };
    form.addEventListener("submit", function (event) { event.preventDefault(); load(); });
    load();
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-landed-cost-bill-panel]").forEach(billPanel);
  });
  // The page's search box hides the report's rows; a row of bills follows the row it belongs to.
  document.addEventListener("input", function (event) {
    if (!event.target || event.target.id !== "tableSearch") return;
    document.querySelectorAll("#reportBody tr[data-detail-row]").forEach(function (detail) {
      const owner = detail.previousElementSibling;
      const toggle = owner && owner.querySelector(".landed-cost-auto-toggle");
      detail.hidden = !toggle || toggle.getAttribute("aria-expanded") !== "true"
        || owner.classList.contains("filtered-out");
    });
  });
})(typeof window !== "undefined" ? window : globalThis);
