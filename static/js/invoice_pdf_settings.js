/* The Invoice PDF card on the Settings page: the company's lines and its ready texts, saved together. */
(function () {
  "use strict";
  const form = document.getElementById("invoicePdfForm");
  const list = document.getElementById("invoicePdfList");
  const lines = { address: "invoicePdfAddress", phone: "invoicePdfPhone", email: "invoicePdfEmail" };
  let version;

  function field(tag, name, label, value, limit) {
    const box = document.createElement(tag);
    box.name = name;
    box.value = value;
    box.maxLength = limit;
    box.placeholder = label;
    box.setAttribute("aria-label", label);
    box.dir = "auto";
    return box;
  }

  function addText(text) {
    const card = document.createElement("div");
    card.className = "invoice-pdf-text";
    if (text.text_id) card.dataset.textId = text.text_id;
    const title = field("input", "title", gettext("Title, for example Warranty"), text.title, 40);
    title.type = "text";
    const body = field("textarea", "body", gettext("What prints on the invoice"), text.body, 1000);
    body.rows = 3;
    const foot = document.createElement("div");
    foot.className = "invoice-pdf-text-foot";
    const always = document.createElement("label");
    const tick = document.createElement("input");
    tick.type = "checkbox";
    tick.name = "on_new_sales";
    tick.checked = text.on_new_sales;
    always.append(tick, gettext("Tick it on every new sale"));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "invoice-pdf-remove";
    remove.textContent = gettext("Delete");
    remove.addEventListener("click", () => card.remove());
    foot.append(always, remove);
    card.append(title, body, foot);
    list.append(card);
    return title;
  }

  function show(settings) {
    version = settings.version;
    Object.keys(lines).forEach((key) => { document.getElementById(lines[key]).value = settings[key]; });
    if (!list) return;
    list.replaceChildren();
    settings.texts.forEach(addText);
  }

  function typed() {
    const settings = { version };
    Object.keys(lines).forEach((key) => { settings[key] = document.getElementById(lines[key]).value.trim(); });
    if (list) {
      settings.texts = Array.from(list.children, (card) => ({
        text_id: Number(card.dataset.textId) || null,
        title: card.querySelector("[name=title]").value.trim(),
        body: card.querySelector("[name=body]").value.trim(),
        on_new_sales: card.querySelector("[name=on_new_sales]").checked,
      })).filter((text) => text.text_id || text.title || text.body); // a new one left empty is not a text
    }
    return settings;
  }

  document.getElementById("invoicePdfAdd")?.addEventListener("click", () =>
    addText({ title: "", body: "", on_new_sales: false }).focus());

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    SaveOnce.fetch(form.dataset.url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest",
        "X-CSRFToken": form.querySelector("[name=csrfmiddlewaretoken]").value },
      body: JSON.stringify(typed()),
    }).then((response) => response.json()).then((answer) => {
      if (!answer.success) return Alerts.error(answer.message);
      show(answer.settings);
      return Alerts.success(answer.message);
    }).catch(() => Alerts.error(gettext("The settings could not be saved. Check your connection and try again.")));
  });

  show(JSON.parse(document.getElementById("invoice-pdf-data").textContent));
})();
