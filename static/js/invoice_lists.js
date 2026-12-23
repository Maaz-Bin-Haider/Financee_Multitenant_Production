var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
/* The Sales Invoices and Purchase Bills tabs of Invoices & Bills: the list by date and party, and one document in
   full on the same page. The server sends the figures ready; nothing is worked out here. */
(function (root) {
  "use strict";
  const document = root.document, words = financeeGettext;
  const page = JSON.parse(document.getElementById("invoice-list-data").textContent);
  const sale = page.kind === "sale";
  const at = (id) => document.getElementById(id);
  let shown = null, turn = 0;

  // ── Writing ────────────────────────────────────────────────────────────────
  const money = (value) => Number(value || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const count = (value) => Number(value || 0).toLocaleString("en-US");
  const withCurrency = (value) => `${root.FINANCEE_CURRENCY || "PKR"} ${money(value)}`;
  function day(iso) {
    const date = new Date(`${iso}T00:00:00Z`);
    if (!iso || Number.isNaN(date.getTime())) return iso || "";
    return date.toLocaleDateString(root.financeeDisplayLocale ? root.financeeDisplayLocale() : "en-GB",
      { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }
  // An element with its class, and its text or what it holds. Text is never read as HTML.
  function make(tag, className, ...content) {
    const built = document.createElement(tag);
    if (className) built.className = className;
    built.append(...content.filter((part) => part != null));
    return built;
  }
  function icon(name) {
    const sign = make("i", `fa-solid ${name}`);
    sign.setAttribute("aria-hidden", "true");
    return sign;
  }
  function button(sign, text, act, main) {
    const built = make("button", `invoices-button${main ? " invoices-button-main" : ""}`, icon(sign), text);
    built.type = "button";
    built.addEventListener("click", act);
    return built;
  }
  function link(url, text) {
    const built = make("a", "invoices-link", text);
    built.href = url;
    return built;
  }
  // A name in any script keeps its own direction.
  const name = (text) => make("bdi", "", text || "—");
  function status(key) {
    const pill = make("span", "invoices-status", page.statuses[key] || "—");
    pill.dataset.status = key || "";
    return pill;
  }
  function table(className, heads, rows, foot) {
    const row = (tag, cells) => make("tr", "", ...cells.map((cell, index) => {
      const built = make(tag, heads[index].number ? "invoices-number" : "", cell);
      if (tag === "td") built.dataset.label = heads[index].text;
      return built;
    }));
    const built = make("table", className, make("thead", "", row("th", heads.map((head) => head.text))),
      make("tbody", "", ...rows.map((cells) => (cells instanceof root.Node ? cells : row("td", cells)))));
    if (foot) built.append(make("tfoot", "", row("td", foot)));
    return built;
  }
  async function ask(url) {
    const response = await root.fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
    const answer = await response.json();
    if (!response.ok || !answer.success) throw Object.assign(new Error("refused"), { words: answer.message });
    return answer;
  }
  const reason = (error) => error.words || words("Unable to load. Try again.");

  // ── The list ───────────────────────────────────────────────────────────────
  // Each column: its title, how a row fills it, whether it is a figure and what totals it.
  function columns() {
    return [
      { key: "id", text: words(sale ? "Invoice No." : "Bill No."), plain: (row) => row.id },
      { key: "date", text: words("Date"), plain: (row) => row.date, seen: (row) => day(row.date) },
      { key: "party", text: words(sale ? "Customer" : "Vendor"), plain: (row) => row.party, seen: (row) => name(row.party) },
      { key: "items", text: words("Items"), number: count },
      { key: "pieces", text: words("Pieces"), number: count, total: true },
      { key: "total", text: words("Total"), number: money, total: true },
      { key: "returned", text: words("Returned"), number: money, total: true },
      { key: "net", text: words("Net"), number: money, total: true },
      ...(shown.settled ? [
        { key: "paid", text: words("Paid"), number: money, total: true },
        { key: "due", text: words("Due"), number: money, total: true },
        { key: "status", text: words("Status"), plain: (row) => page.statuses[row.status] || "", seen: (row) => status(row.status) },
      ] : []),
      ...(shown.linked ? [
        { key: "expenses", text: words("Linked expenses"), number: money, total: true },
        { key: "final_cost", text: words("Final cost"), number: money, total: true },
      ] : []),
    ];
  }
  function drawList() {
    const cols = columns(), found = shown.rows;
    at("invoiceExports").hidden = !found.length;
    if (!found.length) {
      const all = !at("invoiceFrom").value && !at("invoiceTo").value;
      at("invoiceCount").textContent = "";
      at("invoiceTable").replaceChildren(make("div", "invoices-empty", icon(sale ? "fa-file-invoice" : "fa-bag-shopping"),
        make("p", "", words(sale ? "No sales invoices found." : "No purchase bills found.")),
        all ? null : button("fa-calendar", words("Search all dates"), () => range("all"))));
      return;
    }
    at("invoiceCount").textContent = shown.count > found.length
      ? financeeFormat("The newest %(shown)s of %(count)s are listed. The totals count all of them.", { shown: count(found.length), count: count(shown.count) })
      : financeeFormat(sale ? "Sales invoices: %(count)s" : "Purchase bills: %(count)s", { count: count(shown.count) });
    const rows = found.map((row) => {
      const cells = cols.map((col) => {
        let content = col.seen ? col.seen(row) : col.number ? (row[col.key] == null ? "—" : col.number(row[col.key])) : String(col.plain(row));
        if (col.key === "id") {
          content = link(`?invoice=${row.id}`, `#${row.id}`);
          content.addEventListener("click", (event) => { if (!event.ctrlKey && !event.metaKey && !event.shiftKey) event.preventDefault(); });
        }
        const cell = make("td", col.number ? "invoices-number" : "", content);
        cell.dataset.label = col.text;
        cell.dataset.column = col.key;
        return cell;
      });
      const built = make("tr", "invoices-row", ...cells);
      built.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || String(root.getSelection ? root.getSelection() : "")) return;
        go(row.id);
      });
      return built;
    });
    const foot = cols.map((col, index) => (index === 0 ? words("Total") : col.total ? col.number(shown.totals[col.key]) : ""));
    at("invoiceTable").replaceChildren(table("invoices-list", cols, rows, foot));
  }
  async function load() {
    const from = at("invoiceFrom").value, to = at("invoiceTo").value;
    if (from && to && from > to) {
      root.Alerts.warning(words("‘From’ is after ‘To’."), { title: words("Check dates") });
      return;
    }
    const mine = ++turn; // the answer to an earlier question is not shown any more
    at("invoiceTable").setAttribute("aria-busy", "true");
    try {
      const answer = await ask(`${page.list_url}?${new root.URLSearchParams({ from, to, q: at("invoiceSearch").value.trim() })}`);
      if (mine !== turn) return;
      shown = { ...answer, from, to, query: at("invoiceSearch").value.trim() };
      drawList();
    } catch (error) {
      if (mine !== turn) return;
      shown = null;
      at("invoiceExports").hidden = true;
      at("invoiceCount").textContent = "";
      at("invoiceTable").replaceChildren(make("div", "invoices-empty", make("p", "", reason(error)),
        button("fa-rotate-right", words("Try again"), load)));
    }
    at("invoiceTable").removeAttribute("aria-busy");
  }
  function range(which) {
    const today = page.to, year = Number(today.slice(0, 4)), month = Number(today.slice(5, 7));
    const text = (y, m, d) => new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10);
    const [from, to] = { this_month: [page.from, today], last_month: [text(year, month - 2, 1), text(year, month - 1, 0)],
      this_year: [`${today.slice(0, 4)}-01-01`, today], all: ["", ""] }[which];
    at("invoiceFrom").value = from;
    at("invoiceTo").value = to;
    pressed(which);
    load();
  }
  function pressed(which) {
    at("invoiceRanges").querySelectorAll("button").forEach((each) => each.setAttribute("aria-pressed", String(each.dataset.range === which)));
  }

  // ── The list on paper and as a file ────────────────────────────────────────
  const title = () => words(sale ? "Sales Invoices" : "Purchase Bills");
  function period() {
    return shown.from || shown.to ? financeeFormat("%(value0)s  to  %(value1)s", { value0: day(shown.from) || "…", value1: day(shown.to) || "…" })
      : words("All dates");
  }
  function savePdf() {
    const cols = columns();
    const cell = (col, row) => (col.key === "date" ? day(row.date) : col.number ? (row[col.key] == null ? "—" : col.number(row[col.key])) : String(col.plain(row) ?? ""));
    const body = shown.rows.map((row) => cols.map((col) => cell(col, row)));
    body.push(cols.map((col, index) => (index === 0 ? words("Total") : col.total ? col.number(shown.totals[col.key]) : "")));
    const partial = shown.count > shown.rows.length ? at("invoiceCount").textContent : "";
    root.FinanceePdf.save({
      jsPDF: root.jspdf.jsPDF, title: title(), module: page.kind, orient: "l",
      context: [page.company, period(), shown.query, partial].filter(Boolean).join("  ·  "),
      head: cols.map((col) => col.text), body,
      columnStyles: Object.fromEntries(cols.map((col, index) => [index, { halign: col.number ? "right" : "left" }])),
      didParseCell: (data) => {
        if (data.section === "head" && cols[data.column.index].number) data.cell.styles.halign = "right";
        if (data.section === "body" && data.row.index === body.length - 1) data.cell.styles.fontStyle = "bold";
      },
    });
  }
  function saveCsv() {
    const cols = columns();
    // A name that begins like a formula is kept as text by a spreadsheet.
    const safe = (value) => (typeof value === "string" && /^[=+\-@\t\r]/.test(value) ? `'${value}` : value);
    const write = (value) => `"${String(safe(value) ?? "").replace(/"/g, '""')}"`;
    const lines = [cols.map((col) => col.text), ...shown.rows.map((row) => cols.map((col) => (col.number ? row[col.key] : col.plain(row)))),
      cols.map((col, index) => (index === 0 ? words("Total") : col.total ? shown.totals[col.key] : ""))];
    const file = new root.Blob(["\ufeff" + lines.map((line) => line.map(write).join(",")).join("\n")], { type: "text/csv;charset=utf-8;" });
    const saved = document.createElement("a");
    saved.href = root.URL.createObjectURL(file);
    saved.download = `${sale ? "Sales_Invoices" : "Purchase_Bills"}_${root.financeeToday()}.csv`;
    document.body.append(saved);
    saved.click();
    saved.remove();
    root.URL.revokeObjectURL(saved.href);
    if (root.FinanceeActivity) root.FinanceeActivity.exported("csv");
  }

  // ── One document ───────────────────────────────────────────────────────────
  const asked = () => root.FinanceeRecordLink.number(new root.URLSearchParams(root.location.search).get("invoice"));
  function go(number) {
    root.history.pushState({ fromList: true }, "", `${root.location.pathname}?invoice=${number}`);
    follow();
  }
  function back() {
    if (root.history.state && root.history.state.fromList) { root.history.back(); return; }
    root.history.replaceState(null, "", root.location.pathname);
    follow();
  }
  // What the address asks for: one document, or the list as it was left.
  async function follow() {
    const number = asked(), box = at("invoiceDocument");
    at("invoiceList").hidden = Boolean(number);
    box.hidden = !number;
    if (!number) {
      box.replaceChildren();
      if (!shown) load();
      return;
    }
    const heading = () => make("div", "invoices-actions", button("fa-arrow-left", words("Back to the list"), back));
    box.replaceChildren(heading(), make("p", "invoices-note", words("Loading…")));
    try {
      const { document: found } = await ask(page.document_url.replace(/0\/$/, `${number}/`));
      if (asked() !== number) return;
      drawDocument(box, heading(), found);
    } catch (error) {
      if (asked() === number) box.replaceChildren(heading(), make("div", "invoices-card invoices-empty", make("p", "", reason(error))));
    }
  }
  function fact(label, value, sign) {
    const built = make("div", "invoices-fact", make("dt", "", label), make("dd", "", value));
    if (sign != null && Number(sign) < 0) built.classList.add("invoices-loss");
    return built;
  }
  function serials(line) {
    const chips = line.serials.map((piece) => {
      const chip = make("li", piece.returned ? "invoices-serial invoices-serial-returned" : "invoices-serial", make("bdi", "", piece.serial),
        piece.comment ? make("small", "", piece.comment) : null, piece.returned ? make("small", "", words("Returned")) : null);
      return chip;
    });
    return chips.length ? make("ul", "invoices-serials", ...chips) : null;
  }
  function part(sign, text, ...content) {
    return make("section", "invoices-card", make("h3", "", icon(sign), text), ...content);
  }
  const wide = (built) => make("div", "invoices-table", built);
  function drawDocument(box, actions, found) {
    const doc = found;
    if (page.edit_url) {
      const edit = make("a", "invoices-button", icon("fa-pen-to-square"), make("span", "", words("Edit")));
      edit.href = `${page.edit_url}?invoice=${doc.id}`;
      actions.append(edit);
    }
    if (page.document_pdf) actions.append(button("fa-file-pdf", words("Download PDF"), () => print(doc), true));

    const heading = make("header", "invoices-document", make("div", "", make("h2", "", `${words(sale ? "Sales invoice" : "Purchase bill")} #${doc.id}`),
      make("p", "", name(doc.party), " · ", day(doc.date), doc.created_by ? ` · ${financeeFormat("Entry by %(name)s", { name: doc.created_by })}` : null)),
      doc.status ? status(doc.status) : null);
    const facts = make("dl", "invoices-facts", fact(words("Total"), withCurrency(doc.total)),
      Number(doc.returned) ? fact(words("Returned"), withCurrency(doc.returned)) : null,
      Number(doc.returned) ? fact(words("Net"), withCurrency(doc.net)) : null,
      doc.paid != null ? fact(words("Paid"), withCurrency(doc.paid)) : null,
      doc.due != null ? fact(words("Due"), withCurrency(doc.due)) : null,
      doc.expenses != null ? fact(words("Linked expenses"), withCurrency(doc.expenses)) : null,
      doc.expenses != null ? fact(words("Final cost"), withCurrency(doc.final_cost)) : null,
      doc.cost != null ? fact(words("Cost"), withCurrency(doc.cost)) : null,
      doc.profit != null ? fact(words("Profit"), withCurrency(doc.profit), doc.profit) : null);

    const profit = doc.profit != null, back_ = Number(doc.returned) > 0;
    const heads = [{ text: words("Item") }, { text: words("Quantity"), number: true }, { text: words("Unit price"), number: true },
      { text: words("Amount"), number: true }, ...(back_ ? [{ text: words("Returned"), number: true }] : []),
      ...(profit ? [{ text: words("Cost"), number: true }, { text: words("Profit"), number: true }] : [])];
    const lines = doc.lines.map((line) => [
      make("div", "", make("strong", "", name(line.item_name)), line.note ? make("p", "invoices-note", make("bdi", "", line.note)) : null, serials(line)),
      count(line.qty), money(line.unit_price), money(line.amount), ...(back_ ? [line.returned ? count(line.returned) : "—"] : []),
      ...(profit ? [money(line.cost), money(line.profit)] : [])]);
    const parts = [part("fa-list", words("Items"), wide(table("invoices-lines", heads, lines)),
      profit && back_ ? make("p", "invoices-note", words("Cost and profit are for the pieces that did not come back.")) : null)];

    if (doc.returns.length) {
      parts.push(part("fa-rotate-left", words("Returns"), wide(table("", [{ text: words("Return No.") }, { text: words("Date") }, { text: words("Item") },
        { text: words("Pieces"), number: true }, { text: words("Amount"), number: true }],
        doc.returns.flatMap((each) => each.lines.map((line) => [`#${each.id}`, day(each.date),
          make("div", "", name(line.item_name), line.serials.length ? make("p", "invoices-note", make("bdi", "", line.serials.join(", "))) : null),
          count(line.qty), money(line.amount)]))))));
    }
    const paid = doc.walk_in.map((each) => [each.method === "bank" ? name(each.bank_name) : words("Cash"), day(doc.date), each.reference || "—", money(each.amount)])
      .concat((doc.payments || []).map((each) => [link(each.url, `${each.name} #${each.id}`), day(each.date) || "—", each.reference || "—", money(each.amount)]));
    if (paid.length || (doc.payments && doc.status && !["cash", "unverified"].includes(doc.status))) {
      parts.push(part("fa-link", words("Payments applied"), paid.length ? wide(table("", [{ text: words("Payment") }, { text: words("Date") },
        { text: words("Reference") }, { text: words("Amount"), number: true }], paid)) : make("p", "invoices-note", words("No payment is applied yet."))));
    }
    if (doc.status === "unverified") {
      parts.push(make("p", "invoices-note", words("Entered before invoice allocation was switched on, so what was paid on it is not known here.")));
    }
    if (doc.linked && doc.linked.length) {
      parts.push(part("fa-boxes-stacked", words("Linked expenses"), wide(table("", [{ text: words("Expense") }, { text: words("Voucher") },
        { text: words("Date") }, { text: words("Amount"), number: true }], doc.linked.map((each) => [name(each.expense_party),
        each.url && each.voucher_kind !== "charge" ? link(each.url, each.reference_no || `#${each.voucher_id}`) : each.reference_no || `#${each.voucher_id}`,
        day(each.posted_on), money(each.amount)]))),
        make("p", "invoices-note", words("Final cost is a management figure. The Inventory account and cost of goods sold stay at purchase cost."))));
    }
    const files = Object.values(doc.files || {});
    if (files.length) {
      parts.push(part("fa-paperclip", words("Attached files"), make("ul", "invoices-files", ...files.map((file) => {
        const see = link(file.preview_url, make("bdi", "", file.file_name)), take = link(file.download_url, words("Download"));
        see.target = "_blank";
        see.rel = "noopener";
        return make("li", "", icon(file.content_type === "application/pdf" ? "fa-file-pdf" : "fa-image"), see, take);
      }))));
    }
    if (doc.description) parts.push(part("fa-align-left", words("Description"), make("p", "invoices-words", doc.description)));
    box.replaceChildren(actions, make("div", "invoices-card", heading, facts), ...parts);
  }

  // ── The document's own PDF, the one its entry screen makes ─────────────────
  async function print(doc) {
    try {
      if (sale) await printSale(doc); else printBill(doc);
    } catch (error) {
      root.console.error(error);
      root.Alerts.error(words("The PDF could not be made. Check your connection and try again."));
      return;
    }
    if (root.FinanceeActivity) root.FinanceeActivity.exported("pdf");
  }
  async function printSale(doc) {
    const details = await ask(`/sale/invoice-pdf/?party=${encodeURIComponent(doc.party)}`);
    const notes = doc.pdf_notes || { note: "", texts: [] };
    root.SaleInvoicePdf.build(root.jspdf.jsPDF, {
      id: String(doc.id), date: doc.date, currency: root.FINANCEE_CURRENCY || "PKR", total: Number(doc.total).toFixed(2), quantity: String(doc.pieces),
      company: details.company, customer: { name: doc.party, ...details.customer }, note: notes.note, texts: notes.texts,
      items: doc.lines.map((line) => ({ name: line.item_name, price: Number(line.unit_price), qty: line.qty, amount: Number(line.amount),
        serials: line.note ? [line.note] : line.serials.map((piece) => piece.serial), ownLines: Boolean(line.note) })),
      payments: doc.walk_in.map((each) => ({ label: [each.method === "bank" ? each.bank_name : words("Cash"), each.reference].filter(Boolean).join("\n"),
        amount: each.amount })),
    }).save(`Sale_Invoice_${doc.id}.pdf`);
  }
  function printBill(doc) {
    const currency = root.FINANCEE_CURRENCY || "PKR";
    root.PurchaseInvoicePdf.build(root.jspdf.jsPDF, {
      id: String(doc.id), date: doc.date, vendor: doc.party, currency, total: Number(doc.total).toFixed(2), quantity: String(doc.pieces),
      items: doc.lines.map((line, index) => ({ no: index + 1, name: line.item_name, price: Number(line.unit_price), qty: line.qty,
        subtotal: Number(line.amount), serials: line.serials.map((piece) => ({ sn: piece.serial, cmt: piece.comment })) })),
      shipping: doc.shipping ? { text: `${doc.shipping.label}  ${currency} ${money(doc.shipping.total)}`, note: doc.shipping.note } : null,
    }).save(`Purchase_Invoice_${doc.id}.pdf`);
  }

  // ── On the page ────────────────────────────────────────────────────────────
  at("invoiceFrom").value = page.from;
  at("invoiceTo").value = page.to;
  at("invoiceFilters").addEventListener("submit", (event) => { event.preventDefault(); load(); });
  ["invoiceFrom", "invoiceTo"].forEach((id) => at(id).addEventListener("change", () => pressed("")));
  at("invoiceRanges").addEventListener("click", (event) => {
    const chosen = event.target.closest("button");
    if (chosen) range(chosen.dataset.range);
  });
  // Absent while the company has these files switched off.
  if (at("invoicePdf")) at("invoicePdf").addEventListener("click", savePdf);
  if (at("invoiceCsv")) at("invoiceCsv").addEventListener("click", saveCsv);
  root.addEventListener("popstate", follow);
  document.addEventListener("DOMContentLoaded", follow);
})(window);
