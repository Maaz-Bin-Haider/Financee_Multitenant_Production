#!/usr/bin/env node
/* The Dashboard's Overview: figures in whole rupees with lakh and crore beside them, the net profit
   of the month so far (a day is never judged alone and nothing is called a loss), the bell that
   carries a count and opens nothing by itself, the popup of the day's expenses, and the entries
   counted for today. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const code = fs.readFileSync(path.join(__dirname, "..", "static", "js", "home_script.js"), "utf8").replace(/\r\n/g, "\n");

function between(from, to) {
  const start = code.indexOf(from), end = code.indexOf(to, start);
  assert.ok(start >= 0 && end > start, from);
  return code.slice(start, end);
}
function body(head) {
  const start = code.lastIndexOf(`\n${head}`);
  assert.ok(start >= 0, head);
  return code.slice(start, code.indexOf("\n}\n", start) + 2);
}

/* A page of the named boxes; a box that is not on the page is null, as in the browser. */
function page(ids) {
  const boxes = {};
  ids.forEach((id) => {
    const names = new Set();
    boxes[id] = {
      id, textContent: "", innerHTML: "", hidden: true,
      classList: {
        toggle(name, on) { if (on === undefined ? !names.has(name) : on) names.add(name); else names.delete(name); },
        add: (name) => names.add(name), remove: (name) => names.delete(name), contains: (name) => names.has(name),
      },
    };
  });
  return boxes;
}

function overview({ today, boxes, apiFetch, stored = {}, showModal = () => {} }) {
  const helpers = between("const PKR = ", "const shown = ") + body("function rangeToParams(");
  const parts = [
    "const monthSoFar = { profit: null, expenses: null };", body("async function loadMonthSoFar("), body("function showMonthSoFar("),
    body("async function loadSmartAlerts("), body("async function loadExpenseKpi("), body("function rsExactHtml("), "let expensesToday = null;",
    body("async function openTodayExpenses("), "let allTxns = [], txnType = 'all';", body("function showEntriesToday("),
  ];
  const run = new Function("document", "financeeGettext", "financeeFormat", "financeeToday", "apiFetch", "API", "localStorage",
    "showModal", "emptyState", "skeletonRows", `${helpers}\n${parts.join("\n")}
     return { fmtRs, rsHtml, lakhWords, setMoney, loadMonthSoFar, showMonthSoFar, monthSoFar, loadSmartAlerts, loadExpenseKpi,
              openTodayExpenses, showEntriesToday, entries: (list, kind = "all") => { allTxns = list; txnType = kind; } };`);
  const gettext = (text) => text;
  return run({ getElementById: (id) => boxes[id] || null }, gettext,
    (text, values) => text.replace(/%\((\w+)\)s/g, (_, key) => String(values[key])), () => today, apiFetch,
    { salesChart: "chart", smartAlerts: "alerts", expenseKpi: "kpi", expenseDescriptions: "descriptions" },
    { getItem: (key) => (key in stored ? stored[key] : null), setItem: (key, value) => { stored[key] = value; }, removeItem: (key) => { delete stored[key]; } },
    showModal, (text) => `<p>${text}</p>`, () => "");
}

