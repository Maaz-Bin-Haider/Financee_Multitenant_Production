/* The Stock Locations screen: the company's list of locations with the stock
   at each. Every rule is the server's; this draws what it returns. */
(function (root) {
  "use strict";

  // The buttons one location offers. The starting location and the default for new bills stay active,
  // and only an active location can become the default.
  function actions(location) {
    const offered = ["rename"];
    if (location.active && !location.default) offered.push("make_default");
    if (location.active && !location.starting && !location.default) offered.push("deactivate");
    if (!location.active) offered.push("activate");
    return offered;
  }
  function tags(location) {
    return [location.starting ? "starting" : null, location.default ? "default" : null].filter(Boolean);
  }
  // A name as the server will store it: trimmed, inner spaces single.
  function tidy(name) {
    return String(name == null ? "" : name).trim().replace(/\s+/g, " ");
  }

  const api = { actions: actions, tags: tags, tidy: tidy };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const document = root.document;
  const holder = document.getElementById("stock-locations-data");
  const card = document.querySelector("[data-stock-locations]");
  if (!holder || !card) return;
  const config = JSON.parse(holder.textContent);
  const labels = config.labels;
  const rows = card.querySelector("[data-stock-location-rows]");
  const addForm = card.querySelector("[data-stock-location-add]");
  const columns = config.can_manage ? 6 : 5;
  let renaming = null;

  function token() {
    const field = document.querySelector("input[name=csrfmiddlewaretoken]");
    return field ? field.value : "";
  }
  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined && text !== null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function button(text, className, onClick) {
    const element = make("button", text, "btn stock-locations-button stock-locations-button-small" +
                         (className ? " " + className : ""));
    element.type = "button";
    element.addEventListener("click", onClick);
    return element;
  }
  function save(change, done) {
    return fetch(config.save_url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": token() },
      body: JSON.stringify(change),
    }).then(function (response) { return response.json(); }).then(function (result) {
      if (!result.ok) throw new Error(result.message || labels.failed);
      renaming = null;
      draw(result.locations);
      // The transfers on this page offer the same list in From and To.
      document.dispatchEvent(new CustomEvent("stock-locations:changed",
                                             { detail: { locations: result.locations, by: "locations" } }));
      root.Alerts.success(done || labels.saved);
    }).catch(function (error) {
      root.Alerts.error(error.message || labels.failed);
    });
  }
  function nameCell(location) {
    const cell = make("td");
    if (renaming === location.id) {
      const form = make("form", null, "stock-locations-rename");
      const input = make("input");
      input.value = location.name;
      input.maxLength = 60;
      input.required = true;
      input.setAttribute("aria-label", labels.rename);
      const keep = make("button", labels.save, "btn stock-locations-button stock-locations-button-small btn-primary");
      keep.type = "submit";
      form.append(input, keep, button(labels.cancel, "", function () { renaming = null; draw(config.locations); }));
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        const name = tidy(input.value);
        if (!name) { root.Alerts.warning(labels.name_needed); return; }
        if (name === location.name) { renaming = null; draw(config.locations); return; }
        save({ id: location.id, name: name });
      });
      cell.append(form);
      root.setTimeout(function () { input.focus(); input.select(); }, 0);
      return cell;
    }
    cell.append(make("strong", location.name));
    tags(location).forEach(function (tag) { cell.append(" ", make("span", labels[tag], "stock-locations-tag")); });
    return cell;
  }
  function actionCell(location) {
    const cell = make("td", null, "stock-locations-row-actions");
    if (renaming === location.id) return cell;
    actions(location).forEach(function (action) {
      if (action === "rename") {
        cell.append(button(labels.rename, "", function () { renaming = location.id; draw(config.locations); }));
      } else if (action === "make_default") {
        cell.append(button(labels.make_default, "", function () { save({ id: location.id, default: true }); }));
      } else if (action === "activate") {
        cell.append(button(labels.activate, "", function () { save({ id: location.id, active: true }); }));
      } else {
        cell.append(button(labels.deactivate, "", function () {
          // The name goes into the text, which the dialog shows as plain text; its title would be read as markup.
          root.Alerts.confirm({ title: labels.deactivate_title,
                                text: labels.deactivate_text.replace("%(name)s", function () { return location.name; }),
                                confirmText: labels.deactivate }).then(function (confirmed) {
            if (confirmed) save({ id: location.id, active: false });
          });
        }));
      }
    });
    return cell;
  }
  function draw(locations) {
    config.locations = locations;
    if (!locations.length) {
      const empty = make("td", labels.none, "stock-locations-empty");
      empty.colSpan = columns;
      const line = make("tr");
      line.append(empty);
      rows.replaceChildren(line);
      return;
    }
    rows.replaceChildren.apply(rows, locations.map(function (location) {
      const line = make("tr", null, location.active ? "" : "stock-locations-inactive");
      line.append(nameCell(location),
                  make("td", String(location.pieces), "stock-locations-number"),
                  make("td", String(location.leaving), "stock-locations-number"),
                  make("td", String(location.arriving), "stock-locations-number"),
                  make("td", location.active ? labels.active : labels.inactive));
      if (config.can_manage) line.append(actionCell(location));
      return line;
    }));
  }

  if (addForm) {
    addForm.addEventListener("submit", function (event) {
      event.preventDefault();
      const name = tidy(addForm.elements.name.value);
      if (!name) { root.Alerts.warning(labels.name_needed); return; }
      save({ name: name }, labels.added).then(function () { addForm.reset(); });
    });
  }
  // A transfer saved on this page moves stock between the rows.
  document.addEventListener("stock-locations:changed", function (event) {
    if (event.detail.by !== "locations") draw(event.detail.locations);
  });
  draw(config.locations);
})(typeof window !== "undefined" ? window : globalThis);
