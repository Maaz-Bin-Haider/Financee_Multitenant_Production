/* The groups of the side panel (templates/base/nav_groups.html), which both looks include: a group with
   nothing in it goes, a group with one link shows that link, the group of the open page is open, and only
   what the user opens or shuts is remembered. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");

const read = file => fs.readFileSync(path.join(__dirname, "..", file), "utf8");
const part = read("templates/base/nav_groups.html");
const script = part.slice(part.indexOf("<script>") + 8, part.indexOf("</script>"));

/* groups: { name: [is the link the open page?, ...] } */
function menu(groups, stored, blocked) {
  const saved = { value: stored === undefined ? null : stored };
  const shown = [];
  Object.entries(groups).forEach(([name, links]) => {
    const group = { dataset: { navGroup: name }, open: false, links: links.map(active => ({ active, group: name })) };
    group.summary = { addEventListener: (kind, act) => { assert.strictEqual(kind, "click"); group.press = act; } };
    group.querySelectorAll = what => { assert.strictEqual(what, "a"); return group.links; };
    group.querySelector = what => what === "summary" ? group.summary : group.links.find(link => link.active) || null;
    group.remove = () => shown.splice(shown.indexOf(group), 1);
    group.replaceWith = link => shown.splice(shown.indexOf(group), 1, link);
    shown.push(group);
  });
  const document = { querySelectorAll: what => shown.filter(one => one.dataset && (!what.endsWith("[open]") || one.open)) };
  const refuse = () => { throw new Error("blocked"); };
  const localStorage = blocked ? { getItem: refuse, setItem: refuse } : {
    getItem: key => { assert.strictEqual(key, "financee_nav_open"); return saved.value; },
    setItem: (key, value) => { saved.value = value; },
  };
  new Function("document", "localStorage", "setTimeout", script)(document, localStorage, act => act());
  const of = name => shown.find(one => one.dataset && one.dataset.navGroup === name);
  /* The browser opens or shuts the group; the script then hears the press. */
  const press = name => { of(name).open = !of(name).open; of(name).press(); };
  return { shown, of, press, kept: () => JSON.parse(saved.value || "[]") };
}

let one = menu({ opening: [], more: [false, false] });
assert.ok(!one.of("opening") && one.of("more"), "a group with nothing in it goes");

one = menu({ opening: [false] });
assert.deepStrictEqual(one.shown, [{ active: false, group: "opening" }], "one link stands alone, without a group");

one = menu({ opening: [false, false, false] });
assert.strictEqual(one.of("opening").open, false, "shut until it is pressed");
one.press("opening");
assert.deepStrictEqual(one.kept(), ["opening"], "opened by the user: remembered");
one.press("opening");
assert.deepStrictEqual(one.kept(), [], "shut by the user: forgotten");

one = menu({ opening: [false, false, false], more: [false, false] }, '["opening"]');
assert.ok(one.of("opening").open && !one.of("more").open, "open again on the next page");

one = menu({ opening: [false, true, false], more: [false, false] });
assert.ok(one.of("opening").open, "the group of the open page is open");
one.press("more");
assert.deepStrictEqual(one.kept(), ["more"], "the open page's group is not a choice to remember");

for (const stored of ["not json", undefined]) assert.strictEqual(menu({ opening: [false, false] }, stored).of("opening").open, false);
one = menu({ opening: [false, false] }, undefined, true);
one.press("opening");
assert.ok(one.of("opening").open, "works where the browser keeps nothing");

/* Both looks include the one script, and the menu's own filter opens a group that holds a match in both. */
const base = read("templates/base/base.html"), fresh = read("templates/base/new_look_side_panel.html");
for (const file of [base, fresh]) {
  assert.strictEqual(file.split('{% include "base/nav_groups.html" %}').length, 2);
  assert.ok(file.indexOf("</nav>") < file.indexOf('{% include "base/nav_groups.html" %}'));
  assert.ok(!file.includes("financee_nav_open"));
}
const filter = base.slice(base.indexOf("function filterNavLinks()"), base.indexOf("</script>", base.indexOf("function filterNavLinks()")));
assert.ok(!filter.includes("{%"), "the filter is the same in both looks");
function search(query, labels) {
  const flags = target => { target.classList = { toggle: (name, on) => { target.hidden = on; } }; return target; };
  const links = labels.map(label => flags({ textContent: label }));
  const group = flags({ open: false, querySelector: () => links.find(link => !link.hidden) || null });
  const document = {
    getElementById: () => ({ value: query }),
    querySelectorAll: what => what === ".nav-links a" ? links : [group],
  };
  new Function("document", filter + "\nfilterNavLinks();")(document);
  return { seen: links.filter(link => !link.hidden).map(link => link.textContent), group };
}
const labels = ["Opening Cash", "Opening Stock", "Owner Equity"];
let found = search("STOCK", labels);
assert.deepStrictEqual(found.seen, ["Opening Stock"]);
assert.ok(found.group.open && !found.group.hidden);
found = search("sales", labels);
assert.ok(found.group.hidden && !found.group.open);
found = search("", labels);
assert.ok(!found.group.hidden && !found.group.open && found.seen.length === 3);

console.log("Side panel groups: empty, single, open page, remembered, blocked storage and search checks passed.");
