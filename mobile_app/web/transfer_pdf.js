/* ============================================================
   transfer_pdf.js — the slip that goes with a stock transfer, for the
   phone app

   The website draws it inside the script of its Stock Locations page
   (static/js/stock_location_transfers.js, drawSlip), which works only on
   that page. This draws the same slip out of the saved transfer: who ships
   what to where, and no price anywhere.
   tests/test_phone_app.js holds both equal, line by line.

   FinanceeTransferPdf.build(jsPDF, transfer, company, words)
     transfer    as the website's own address gives it
     words       what it says, in the app's language: the website keeps these
                 words for its page, not in the catalogue of its scripts
     the finished jsPDF document
   ============================================================ */

(function (root, factory) {
  const api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.FinanceeTransferPdf = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const WIDTH = 210, LEFT = 14, RIGHT = 196, BOTTOM = 282;
  const NAVY = [15, 40, 80];

  /* What travels: every piece except those taken off the transfer. */
  function items(lines) {
    const found = new Map();
    for (const { item_name: item, serial, state } of lines) {
      if (state === "cancelled") continue;
      if (!found.has(item)) found.set(item, []);
      found.get(item).push(serial);
    }
    return Array.from(found, ([item, serials]) => ({ item, serials }));
  }

  /* After words written from right to left the digits of a date would stand in
     reverse order; the mark keeps the value as it is written. */
  function labelled(label, value) {
    return `${label}: ${/[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]/.test(label) ? "\u200e" : ""}${value}`;
  }

  function build(JsPDF, transfer, company, words) {
    const doc = new JsPDF({ orientation: "portrait", unit: "mm", format: "a4" });
    if (root.FinanceePdfText) root.FinanceePdfText.attach(doc);
    const right = { align: "right" };
    let y = 56;
    function pen(font, style, size, colour) {
      doc.setFont(font, style);
      doc.setFontSize(size);
      if (colour) doc.setTextColor(...colour);
    }
    function room(needed) {
      if (y + needed > BOTTOM) { doc.addPage(); y = 20; }
    }

    doc.setFillColor(...NAVY);
    doc.rect(0, 0, WIDTH, 44, "F");
    pen("helvetica", "bold", 20, [255, 255, 255]);
    doc.text(words.title, LEFT, 18);
    pen("helvetica", "normal", 11);
    if (company) doc.text(company, LEFT, 27);
    doc.setFontSize(9);
    doc.text(labelled(words.transfer, transfer.transfer_no), RIGHT, 14, right);
    doc.text(labelled(words.date, transfer.ship_date), RIGHT, 22, right);

    pen("helvetica", "bold", 11, NAVY);
    doc.text(labelled(words.from, transfer.from), LEFT, y);
    doc.text(labelled(words.to, transfer.to), 110, y);
    y += 8;
    if (transfer.note) {
      pen("helvetica", "normal", 9, [60, 60, 60]);
      const note = doc.splitTextToSize(labelled(words.note, transfer.note), RIGHT - LEFT);
      doc.text(note, LEFT, y);
      y += note.length * 4.5 + 3;
    }
    doc.setFillColor(...NAVY);
    doc.rect(LEFT - 2, y, WIDTH - (LEFT - 2) * 2, 8, "F");
    pen("helvetica", "bold", 8, [255, 255, 255]);
    doc.text("#", LEFT, y + 5.5);
    doc.text(`${words.item} / ${words.serials}`, LEFT + 10, y + 5.5);
    doc.text(words.quantity, RIGHT, y + 5.5, right);
    y += 14;

    items(transfer.lines).forEach(({ item, serials }, index) => {
      const longest = Math.max(...serials.map((serial) => serial.length));
      const perLine = longest <= 30 ? 3 : longest <= 48 ? 2 : 1;
      const name = doc.splitTextToSize(item, 150);
      room(name.length * 4.5 + 6);
      pen("helvetica", "bold", 9, [20, 20, 20]);
      doc.text(String(index + 1), LEFT, y);
      doc.text(name, LEFT + 10, y);
      doc.text(String(serials.length), RIGHT, y, right);
      y += name.length * 4.5 + .5;
      pen("courier", "normal", 8, [70, 70, 70]);
      for (let start = 0; start < serials.length; start += perLine) {
        room(0);
        serials.slice(start, start + perLine).forEach((serial, column) => {
          doc.text(serial, LEFT + 10 + column * (172 / perLine), y);
        });
        y += 4.5;
      }
      y += 3;
    });

    room(42);
    doc.setDrawColor(...NAVY);
    doc.line(LEFT - 2, y, RIGHT + 2, y);
    y += 7;
    pen("helvetica", "bold", 10, NAVY);
    doc.text(words.total, LEFT, y);
    y += 26;
    doc.setDrawColor(120, 120, 120);
    doc.line(LEFT, y, LEFT + 75, y);
    doc.line(RIGHT - 75, y, RIGHT, y);
    pen("helvetica", "normal", 8, [90, 90, 90]);
    doc.text(words.sender, LEFT, y + 5);
    doc.text(words.receiver, RIGHT - 75, y + 5);
    return doc;
  }

  return { build };
});
