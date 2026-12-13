/* Linked expenses beside the reports: the breakdown under a Serial Ledger,
   the panel on a purchase bill and the Linked Expenses report. Everything
   here only reads; the figures come from the server as they are. */
// The shared PDF theme (report_pdf.js) numbers its pages through this global, which each page's own script provides.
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
  function csvText(rows) {
    return rows.map(function (row) { return row.map(csvCell).join(","); }).join("\n");
  }
  // Which Serial Ledger a report address belongs to; undefined for reports that show no purchase cost.
  function serialReport(url) {
    const match = /\/(serial-ledger(?:-sold-flag|-purchase-only)?)\/$/.exec(String(url || ""));
    return match ? match[1] : undefined;
  }

  const api = { money: money, plain: plain, billName: billName, expenseDetail: expenseDetail, serialRows: serialRows,
                targetsText: targetsText, statusText: statusText, sourceText: sourceText,
                REPORT_COLUMNS: REPORT_COLUMNS, reportCells: reportCells, reportTotals: reportTotals,
                csvCell: csvCell, csvText: csvText, serialReport: serialReport };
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
  function download(name, text) {
    const link = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8;" })), download: name,
    });
    document.body.appendChild(link); link.click(); document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
    if (root.FinanceeActivity) root.FinanceeActivity.exported("csv");
  }

  /* ── Under a Serial Ledger ───────────────────────────────────────────── */
  let shownCost = null;   // what the exports add to the ledger
  let asked = 0;
  root.FinanceeLandedCostReports = {
    clear: function () {
      asked += 1;
      shownCost = null;
      const old = document.getElementById("landedCostBreakdown");
      if (old) old.remove();
    },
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
      input.value = wanted;
      const navigate = root[panel.dataset.navigate];
      if (typeof navigate === "function") navigate("current");
    }
    refresh();
  }

  /* ── The Linked Expenses report ──────────────────────────────────────── */
  function reportPage(page) {
    const form = page.querySelector("[data-landed-cost-filters]");
    const output = page.querySelector("[data-landed-cost-report]");
    const chips = page.querySelector("[data-landed-cost-summary]");
    const head = REPORT_COLUMNS.map(function (key) { return labels[key]; });
    let shown = null;
    const allowed = function (feature, sub) {
      return !root.financeeFeatureEnabled || root.financeeFeatureEnabled(feature, sub);
    };
    const context = function () {
      const parts = [labels.period + ": " + shown.from + " – " + shown.to];
      ["party", "status", "bill", "serial"].forEach(function (name) {
        const field = form.elements[name];
        if (field && field.value) {
          parts.push((field.labels && field.labels[0] ? field.labels[0].firstChild.textContent.trim() : name) + ": " +
                     (field.selectedOptions ? field.selectedOptions[0].textContent.trim() : field.value));
        }
      });
      return parts.join(" · ");
    };
    const summary = function () {
      const totals = shown.totals;
      return [[labels.vouchers, String(totals.vouchers)], [labels.expense_amount, money(totals.amount)],
              [labels.attached, money(totals.attached)], [labels.remaining, money(totals.remaining)],
              [labels.in_hand, money(totals.in_hand)], [labels.on_sold, money(totals.on_sold)],
              [labels.on_returned, money(totals.on_returned)]];
    };
    const load = async function () {
      const query = new URLSearchParams(new FormData(form));
      if (!query.get("from") || !query.get("to") || query.get("from") > query.get("to")) {
        return root.Alerts.warning(labels.bad_dates);
      }
      root.Alerts.loading(labels.title);
      let found = null, message = labels.lookup_failed;
      try {
        const response = await root.fetch(config.data_url + "?" + query, { headers: { Accept: "application/json" } });
        const data = await response.json().catch(function () { return {}; });
        if (response.ok && data.ok) found = data; else if (data.message) message = data.message;
      } catch (error) { /* the message above stands */ }
      root.Alerts.close();
      if (!found) return root.Alerts.error(message);
      shown = found;
      chips.replaceChildren();
      summary().forEach(function (pair) {
        const chip = make("div");
        chip.appendChild(make("dt", pair[0]));
        chip.appendChild(make("dd", pair[1]));
        chips.appendChild(chip);
      });
      output.replaceChildren();
      if (!found.rows.length) return output.appendChild(make("p", labels.no_rows, "landed-cost-muted"));
      const built = table(head, "landed-cost-report-table");
      found.rows.forEach(function (row) {
        const cells = reportCells(labels, row);
        cells[1] = linked(cells[1], row.url);
        line(built.body, cells);
      });
      line(built.body, reportTotals(labels, found.totals), true);
      output.appendChild(built.wrapper);
      output.appendChild(make("p", labels.management, "landed-cost-muted"));
    };
    form.addEventListener("submit", function (event) { event.preventDefault(); load(); });
    const pdfButton = page.querySelector("[data-landed-cost-pdf]");
    if (pdfButton) pdfButton.addEventListener("click", function () {
      if (!allowed("pdf_export", "reports") || !root.FinanceePdf || !root.jspdf) return;
      if (!shown || !shown.rows.length) return root.Alerts.warning(labels.nothing_to_export);
      // Grouped amounts, as on the screen; the direction marks around a bill number are for the page only.
      const printed = function (cells) {
        return cells.map(function (cell) { return String(cell).replace(/[\u2066\u2069]/g, ""); });
      };
      const body = shown.rows.map(function (row) { return printed(reportCells(labels, row)); });
      body.push(printed(reportTotals(labels, shown.totals)));
      root.FinanceePdf.save({
        jsPDF: root.jspdf.jsPDF, module: "stock", title: labels.title,
        context: [config.company, context()].filter(Boolean).join(" · "), orient: "l", fontSize: 6.5,
        summary: summary().slice(0, 4), head: head, body: body,
      });
    });
    const csvButton = page.querySelector("[data-landed-cost-csv]");
    if (csvButton) csvButton.addEventListener("click", function () {
      if (!allowed("excel_export")) return;
      if (!shown || !shown.rows.length) return root.Alerts.warning(labels.nothing_to_export);
      const rows = [[labels.title], [context()], [], head];
      shown.rows.forEach(function (row) { rows.push(reportCells(labels, row, true)); });
      rows.push(reportTotals(labels, shown.totals, true));
      download(labels.title.replace(/\s+/g, "_") + "_" + shown.from + "_" + shown.to + ".csv", csvText(rows));
    });
    load();
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-landed-cost-bill-panel]").forEach(billPanel);
    const page = document.querySelector("[data-landed-cost-report-page]");
    if (page) reportPage(page);
  });
})(typeof window !== "undefined" ? window : globalThis);
