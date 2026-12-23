/* The PDF of a sale invoice: the company at the top, the customer and the invoice's number and date, the lines
   with their serial numbers, the total, how it was paid, the notes and terms, and a line to sign on.
   sales_script.js gathers what is printed; this only draws it, on as many pages as it takes. */
(function (root) {
  "use strict";
  const LEFT = 16, RIGHT = 194, TOP = 26, BOTTOM = 272, SIGN = 264;
  const INK = [30, 58, 95], TEXT = [31, 41, 55], MUTED = [107, 114, 128], RULE = [229, 231, 235];
  const NAME = 27.5, QTY = 121.5, PRICE = 155.5, AMOUNT = 191.5;

  const amount = (value) => Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // Written from right to left: decided by the first letter, as a browser does.
  const fromRight = (text) => /^[^\p{L}]*[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]/u.test(text);
  // Marked so, its words and its full stop keep their order.
  const marked = (text) => (!text.startsWith("\u202b") && fromRight(text) ? `\u202b${text}\u202c` : text);

  function day(iso) {
    const date = new Date(`${iso}T00:00:00Z`);
    if (Number.isNaN(date.getTime())) return iso || "";
    return date.toLocaleDateString(root.financeeDisplayLocale ? root.financeeDisplayLocale() : "en-GB",
      { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }

  /* invoice: { id, date, company: {name, address, phone, email}, customer: {name, phone, address}, currency,
     quantity, total, items: [{name, qty, price, amount, serials, ownLines}], payments: [{label, amount}], note,
     texts: [{title, body}] }. With ownLines the serials are lines of text already. */
  function build(JsPDF, invoice) {
    const words = root.financeeGettext, number = invoice.id || words("DRAFT");
    const doc = new JsPDF({ orientation: "portrait", unit: "mm", format: "a4" });
    if (root.FinanceePdfText) root.FinanceePdfText.attach(doc, true);
    let y = TOP;

    function pen(size, colour, bold) {
      doc.setFont("helvetica", bold ? "bold" : "normal");
      doc.setFontSize(size);
      doc.setTextColor(...colour);
    }
    function rule(from, to, at, colour, width) {
      doc.setDrawColor(...colour);
      doc.setLineWidth(width);
      doc.line(from, at, to, at);
    }
    // A text in lines no wider than the room there is, with the line ends that were typed.
    function broken(text, room) {
      return String(text || "").replace(/\t/g, " ").split("\n").flatMap((typed) => {
        const part = typed.trim();
        if (!part) return [""];
        const lines = doc.splitTextToSize(part, room);
        return fromRight(part) ? lines.map((line) => `\u202b${line}\u202c`) : lines;
      });
    }
    const print = (text, x, at, options) => doc.text(marked(text), x, at, options || {});
    const right = (text, x, at) => print(text, x, at, { align: "right" });

    // A later page says whose invoice it belongs to.
    function nextPage() {
      doc.addPage();
      pen(8, MUTED);
      const name = broken(invoice.company.name, 110);
      print(name[0] + (name.length > 1 ? "…" : ""), LEFT, 14);
      right(`${words("Invoice No.")} ${number}`, RIGHT, 14);
      rule(LEFT, RIGHT, 17, RULE, 0.2);
      y = TOP;
    }

    // ── The company, the customer and the invoice ──
    pen(18, INK, true);
    broken(invoice.company.name, 112).forEach((line) => { print(line, LEFT, y - 4); y += 7; });
    pen(22, INK, true);
    const title = words("INVOICE"), apart = /^[ -~]*$/.test(title) ? 0.6 : 0; // other scripts join their letters
    print(title, RIGHT - doc.getTextWidth(title) - apart * (title.length - 1), TOP - 3.5, { charSpace: apart });
    pen(9.5, MUTED);
    const reach = [invoice.company.phone, invoice.company.email].filter(Boolean).join("   ·   ");
    [invoice.company.address, reach].filter(Boolean).flatMap((text) => broken(text, 112))
      .forEach((line) => { print(line, LEFT, y - 4); y += 4.7; });
    rule(LEFT, RIGHT, y, INK, 0.6);

    const start = y + 10;
    y = start;
    pen(7.5, MUTED, true);
    print(words("BILL TO"), LEFT, y, { charSpace: 0.2 });
    y += 5.6;
    pen(11.5, TEXT, true);
    broken(invoice.customer.name, 108).forEach((line) => { print(line, LEFT, y); y += 5.2; });
    pen(9.5, MUTED);
    [invoice.customer.phone, invoice.customer.address].filter(Boolean).flatMap((text) => broken(text, 108))
      .forEach((line) => { print(line, LEFT, y); y += 4.7; });
    let fact = start + 1.2;
    [["Invoice No.", number], ["Date", day(invoice.date)], ["Total quantity", invoice.quantity]].forEach(([label, value]) => {
      pen(9.5, TEXT);
      print(words(label), 146, fact);
      pen(9.5, TEXT, true);
      right(String(value), RIGHT, fact);
      fact += 6.6;
    });
    y = Math.max(y, fact - 2) + 4;

    // ── The lines ──
    function columns() {
      doc.setFillColor(238, 242, 247);
      doc.rect(LEFT, y, RIGHT - LEFT, 9, "F");
      rule(LEFT, RIGHT, y + 9, INK, 0.3);
      pen(8, INK, true);
      print("#", LEFT + 2.5, y + 5.6);
      print(words("ITEM"), NAME, y + 5.6);
      right(words("QTY"), QTY, y + 5.6);
      right(words("UNIT PRICE"), PRICE, y + 5.6);
      right(words("AMOUNT"), AMOUNT, y + 5.6);
      y += 9;
    }
    // Serial numbers side by side; one is broken only when it is wider than the page.
    function side(serials) {
      const lines = [];
      let line = "";
      serials.forEach((serial) => {
        const next = line ? `${line}   ${serial}` : serial;
        if (doc.getTextWidth(next) <= AMOUNT - NAME) { line = next; return; }
        if (line) lines.push(line);
        const parts = doc.getTextWidth(serial) > AMOUNT - NAME ? doc.splitTextToSize(serial, AMOUNT - NAME) : [serial];
        line = parts.pop();
        lines.push(...parts);
      });
      return line ? lines.concat(line) : lines;
    }
    columns();
    invoice.items.forEach((item, index) => {
      pen(7.8, MUTED);
      const serials = item.ownLines ? item.serials.flatMap((line) => broken(line, AMOUNT - NAME)) : side(item.serials);
      pen(9.5, TEXT, true);
      const name = broken(item.name, 82);
      const height = 5.6 + name.length * 4.4 + serials.length * 3.9;
      // A line that fits on one page stays together; a longer one goes on over the next pages.
      if (y + height > BOTTOM && (TOP + 9 + height <= BOTTOM || y > BOTTOM - 40)) { nextPage(); columns(); }
      let done = 0;
      do {
        if (done) { nextPage(); columns(); }
        y += 6;
        pen(9.5, TEXT);
        print(String(index + 1), LEFT + 2.5, y);
        if (!done) {
          right(String(item.qty), QTY, y);
          right(amount(item.price), PRICE, y);
          right(amount(item.amount), AMOUNT, y);
        }
        pen(9.5, TEXT, true);
        name.forEach((line) => { print(line, NAME, y); y += 4.4; });
        pen(7.8, MUTED);
        const part = serials.slice(done, done + Math.max(1, Math.floor((BOTTOM - y) / 3.9)));
        part.forEach((line) => { print(line, NAME, y); y += 3.9; });
        done += part.length;
        y -= 0.4;
        rule(LEFT, RIGHT, y, RULE, 0.2);
      } while (done < serials.length);
    });

    // ── The total, and how a walk-in sale was paid ──
    y += 5;
    if (y + 11 > BOTTOM) nextPage();
    doc.setFillColor(...INK);
    doc.rect(116, y, RIGHT - 116, 11, "F");
    pen(11.5, [255, 255, 255], true);
    print(`${words("Total")} (${invoice.currency})`, 118.5, y + 7);
    right(amount(invoice.total), AMOUNT, y + 7);
    y += 11;
    if (invoice.payments.length) {
      const row = (label, value, bold) => {
        pen(9.5, TEXT, bold);
        const lines = broken(label, 44);
        if (y + 1.4 + lines.length * 4.6 > BOTTOM) { nextPage(); pen(9.5, TEXT, bold); }
        y += 5.6;
        right(amount(value), AMOUNT, y);
        lines.forEach((line, place) => { print(line, 118.5, y + place * 4.6); });
        y += (lines.length - 1) * 4.6;
      };
      y += 5.6;
      pen(7.5, MUTED, true);
      print(words("PAID IN FULL"), 118.5, y, { charSpace: 0.2 });
      invoice.payments.forEach((payment) => row(payment.label, payment.amount));
      row(words("Balance due"), 0, true);
      y += 1.5;
    }

    // ── Notes and terms ──
    const wide = RIGHT - LEFT;
    function write(line) {
      if (y > BOTTOM) { const pencil = [doc.getFontSize(), doc.getFont().fontStyle]; nextPage(); pen(pencil[0], TEXT, pencil[1] === "bold"); }
      if (marked(line).startsWith("\u202b")) right(line, RIGHT, y);
      else print(line, LEFT, y);
      y += 4.8;
    }
    function heading(text) {
      y += 9;
      if (y + 11 > BOTTOM) nextPage();
      pen(7.5, MUTED, true);
      print(text, LEFT, y, { charSpace: 0.2 });
      y += 5.2;
    }
    // As many words as fit beside a title, and the rest.
    function beside(text, room) {
      const rest = text.split(" ");
      let line = "";
      while (rest.length && doc.getTextWidth(line ? `${line} ${rest[0]}` : rest[0]) <= room) {
        line = line ? `${line} ${rest[0]}` : rest[0];
        rest.shift();
      }
      return [line, rest.join(" ")];
    }
    if (invoice.note) {
      heading(words("NOTES"));
      pen(9.5, TEXT);
      broken(invoice.note, wide).forEach(write);
    }
    if (invoice.texts.length) heading(words("TERMS"));
    invoice.texts.forEach((text) => {
      const name = `${text.title.replace(/\s*:$/, "")}:`, body = text.body.replace(/\t/g, " ").trim();
      if (y + 4.8 > BOTTOM) nextPage();
      pen(9.5, INK, true);
      if (fromRight(name) || fromRight(body)) {
        write(name);
        pen(9.5, TEXT);
        broken(body, wide).forEach(write);
      } else {
        const width = doc.getTextWidth(`${name} `);
        print(name, LEFT, y);
        pen(9.5, TEXT);
        const parts = body.split("\n"), [line, rest] = beside(parts[0].trim(), wide - width);
        if (line) print(line, LEFT + width, y);
        y += 4.8;
        if (rest || parts.length > 1) broken([rest, ...parts.slice(1)].slice(rest ? 0 : 1).join("\n"), wide).forEach(write);
      }
      y += 0.6;
    });

    // ── The line to sign on, and the foot of every page ──
    if (y + 14 > BOTTOM + 2) nextPage();
    const sign = Math.max(SIGN, y + 14);
    rule(136, RIGHT, sign, [156, 163, 175], 0.3);
    pen(8.5, MUTED);
    print(words("Authorised signature"), 165, sign + 4.5, { align: "center" });
    const pages = doc.getNumberOfPages();
    for (let page = 1; page <= pages; page += 1) {
      doc.setPage(page);
      rule(LEFT, RIGHT, 283, RULE, 0.2);
      pen(7.5, [156, 163, 175]);
      // In Urdu this line starts with the program's name and is still read from the right.
      const maker = words("Generated by Financee · Developed by Maaz Rehan");
      print(/[\u0600-\u06ff]/.test(maker) ? `\u202b${maker}\u202c` : maker, LEFT, 287.5);
      right(root.financeeFormat("Page %(value0)s of %(value1)s", { value0: page, value1: pages }), RIGHT, 287.5);
    }
    return doc;
  }

  root.SaleInvoicePdf = { build, amount, day };
})(typeof window !== "undefined" ? window : globalThis);
