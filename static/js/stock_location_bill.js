/* The Location box on a purchase bill and on an opening stock load. The
   screen's own script calls in here; without this file on the page it posts
   exactly what it always did. Which location a bill has, and whether it can
   still change, is decided by the server: this only offers the choice. */
(function (root) {
  "use strict";

  function fill(text, values) {
    return String(text).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); });
  }
  // What the box shows. locations: the active ones; bill: a saved bill's location, or nothing for a new bill.
  // A saved bill at a location that is no longer active still shows it, marked.
  function view(locations, bill, defaultId, labels) {
    const options = locations.map(function (location) { return { id: location.id, name: location.name }; });
    if (!bill) {
      const preset = options.some(function (option) { return option.id === defaultId; }) ? defaultId
        : options.length ? options[0].id : null;
      return { options: options, value: preset, locked: false, note: "" };
    }
    if (!options.some(function (option) { return option.id === bill.location_id; })) {
      options.push({ id: bill.location_id, name: fill(labels.inactive, { name: bill.location }) });
    }
    return { options: options, value: bill.location_id, locked: !!bill.locked_by,
             note: bill.locked_by ? fill(labels.locked, { serial: bill.locked_by }) : "" };
  }
  // The location a request carries: nothing while the box is locked, still loading or failed to load,
  // so the server leaves the bill as it is.
  function chosen(state) {
    return state.ready && !state.locked && state.value ? Number(state.value) : null;
  }

  const api = { fill: fill, view: view, chosen: chosen };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const holder = document.getElementById("stock-location-bill-data");
  const box = document.querySelector("[data-stock-location-bill]");
  if (!holder || !box) return;
  const config = JSON.parse(holder.textContent);
  const labels = config.labels;
  const select = box.querySelector("[data-stock-location-select]");
  const note = box.querySelector("[data-stock-location-note]");
  const state = { ready: false, locked: false };
  let ticket = 0;

  function token() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }
  function option(entry) {
    const element = document.createElement("option");
    element.value = String(entry.id);
    element.textContent = entry.name;
    return element;
  }
  function say(text) {
    note.textContent = text || "";
    note.hidden = !text;
  }
  function show(shown) {
    select.replaceChildren.apply(select, shown.options.map(option));
    select.value = shown.value === null ? "" : String(shown.value);
    select.disabled = shown.locked;
    state.ready = true;
    state.locked = shown.locked;
    say(shown.note);
  }
  function fetchBill(billId) {
    return fetch(config.lookup_url.replace("/0/", "/" + encodeURIComponent(billId) + "/"),
                 { credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (response) { return response.json(); })
      .then(function (result) { if (!result.ok) throw new Error(result.message || ""); return result.bill; });
  }

  // A new bill: the default for new bills, free to change.
  function reset() {
    ticket += 1;
    show(view(config.locations, null, config.default_id, labels));
  }
  // A saved bill: its own location, fixed once one of its serials has been shipped.
  function load(billId) {
    if (!billId) { reset(); return; }
    const mine = ++ticket;
    state.ready = false;
    select.disabled = true;
    say("");
    fetchBill(billId).then(function (bill) {
      if (mine === ticket) show(view(config.locations, bill, config.default_id, labels));
    }).catch(function () {
      if (mine === ticket) say(labels.load_failed);
    });
  }
  function attach(payload) {
    const value = chosen({ ready: state.ready, locked: state.locked, value: select.value });
    if (value !== null) payload.location_id = value;
    return payload;
  }

  // Opening stock has no edit screen, so a saved load's location is shown, and corrected, where the load is viewed.
  function details(billId, container) {
    const line = document.createElement("div");
    line.className = "stock-location-detail";
    container.prepend(line);
    fetchBill(billId).then(function (bill) {
      const shown = view(config.locations, bill, config.default_id, labels);
      const name = document.createElement("strong");
      name.textContent = bill.location;
      line.append(labels.location + ": ", name);
      if (shown.locked) {
        const why = document.createElement("p");
        why.className = "stock-location-bill-note";
        why.textContent = shown.note;
        line.append(why);
        return;
      }
      if (!config.change_url || config.locations.length < 2) return;
      const picker = document.createElement("select");
      picker.className = "sale-input";
      picker.setAttribute("aria-label", labels.location);
      picker.replaceChildren.apply(picker, shown.options.map(option));
      picker.value = String(shown.value);
      const save = document.createElement("button");
      save.type = "button";
      save.className = "custom-btn stock-location-detail-save";
      save.textContent = labels.save;
      save.disabled = true;
      picker.addEventListener("change", function () { save.disabled = picker.value === String(bill.location_id); });
      save.addEventListener("click", function () {
        save.disabled = true;
        fetch(config.change_url.replace("/0/", "/" + encodeURIComponent(billId) + "/"), {
          method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": token() },
          body: JSON.stringify({ location_id: Number(picker.value) }),
        }).then(function (response) { return response.json(); }).then(function (result) {
          if (!result.ok) throw new Error(result.message || labels.failed);
          bill.location_id = result.bill.location_id;
          name.textContent = result.bill.location;
          root.Alerts.success(labels.saved);
        }).catch(function (error) {
          save.disabled = false;
          root.Alerts.error(error.message || labels.failed);
        });
      });
      line.append(picker, save);
    }).catch(function () { line.remove(); });
  }

  box.hidden = false;
  reset();
  root.BillLocation = { load: load, reset: reset, attach: attach, details: details };
})(typeof window !== "undefined" ? window : globalThis);
