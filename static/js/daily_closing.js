/* ============================================================
   DAILY CLOSING

   One day of the company: its cash, its sales and profit, what it
   had and owed when the day ended, and the cash somebody counted.
   Every figure and every rule is the server's (daily_closing/views.py,
   tenancy/sql/add_daily_closing.sql). This only words them, on the
   page, in the PDF and in the CSV, from the same lines.

   The phone app has this script make its two files as well (file and
   list, asked by mobile_app/lib/closing.dart), so both are the same.
   ============================================================ */
(function (root) {
  "use strict";

  const t = (text) => (typeof root.gettext === "function" ? root.gettext(text) : text);
  const words = (text, values) => t(text).replace(/%\((\w+)\)s/g, (_, key) => String(values[key]));
  const html = (text) => String(text ?? "").replace(/[&<>"']/g, (sign) => `&#${sign.charCodeAt(0)};`);
  const locale = () => (root.financeeDisplayLocale ? root.financeeDisplayLocale() : "en-GB");

  // ── Amounts, in hundredths, and dates ──

  const cents = (value) => Math.round((parseFloat(value) || 0) * 100);
  const size = (hundredths, digits) => (Math.abs(hundredths) / 100).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: 2 });
  /* On the page without empty hundredths, 1,234 or −320.50; in a file always with them, 1,234.00 or -320.50. */
  const exact = (hundredths) => `${hundredths < 0 ? "−" : ""}${size(hundredths, hundredths % 100 ? 2 : 0)}`;
  const full = (hundredths) => `${hundredths < 0 ? "-" : ""}${size(hundredths, 2)}`;
  const bare = (hundredths) => full(hundredths).replace(/,/g, "");

  const dated = (iso, how) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(locale(), { timeZone: "UTC", ...how });
  const dayName = (iso) => dated(iso, { day: "2-digit", month: "short", year: "numeric" });
  const later = (iso, days) => new Date(Date.parse(`${iso}T00:00:00Z`) + days * 86400000).toISOString().slice(0, 10);
  /* By the server's clock, as it is written, wherever it is read. */
  const moment = (at) => new Date(`${at.slice(0, 19)}Z`).toLocaleString(locale(), {
    timeZone: "UTC", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });

  // ── Words ──

  const CAME = {
    sales: () => t("Cash sales"), customers: () => t("Received from customers"), vendors: () => t("Received from vendors"),
    expenses: () => t("Expenses given back"), banks: () => t("Taken out of the bank"), owner: () => t("Put in by the owner"),
    purchase_returns: () => t("Given back by vendors"), opening: () => t("Opening cash"),
  };
  const WENT = {
    vendors: () => t("Paid to vendors"), customers: () => t("Paid to customers"), expenses: () => t("Expenses"),
    purchases: () => t("Cash purchases"), banks: () => t("Put into the bank"), owner: () => t("Taken by the owner"),
    sale_returns: () => t("Given back for returns"), opening: () => t("Opening cash"),
  };
  const KINDS = {
    sale: () => t("Sale"), sale_return: () => t("Sale Return"), purchase: () => t("Purchase"), purchase_return: () => t("Purchase Return"),
    receipt: () => t("Receipt"), payment: () => t("Payment"), contra: () => t("Contra Entry"), opening_stock: () => t("Opening Stock"),
    opening_cash: () => t("Opening Cash"), owner_equity: () => t("Owner Equity"),
  };
  const CHANGES = { added: () => t("Added later"), changed: () => t("Changed"), deleted: () => t("Taken off this day") };
  const FIGURES = {
    opening: () => t("Cash in the morning"), expected: () => t("Cash should be"), sales: () => t("Net sales"),
    cost: () => t("Cost of the goods sold"), expenses: () => t("Expenses"), profit: () => t("Profit of the day"),
    difference: () => t("Short or extra"),
  };
  const STATES = {
    open: { name: () => t("Not closed"), tone: "" }, closed: { name: () => t("Closed"), tone: "good" },
    changed: { name: () => t("Changed after closing"), tone: "warn" }, earlier: { name: () => t("Morning cash changed"), tone: "info" },
  };

  /* What was counted against what should be there: how it is said, its size and its tone. */
  function gap(hundredths) {
    if (hundredths === 0) return { name: t("The cash is right"), cents: 0, tone: "good" };
    return hundredths < 0 ? { name: t("Cash short"), cents: -hundredths, tone: "bad" }
      : { name: t("Cash extra"), cents: hundredths, tone: "warn" };
  }
  const gapText = (hundredths) => { const one = gap(hundredths); return one.cents ? `${one.name}: ${exact(one.cents)}` : one.name; };

  const closedBy = (closing) => (closing.by ? words("Closed by %(name)s", { name: closing.by }) : t("Closed"));
  const entryName = (one) => (KINDS[one.kind] ? `${KINDS[one.kind]()} ${one.number}` : one.what || t("Other entry"));

  // ── The report as lines ──

  /* What was counted, under the cash that should be there. A line without an amount is only said, and one that
     is `filed` only in the files: the page says it above. */
  function counted({ closing }, line) {
    if (!closing) return [line(t("This day is not closed yet"), null, { filed: true })];
    const left = gap(cents(closing.difference_now)), tone = left.tone;
    return [line(t("Counted cash"), cents(closing.counted), { about: `${closedBy(closing)} · ${moment(closing.at)}` }),
      line(left.name, left.cents || null, { sum: true, tone }),
      ...(closing.note ? [line(`${t("Note")}: ${closing.note}`, null)] : [])];
  }

  /* Its parts: {key, title, lines: [{name, cents, about, under, sum, tone}]}. What this person may not see is not in it. */
  function parts(report) {
    const { cash, sales, profit, balances } = report, line = (name, amount, more) => ({ name, cents: amount, ...more });
    const list = (names, lines, sign) => lines.map(({ kind, amount }) =>
      line((names[kind] || (() => t("Other")))(), sign * cents(amount), { under: true }));
    const found = [{ key: "cash", title: t("Cash drawer"), lines: [
      line(t("Cash in the morning"), cents(cash.opening)),
      line(t("Money in"), cents(cash.total_in), { sum: true }), ...list(CAME, cash.in, 1),
      line(t("Money out"), -cents(cash.total_out), { sum: true }), ...list(WENT, cash.out, -1),
      line(t("Cash should be"), cents(cash.expected), { sum: true }), ...counted(report, line),
    ] }, { key: "sales", title: profit ? t("Sales and profit") : t("Sales"), lines: [
      line(t("Cash sales"), cents(sales.cash)),
      ...(cents(sales.into_bank) ? [line(t("Of this, paid into the bank"), cents(sales.into_bank), { under: true })] : []),
      line(t("Credit sales"), cents(sales.credit)),
      line(t("Returns"), -cents(sales.returns)),
      line(t("Net sales"), cents(sales.net), { sum: true }),
      ...(profit ? [line(t("Cost of the goods sold"), -cents(profit.cost)), line(t("Expenses"), -cents(profit.expenses)),
        line(t("Profit of the day"), cents(profit.profit), { sum: true })] : []),
    ] }];
    const had = [["banks", t("In the banks")], ["customers", t("Customers owe you")], ["vendors", t("You owe vendors")], ["stock", t("Stock at cost")]]
      .filter(([key]) => key in balances).map(([key, name]) => line(name, cents(balances[key])));
    if (had.length) found.push({ key: "balances", title: t("At the end of the day"), lines: had });
    return found;
  }

  /* The figures that are not those of the closing any more: [name, before, now]. */
  function moved(report) {
    const { closing } = report, figures = report.moved.map((one) => [FIGURES[one.figure](), cents(one.before), cents(one.now)]);
    if (closing && cents(closing.difference) !== cents(closing.difference_now)) {
      figures.push([FIGURES.difference(), cents(closing.difference), cents(closing.difference_now)]);
    }
    return figures;
  }

  /* How the day stands, in one sentence or two. */
  function standing(report) {
    const { state, closing, changes } = report, by = closing && [closedBy(closing), moment(closing.at)].join(" · ");
    if (state === "open") return { tone: "", icon: "lock-open", title: t("This day is not closed yet"), text: "" };
    if (state === "closed") return { tone: "good", icon: "circle-check", title: by, text: closing.note || "" };
    if (state === "earlier") {
      return { tone: "info", icon: "circle-info", title: t("The cash in the morning has changed since this day was closed"),
        text: `${t("An entry of an earlier day was saved, changed or deleted.")} ${by}` };
    }
    return { tone: "warn", icon: "triangle-exclamation", title: t("Changed after closing"), text: `${changes.length === 1
      ? t("One entry of this day was saved, changed or deleted after it was closed.")
      : words("%(count)s entries of this day were saved, changed or deleted after it was closed.", { count: changes.length })} ${by}` };
  }

  // ── The files ──

  const COLOURS = { cash: [5, 150, 105], sales: [37, 99, 235], balances: [100, 116, 139], changes: [180, 83, 9] };

  /* A line of a file, with who counted it. */
  const named = ({ name, about }) => (about ? `${name} (${about})` : name);

  /* The PDF: {title, day, tables: [{head, rows, colour}]}. */
  function statement(report) {
    const bold = { fontStyle: "bold" }, right = { halign: "right" };
    const amount = (hundredths, style) => ({ content: hundredths === null ? "" : full(hundredths), styles: { ...right, ...style } });
    const head = (...names) => names.map((name, at) => (at ? { content: name, styles: right } : name));
    const tables = parts(report).map((part) => ({ colour: COLOURS[part.key], head: head(part.title, t("Amount")),
      rows: part.lines.map((line) => (line.sum ? [{ content: named(line), styles: bold }, amount(line.cents, bold)]
        : [line.under ? `      ${line.name}` : named(line), amount(line.cents)])) }));
    if (report.state === "changed" || report.state === "earlier") {
      tables.push({ colour: COLOURS.changes, head: head(t("Changed after closing"), t("At closing"), t("Now")), rows: [
        ...report.changes.map((one) => [[entryName(one), one.party, CHANGES[one.change]()].filter(Boolean).join(" · "),
          ...[one.before, one.now].map((value) => amount(value === null ? null : cents(value)))]),
        ...moved(report).map(([name, before, now]) => [name, amount(before), amount(now)]),
      ] });
    }
    return { title: t("Daily Closing"), day: report.date, tables };
  }

  /* The CSV, as rows of cells. A name that a spreadsheet would take for a formula is only text. */
  function sheet(report) {
    const text = (value) => (/^\s*[=+@\-]/.test(value) ? `'${value}` : value), money = (value) => (value === null ? "" : bare(value));
    const rows = [[t("Daily Closing"), report.date], []];
    for (const part of parts(report)) {
      rows.push([part.title, t("Amount")], ...part.lines.map((line) => [text(named(line)), money(line.cents)]), []);
    }
    if (report.state === "changed" || report.state === "earlier") {
      rows.push([t("Changed after closing"), t("At closing"), t("Now")],
        ...report.changes.map((one) => [text([entryName(one), one.party, CHANGES[one.change]()].filter(Boolean).join(" · ")),
          ...[one.before, one.now].map((value) => money(value === null ? null : cents(value)))]),
        ...moved(report).map(([name, before, now]) => [name, money(before), money(now)]), []);
    }
    return rows.slice(0, -1);
  }

  const csv = (rows) => rows.map((row) => row.map((cell) => `"${cell.replace(/"/g, '""')}"`).join(",")).join("\n");

  /* The amounts of every table stand below each other. */
  const columns = (head) => Object.fromEntries(head.slice(1).map((_, at) => [at + 1, { cellWidth: 36 }]));

  function pdf(JsPDF, { title, day, tables }, company) {
    const doc = new JsPDF();
    if (root.FinanceePdfText) root.FinanceePdfText.attach(doc);
    doc.setFontSize(15); doc.text(title, 14, 18);
    const room = 174 - doc.getTextWidth(title);
    doc.setFontSize(11); doc.text(doc.splitTextToSize(company, room)[0], 196, 18, { align: "right" });
    doc.setFontSize(10); doc.text(dayName(day), 14, 25);
    tables.forEach(({ head, rows, colour }, at) => doc.autoTable({
      startY: at ? doc.lastAutoTable.finalY + 5 : 31, head: [head], body: rows, theme: "grid",
      headStyles: { fillColor: colour }, styles: { fontSize: 9, cellPadding: 1.4 }, columnStyles: columns(head),
    }));
    return doc;
  }

  /* Each file from the server's answer alone, for the phone app. */
  const file = (JsPDF, one, company) => pdf(JsPDF, statement(one), company);
  const list = (one) => csv(sheet(one));

  const api = { cents, exact, full, parts, moved, standing, statement, sheet, csv, pdf, gap, file, list };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.FinanceeDailyClosing = api;

  // ── The page ──

  const $ = (id) => document.getElementById(id);
  const DAY = /^\d{4}-\d{2}-\d{2}$/;
  let report = null, turn = 0;

  const today = () => report?.today || root.financeeToday();

  async function read(address) {
    const response = await fetch(address, { headers: { "X-Requested-With": "XMLHttpRequest" } });
    const said = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(said.message || t("Could not load the report."));
    return said;
  }

  function trouble(text) {
    $("dcTrouble").hidden = !text;
    $("dcTrouble").textContent = text || "";
  }

  const lineOf = ({ name, cents: value, about, under, sum, tone }) =>
    `<div class="dc-line${under ? " dc-under" : ""}${sum ? " dc-sum" : ""}${tone ? ` dc-is-${tone}` : ""}"><span>${html(name)}`
    + `${about ? `<small>${html(about)}</small>` : ""}</span>${value === null ? "" : `<b dir="ltr">${exact(value)}</b>`}</div>`;
  const card = (title, inside) => `<section class="dc-card"><h3>${html(title)}</h3>${inside}</section>`;
  const tile = (name, value, about, tone = "") =>
    `<div class="dc-tile${tone && ` dc-is-${tone}`}"><span>${html(name)}</span><b dir="ltr">${html(value)}</b><small>${html(about)}</small></div>`;
  const figure = (value, column) => `<td class="dc-num" data-column="${html(column)}"><span dir="ltr">${value === null ? "—" : exact(cents(value))}</span></td>`;

  function tiles() {
    const { sales, profit, cash, closing } = report, left = closing && gap(cents(closing.difference_now));
    return `<div class="dc-tiles">${[
      tile(t("Net sales"), exact(cents(sales.net)), words("Invoices: %(count)s", { count: sales.invoices })),
      profit ? tile(t("Profit of the day"), exact(cents(profit.profit)), t("After costs and expenses")) : "",
      tile(t("Cash should be"), exact(cents(cash.expected)), t("In the drawer when the day ends")),
      left ? tile(left.name, left.cents ? exact(left.cents) : exact(cents(closing.counted)),
        words("Counted: %(amount)s", { amount: exact(cents(closing.counted)) }), left.tone)
        : tile(t("Counted cash"), "—", t("Not counted yet")),
    ].join("")}</div>`;
  }

  function changed() {
    if (report.state !== "changed" && report.state !== "earlier") return "";
    const head = (first) => `<thead><tr>${[first, t("Party"), t("What happened")].map((name) => `<th>${html(name)}</th>`).join("")}`
      + `${[t("At closing"), t("Now")].map((name) => `<th class="dc-num">${html(name)}</th>`).join("")}</tr></thead>`;
    const entries = report.changes.map((one) => `<tr><td>${one.url ? `<a href="${html(one.url)}">${html(entryName(one))}</a>` : html(entryName(one))}</td>`
      + `<td class="dc-party">${html(one.party || "—")}</td><td><span class="dc-pill dc-warn">${html(CHANGES[one.change]())}</span></td>`
      + `${figure(one.before, t("At closing"))}${figure(one.now, t("Now"))}</tr>`).join("");
    const figures = moved(report).map(([name, before, now]) => `<tr><td colspan="3">${html(name)}</td>`
      + [[before, t("At closing")], [now, t("Now")]].map(([value, column]) =>
        `<td class="dc-num" data-column="${html(column)}"><span dir="ltr">${exact(value)}</span></td>`).join("") + "</tr>").join("");
    return card(t("What is different now"), `<div class="dc-scroll"><table class="dc-table dc-changes">${head(t("Entry"))}<tbody>${entries}${figures}</tbody></table></div>`);
  }

  function counts() {
    if (!report.earlier_counts.length) return "";
    return card(t("Earlier counts of this day"), report.earlier_counts.map((one) => {
      const left = gap(cents(one.difference));
      return `<div class="dc-line dc-is-${left.tone}"><span>${html([closedBy(one), moment(one.at)].join(" · "))}${one.note ? `<br><small>${html(one.note)}</small>` : ""}</span>`
        + `<b>${html(words("Counted: %(amount)s", { amount: exact(cents(one.counted)) }))} · ${html(gapText(cents(one.difference)))}</b></div>`;
    }).join(""));
  }

  function draw() {
    const stands = standing(report), [cash, ...others] = parts(report).map((part) => card(part.title, part.lines.filter((line) => !line.filed).map(lineOf).join("")));
    $("dcParts").hidden = false;
    $("dcCash").innerHTML = cash;
    $("dcOthers").innerHTML = others.join("");
    $("dcCounts").innerHTML = counts();
    $("dcReport").innerHTML = `<div class="dc-note${stands.tone && ` dc-${stands.tone}`}"><i class="fa-solid fa-${stands.icon}" aria-hidden="true"></i>`
      + `<div><strong>${html(stands.title)}</strong>${html(stands.text)}</div></div>`
      + tiles() + changed();
    $("dcDate").value = report.date;
    $("dcAfter").disabled = report.date >= today();
    if ($("dcCount")) {
      $("dcCount").hidden = report.date > today();
      $("dcCountTitle").textContent = report.closing ? t("Count again") : t("Count the cash");
      $("dcCloseText").textContent = report.closing ? t("Save the new count") : t("Close the day");
      left();
    }
  }

  /* What is short or extra while it is typed. The server says it again when the day is closed. */
  function left() {
    const typed = $("dcCounted").value.trim(), one = typed && gap(cents(typed) - cents(report.cash.expected));
    $("dcGap").className = `dc-gap${one ? ` dc-is-${one.tone}` : ""}`;
    $("dcGap").textContent = one ? gapText(cents(typed) - cents(report.cash.expected)) : "";
  }

  function drawDays({ month, days }) {
    $("dcMonth").textContent = dated(`${month}-01`, { month: "long", year: "numeric" });
    $("dcDays").innerHTML = days.map((one) => {
      const state = STATES[one.state], over = one.difference === null ? null : gap(cents(one.difference));
      return `<tr class="${one.date === report?.date ? "dc-here" : ""}${one.at ? "" : " dc-uncounted"}"><td><button type="button" class="dc-open" data-day="${one.date}">${html(dayName(one.date))}</button></td>`
        + `<td><span class="dc-pill${state.tone && ` dc-${state.tone}`}">${html(state.name())}</span></td>${figure(one.expected, t("Cash should be"))}${figure(one.counted, t("Counted cash"))}`
        + `<td class="dc-num dc-left${over ? ` dc-is-${over.tone}` : ""}">${over ? html(gapText(cents(one.difference))) : "—"}</td>`
        + `<td class="dc-who">${one.at ? `${html(one.by || "—")}<small>${html(moment(one.at))}</small>` : "—"}</td></tr>`;
    }).join("") || `<tr><td colspan="6" class="dc-wait">${html(t("No entries in this month"))}</td></tr>`;
  }

  /* The day and the days of its month. An older answer never writes over a newer one. */
  async function open(day) {
    const mine = ++turn;
    $("dcReport").setAttribute("aria-busy", "true");
    try {
      const [found, days] = await Promise.all([read(`/daily-closing/api/day/?date=${day}`), read(`/daily-closing/api/days/?date=${day}`)]);
      if (mine !== turn) return;
      if (report?.date !== found.date && $("dcCount")) $("dcCount").reset();
      report = found;
      trouble("");
      draw();
      drawDays(days);
      root.history.replaceState(null, "", found.date === found.today ? root.location.pathname : `?date=${found.date}`);
    } catch (error) {
      if (mine === turn) { trouble(error.message); if (!report) $("dcReport").innerHTML = ""; }
    } finally {
      if (mine === turn) $("dcReport").setAttribute("aria-busy", "false");
    }
  }

  async function close(event) {
    event.preventDefault();
    if (!report) return;
    const typed = $("dcCounted").value.trim(), over = gapText(cents(typed) - cents(report.cash.expected));
    const sure = await Alerts.confirm({
      title: words("Close %(day)s?", { day: dayName(report.date) }), icon: "question",
      html: [`${t("Cash should be")}: ${exact(cents(report.cash.expected))}`,
        words("Counted: %(amount)s", { amount: exact(cents(typed)) }), over].map(html).join("<br>"),
      confirmText: report.closing ? t("Save the new count") : t("Close the day"),
    });
    if (!sure) return;
    const day = report.date;
    try {
      const response = await SaveOnce.fetch("/daily-closing/api/close/", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "" },
        body: JSON.stringify({ date: day, counted: typed, expected: report.cash.expected, note: $("dcNote").value.trim() }),
      });
      const said = await response.json().catch(() => ({}));
      if (response.ok && said.status === "success") {
        $("dcCount").reset();
        Alerts.success(gapText(cents(said.difference)), { title: words("%(day)s is closed", { day: dayName(day) }) });
      } else {
        Alerts.error(said.message || t("Could not save."));
      }
    } catch (error) {
      Alerts.error(t("Could not reach the server. Check the connection and try again."));
    }
    open(day);
  }

  function saved(kind, make) {
    if (!report) return;
    try { make(`daily_closing_${report.date}.${kind}`); } catch (error) { Alerts.error(t("The PDF could not be made. Check your connection and try again.")); return; }
    root.FinanceeActivity?.exported(kind);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const company = JSON.parse($("dc-company").textContent) || "";
    $("dcBefore").addEventListener("click", () => open(later($("dcDate").value || today(), -1)));
    $("dcAfter").addEventListener("click", () => open(later($("dcDate").value || today(), 1)));
    $("dcToday").addEventListener("click", () => open(today()));
    $("dcDate").addEventListener("change", () => { if ($("dcDate").value) open($("dcDate").value); });
    $("dcDays").addEventListener("click", (event) => {
      const day = event.target.closest("[data-day]")?.dataset.day;
      if (day) { open(day); $("dc").scrollIntoView({ behavior: "smooth" }); }
    });
    $("dcCounted")?.addEventListener("input", () => { if (report) left(); });
    $("dcCount")?.addEventListener("submit", close);
    $("dcPdf")?.addEventListener("click", () => saved("pdf", (name) => pdf(root.jspdf.jsPDF, statement(report), company).save(name)));
    $("dcCsv")?.addEventListener("click", () => saved("csv", (name) => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob(["\ufeff", csv(sheet(report))], { type: "text/csv;charset=utf-8;" }));
      link.download = name;
      link.click();
      URL.revokeObjectURL(link.href);
    }));
    const asked = new URLSearchParams(root.location.search).get("date");
    open(DAY.test(asked || "") ? asked : root.financeeToday());
  });
})(typeof window !== "undefined" ? window : globalThis);
