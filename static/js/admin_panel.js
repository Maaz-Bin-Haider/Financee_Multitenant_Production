/*
 * The admin panel's pages: menu, search, tabs, unsaved changes, the payment drawer and the permission ticks.
 *
 * Nothing is decided here. Every form is an ordinary Django form that is sent whole, and works without this
 * script (then all tabs are shown one under the other).
 */
(function () {
  "use strict";

  document.documentElement.classList.add("ap-js");

  const all = (selector, root) => Array.from((root || document).querySelectorAll(selector));
  const one = (selector, root) => (root || document).querySelector(selector);
  const plain = (text) => (text || "").trim().toLowerCase();
  const tell = (field) => field.dispatchEvent(new Event("change", { bubbles: true }));

  /* ── Menu on a phone ── */
  function menu() {
    const button = one("[data-ap-menu]");
    if (!button) return;
    const show = (open) => {
      document.body.classList.toggle("ap-menu-open", open);
      button.setAttribute("aria-expanded", String(open));
    };
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      show(!document.body.classList.contains("ap-menu-open"));
    });
    document.addEventListener("click", (event) => { if (!event.target.closest("#ap-side")) show(false); });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") show(false); });
  }

  /* ── Search for a company or a person ── */
  function find() {
    const form = one("[data-ap-find]");
    if (!form) return;
    const input = one("input", form);
    const list = one(".ap-found", form);
    let timer = 0;
    let asked = 0;
    const close = () => { list.hidden = true; };
    const draw = (found) => {
      list.replaceChildren(...found.map((entry) => {
        const link = document.createElement("a");
        const name = document.createElement("strong");
        const about = document.createElement("small");
        link.href = entry.url;
        name.textContent = entry.name;
        about.textContent = entry.kind + " · " + entry.about;
        link.append(name, about);
        return link;
      }));
      if (!found.length) list.textContent = "Nothing found.";
      list.hidden = false;
    };
    input.addEventListener("input", () => {
      clearTimeout(timer);
      const words = input.value.trim();
      const mine = ++asked;
      if (!words) return close();
      timer = setTimeout(() => {
        fetch(form.dataset.apFind + "?q=" + encodeURIComponent(words), { credentials: "same-origin" })
          .then((answer) => (answer.ok ? answer.json() : Promise.reject(answer)))
          .then((data) => { if (mine === asked) draw(data.found); })
          .catch(() => { if (mine === asked) close(); });
      }, 180);
    });
    form.addEventListener("keydown", (event) => {
      const links = all("a", list);
      const at = links.indexOf(document.activeElement);
      if (event.key === "Escape") { close(); input.focus(); }
      if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !list.hidden && links.length) {
        event.preventDefault();
        const next = at + (event.key === "ArrowDown" ? 1 : -1);
        (next < 0 ? input : links[Math.min(next, links.length - 1)]).focus();
      }
    });
    document.addEventListener("click", (event) => { if (!form.contains(event.target)) close(); });
  }

  /* ── Lists: hide what does not match, open a row by a press anywhere on it ── */
  function lists() {
    all("[data-ap-rows]").forEach((input) => {
      const list = one(input.dataset.apRows);
      if (!list) return;
      const rows = all("tr[data-ap-words]", list);
      const nothing = one("[data-ap-nothing]", list);
      input.addEventListener("input", () => {
        const words = plain(input.value);
        let shown = 0;
        rows.forEach((row) => {
          row.hidden = !plain(row.dataset.apWords).includes(words);
          shown += row.hidden ? 0 : 1;
        });
        if (nothing) nothing.hidden = Boolean(shown) || !rows.length;
      });
    });
    all(".ap-list tr[data-ap-words]").forEach((row) => {
      row.addEventListener("click", (event) => {
        const link = one(".ap-who", row);
        if (link && !event.target.closest("a, input, button, label, .action-checkbox")) link.click();
      });
    });
  }

  /* ── Tabs: the page's address remembers which one is open ── */
  function tabs() {
    const bar = one("[data-ap-tabs]");
    if (!bar) return;
    const names = all("[data-ap-tab]", bar);
    const open = (name) => {
      if (!names.some((tab) => tab.dataset.apTab === name)) return;
      names.forEach((tab) => {
        const on = tab.dataset.apTab === name;
        tab.classList.toggle("on", on);
        tab.setAttribute("aria-selected", String(on));
        if (on && bar.scrollWidth > bar.clientWidth) tab.scrollIntoView({ block: "nearest", inline: "nearest" });
      });
      all("[data-ap-pane]").forEach((pane) => pane.classList.toggle("on", pane.dataset.apPane === name));
    };
    bar.addEventListener("click", (event) => {
      const tab = event.target.closest("[data-ap-tab]");
      if (!tab) return;
      event.preventDefault();
      history.replaceState(null, "", location.pathname + location.search + "#" + tab.dataset.apTab);
      open(tab.dataset.apTab);
    });
    window.addEventListener("hashchange", () => open(location.hash.slice(1)));
    open(names[0].dataset.apTab);
    const wrong = one("[data-ap-pane] .errorlist");
    open(wrong ? wrong.closest("[data-ap-pane]").dataset.apPane : location.hash.slice(1));
  }

  /* ── What is changed and not saved ── */
  function guard() {
    const form = one("[data-ap-guard]");
    const bar = form && one("[data-ap-save]", form);
    if (!bar) return;
    const undo = one("[data-ap-undo]", bar);
    const count = one("[data-ap-count]", bar);
    const names = one("[data-ap-names]", bar);
    const start = count.textContent;
    const refused = Boolean(one(".errornote", form));
    const value = (field) => (field.type === "checkbox" || field.type === "radio" ? field.checked : field.value);
    const fields = () => Array.from(form.elements).filter((field) =>
      field.name && field.type !== "submit" && !/^csrf|_FORMS$|__prefix__/.test(field.name));
    const before = new Map(fields().map((field) => [field, value(field)]));
    const changed = () => fields().filter((field) =>
      (before.has(field) ? value(field) !== before.get(field) : field.type !== "hidden" && value(field)));
    const nameOf = (field) => {
      if (field.dataset.label) return field.dataset.label;
      if (field.name.endsWith("-DELETE")) return "a person taken out";
      if (!before.has(field)) return "a person added";
      const label = field.labels && field.labels[0];
      return label ? label.textContent.trim().replace(/:$/, "") : field.name;
    };
    let leaving = false;

    const look = () => {
      const now = changed();
      const labels = Array.from(new Set(now.map(nameOf)));
      all(".ap-changed", form).forEach((row) => row.classList.remove("ap-changed"));
      now.forEach((field) => {
        const row = field.closest(".ap-rights label, .form-row");
        if (row) row.classList.add("ap-changed");
      });
      bar.classList.toggle("on", now.length > 0);
      undo.hidden = !now.length;
      count.textContent = !now.length ? start
        : now.length === 1 ? "1 change not saved." : now.length + " changes not saved.";
      names.textContent = labels.slice(0, 3).join(", ") + (labels.length > 3 ? " and " + (labels.length - 3) + " more" : "");
      all("[data-ap-unsaved]").forEach((note) => {
        note.hidden = !now.length;
        all("[type=submit]", note.closest("form")).forEach((button) => { button.disabled = now.length > 0; });
      });
    };

    form.addEventListener("input", look);
    form.addEventListener("change", look);
    // The list of people (select2) tells only jQuery when somebody is chosen.
    if (window.django && window.django.jQuery) {
      window.django.jQuery(form).on("change", "select", look);
      window.django.jQuery(document).on("formset:added formset:removed", look);
    }
    document.addEventListener("formset:removed", look);
    undo.addEventListener("click", () => {
      changed().forEach((field) => {
        if (!before.has(field)) {
          const row = field.closest("tr");
          const remove = row && one(".inline-deletelink", row);
          if (remove) remove.click();
          return;
        }
        if (typeof before.get(field) === "boolean") field.checked = before.get(field);
        else field.value = before.get(field);
        tell(field);
      });
      look();
    });
    form.addEventListener("submit", () => {
      leaving = true;
      // The answer comes back to this same tab.
      form.action = location.pathname + location.search + location.hash;
    });
    window.addEventListener("beforeunload", (event) => {
      if (!leaving && (refused || changed().length)) event.preventDefault();
    });
    look();
  }

  /* ── Options and features: one group at a time, or everything that matches ── */
  function options() {
    const pane = one(".ap-options");
    if (!pane) return;
    const buttons = all("[data-ap-group]", pane);
    const groups = all("[data-ap-options-of]", pane);
    const search = one("[data-ap-options]", pane);
    const nothing = one("[data-ap-no-option]", pane);
    const open = (key) => {
      buttons.forEach((button) => button.classList.toggle("on", button.dataset.apGroup === key));
      groups.forEach((group) => group.classList.toggle("on", group.dataset.apOptionsOf === key));
    };
    const count = () => buttons.forEach((button) => {
      const ticks = all('[data-ap-options-of="' + button.dataset.apGroup + '"] input[type=checkbox]', pane);
      one("b", button).textContent = ticks.filter((tick) => tick.checked).length + " of " + ticks.length;
    });
    const filter = () => {
      const words = plain(search.value);
      let shown = 0;
      pane.classList.toggle("ap-searching", Boolean(words));
      all(".form-row", pane).forEach((row) => {
        row.classList.toggle("ap-hide", Boolean(words) && !plain(row.textContent).includes(words));
        shown += row.classList.contains("ap-hide") || row.classList.contains("hidden") ? 0 : 1;
      });
      all("fieldset", pane).forEach((set) =>
        set.classList.toggle("ap-hide", Boolean(words) && !one(".form-row:not(.ap-hide)", set)));
      nothing.hidden = !words || shown > 0;
    };
    buttons.forEach((button) => button.addEventListener("click", () => {
      search.value = "";
      filter();
      open(button.dataset.apGroup);
    }));
    search.addEventListener("input", filter);
    search.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
    pane.addEventListener("change", count);
    const wrong = one(".errorlist", pane);
    if (wrong) open(wrong.closest("[data-ap-options-of]").dataset.apOptionsOf);
    count();
  }

  /* ── Drawer ── */
  function drawers() {
    all("[data-ap-open]").forEach((link) => {
      const drawer = document.getElementById(link.dataset.apOpen);
      if (!drawer || !drawer.showModal) return; // the link leads to a page of its own
      const show = () => {
        drawer.showModal();
        const first = one("input:not([type=hidden])", drawer);
        if (first) first.focus();
      };
      link.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey) return;
        event.preventDefault();
        show();
      });
      drawer.addEventListener("click", (event) => {
        if (event.target === drawer || event.target.closest("[data-ap-close]")) drawer.close();
      });
      const asked = new URLSearchParams(location.search);
      if (asked.has("pay")) {
        asked.delete("pay");
        const rest = asked.toString();
        history.replaceState(null, "", location.pathname + (rest ? "?" + rest : "") + location.hash);
        show();
      }
    });
  }

  /* ── A payment: months by a press, and what it will do, worked out by the server ── */
  function payments() {
    all("[data-ap-payment]").forEach((form) => {
      const months = one("[name=months_covered]", form);
      const date = one("[name=date_received]", form);
      const say = one("[data-ap-until]", form);
      const buttons = all("[data-months]", form);
      let asked = 0;
      const look = () => {
        const mine = ++asked;
        buttons.forEach((button) => button.classList.toggle("on", button.dataset.months === months.value));
        const query = new URLSearchParams({ months: months.value, date: date.value });
        fetch(form.dataset.apPayment + "?" + query, { credentials: "same-origin" })
          .then((answer) => (answer.ok ? answer.json() : Promise.reject(answer)))
          .then((data) => {
            if (mine !== asked) return;
            say.hidden = !data.until;
            if (!data.until) return;
            const until = document.createElement("strong");
            until.textContent = data.until;
            say.replaceChildren("Paid until becomes ", until, ". " + data.note);
            say.classList.toggle("warn", !data.works);
          })
          .catch(() => { if (mine === asked) say.hidden = true; });
      };
      buttons.forEach((button) => button.addEventListener("click", () => { months.value = button.dataset.months; look(); }));
      months.addEventListener("input", look);
      date.addEventListener("change", look);
      form.addEventListener("submit", (event) => {
        if (form.dataset.sent) event.preventDefault(); // the server keeps it to one payment as well
        form.dataset.sent = "1";
      });
      look();
    });
  }

  /* ── Permissions ── */
  function rights() {
    all("[data-ap-rights]").forEach((box) => {
      const technical = one("details", box);
      const ticks = all("input[type=checkbox]", box).filter((tick) => !technical || !technical.contains(tick));
      const work = ticks.filter((tick) => tick.value !== box.dataset.phone); // a set never touches the phone app
      const sets = all("[data-ap-set]", box);
      const about = one("[data-ap-set-about]", box);
      const copy = one("[data-ap-copy]", box);
      const search = one("[data-ap-find-right]", box);

      const look = () => {
        one("[data-ap-ticked]", box).textContent = ticks.filter((tick) => tick.checked).length;
        const now = work.filter((tick) => tick.checked).map((tick) => tick.value).sort().join();
        sets.forEach((set) => {
          const on = set.dataset.apSet.split(",").filter(Boolean).sort().join() === now;
          set.classList.toggle("on", on);
          set.setAttribute("aria-pressed", String(on));
        });
      };
      const tickOnly = (ids) => {
        const wanted = new Set(ids.map(String));
        work.forEach((tick) => { tick.checked = wanted.has(tick.value); });
        tell(work[0]);
      };

      sets.forEach((set) => set.addEventListener("click", () => {
        tickOnly(set.dataset.apSet.split(",").filter(Boolean));
        copy.value = "";
        about.textContent = set.title + " Nothing is saved until you press Save.";
      }));
      copy.addEventListener("change", (event) => {
        event.stopPropagation();
        if (!copy.value) return;
        const from = copy.value;
        fetch(copy.dataset.apCopy.replace("/0/", "/" + from + "/"), { credentials: "same-origin" })
          .then((answer) => (answer.ok ? answer.json() : Promise.reject(answer)))
          .then((data) => {
            if (copy.value !== from) return;
            tickOnly(data.ids);
            about.textContent = "Copied from " + data.name + ", without the phone app."
              + (data.groups.length ? " Groups are not copied: " + data.name + " is in " + data.groups.join(", ") + "." : "")
              + " Nothing is saved until you press Save.";
          })
          .catch(() => { about.textContent = "The ticks could not be fetched. Nothing was changed. Try again."; });
      });
      box.addEventListener("change", (event) => {
        const tick = event.target;
        const row = event.isTrusted && tick.closest("[data-ap-row]");
        if (row) {
          // Nothing can be added, changed or deleted on a screen the person cannot open.
          const see = one("[data-act=See]", row);
          if (tick === see && !see.checked) all("input", row).forEach((other) => { other.checked = false; });
          if (tick !== see && tick.checked) see.checked = true;
        }
        const opens = event.isTrusted && tick.checked && tick.closest("[data-ap-opens]");
        if (opens) one("input", opens).checked = true;
        look();
      });
      search.addEventListener("input", () => {
        const words = plain(search.value);
        const hit = (tick) => tick.dataset.words.includes(words);
        let shown = 0;
        all("[data-ap-row]", box).forEach((row) => { row.hidden = !all("input", row).some(hit); shown += row.hidden ? 0 : 1; });
        all(".ap-ticks label", box).forEach((label) => { label.hidden = !hit(one("input", label)); shown += label.hidden ? 0 : 1; });
        all(".ap-matrix", box).forEach((card) => { card.hidden = !one("[data-ap-row]:not([hidden])", card); });
        all(".ap-ticks", box).forEach((card) => { card.hidden = !one("label:not([hidden])", card); });
        if (technical) technical.open = Boolean(words) && !technical.hidden;
        one("[data-ap-no-right]", box).hidden = shown > 0;
      });
      search.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
      look();
    });
  }

  function init() {
    menu();
    find();
    lists();
    tabs();
    options();
    rights();
    guard();
    payments();
    drawers();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
