/* Several amounts for one party on the Receipt, Payment and Contra screens.

   One amount is entered and saved exactly as before. "Add another amount" swaps the screen's own
   amount and note for a list, and one save makes an entry of each line. An entry saved with others
   shows a bar from which all of them are corrected or deleted at once. The rules are in the
   database; this only shows the obvious problems before anything is sent. */
(function (root) {
  "use strict";

  const LIMIT = 20;
  // Named like the page scripts' own helpers, so that makemessages finds the texts.
  const gettext_noop = (message) => message;
  const financeeGettext = (message) => (typeof root.gettext === "function" ? root.gettext(message) : message);
  const financeeFormat = (message, values) =>
    financeeGettext(message).replace(/%\((\w+)\)s/g, (_, key) => String(values[key]));

  const TEXT = {
    receipt: {
      save: gettext_noop("Save %(count)s Receipts"), update: gettext_noop("Update %(count)s Receipts"),
      updateOne: gettext_noop("Update Receipt"),
      bar: gettext_noop("Saved together: %(count)s receipts, total %(total)s"), to: gettext_noop("Received from"),
    },
    payment: {
      save: gettext_noop("Save %(count)s Payments"), update: gettext_noop("Update %(count)s Payments"),
      updateOne: gettext_noop("Update Payment"),
      bar: gettext_noop("Saved together: %(count)s payments, total %(total)s"), to: gettext_noop("Paid to"),
    },
    contra: {
      save: gettext_noop("Save %(count)s Transfers"), update: gettext_noop("Update %(count)s Transfers"),
      updateOne: gettext_noop("Update Contra"),
      bar: gettext_noop("Saved together: %(count)s transfers, total %(total)s"),
    },
  };

  const isBlank = (line) => !line.entry_id && !line.amount.trim() && !line.note.trim();
  const isAmount = (text) => /^\d+(\.\d+)?$/.test(text) && Number(text) >= 0.00005 && Number(text) < 1e10;

  /* What the lines come to. A new line left empty does not count; "problem" is the index of the
     first line whose amount cannot be saved. */
  function summary(lines) {
    const filled = lines.filter((line) => !isBlank(line));
    const problem = lines.findIndex((line) => !isBlank(line) && !isAmount(plain(line.amount)));
    const total = filled.reduce((sum, line) => sum + (isAmount(plain(line.amount)) ? Number(plain(line.amount)) : 0), 0);
    return { count: filled.length, total: Math.round(total * 10000) / 10000, problem };
  }

  /* A number field also accepts 1e3; it is read as the number it is. */
  function plain(text) {
    const value = text.trim();
    return /e/i.test(value) && Number.isFinite(Number(value)) ? String(Number(value)) : value;
  }

  const money = (value) =>
    Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 });

  function saveLabel(kind, count, editing) {
    const text = TEXT[kind];
    if (editing && count === 1) return financeeGettext(text.updateOne);
    return financeeFormat(editing ? text.update : text.save, { count });
  }

  const api = { LIMIT, summary, money, saveLabel, plain };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
    return;
  }

  const byId = (id) => document.getElementById(id);
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (ch) => `&#${ch.charCodeAt(0)};`);

  // jQuery's own ready queue: this has to run after the page script has set up the form.
  root.jQuery(function () {
    const box = byId("entryLines");
    if (!box) return;
    const kind = box.dataset.kind;
    const form = box.closest("form");
    const list = byId("entryLineRows");
    const bar = byId("entryGroupBar");
    const addButton = byId("entryLineAdd");
    const submitButton = byId("submitBtn");
    const deleteButton = byId("deleteBtn");
    const currentId = byId(`current_${kind}_id`);
    const readUrl = { receipt: "/receipts/receipt/", payment: "/payments/payment/", contra: "/contra/contra/" }[kind];
    const singles = Array.from(document.querySelectorAll("[data-entry-single]"));
    const files = byId("attachments_panel");
    let mode = "single"; // "new": several new amounts; "edit": every entry of a saved group
    let group = null;    // the group of the entry on the screen
    let sending = false;

    // ── The lines ──────────────────────────────────────────────────────────
    const rows = () => Array.from(list.children);
    const field = (row, name) => row.querySelector(`[name="${name}"]`);
    const read = () => rows().map((row) => ({
      entry_id: field(row, "line_id").value, amount: field(row, "line_amount").value, note: field(row, "line_note").value,
    }));

    function grow(note) {
      note.style.height = "auto";
      note.style.height = `${Math.min(note.scrollHeight + 3, 160)}px`;
    }

    function addRow(line) {
      const row = document.createElement("div");
      row.className = "entry-line";
      row.innerHTML = `
        <span class="entry-line-no" aria-hidden="true"></span>
        <input type="hidden" name="line_id">
        <input type="number" name="line_amount" class="entry-line-amount" step="0.0001" min="0" placeholder="0.00">
        <textarea name="line_note" class="entry-line-note" rows="1" maxlength="1000"></textarea>
        <button type="button" class="entry-line-remove"><i class="fa-solid fa-xmark" aria-hidden="true"></i></button>`;
      // Shown on a phone, where the headings over the lines are not.
      field(row, "line_note").placeholder = box.querySelector(".entry-lines-head").children[2].textContent;
      field(row, "line_id").value = (line && line.entry_id) || "";
      field(row, "line_amount").value = (line && line.amount) || "";
      field(row, "line_note").value = (line && line.note) || "";
      list.appendChild(row);
      grow(field(row, "line_note"));
      return row;
    }

    function refresh() {
      const { count, total } = summary(read());
      rows().forEach((row, index) => {
        const number = index + 1;
        row.querySelector(".entry-line-no").textContent = number;
        field(row, "line_amount").setAttribute("aria-label", financeeFormat("Amount %(line)s", { line: number }));
        field(row, "line_note").setAttribute("aria-label", financeeFormat("Note for amount %(line)s", { line: number }));
        const remove = row.querySelector(".entry-line-remove");
        remove.title = financeeGettext("Remove this amount");
        remove.setAttribute("aria-label", financeeFormat("Remove amount %(line)s", { line: number }));
        // Taking out the last saved entry is "Delete all", which says so.
        remove.hidden = mode === "edit" && rows().length === 1;
      });
      addButton.hidden = mode === "single" ? Boolean(currentId.value) : rows().length >= LIMIT;
      addButton.parentElement.hidden = mode === "single" && addButton.hidden;
      byId("entryLinesTotal").textContent = mode === "single" ? ""
        : financeeFormat("Total: %(total)s (%(count)s entries)", { total: money(total), count });
      if (mode !== "single") {
        submitButton.innerHTML = `<i class="fa-solid ${mode === "edit" ? "fa-pen-to-square" : "fa-floppy-disk"}"></i> `
          + escapeHtml(saveLabel(kind, Math.max(count, 1), mode === "edit"));
      }
    }

    // ── Moving between one amount and several ──────────────────────────────
    function enter(next, lines) {
      mode = next;
      list.textContent = "";
      lines.forEach(addRow);
      singles.forEach((element) => {
        element.hidden = true;
        element.querySelectorAll("input, textarea").forEach((input) => { input.disabled = true; });
      });
      box.hidden = false;
      deleteButton.hidden = true;
      if (byId("entryLinesFiles")) byId("entryLinesFiles").hidden = mode !== "new";
      if (files) {
        files.hidden = mode === "edit";
        files.querySelectorAll("input").forEach((input) => { input.disabled = mode === "edit"; });
      }
      showBar();
      refresh();
      rows().forEach((row) => grow(field(row, "line_note")));
    }

    function leave() {
      if (mode === "single") return;
      mode = "single";
      list.textContent = "";
      singles.forEach((element) => {
        element.hidden = false;
        element.querySelectorAll("input, textarea").forEach((input) => { input.disabled = false; });
      });
      box.hidden = true;
      deleteButton.hidden = false;
      if (byId("entryLinesFiles")) byId("entryLinesFiles").hidden = true;
      if (files) {
        files.hidden = false;
        files.querySelectorAll("input").forEach((input) => { input.disabled = false; });
      }
      root.setFormMode(currentId.value ? "edit" : "new");
    }

    function showBar() {
      bar.hidden = !group;
      if (!group) return;
      const editing = mode === "edit";
      byId("entryGroupText").textContent = editing
        ? financeeFormat("Editing %(count)s entries together. The date and party apply to all of them.", { count: group.count })
        : financeeFormat(TEXT[kind].bar, { count: group.count, total: money(group.total) });
      byId("entryGroupEdit").textContent = financeeFormat("Edit all %(count)s", { count: group.count });
      byId("entryGroupEdit").hidden = editing;
      byId("entryGroupDelete").hidden = editing;
      byId("entryGroupCancel").hidden = !editing;
    }

    function readGroup(entryId) {
      return fetch(`${readUrl}group/?current_id=${encodeURIComponent(entryId)}`)
        .then((response) => response.json())
        .then((data) => data.group || null);
    }

    function openEntry(entryId) {
      return fetch(`${readUrl}get/?current_id=${encodeURIComponent(entryId)}`)
        .then((response) => response.json())
        .then((data) => { if (!data.error) root.populateForm(data); });
    }

    /* Called by the page whenever it shows an entry, or clears the form for a new one. */
    function show(entryId, groupId) {
      leave();
      group = null;
      showBar();
      refresh();
      if (!entryId || !groupId) return;
      readGroup(entryId).then((found) => {
        if (String(currentId.value) !== String(entryId) || mode !== "single") return;
        group = found;
        showBar();
      }).catch((error) => console.error("Entry group:", error));
    }

    addButton.addEventListener("click", function () {
      if (mode === "single") {
        const amount = byId("amount");
        enter("new", [{ amount: amount.value, note: byId("description").value }, null]);
        field(rows()[amount.value ? 1 : 0], "line_amount").focus();
        return;
      }
      if (rows().length >= LIMIT) return;
      field(addRow(null), "line_amount").focus();
      refresh();
    });

    list.addEventListener("click", function (event) {
      const button = event.target.closest(".entry-line-remove");
      if (!button) return;
      button.closest(".entry-line").remove();
      if (mode === "new" && rows().length === 1) {
        const [last] = read();
        leave();
        byId("amount").value = last.amount;
        byId("description").value = last.note;
        if (root.SmartDescriptions) root.SmartDescriptions.refreshAll();
        refresh();
        byId("amount").focus();
        return;
      }
      refresh();
    });

    list.addEventListener("input", function (event) {
      if (event.target.name === "line_note") grow(event.target);
      event.target.closest(".entry-line").classList.remove("has-problem");
      refresh();
    });

    // Enter: amount, its note, the next amount. Shift+Enter starts a new line inside a note.
    list.addEventListener("keydown", function (event) {
      const row = event.target.closest(".entry-line");
      const index = rows().indexOf(row);
      const inAmount = event.target.name === "line_amount";
      if (event.key === "Enter" && !event.shiftKey && (inAmount || event.target.name === "line_note")) {
        event.preventDefault();
        event.stopPropagation();
        const line = read()[index];
        if (isBlank(line)) submitButton.focus();
        else if (inAmount) field(row, "line_note").focus();
        else if (rows()[index + 1]) field(rows()[index + 1], "line_amount").focus();
        else if (rows().length < LIMIT) addButton.click();
        else submitButton.focus();
      } else if (inAmount && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
        event.preventDefault();
        event.stopPropagation();
        const other = rows()[index + (event.key === "ArrowDown" ? 1 : -1)];
        if (other) field(other, "line_amount").focus();
      }
    });

    /* The page's own Enter and arrow keys know only the fields it was drawn with. While its amount
       and note are hidden, go on to the next field that is on the screen. */
    form.addEventListener("keydown", function (event) {
      if (mode === "single" || !["Enter", "ArrowDown"].includes(event.key) || !event.defaultPrevented) return;
      if (document.activeElement !== event.target || root.jQuery("#suggestions:visible, .suggestions-box:visible").length) return;
      const fields = Array.from(form.querySelectorAll("input:not([type=hidden]):not([type=file]), textarea, button"))
        .filter((element) => !element.disabled && element.offsetParent);
      const next = fields[fields.indexOf(event.target) + 1];
      if (next) next.focus();
    });

    // ── Saving, correcting and deleting ────────────────────────────────────
    const confirm = (options) => (root.Alerts ? root.Alerts.confirm(options)
      : Promise.resolve(root.confirm(options.title)));
    const warn = (message) => (root.Alerts ? root.Alerts.warning(message) : root.alert(message));
    const partyHtml = () => (kind === "contra"
      ? [[gettext_noop("From Party"), "from_search_name"], [gettext_noop("To Party"), "to_search_name"]]
      : [[TEXT[kind].to, "search_name"]])
      .map(([label, id]) => `<span>${escapeHtml(financeeGettext(label))}</span>`
        + `<strong dir="auto">${escapeHtml(byId(id).value)}</strong>`).join("");

    function send(action) {
      sending = true;
      byId("entryGroupAction").disabled = false;
      byId("entryGroupAction").value = action;
      byId("entryGroupVersion").disabled = !group;
      byId("entryGroupVersion").value = group ? group.version : "";
      root.SaveOnce.sign(form);
      submitButton.disabled = true;
      HTMLFormElement.prototype.submit.call(form);
    }

    form.addEventListener("submit", function (event) {
      if (mode === "single") return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if (sending) return;
      const lines = read();
      const { count, total, problem } = summary(lines);
      const parties = kind === "contra" ? ["from_search_name", "to_search_name"] : ["search_name"];
      const missing = parties.find((id) => !byId(id).value.trim());
      if (missing) {
        warn(financeeGettext("Choose the party first."));
        byId(missing).focus();
        return;
      }
      if (!count || problem >= 0) {
        const row = rows()[Math.max(problem, 0)];
        row.classList.add("has-problem");
        warn(financeeFormat("Amount %(line)s: enter an amount greater than zero.", { line: Math.max(problem, 0) + 1 }));
        field(row, "line_amount").focus();
        return;
      }
      const left = new Set(lines.map((line) => line.entry_id));
      const removed = mode === "edit" ? group.entries.filter((entry) => !left.has(String(entry.entry_id))).length : 0;
      confirm({
        icon: "question",
        title: financeeFormat("%(action)s?", { action: saveLabel(kind, count, mode === "edit") }),
        html: `<div class="entry-confirm">${partyHtml()}<span>${escapeHtml(financeeFormat("Total: %(total)s (%(count)s entries)", { total: money(total), count }))}</span>`
          + (removed ? `<em>${escapeHtml(financeeFormat("Entries you took out, deleted with any files attached to them: %(count)s",
                                                { count: removed }))}</em>` : "")
          + "</div>",
        confirmText: financeeGettext("Yes, save"),
      }).then((confirmed) => { if (confirmed) send("submit"); });
    }, true);

    byId("entryGroupEdit").addEventListener("click", function () {
      enter("edit", group.entries);
      byId(kind === "contra" ? "from_search_name" : "search_name").focus();
    });
    byId("entryGroupCancel").addEventListener("click", () => openEntry(currentId.value));
    byId("entryGroupDelete").addEventListener("click", function () {
      if (sending) return;
      confirm({
        title: financeeFormat("Delete all %(count)s entries?", { count: group.count }),
        html: `<div class="entry-confirm">${partyHtml()}<span>${escapeHtml(financeeFormat("Total: %(total)s (%(count)s entries)",
                                       { total: money(group.total), count: group.count }))}</span>`
          + `<em>${escapeHtml(financeeGettext("Files attached to them are deleted too. This action cannot be undone."))}</em></div>`,
        confirmText: financeeGettext("Yes, delete"), danger: true,
      }).then((confirmed) => { if (confirmed) send("delete_group"); });
    });

    // A page the browser brings back from its history can be sent again.
    root.addEventListener("pageshow", function () {
      sending = false;
      submitButton.disabled = false;
      byId("entryGroupAction").disabled = true;
    });

    // ── A save the server refused comes back as it was filled in ───────────
    const posted = byId("entryGroupPosted") && JSON.parse(byId("entryGroupPosted").textContent);
    if (posted && !posted.entry_id) {
      const lines = posted.lines.length > 1 ? posted.lines : [...posted.lines, null, null].slice(0, 2);
      enter("new", lines);
    } else if (posted) {
      readGroup(posted.entry_id).then((found) => {
        if (!found || found.version !== posted.version) {
          openEntry(posted.entry_id); // it changed meanwhile: show it as it is now
          return;
        }
        group = found;
        enter("edit", posted.lines);
      });
    } else {
      // A refused correction: the entry stays on the screen with what was typed.
      const entryId = currentId.value;
      show(entryId, entryId);
      if (entryId) {
        fetch(`${readUrl}get/?current_id=${encodeURIComponent(entryId)}`)
          .then((response) => response.json())
          .then((data) => { if (currentId.value === entryId) byId("entryByName").textContent = data.created_by || "—"; })
          .catch((error) => console.error("Entry:", error));
      }
    }

    root.EntryLines = { show, reset: () => show(null, null) };
  });
})(typeof window !== "undefined" ? window : globalThis);
