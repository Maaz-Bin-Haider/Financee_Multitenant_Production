/* The PDF of a purchase bill, for the purchase screen and for Invoices & Bills. They gather what is printed; this
   only draws it, on as many pages as it takes. */
(function (root) {
  "use strict";
  const words = root.gettext;
  const financeeGettext = typeof words === "function" ? (text) => words(text) : (text) => text;
  const financeeFormat = (text, values) => financeeGettext(text).replace(/%\((\w+)\)s/g, (_, key) => String(values[key]));

  /* bill: { id, date, vendor, currency, total, quantity, items: [{no, name, price, qty, subtotal, serials: [{sn, cmt}]}],
     shipping: { text, note } or null } */
  function build(JsPDF, bill) {
    const { id: invoiceId, date: purchDate, vendor: partyName, currency, total: amount, quantity: totalQty, items } = bill;
    const doc = new JsPDF({ orientation:"portrait", unit:"mm", format:"a4" });
    if (typeof FinanceePdfText !== "undefined") FinanceePdfText.attach(doc);
    const W=210, PL=14, PR=196;
    let y=0;

    // Header band
    doc.setFillColor(15, 40, 80);
    doc.rect(0,0,W,44,"F");
    doc.setTextColor(255,255,255);
    doc.setFont("helvetica","bold");
    doc.setFontSize(22);
    doc.text(financeeGettext("PURCHASE INVOICE"), PL, 18);
    doc.setFont("helvetica","normal");
    doc.setFontSize(10);
    doc.text(financeeGettext("Finance Management System"), PL, 27);
    doc.setFontSize(9);
    doc.text(financeeGettext("Invoice #") + ": " + (invoiceId || financeeGettext("DRAFT")), PR, 14, {align:"right"});
    doc.text(financeeGettext("Date") + ": " + (purchDate || new Date().toLocaleDateString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK"))), PR, 22, {align:"right"});
    doc.text(financeeGettext("Vendor:") + " " + partyName, PR, 30, {align:"right"});

    y = 54;

    // Summary band
    doc.setFillColor(236, 242, 255);
    doc.rect(PL-2, y-6, W-(PL-2)*2, 12, "F");
    doc.setTextColor(15, 40, 80);
    doc.setFont("helvetica","bold");
    doc.setFontSize(9);
    doc.text(financeeFormat("Total Qty: %(value0)s   ·   Total Items: %(value1)s   ·   Invoice Amount: %(currency)s %(value2)s", {value0: (totalQty), value1: (items.length), currency, value2: (amount)}), PL, y+1);

    y += 14;

    // Table header
    doc.setFillColor(15, 40, 80);
    doc.rect(PL-2, y, W-(PL-2)*2, 8, "F");
    doc.setTextColor(255,255,255);
    doc.setFont("helvetica","bold");
    doc.setFontSize(8);
    doc.text("#",          PL,     y+5.5);
    doc.text(financeeGettext("ITEM"),       PL+10,  y+5.5);
    doc.text(financeeGettext("QTY"),        PL+82,  y+5.5);
    doc.text(financeeGettext("UNIT PRICE"), PL+100, y+5.5);
    doc.text(financeeGettext("SUBTOTAL"),   PR,     y+5.5, {align:"right"});
    y += 10;

    // Rows
    doc.setFont("helvetica","normal");
    doc.setFontSize(8);
    doc.setTextColor(20,20,20);

    items.forEach((item, idx) => {
      // Serials: 2 per line  (SN | comment); a line wider than the page is broken
      const lines = [];
      doc.setFontSize(7);
      for (let i=0; i<item.serials.length; i+=2) {
        const a = item.serials[i];
        const b = item.serials[i+1];
        const aText = `${a.sn}${a.cmt && a.cmt !== "All Ok" ? ` (${a.cmt})` : ""}`;
        const bText = b ? `   ${b.sn}${b.cmt && b.cmt !== "All Ok" ? ` (${b.cmt})` : ""}` : "";
        const text = aText + bText;
        if (doc.getTextWidth(text) > PR-PL-10) lines.push(...doc.splitTextToSize(text, PR-PL-10));
        else lines.push(text);
      }
      doc.setFontSize(8);

      // A row that fits on one page stays together; a longer one goes on over the next pages.
      const wholeH = 8 + lines.length * 5;
      if (y + wholeH > 270 && (20 + wholeH <= 270 || y > 240)) { doc.addPage(); y = 20; }

      let done = 0;
      do {
        if (done) { doc.addPage(); y = 20; }
        const part = lines.slice(done, done + Math.floor((270 - y - 8) / 5));
        const rowH = 8 + part.length * 5;

        if (idx % 2 === 0) {
          doc.setFillColor(248,250,252);
          doc.rect(PL-2, y-2, W-(PL-2)*2, rowH, "F");
        }

        doc.text(String(item.no), PL, y+3.5);
        doc.setFont("helvetica","bold");
        doc.text(item.name, PL+10, y+3.5);
        doc.setFont("helvetica","normal");
        if (!done) {
          doc.text(String(item.qty), PL+82, y+3.5);
          doc.text(`${currency} ${item.price.toFixed(2)}`, PL+100, y+3.5);
          doc.text(`${currency} ${item.subtotal.toFixed(2)}`, PR, y+3.5, {align:"right"});
        }

        if (part.length) {
          doc.setFontSize(7);
          doc.setTextColor(100,100,120);
          part.forEach((text, i) => doc.text(text, PL+10, y + 8 + i*5));
          doc.setFontSize(8);
          doc.setTextColor(20,20,20);
        }

        doc.setDrawColor(229,231,235);
        doc.setLineWidth(0.2);
        doc.line(PL-2, y+rowH-2, PR+2, y+rowH-2);
        y += rowH;
        done += part.length;
      } while (done < lines.length);
    });

    // Total band
    y += 4;
    if (y > 264) { doc.addPage(); y=20; }
    doc.setFillColor(15,40,80);
    doc.rect(PL-2, y, W-(PL-2)*2, 10, "F");
    doc.setTextColor(255,255,255);
    doc.setFont("helvetica","bold");
    doc.setFontSize(10);
    doc.text(financeeFormat("TOTAL AMOUNT:  %(currency)s %(value0)s", {currency, value0: (amount)}), PR, y+7, {align:"right"});
    // Shipping entered on the bill is not part of the vendor total: it prints on its own line below it.
    if (bill.shipping) {
      doc.setTextColor(20, 20, 20);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(9);
      doc.text(bill.shipping.text, PR, y + 17, { align: "right" });
      doc.setFontSize(7.5);
      doc.setTextColor(110, 110, 110);
      doc.text(bill.shipping.note, PR, y + 22, { align: "right" });
    }

    // Footer
    doc.setFontSize(7.5);
    doc.setTextColor(150,150,150);
    doc.setFont("helvetica","normal");
    doc.text(financeeGettext("Generated by Finance Management System"), W/2, 290, {align:"center"});
    doc.text(financeeFormat("Printed on %(value0)s", {value0: (new Date().toLocaleString((typeof window !== "undefined" && window.financeeDisplayLocale ? window.financeeDisplayLocale() : "en-PK")))}), W/2, 294, {align:"center"});
    return doc;
  }

  root.PurchaseInvoicePdf = { build };
})(typeof window !== "undefined" ? window : globalThis);