async function main() {
  // ── Whole rupees, and lakh and crore in words ────────────────────────────
  const plain = overview({ today: "2026-12-19", boxes: {}, apiFetch: async () => null });
  assert.strictEqual(plain.fmtRs(535600.4), "Rs 535,600");
  assert.strictEqual(plain.fmtRs("-1250"), "−Rs 1,250");
  assert.strictEqual(plain.fmtRs(-0.4), "Rs 0", "a few paisas under zero are not a minus");
  assert.strictEqual(plain.rsHtml(25), '<span class="fd-rs">Rs</span> 25');
  assert.strictEqual(plain.lakhWords(535600), "5.36 lakh");
  assert.strictEqual(plain.lakhWords(12500000), "1.25 crore");
  assert.strictEqual(plain.lakhWords(99999), "", "nothing below one lakh");
  const figure = page(["cash"]);
  overview({ today: "2026-12-19", boxes: figure, apiFetch: async () => null }).setMoney("cash", 123456789);
  assert.ok(figure.cash.classList.contains("fd-fig--l"), "a long figure is set a size smaller");
  plain.setMoney("not-on-the-page", 5);

  // ── The month so far ─────────────────────────────────────────────────────
  const month = ["fd-net-row", "fd-net-month", "fd-net-note", "fd-sale-yesterday", "fd-sale-yesterday-amt",
                 "kpi-expense-today", "kpi-expense-month", "kpi-expense-year", "fd-expense-today"];
  const days = [
    { date: "2026-11-30", revenue: 9000, profit: 999 },
    { date: "2026-12-01", revenue: 500, profit: 100 },
    { date: "2026-12-18", revenue: 360, profit: 160 },
  ];
  let boxes = page(month), asked = [], expenses = { today: 0, this_month: 100, this_year: 100 };
  const api = async (url, params) => { asked.push([url, params]); return url === "chart" ? days.filter((day) => day.date >= params.from && day.date <= params.to) : url === "kpi" ? expenses : null; };
  let screen = overview({ today: "2026-12-19", boxes, apiFetch: api });
  await screen.loadMonthSoFar();
  assert.deepStrictEqual(asked[0], ["chart", { from: "2026-12-01", to: "2026-12-19" }]);
  assert.strictEqual(screen.monthSoFar.profit, 260, "only this month's days are counted");
  assert.strictEqual(boxes["fd-sale-yesterday-amt"].innerHTML, '<span class="fd-rs">Rs</span> 360');
  assert.strictEqual(boxes["fd-sale-yesterday"].hidden, false);
  assert.strictEqual(boxes["fd-net-month"].innerHTML, "", "nothing is shown until the expenses are known too");
  await screen.loadExpenseKpi();
  assert.strictEqual(boxes["fd-net-month"].innerHTML, '<span class="fd-rs">Rs</span> 160');
  assert.strictEqual(boxes["fd-net-note"].textContent, "Profit Rs 260 − expenses Rs 100");
  assert.ok(!boxes["fd-net-row"].classList.contains("is-behind"));
  assert.strictEqual(boxes["fd-expense-today"].innerHTML, '<span class="fd-rs">Rs</span> 0');

  // A day without a sale changes nothing; a month in which expenses are ahead is said calmly.
  expenses = { today: 400, this_month: 500, this_year: 500 };
  await screen.loadExpenseKpi();
  assert.strictEqual(boxes["fd-net-month"].innerHTML, '−<span class="fd-rs">Rs</span> 240');
  assert.strictEqual(boxes["fd-net-note"].textContent, "Expenses are ahead of profit so far");
  assert.ok(boxes["fd-net-row"].classList.contains("is-behind"));
  assert.ok(!boxes["fd-net-month"].classList.contains("fd-neg"), "not in the red of a loss");
  assert.ok(!/loss/i.test(between("async function loadMonthSoFar(", "let salesChart").replace(/\/\/.*$/gm, "")), "the word is never shown");

  // On the first of a month the same request still brings yesterday's sale, and no profit of the old month.
  boxes = page(month); asked = [];
  screen = overview({ today: "2026-12-01", boxes, apiFetch: api });
  await screen.loadMonthSoFar();
  assert.deepStrictEqual(asked[0][1], { from: "2026-11-30", to: "2026-12-01" });
  assert.strictEqual(screen.monthSoFar.profit, 100);
  assert.strictEqual(boxes["fd-sale-yesterday-amt"].innerHTML, '<span class="fd-rs">Rs</span> 9,000');

  // ── The bell ─────────────────────────────────────────────────────────────
  const bell = ["bell-badge", "dash-alerts-bell", "alerts-modal-body"];
  const never = () => { throw new Error("the list opened by itself"); };
  const alerts = [{ type: "warning", icon: "fa-box", title: "Low <stock>", message: "3 items" }, { type: "danger", icon: "fa-x", title: "b", message: "c" }];
  boxes = page(bell);
  await overview({ today: "2026-12-19", boxes, apiFetch: async () => alerts, showModal: never }).loadSmartAlerts();
  assert.strictEqual(boxes["bell-badge"].textContent, 2);
  assert.strictEqual(boxes["bell-badge"].hidden, false);
  assert.ok(boxes["alerts-modal-body"].innerHTML.includes("Low &lt;stock&gt;"));
  boxes = page(bell);
  await overview({ today: "2026-12-19", boxes, apiFetch: async () => alerts, stored: { dash_alerts_dismissed: "2026-12-19" }, showModal: never }).loadSmartAlerts();
  assert.strictEqual(boxes["bell-badge"].hidden, true, "not counted again today");
  assert.ok(boxes["alerts-modal-body"].innerHTML.includes("3 items"), "the list can still be opened");
  boxes = page(bell);
  await overview({ today: "2026-12-20", boxes, apiFetch: async () => alerts, stored: { dash_alerts_dismissed: "2026-12-19" }, showModal: never }).loadSmartAlerts();
  assert.strictEqual(boxes["bell-badge"].hidden, false, "counted again the next day");
  boxes = page(bell);
  await overview({ today: "2026-12-19", boxes, apiFetch: async () => null, showModal: never }).loadSmartAlerts();
  assert.strictEqual(boxes["bell-badge"].hidden, true);
  assert.ok(boxes["alerts-modal-body"].innerHTML.includes("Nothing needs your attention right now."));

  // ── Today's expenses ─────────────────────────────────────────────────────
  const popup = ["today-expenses-body", "today-expenses-total"];
  let opened = [], rows = [{ description: "Tea & lunch", category: "Office", total: 200 }, { description: "Rent", category: "Shop", total: 100 }];
  boxes = page(popup); asked = [];
  const dayApi = async (url, params) => { asked.push([url, params]); return url === "descriptions" ? rows : { today: 450 }; };
  await overview({ today: "2026-12-19", boxes, apiFetch: dayApi, showModal: (id) => opened.push(id) }).openTodayExpenses();
  assert.deepStrictEqual(opened, ["today-expenses-modal-overlay"]);
  assert.deepStrictEqual(asked[0], ["descriptions", { limit: 100, from: "2026-12-19", to: "2026-12-19" }]);
  assert.ok(boxes["today-expenses-body"].innerHTML.includes("Tea &amp; lunch"));
  assert.ok(/Other entries[\s\S]*<span class="fd-rs">Rs<\/span> 150</.test(boxes["today-expenses-body"].innerHTML), "entries without a note make up the difference");
  assert.ok(boxes["today-expenses-total"].innerHTML.includes('<span class="fd-rs">Rs</span> 450<'));
  boxes = page(popup); rows = [{ description: "Rent", category: "Shop", total: 450 }];
  await overview({ today: "2026-12-19", boxes, apiFetch: dayApi }).openTodayExpenses();
  assert.ok(!boxes["today-expenses-body"].innerHTML.includes("Other entries"));
  boxes = page(popup); rows = [{ description: "Rent", category: "Shop", total: 450.5 }];
  await overview({ today: "2026-12-19", boxes, apiFetch: async (url) => (url === "descriptions" ? rows : { today: 400.5 }) }).openTodayExpenses();
  assert.ok(/Rent[\s\S]*Rs<\/span> 450\.50<[\s\S]*Money back[\s\S]*−<span class="fd-rs">Rs<\/span> 50</.test(boxes["today-expenses-body"].innerHTML),
    "money an expense party gave back is named, and paisas are shown when there are any");
  boxes = page(popup); rows = [];
  await overview({ today: "2026-12-19", boxes, apiFetch: async (url) => (url === "descriptions" ? [] : { today: 0 }) }).openTodayExpenses();
  assert.ok(boxes["today-expenses-body"].innerHTML.includes("No expense today."));

  // ── Entries today ────────────────────────────────────────────────────────
  boxes = page(["fd-entries-today", "fd-entries-count"]);
  screen = overview({ today: "2026-12-19", boxes, apiFetch: async () => null });
  const entry = (date) => ({ txn_date: date });
  screen.entries([entry("2026-12-19"), entry("2026-12-19"), entry("2026-12-18")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "2 entries today");
  assert.strictEqual(boxes["fd-entries-today"].hidden, false);
  screen.entries([entry("2026-12-19")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "1 entry today");
  screen.entries(Array.from({ length: 20 }, () => entry("2026-12-19"))); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-count"].textContent, "20+ entries today", "the list holds the latest 20 only");
  screen.entries([entry("2026-12-18")]); screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-today"].hidden, true);
  screen.entries([entry("2026-12-19")], "Sale"); boxes["fd-entries-today"].hidden = true; screen.showEntriesToday();
  assert.strictEqual(boxes["fd-entries-today"].hidden, true, "a list of one kind is not the day's count");

  console.log("dashboard pages: all checks passed");
}

main().catch((error) => { console.error(error); process.exit(1); });
