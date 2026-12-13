/* Where the stock on a sale is: a panel under the item lines of the Sale,
   Draft Invoice and Confirm Draft screens. It lists the entered serials that
   are in stock by location and says when one is in shipping. It only reads,
   and it never stops a save. */
(function (root) {
  "use strict";

  function fill(text, values) {
    return String(text).replace(/%\((\w+)\)s/g, function (_, key) { return String(values[key]); });
  }
  // A sentence as its plain words and the values put into it; a value keeps its own direction on screen.
  function parts(text, values) {
    return String(text).split(/%\((\w+)\)s/).map(function (piece, index) {
      return index % 2 ? { value: String(values[piece]) } : { text: piece };
    }).filter(function (part) { return part.value != null || part.text; });
  }
  // The serials on the form, each once, in the order they were entered.
  function unique(values) {
    const seen = new Set(), list = [];
    values.forEach(function (value) {
      const serial = String(value == null ? "" : value).trim();
      if (serial && !seen.has(serial)) { seen.add(serial); list.push(serial); }
    });
    return list;
  }
  // Only stock in hand has a place worth showing: a sold or returned piece is left out.
  function inStock(entry) {
    return Boolean(entry && entry.found && entry.state === "in_stock");
  }
  // The entered pieces grouped by where they are: each transfer in shipping first, then each location.
  function places(found) {
    const groups = new Map();
    found.filter(inStock).forEach(function (entry) {
      const key = entry.in_shipping ? "t" + entry.transfer_id : "l" + entry.location_id;
      if (!groups.has(key)) {
        groups.set(key, entry.in_shipping
          ? { moving: true, to: entry.to_location, transfer_id: entry.transfer_id, transfer_no: entry.transfer_no, serials: [] }
          : { moving: false, location: entry.location, serials: [] });
      }
      groups.get(key).serials.push(entry.serial);
    });
    return Array.from(groups.values()).sort(function (a, b) {
      if (a.moving !== b.moving) return a.moving ? -1 : 1;
      return String(a.moving ? a.transfer_no : a.location).localeCompare(String(b.moving ? b.transfer_no : b.location));
    });
  }
  // The pieces in shipping that the user has not been told about yet.
  function fresh(found, warned) {
    return found.filter(function (entry) { return inStock(entry) && entry.in_shipping && !warned.has(entry.serial); });
  }
  function warning(labels, list) {
    if (list.length === 1) {
      return fill(labels.warn_one, { serial: list[0].serial, location: list[0].to_location,
                                     transfer: list[0].transfer_no });
    }
    return fill(labels.warn_many, { count: list.length });
  }
  // Which serials still need asking about: the ones never asked, and the ones whose answer has aged.
  function stale(serials, known, now, life) {
    return serials.filter(function (serial) {
      const entry = known.get(serial);
      return !entry || now - entry.at > life;
    });
  }

  const helpers = { fill: fill, parts: parts, unique: unique, inStock: inStock, places: places, fresh: fresh,
                    warning: warning, stale: stale };
  if (typeof module !== "undefined" && module.exports) { module.exports = helpers; return; }

  const document = root.document;
  // Where each screen keeps its serials.
  const SCREENS = {
    sale: { within: "#items", boxes: ".serials input.serial-valid" },
    draft: { within: "#items", boxes: ".serials input" },
    convert: { within: "#convertItems", boxes: ".serial-tick:checked" },
  };
  const LIFE = 30000;   // an answer is asked for again after half a minute, since stock moves
  const OPEN_UP_TO = 20;

  function start() {
    const holder = document.getElementById("stock-location-sale-data");
    const panel = document.querySelector("[data-stock-location-sale]");
    if (!holder || !panel) return;
    const config = JSON.parse(holder.textContent);
    const labels = config.labels;
    const screen = SCREENS[config.screen];
    const within = screen && document.querySelector(screen.within);
    if (!within) return;

    const known = new Map();    // serial as entered -> { at, entry }
    const warned = new Set();
    let timer = null, busy = false, again = false, drawn = "";

    function make(tag, text, className) {
      const element = document.createElement(tag);
      if (text != null) element.textContent = text;
      if (className) element.className = className;
      return element;
    }
    function spread(list) {
      const built = document.createDocumentFragment();
      list.forEach(function (part) {
        built.appendChild(part.value != null ? make("bdi", part.value) : document.createTextNode(part.text));
      });
      return built;
    }
    function entered() {
      return unique(Array.from(within.querySelectorAll(screen.boxes)).map(function (box) { return box.value; }));
    }
    function token() {
      const match = /(?:^|;\s*)csrftoken=([^;]+)/.exec(document.cookie);
      return match ? decodeURIComponent(match[1]) : "";
    }
    async function ask(serials) {
      try {
        const response = await root.fetch(config.lookup_url, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRFToken": token() },
          body: JSON.stringify({ serials: serials }),
        });
        const data = await response.json().catch(function () { return {}; });
        return response.ok && data.ok ? data.serials : null;
      } catch (error) { return null; }
    }

    function draw(serials) {
      const found = serials.map(function (serial) { return known.get(serial); })
        .filter(Boolean).map(function (entry) { return entry.entry; });
      const groups = places(found);
      const picture = JSON.stringify(groups);
      if (picture === drawn) return;
      drawn = picture;
      panel.replaceChildren();
      panel.hidden = !groups.length;
      if (!groups.length) return;
      panel.appendChild(make("h3", labels.title));
      groups.forEach(function (group) {
        const block = make("details", null, group.moving ? "stock-locations-sale-moving" : "");
        // A short list is shown at once; a long one opens on request, except the pieces in shipping.
        block.open = group.moving || group.serials.length <= OPEN_UP_TO;
        const title = make("summary");
        if (group.moving) {
          title.appendChild(spread(parts(labels.in_shipping_on, { location: group.to, transfer: group.transfer_no })));
        } else {
          title.appendChild(make("bdi", group.location));
        }
        title.appendChild(document.createTextNode(" "));
        title.appendChild(make("span", String(group.serials.length), "stock-locations-sale-count"));
        block.appendChild(title);
        const list = make("p", null, "stock-locations-sale-serials");
        group.serials.forEach(function (serial) { list.appendChild(make("bdi", serial)); });
        block.appendChild(list);
        panel.appendChild(block);
      });
      if (groups[0].moving) panel.appendChild(make("p", labels.still_sold, "stock-locations-muted"));
      const news = fresh(found, warned);
      if (news.length) {
        news.forEach(function (entry) { warned.add(entry.serial); });
        root.Alerts.warning(warning(labels, news), { title: labels.in_shipping });
      }
    }

    async function scan() {
      if (busy) { again = true; return; }
      busy = true;
      const serials = entered();
      const waiting = stale(serials, known, Date.now(), LIFE);
      if (waiting.length) {
        const found = await ask(waiting.slice(0, config.limit));
        const at = Date.now();
        (found || []).forEach(function (entry) { known.set(entry.entered, { at: at, entry: entry }); });
        // More than one request holds: come back for the rest, unless the server did not answer.
        if (found && waiting.length > config.limit) again = true;
      }
      busy = false;
      // The form may have changed while the answer was on its way: draw what it holds now.
      draw(entered());
      if (again) { again = false; schedule(); }
    }
    function schedule() {
      root.clearTimeout(timer);
      timer = root.setTimeout(scan, 400);
    }

    // Serials arrive by typing, scanning, pasting and loading a saved document; each ends in one of these.
    ["change", "click", "focusin"].forEach(function (name) { document.addEventListener(name, schedule); });
    new root.MutationObserver(schedule).observe(within, {
      childList: true, subtree: true, attributes: true, attributeFilter: ["class"],
    });
    schedule();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})(typeof window !== "undefined" ? window : globalThis);
