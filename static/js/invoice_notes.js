/* The note for the PDF and the ready texts to tick on the sale screen. sales_script.js shows the ones of the
   invoice it opens, sends them with the sale and prints them; every rule is in the database. */
(function (root) {
  "use strict";
  const data = JSON.parse(document.getElementById("invoice-notes-data").textContent);
  const note = document.getElementById("invoice_note");
  const list = document.getElementById("invoiceNoteList");
  let shown = [];

  // An invoice keeps the wording it was saved with, also of a text that was changed or deleted since.
  function textsFor(saved) {
    const held = new Map(saved.map((text) => [text.text_id, text]));
    const texts = data.texts.map((text) => ({ ...text, ...held.get(text.text_id) }));
    const known = new Set(data.texts.map((text) => text.text_id));
    return texts.concat(saved.filter((text) => !known.has(text.text_id)));
  }

  function draw(ticked) {
    list.replaceChildren(...shown.map((text) => {
      const label = document.createElement("label");
      label.className = "invoice-notes-text";
      label.title = text.body;
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = text.text_id;
      box.checked = ticked.has(text.text_id);
      const words = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = text.title;
      const body = document.createElement("small");
      body.textContent = text.body.replace(/\s+/g, " ");
      title.dir = body.dir = "auto";
      words.append(title, body);
      label.append(box, words);
      return label;
    }));
    document.getElementById("invoiceNoteTexts").hidden = !shown.length;
  }

  // The notes of a saved invoice; without them, those of a new sale: the texts that always come ticked.
  function show(saved) {
    note.value = saved ? saved.note : "";
    shown = textsFor(saved ? saved.texts : []);
    draw(new Set((saved ? saved.texts : data.texts.filter((text) => text.on_new_sales)).map((text) => text.text_id)));
  }

  function ticked() {
    const ids = new Set(Array.from(list.querySelectorAll("input")).filter((box) => box.checked).map((box) => Number(box.value)));
    return shown.filter((text) => ids.has(text.text_id));
  }

  root.InvoiceNotes = {
    show,
    sent: () => ({ note: note.value.trim(), text_ids: ticked().map((text) => text.text_id) }),
    printed: () => ({ note: note.value.trim(), texts: ticked().map((text) => ({ title: text.title, body: text.body })) }),
  };
  show(null);
})(window);
