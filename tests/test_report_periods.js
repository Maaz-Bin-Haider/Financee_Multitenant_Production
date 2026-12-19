#!/usr/bin/env node
/* Every screen goes by one date, Pakistan's, as the server does: at one in the morning there it is still
   yesterday in UTC. The periods of the Sales Reports and the dashboard start and end on the right day by
   that date, wherever the browser is. */
const { execFileSync } = require("child_process");
const assert = require("assert");
const fs = require("fs");
const path = require("path");

if (!process.env.PERIODS_ZONE) {
  for (const zone of ["Asia/Karachi", "UTC", "America/New_York"]) {
    execFileSync(process.execPath, [__filename], { env: { ...process.env, TZ: zone, PERIODS_ZONE: zone }, stdio: "inherit" });
  }
  console.log("Report periods: all checks passed.");
  process.exit(0);
}

const read = (name) => fs.readFileSync(path.join(__dirname, "..", "static", "js", name), "utf8").replace(/\r\n/g, "\n");
const take = (code, name) => {
  const start = code.indexOf(`\nfunction ${name}(`);
  assert.ok(start >= 0, name);
  return new Function(`${code.slice(start, code.indexOf("\n}\n", start) + 2)}; return ${name};`)();
};
const period = take(read("sales_reports.js"), "periodDates");
// The earlier Dashboard and the new one each carry the function: they must agree.
const ranges = ["home_script.js", "home_dashboard.js"].map((name) => take(read(name), "rangeToParams"));
const range = (name, today) => {
  const [earlier, later] = ranges.map((fn) => fn(name, today));
  assert.deepStrictEqual(later, earlier, `the two Dashboards differ on ${name} ${today}`);
  return earlier;
};
const zone = process.env.PERIODS_ZONE;

// ── Today ──────────────────────────────────────────────────────────────────
const page = { gettext: (text) => text };
new Function("window", "document", read("locale_ui.js"))(page, { documentElement: { dataset: { timeZone: "Asia/Karachi" } } });
for (const [time, today] of [
  ["2026-12-15T18:59:59Z", "2026-12-15"], ["2026-12-15T19:00:00Z", "2026-12-16"],
  ["2026-12-16T09:30:00Z", "2026-12-16"], ["2026-12-31T20:00:00Z", "2027-01-01"],
]) assert.strictEqual(page.financeeToday(new Date(time)), today, `${zone} ${time}`);
assert.match(page.financeeToday(), /^\d{4}-\d{2}-\d{2}$/);

const root = path.join(__dirname, "..");
const files = (folder, end) => fs.readdirSync(path.join(root, folder), { recursive: true })
  .filter((name) => name.endsWith(end)).map((name) => path.join(root, folder, name));
assert.ok(fs.readFileSync(path.join(root, "templates", "base", "base.html"), "utf8").includes('data-time-zone="{{ TIME_ZONE }}"'));
for (const file of [...files("static/js", ".js"), ...files("templates", ".html")]) {
  const own = fs.readFileSync(file, "utf8").split("\n").filter((line) => !/^\s*\/\//.test(line)).join("\n");
  assert.ok(!/new Date\(\)\.toISOString|valueAsDate = new Date|new Date\(\)\.getFullYear/.test(own), `${file} works out today by itself`);
}

// ── Periods ────────────────────────────────────────────────────────────────
for (const [today, month, last, year, week, thirty] of [
  ["2026-12-16", "2026-12-01", ["2026-11-01", "2026-11-30"], "2026-01-01", "2026-12-10", "2026-11-17"],
  ["2027-01-01", "2027-01-01", ["2026-12-01", "2026-12-31"], "2027-01-01", "2026-12-26", "2026-12-03"],
  ["2028-03-31", "2028-03-01", ["2028-02-01", "2028-02-29"], "2028-01-01", "2028-03-25", "2028-03-02"],
  ["2026-07-01", "2026-07-01", ["2026-06-01", "2026-06-30"], "2026-01-01", "2026-06-25", "2026-06-02"],
]) {
  assert.deepStrictEqual(period("this_month", today), { from: month, to: today }, `${zone} ${today}`);
  assert.deepStrictEqual(period("last_month", today), { from: last[0], to: last[1] }, `${zone} ${today}`);
  assert.deepStrictEqual(period("this_year", today), { from: year, to: today }, `${zone} ${today}`);
  for (const [name, from] of [["today", today], ["mtd", month], ["ytd", year], ["7d", week], ["30d", thirty]]) {
    assert.deepStrictEqual(range(name, today), { from, to: today }, `${zone} ${today} ${name}`);
  }
  const days = (name) => (new Date(range(name, today).to) - new Date(range(name, today).from)) / 864e5 + 1;
  assert.deepStrictEqual([days("7d"), days("30d")], [7, 30]);
}
assert.deepStrictEqual(range("all", "2026-12-16"), {});
