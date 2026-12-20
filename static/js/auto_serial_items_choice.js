/* How an item's stock is kept, on the items page of a company that keeps some items by quantity.
   Loaded only for such a company, by {% auto_serial_items_choice %}. The page's own script calls in
   when it fills the update form and when it draws the list of items. */
(function (root) {
  "use strict";
  const document = root.document;

  function group(place) {
    return document.querySelector('[data-auto-serial-items-choice="' + place + '"]');
  }
  // The choice as the form shows it: which is ticked, and whether it can still change.
  function show(box, state) {
    const byQuantity = Boolean(state && state.by_quantity);
    const bought = Boolean(state && state.bought);
    box.querySelectorAll('input[name="stock_kept"]').forEach(function (radio) {
      radio.checked = (radio.value === "quantity") === byQuantity;
      radio.disabled = bought;
    });
    const note = box.querySelector(".auto-serial-items-choice-note");
    if (note) note.textContent = bought ? note.dataset.locked : note.dataset.open;
  }
  // The update form was filled with an item: its choice is read and shown. Until it arrives the
  // choice cannot be changed, so an older answer is never sent back.
  let asked = 0;
  function fill(item) {
    const box = group("update");
    if (!box || !item || !item.item_id) return;
    const mine = ++asked;
    box.querySelectorAll('input[name="stock_kept"]').forEach(function (radio) { radio.disabled = true; });
    fetch(box.dataset.stateUrl + "?id=" + encodeURIComponent(item.item_id), { headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
      .then(function (state) { if (mine === asked) show(box, state); })
      .catch(function () { /* left as it is: the choice stays out of the save */ });
  }
  // Beside an item's name in the list: a mark for an item kept by quantity.
  function badge(item) {
    if (!item || item.stock_kept !== "quantity") return "";
    const box = group("add") || group("update");
    const label = box ? box.querySelector('input[value="quantity"]').parentNode.textContent.trim() : "";
    const span = document.createElement("span");
    span.className = "auto-serial-items-badge";
    span.textContent = label;
    return " " + span.outerHTML;
  }

  root.AutoSerialItemChoice = { fill: fill, badge: badge };
})(window);
