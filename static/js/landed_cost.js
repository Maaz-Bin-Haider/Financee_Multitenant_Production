/* Attach an expense voucher to stock. The server owns every rule and the sharing
   arithmetic; this file collects the input and shows what the server answers. */
(function (root) {
  "use strict";

  // Money is handled in whole paisa so that nothing drifts while typing.
  function paisa(value) {
    const text = String(value == null ? "" : value).trim();
    if (!/^\d{1,12}(\.\d{1,2})?$/.test(text)) return null;
    const parts = text.split(".");
    return Number(parts[0]) * 100 + Number(((parts[1] || "") + "00").slice(0, 2));
  }
  function money(value) {
    return Math.floor(value / 100) + "." + String(value % 100).padStart(2, "0");
  }
  function shown(value) {
    if (!Number.isInteger(value) || value < 0) return "";
    return Math.floor(value / 100).toLocaleString("en-US") + "." + String(value % 100).padStart(2, "0");
  }
  // A moment in the reader's own time, written the way the page writes dates.
  function stamp(when) {
    if (!(when instanceof Date) || Number.isNaN(when.getTime())) return "";
    const two = function (value) { return String(value).padStart(2, "0"); };
    return when.getFullYear() + "-" + two(when.getMonth() + 1) + "-" + two(when.getDate()) + " " +
      two(when.getHours()) + ":" + two(when.getMinutes());
  }
  // An amount the server sent as a number.
  function fromNumber(value) {
    return paisa(Number(value || 0).toFixed(2));
  }
  // One amount over several serials; the first ones take the paisa left over.
  function splitEqually(total, count) {
    if (!Number.isInteger(total) || !Number.isInteger(count) || count < 1 || total < 0) return [];
    const base = Math.floor(total / count), extra = total - base * count;
    return Array.from({ length: count }, function (_, index) { return base + (index < extra ? 1 : 0); });
  }
  // A scanner sends one serial per line; a pasted list may use commas or tabs.
  function parseSerials(text) {
    const seen = new Set(), serials = [];
    for (const part of String(text || "").split(/[\n\r,;\t]+/)) {
      const serial = part.trim();
      if (!serial || seen.has(serial.toUpperCase())) continue;
      seen.add(serial.toUpperCase());
      serials.push(serial);
    }
    return serials;
  }
  // Only what the user changed is sent, each with the amount the screen showed.
  function changedLinks(rows) {
    const changes = [];
    for (const row of rows) {
      const amount = paisa(row.amount), before = paisa(row.initialAmount);
      if (amount === null || before === null) return null;
      const method = row.target === "bill" ? row.method : "equal";
      if (amount === before && (amount === 0 || method === row.initialMethod)) continue;
      const change = { target: row.target, amount: money(amount), expected: money(before) };
      if (row.target === "bill") { change.id = row.id; change.share_method = method; }
      else change.serial = row.serial;
      changes.push(change);
    }
    return changes;
  }

  // What attaching one amount to a bill sends, or the name of what is wrong with it.
  function billLink(bill, amountText, method, remaining) {
    const amount = paisa(amountText);
    if (!bill || !amount) return { problem: "enter_amount" };
    if (amount > remaining) return { problem: "over" };
    return { links: [{ target: "bill", id: bill.id, amount: money(amount),
                       share_method: method === "value" ? "value" : "equal", expected: "0.00" }] };
  }
  // The same for serials: every serial listed must be found and carry an amount.
  function serialLinks(entries, missing, remaining) {
    if (missing) return { problem: "fix_serials" };
    if (!entries.length) return { problem: "no_serials" };
    const links = [];
    let total = 0;
    for (const entry of entries) {
      const amount = paisa(entry.amount);
      if (!amount) return { problem: "enter_amount" };
      total += amount;
      links.push({ target: "serial", serial: entry.serial, amount: money(amount), expected: "0.00" });
    }
    return total > remaining ? { problem: "over" } : { links: links };
  }

  const api = { paisa: paisa, money: money, shown: shown, stamp: stamp, fromNumber: fromNumber, splitEqually: splitEqually,
                parseSerials: parseSerials, changedLinks: changedLinks, billLink: billLink,
                serialLinks: serialLinks };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.FinanceeLandedCost = api;

  document.addEventListener("DOMContentLoaded", function () {
    const source = document.getElementById("landed-cost-data");
    if (!source) return;
    const data = JSON.parse(source.textContent), labels = data.labels, voucher = data.voucher;
    const page = document.querySelector(".landed-cost-page");
    const token = (page.querySelector("[name=csrfmiddlewaretoken]") || {}).value || "";
    const remaining = fromNumber(voucher.remaining) || 0;
    const linkedBills = new Set(), linkedSerials = new Set();
    for (const link of voucher.links || []) {
      if (link.target === "bill") linkedBills.add(String(link.bill_id));
      else linkedSerials.add(String(link.serial).toUpperCase());
    }
    let busy = false;

    page.querySelectorAll("time[data-landed-cost-time]").forEach(function (moment) {
      const local = stamp(new Date(moment.dateTime));
      if (local) moment.textContent = local;
    });
    const saved = root.sessionStorage.getItem("landedCostSaved");
    if (saved) { root.sessionStorage.removeItem("landedCostSaved"); root.Alerts.success(saved); }

    function cell(row, text, className) {
      const td = document.createElement("td");
      td.textContent = text == null ? "" : text;
      if (className) td.className = className;
      row.appendChild(td);
      return td;
    }
    function billName(bill) {
      // The number keeps its own direction, so a right-to-left page does not show "11#".
      return (bill.opening ? labels.opening : labels.bill) + " \u2066#" + bill.id + "\u2069";
    }
    async function ask(url, options) {
      const response = await fetch(url, options);
      const result = await response.json().catch(function () { return {}; });
      if (!response.ok || !result.ok) throw new Error(result.message || labels.lookup_failed);
      return result;
    }
    async function save(links, reason) {
      if (busy) return;
      busy = true;
      try {
        const result = await ask(data.save_url, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": token },
          body: JSON.stringify({ request_key: data.request_key, reason: reason || "", links: links }),
        });
        // Switched off and nothing left to show here: back to the voucher, which shows the message.
        if (result.next) return root.location.assign(result.next);
        root.sessionStorage.setItem("landedCostSaved", result.message);
        root.location.reload();
      } catch (error) {
        root.Alerts.error(error.message === labels.lookup_failed ? labels.failed : error.message);
        busy = false;
      }
    }

    /* ---- a purchase bill ------------------------------------------------- */
    const billCard = page.querySelector("[data-landed-cost-bill]");
    if (billCard) {
      const results = billCard.querySelector("[data-landed-cost-bill-results]");
      const chosen = billCard.querySelector("[data-landed-cost-bill-chosen]");
      const amountInput = billCard.querySelector("[data-landed-cost-bill-amount]");
      const previewRows = billCard.querySelector("[data-landed-cost-bill-preview]");
      let bill = null, previewRequest = null;

      const method = function () { return billCard.querySelector("[name=share_method]:checked").value; };
      const preview = async function () {
        if (previewRequest) previewRequest.abort();
        const amount = paisa(amountInput.value);
        previewRows.replaceChildren();
        if (!bill || !amount) return;
        previewRequest = new AbortController();
        try {
          const query = new URLSearchParams({ bill: bill.id, amount: money(amount), method: method() });
          const result = await ask(data.preview_url + "?" + query, { signal: previewRequest.signal });
          // With automatic serials the shares come added up by bill line: item and quantity, no serial.
          for (const share of result.lines || result.shares) {
            const row = document.createElement("tr");
            if (result.lines) { cell(row, share.item_name); cell(row, share.qty); }
            // A line of an item kept by quantity is one row: how many pieces, in place of a serial.
            else { cell(row, share.serial || (share.qty ? "× " + share.qty : "")); cell(row, share.item_name); }
            cell(row, shown(fromNumber(share.purchase_cost)));
            cell(row, shown(fromNumber(share.share)), "landed-cost-strong");
            previewRows.appendChild(row);
          }
        } catch (error) {
          if (error.name !== "AbortError") root.Alerts.error(error.message);
        }
      };
      const choose = function (found) {
        bill = found;
        billCard.querySelector("[data-landed-cost-bill-title]").textContent =
          [billName(found), found.vendor, found.date, labels.pieces + ": " + found.pieces].filter(Boolean).join(" · ");
        amountInput.value = remaining > 0 ? money(remaining) : "";
        chosen.hidden = false;
        results.hidden = true;
        preview();
        amountInput.focus();
      };
      billCard.querySelector("[data-landed-cost-bill-search]").addEventListener("submit", async function (event) {
        event.preventDefault();
        const body = results.querySelector("tbody");
        try {
          const result = await ask(data.bills_url + "?" + new URLSearchParams({ q: event.target.q.value.trim() }));
          body.replaceChildren();
          chosen.hidden = true;
          bill = null;
          for (const found of result.bills) {
            const row = document.createElement("tr");
            cell(row, billName(found)); cell(row, found.vendor); cell(row, found.date); cell(row, found.pieces);
            cell(row, shown(fromNumber(found.total)));
            const action = cell(row, "");
            if (linkedBills.has(String(found.id))) action.textContent = labels.already;
            else if (!found.pieces) action.textContent = labels.no_serials_on_bill;
            else {
              const button = document.createElement("button");
              button.type = "button";
              button.className = "btn landed-cost-button landed-cost-button-small";
              button.textContent = labels.choose;
              button.addEventListener("click", function () { choose(found); });
              action.appendChild(button);
            }
            body.appendChild(row);
          }
          if (!result.bills.length) {
            const row = document.createElement("tr");
            cell(row, labels.no_bills).colSpan = 6;
            body.appendChild(row);
          }
          results.hidden = false;
          if (result.bills.length === 1 && body.querySelector("button")) choose(result.bills[0]);
        } catch (error) {
          root.Alerts.error(error.message);
        }
      });
      amountInput.addEventListener("input", preview);
      billCard.querySelectorAll("[name=share_method]").forEach(function (radio) {
        radio.addEventListener("change", preview);
      });
      billCard.querySelector("[data-landed-cost-bill-save]").addEventListener("click", function () {
        const wanted = billLink(bill, amountInput.value, method(), remaining);
        if (wanted.problem) return root.Alerts.warning(labels[wanted.problem]);
        save(wanted.links);
      });
    }

    /* ---- particular serials --------------------------------------------- */
    const serialCard = page.querySelector("[data-landed-cost-serials]");
    if (serialCard) {
      const input = serialCard.querySelector("[data-landed-cost-serial-input]");
      const amountInput = serialCard.querySelector("[data-landed-cost-serial-amount]");
      const checked = serialCard.querySelector("[data-landed-cost-serial-checked]");
      const rows = serialCard.querySelector("[data-landed-cost-serial-rows]");
      const total = serialCard.querySelector("[data-landed-cost-serial-total]");
      let missing = 0;

      const amounts = function () { return Array.from(rows.querySelectorAll("input")); };
      const sum = function () {
        let all = 0;
        for (const field of amounts()) all += paisa(field.value) || 0;
        total.value = shown(all);
        return all;
      };
      const spread = function () {
        const fields = amounts(), amount = paisa(amountInput.value);
        if (amount === null || !fields.length) return sum();
        const each = serialCard.querySelector("[name=serial_mode]:checked").value === "each";
        const shares = each ? fields.map(function () { return amount; }) : splitEqually(amount, fields.length);
        fields.forEach(function (field, index) { field.value = money(shares[index]); });
        sum();
      };
      serialCard.querySelector("[data-landed-cost-serial-check]").addEventListener("click", async function () {
        const serials = parseSerials(input.value);
        if (!serials.length) return root.Alerts.warning(labels.no_serials);
        try {
          const result = await ask(data.serials_url, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": token },
            body: JSON.stringify({ serials: serials }),
          });
          rows.replaceChildren();
          missing = 0;
          for (const found of result.serials) {
            const row = document.createElement("tr");
            if (!found.found) {
              missing += 1;
              cell(row, found.entered); cell(row, ""); cell(row, "");
              cell(row, labels.not_found, "landed-cost-problem"); cell(row, "");
            } else {
              cell(row, found.serial); cell(row, found.item_name);
              cell(row, billName({ id: found.bill_id, opening: found.opening }));
              cell(row, labels[found.state] || "");
              const amount = cell(row, "");
              if (linkedSerials.has(String(found.serial).toUpperCase())) amount.textContent = labels.already;
              else {
                const field = document.createElement("input");
                field.type = "number"; field.min = "0"; field.step = "0.01"; field.inputMode = "decimal";
                field.dataset.serial = found.serial;
                field.setAttribute("aria-label", labels.amount_for + " " + found.serial);
                field.addEventListener("input", sum);
                amount.appendChild(field);
              }
            }
            rows.appendChild(row);
          }
          checked.hidden = false;
          spread();
        } catch (error) {
          root.Alerts.error(error.message);
        }
      });
      amountInput.addEventListener("input", spread);
      serialCard.querySelectorAll("[name=serial_mode]").forEach(function (radio) {
        radio.addEventListener("change", spread);
      });
      input.addEventListener("input", function () { checked.hidden = true; });
      serialCard.querySelector("[data-landed-cost-serial-save]").addEventListener("click", function () {
        const wanted = serialLinks(amounts().map(function (field) {
          return { serial: field.dataset.serial, amount: field.value };
        }), missing, remaining);
        if (wanted.problem) return root.Alerts.warning(labels[wanted.problem]);
        save(wanted.links);
      });
    }

    /* ---- what is attached now ------------------------------------------- */
    const current = page.querySelector("[data-landed-cost-current]");
    const saveLinks = current && current.querySelector("[data-landed-cost-links-save]");
    if (saveLinks) {
      current.querySelectorAll("[data-landed-cost-link-remove]").forEach(function (button) {
        button.addEventListener("click", function () {
          const row = button.closest("tr");
          row.querySelector("[data-landed-cost-link-amount]").value = "0";
          row.classList.add("landed-cost-removed");
        });
      });
      current.addEventListener("input", function (event) {
        if (event.target.matches("[data-landed-cost-link-amount]")) {
          event.target.closest("tr").classList.toggle("landed-cost-removed", paisa(event.target.value) === 0);
        }
      });
      saveLinks.addEventListener("click", function () {
        const edited = [];
        current.querySelectorAll("[data-landed-cost-link]").forEach(function (row) {
          const amount = row.querySelector("[data-landed-cost-link-amount]");
          if (!amount) return;
          const method = row.querySelector("[data-landed-cost-link-method]");
          edited.push({
            target: row.dataset.target, id: row.dataset.id, serial: row.dataset.serial,
            amount: amount.value, initialAmount: row.dataset.amount,
            method: method ? method.value : row.dataset.method, initialMethod: row.dataset.method,
          });
        });
        const changes = changedLinks(edited);
        if (changes === null) return root.Alerts.warning(labels.enter_amount);
        if (!changes.length) return root.Alerts.notify(labels.no_changes);
        const reason = current.querySelector("[data-landed-cost-reason]").value.trim();
        if (!reason) return root.Alerts.warning(labels.reason_needed);
        save(changes, reason);
      });
    }
  });
})(typeof globalThis !== "undefined" ? globalThis : this);
