var financeeFormat = function (message, values) { return financeeGettext(message).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); }); };
var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };
var financeeHtml = function (message) { return financeeGettext(message).replace(/[&<>"']/g, function (ch) { return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]; }); };
// ============================================================
// Month-End Close — section script
// Records each month's earned profit (Sales − COGS − Expenses)
// into Retained Earnings, and keeps a month-by-month log.
// Withdrawals are done from the Owner Equity page.
// ============================================================

const MC_API = {
  overview: "/month-close/api/overview/",
  preview:  "/month-close/api/preview/",
  close:    "/month-close/api/close/",
  reverse:  "/month-close/api/reverse/",
};

function mcCsrf() {
  return document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "";
}

let _mcClosed = [];
let _mcTotals = { total_closed_profit: 0, retained_earnings_balance: 0 };

function mcFmt(n) {
  return (parseFloat(n) || 0).toLocaleString("en-PK", {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  });
}

// year + month (1-12) -> "June 2026"
function mcMonthName(year, month) {
  const d = new Date(Number(year), Number(month) - 1, 1);
  if (isNaN(d)) return `${month}/${year}`;
  return d.toLocaleString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"), { month: "long", year: "numeric" });
}

function mcDate(ts) {
  if (!ts) return "—";
  const d = new Date(ts);
  return isNaN(d) ? String(ts).slice(0, 10) : d.toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"));
}

function mcProfitCell(value) {
  const v = parseFloat(value) || 0;
  const cls = v < 0 ? "mc-amt-neg" : "mc-amt-pos";
  const sign = v < 0 ? "−" : "";
  return `<span class="mc-amt ${cls}">${sign}${mcFmt(Math.abs(v))}</span>`;
}

// A month is closed from its last day, when its profit is known.
function mcLastDay(year, month) {
  const days = new Date(Date.UTC(Number(year), Number(month), 0)).getUTCDate();
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${days}`;
}

function mcCloseCell(m) {
  const last = mcLastDay(m.year, m.month);
  if (last > financeeToday()) return `<span class="mc-wait">${financeeFormat("From %(date)s", { date: last })}</span>`;
  return `<button class="mc-close-btn" onclick="mcClose(${m.year}, ${m.month})">
              <i class="fa-solid fa-lock"></i> ${financeeHtml("Close")}
            </button>`;
}

async function mcLoadOverview() {
  try {
    const r = await fetch(MC_API.overview, { headers: { "X-Requested-With": "XMLHttpRequest" } });
    if (!r.ok) return;
    const d = await r.json();

    _mcTotals = {
      total_closed_profit: d.total_closed_profit || 0,
      retained_earnings_balance: d.retained_earnings_balance || 0,
    };
    _mcClosed = d.closed || [];

    document.getElementById("mc-total").textContent = mcFmt(d.total_closed_profit);
    document.getElementById("mc-re").textContent    = mcFmt(d.retained_earnings_balance);

    // ----- open months -----
    const openTb = document.getElementById("mc-open-tbody");
    const mayChange = "mayChange" in openTb.dataset;
    const open = d.open || [];
    if (!open.length) {
      openTb.innerHTML = `<tr><td colspan="3" class="mc-empty">${financeeHtml("Nothing to close — all months with activity are closed")}</td></tr>`;
    } else {
      openTb.innerHTML = open.map((m) => `
        <tr>
          <td>${mcMonthName(m.year, m.month)}</td>
          <td class="mc-num">${mcProfitCell(m.profit)}</td>
          <td style="text-align:right;">
            ${mayChange ? mcCloseCell(m) : ""}
          </td>
        </tr>`).join("");
    }

    // ----- closed months -----
    const closedTb = document.getElementById("mc-closed-tbody");
    if (!_mcClosed.length) {
      closedTb.innerHTML = `<tr><td colspan="7" class="mc-empty">${financeeHtml("No months closed yet")}</td></tr>`;
    } else {
      closedTb.innerHTML = _mcClosed.map((m) => `
        <tr>
          <td>${mcMonthName(m.year, m.month)}</td>
          <td class="mc-num">${mcFmt(m.sales)}</td>
          <td class="mc-num">${mcFmt(m.cogs)}</td>
          <td class="mc-num">${mcFmt(m.expenses)}</td>
          <td class="mc-num">${mcProfitCell(m.profit)}</td>
          <td>${mcDate(m.closed_at)}</td>
          <td style="text-align:right;">
            ${mayChange ? `<button class="mc-reverse" title="${financeeHtml("Reverse this close")}" onclick="mcReverse(${m.year}, ${m.month})">
              <i class="fa-solid fa-rotate-left"></i>
            </button>` : ""}
          </td>
        </tr>`).join("");
    }
  } catch (e) { /* ignore */ }
}

async function mcClose(year, month) {
  const label = mcMonthName(year, month);
  // const ok = await Swal.fire({
  //   title: `Close ${label}?`,
  //   html: `This posts a closing entry moving that month's earned profit into <b>Retained Earnings</b>. ` +
  //         `No cash is moved and your Net Position is unchanged. You can reverse it later.`,
  //   icon: "question", showCancelButton: true, confirmButtonText: "Close month",
  //   confirmButtonColor: "#2563eb",
  // });
  // if (!ok.isConfirmed) return;
  const ok = await Alerts.confirm({
    title: financeeFormat("Close %(value0)s?", {value0: (label)}),
    icon: "question",
    html: `${financeeHtml("This posts a closing entry moving that month's earned profit into")} <b>${financeeHtml("Retained Earnings")}</b>. ` +
          `No cash is moved and your Net Position is unchanged. You can reverse it later.`,
    confirmText: financeeGettext("Close month"),
  });
  if (!ok) return;
  try {
    const r = await fetch(MC_API.close, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": mcCsrf() },
      body: JSON.stringify({ year, month }),
    });
    const d = await r.json();
    if (!r.ok || d.status !== "success") {
      // Swal.fire("Error", d.message || "Could not close the month.", "error");
      Alerts.error(d.message || financeeGettext("Could not close the month."));
    } else {
      const p = d.result || {};
      await mcLoadOverview();
      // Swal.fire({
      //   icon: "success",
      //   title: `${label} closed`,
      //   text: `Profit recognised: ${mcFmt(p.profit)}`,
      //   timer: 1600, showConfirmButton: false,
      // });
      Alerts.success(financeeFormat("Profit recognised: %(value0)s", {value0: (mcFmt(p.profit))}), { title: financeeFormat("%(value0)s closed", {value0: (label)}) });
    }
  } catch (e) {
    // Swal.fire("Error", "Request failed. " + e.message, "error");
    Alerts.error(financeeGettext("Request failed. ") + e.message);
  }
}

async function mcReverse(year, month) {
  const label = mcMonthName(year, month);
  // const ok = await Swal.fire({
  //   title: `Reverse close for ${label}?`,
  //   text: "The closing entry will be removed and the month re-opened. Retained Earnings is restored.",
  //   icon: "warning", showCancelButton: true, confirmButtonText: "Reverse",
  //   confirmButtonColor: "#dc2626",
  // });
  // if (!ok.isConfirmed) return;
  const ok = await Alerts.confirm({
    title: financeeFormat("Reverse close for %(value0)s?", {value0: (label)}),
    text: financeeGettext("The closing entry will be removed and the month re-opened. Retained Earnings is restored."),
    confirmText: financeeGettext("Reverse"), danger: true,
  });
  if (!ok) return;
  try {
    const r = await fetch(MC_API.reverse, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": mcCsrf() },
      body: JSON.stringify({ year, month }),
    });
    const d = await r.json();
    if (!r.ok || d.status !== "success") {
      // Swal.fire("Error", d.message || "Could not reverse the close.", "error");
      Alerts.error(d.message || financeeGettext("Could not reverse the close."));
    } else {
      await mcLoadOverview();
      // Swal.fire({ icon: "success", title: "Re-opened", timer: 1100, showConfirmButton: false });
      Alerts.success("", { title: financeeGettext("Re-opened") });
    }
  } catch (e) {
    // Swal.fire("Error", "Request failed. " + e.message, "error");
    Alerts.error(financeeGettext("Request failed. ") + e.message);
  }
}

/* ─────────────────────────── Export: PDF / CSV ─────────────────────────── */
function mcExportPDF() {
  // if (!_mcClosed.length) { Swal.fire("Nothing to export", "No months have been closed yet.", "info"); return; }
  if (!_mcClosed.length) { Alerts.notify(financeeGettext("No months have been closed yet."), { title: financeeGettext("Nothing to export") }); return; }
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF();
  if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
  doc.setFontSize(15); doc.text(financeeGettext("Month-End Close — Profit Log"), 14, 18);
  doc.setFontSize(10);
  doc.text(financeeGettext("Generated ") + new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK")), 14, 25);

  doc.autoTable({
    startY: 32,
    head: [[financeeGettext("Month"), financeeGettext("Sales"), financeeGettext("COGS"), financeeGettext("Expenses"), financeeGettext("Profit"), financeeGettext("Closed on")]],
    body: _mcClosed.map((m) => [
      mcMonthName(m.year, m.month),
      mcFmt(m.sales),
      mcFmt(m.cogs),
      mcFmt(m.expenses),
      (parseFloat(m.profit) < 0 ? "-" : "") + mcFmt(Math.abs(parseFloat(m.profit) || 0)),
      mcDate(m.closed_at),
    ]),
    theme: "grid",
    headStyles: { fillColor: [37, 99, 235] },
    columnStyles: { 1: { halign: "right" }, 2: { halign: "right" }, 3: { halign: "right" }, 4: { halign: "right" } },
  });

  doc.autoTable({
    startY: doc.lastAutoTable.finalY + 6,
    body: [
      [financeeGettext("Total profit recognised"), mcFmt(_mcTotals.total_closed_profit)],
      [financeeGettext("Retained Earnings balance"), mcFmt(_mcTotals.retained_earnings_balance)],
    ],
    theme: "plain",
    styles: { fontStyle: "bold" },
  });

  doc.save("month_end_close_" + financeeToday() + ".pdf");
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("pdf");
}

function mcExportCSV() {
  // if (!_mcClosed.length) { Swal.fire("Nothing to export", "No months have been closed yet.", "info"); return; }
  if (!_mcClosed.length) { Alerts.notify(financeeGettext("No months have been closed yet."), { title: financeeGettext("Nothing to export") }); return; }
  const esc = (v) => '"' + String(v ?? "").replace(/"/g, '""') + '"';
  const rows = [["Month", "Sales", "COGS", "Expenses", "Profit", financeeGettext("Closed on")].map(esc)];
  _mcClosed.forEach((m) => {
    rows.push([
      mcMonthName(m.year, m.month),
      m.sales, m.cogs, m.expenses, m.profit, mcDate(m.closed_at),
    ].map(esc));
  });
  rows.push([]);
  rows.push([financeeGettext("Total profit recognised"), _mcTotals.total_closed_profit].map(esc));
  rows.push([financeeGettext("Retained Earnings balance"), _mcTotals.retained_earnings_balance].map(esc));

  const blob = new Blob([rows.map((r) => r.join(",")).join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "month_end_close_" + financeeToday() + ".csv";
  document.body.appendChild(a); a.click(); a.remove();
  if (globalThis.FinanceeActivity) globalThis.FinanceeActivity.exported("csv");
  URL.revokeObjectURL(a.href);
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("mc-download-pdf")?.addEventListener("click", mcExportPDF);
  document.getElementById("mc-download-csv")?.addEventListener("click", mcExportCSV);
  mcLoadOverview();
});
