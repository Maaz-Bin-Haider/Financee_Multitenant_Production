// A History popup lists the latest 20 documents. Its button adds the 20 before them, and again,
// until the first one is shown. A popup of chosen dates lists everything, so it has no button.
(function (global) {
  "use strict";
  var PAGE = 20;
  var financeeGettext = typeof gettext === "function" ? gettext : function (message) { return message; };

  function button(rows, dated) {
    if (dated || !Array.isArray(rows) || rows.length < PAGE) return "";
    return '<button type="button" class="older-history" data-older-history>' + financeeGettext("Show older") + "</button>";
  }

  // row(entry, place) is the popup's own table row; search is its filter box.
  function attach(popup, url, body, row, search) {
    var more = popup.querySelector("[data-older-history]");
    if (!more) return;
    var shown = PAGE;
    more.addEventListener("click", function () {
      more.disabled = true;
      return fetch(url + "?skip=" + shown)
        .then(function (answer) { return answer.json(); })
        .then(function (rows) {
          if (!Array.isArray(rows)) throw new Error(rows.message);
          popup.querySelector(body).insertAdjacentHTML("beforeend", rows.map(function (entry, at) {
            return row(entry, shown + at);
          }).join(""));
          shown += rows.length;
          more.hidden = rows.length < PAGE;
          // The rows just added follow what is typed in the filter box.
          if (search && search.value) search.dispatchEvent(new Event(search.oninput ? "input" : "keyup"));
        })
        .catch(function () { more.textContent = financeeGettext("Cannot fetch history. Press to try again."); })
        .then(function () { more.disabled = false; });
    });
  }

  global.OlderHistory = { button: button, attach: attach };
})(typeof window !== "undefined" ? window : globalThis);
