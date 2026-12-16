#!/usr/bin/env node
/* The periods of the Sales Reports and the dashboard start and end on the right day, wherever the
   browser is: in Pakistan a month began on the last day of the month before. */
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
const range = take(read("home_script.js"), "rangeToParams");
const zone = process.env.PERIODS_ZONE;

for (const [time, month, last, year, week, thirty] of [
  ["2026-12-16T09:30:00Z", "2026-12-01", ["2026-11-01", "2026-11-30"], "2026-01-01", "2026-12-10", "2026-11-17"],
  ["2027-01-01T06:00:00Z", "2027-01-01", ["2026-12-01", "2026-12-31"], "2027-01-01", "2026-12-26", "2026-12-03"],
  ["2028-03-31T18:00:00Z", "2028-03-01", ["2028-02-01", "2028-02-29"], "2028-01-01", "2028-03-25", "2028-03-02"],
  ["2026-07-01T00:00:00Z", "2026-07-01", ["2026-06-01", "2026-06-30"], "2026-01-01", "2026-06-25", "2026-06-02"],
]) {
  const now = new Date(time);
  const today = time.slice(0, 10);
  assert.deepStrictEqual(period("this_month", now), { from: month, to: today }, `${zone} ${time}`);
  assert.deepStrictEqual(period("last_month", now), { from: last[0], to: last[1] }, `${zone} ${time}`);
  assert.deepStrictEqual(period("this_year", now), { from: year, to: today }, `${zone} ${time}`);
  for (const [name, from] of [["today", today], ["mtd", month], ["ytd", year], ["7d", week], ["30d", thirty]]) {
    assert.deepStrictEqual(range(name, now), { from, to: today }, `${zone} ${time} ${name}`);
  }
  const days = (name) => (new Date(range(name, now).to) - new Date(range(name, now).from)) / 864e5 + 1;
  assert.deepStrictEqual([days("7d"), days("30d")], [7, 30]);
}
assert.deepStrictEqual(range("all"), {});
