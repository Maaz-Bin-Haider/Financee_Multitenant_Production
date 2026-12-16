/* One press of Save makes one entry.

   Save is switched off while a save is on its way, and every save carries a key of its own. A save
   that got no answer keeps its key, so sending it again unchanged is answered by the server and not
   saved twice (financee/save_once.py). Two saves that only look alike have two keys.

   SaveOnce.fetch(url, options)  fetch() for a save
   SaveOnce.hold() / release()   keep Save off while a saved screen is on its way out
   SaveOnce.sign(form)           for a form that a script submits
   <form data-save-once>         a form the browser submits

   Enter in a box of a line goes to the next box: only the Save button saves. */
(function (root) {
  "use strict";

  // How long Save stays off on a form the browser sends itself: the page never learns that it was stopped.
  const FORM_SECONDS = 15;

  const isFile = (value) => typeof value === "object" && value !== null && "lastModified" in value;

  /* What a save sends, to know it again. */
  function contentOf(url, body) {
    if (!body || typeof body !== "object") return `${url}\n${body || ""}`;
    const fields = Array.from(body, ([name, value]) =>
      [name, isFile(value) ? [value.name, value.size, value.lastModified] : value]);
    return `${url}\n${JSON.stringify(fields.filter(([name]) => name !== "save_key"))}`;
  }

  function newKey() {
    const bytes = root.crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  /* The keys of this page. Only a save that has no answer yet is remembered. */
  function keyring(makeKey) {
    let open = null;
    return {
      keyFor(content) {
        if (!open || open.content !== content) open = { key: makeKey(), content };
        return open.key;
      },
      answered() { open = null; },
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { contentOf, keyring };
    return;
  }

  const keys = keyring(newKey);
  let busy = false;
  let switchedOff = [];
  let timer = null;

  const saveButtons = () => Array.from(document.querySelectorAll("main button[type=submit], main button[data-save]"));

  function hold() {
    busy = true;
    const buttons = saveButtons().filter((button) => !button.disabled);
    buttons.forEach((button) => { button.disabled = true; });
    switchedOff = switchedOff.concat(buttons);
  }

  function release() {
    root.clearTimeout(timer);
    busy = false;
    switchedOff.forEach((button) => { button.disabled = false; });
    switchedOff = [];
  }

  function send(url, options) {
    // A press while another save is on its way is not a save of its own.
    if (busy) return new Promise(() => {});
    const key = keys.keyFor(contentOf(url, options.body));
    hold();
    return root.fetch(url, { ...options, headers: { ...options.headers, "X-Save-Key": key } }).then((response) => {
      if (response.status < 500) keys.answered(); // a gateway that gave up says nothing about the save
      return response;
    }).finally(release);
  }

  function sign(form, button) {
    let field = form.querySelector("input[name=save_key]");
    if (!field) {
      field = document.createElement("input");
      field.type = "hidden";
      field.name = "save_key";
      form.appendChild(field);
    }
    field.value = keys.keyFor(contentOf(button ? button.value : "", new FormData(form)));
  }

  // On the document: after the form's own scripts, which may stop the save to ask something first.
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (event.defaultPrevented || !form.matches("form[data-save-once]")) return;
    if (busy) {
      event.preventDefault();
      return;
    }
    sign(form, event.submitter);
    busy = true;
    // The browser reads the pressed button after this, and leaves out one that is switched off.
    root.setTimeout(hold, 0);
    timer = root.setTimeout(release, FORM_SECONDS * 1000);
  });

  /* A box of a line with no use of its own for Enter, such as the price, would send the whole form.
     On the window: after the screen's own scripts. */
  root.addEventListener("keydown", (event) => {
    const box = event.target;
    if (event.key !== "Enter" || event.defaultPrevented || event.isComposing
        || !(box instanceof Element) || !box.matches(".item-row input, .return-serial-row input")) return;
    event.preventDefault();
    const boxes = Array.from(document.querySelectorAll("main input, main select")).filter((other) =>
      other === box || (!other.readOnly && !other.disabled && other.offsetParent));
    (boxes[boxes.indexOf(box) + 1] || box).focus();
  });

  // A page the browser brings back from its history can be sent again.
  root.addEventListener("pageshow", (event) => { if (event.persisted) release(); });

  root.SaveOnce = { fetch: send, hold, release, sign };
})(typeof window !== "undefined" ? window : globalThis);
