/* English exports retain their native text path, including punctuation.
   Complex scripts are verified in the real browser/PDF visual checks. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const calls = [];
const document = {createElement() { throw Error('Latin text must not use canvas'); }};
const context = {window: {document}, document};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/js/locale_pdf.js'), 'utf8'), context);
const doc = {
  text(...args) { calls.push(args); return this; }, getTextWidth: () => 123,
  getStringUnitWidth: () => 4, splitTextToSize: value => [value]
};
context.window.FinanceePdfText.attach(doc);
for (const text of ['Total: 540.00', 'Revenue · Profit', 'Sales − Returns', 'José', 'Margin ≤ 5%']) {
  assert.strictEqual(doc.text(text, 10, 20), doc);
  assert.strictEqual(doc.getTextWidth(text), 123);
  assert.strictEqual(doc.getStringUnitWidth(text), 4);
  assert.deepStrictEqual(doc.splitTextToSize(text, 100), [text]);
}
assert.strictEqual(calls.length, 5);
console.log('Native English/Latin PDF text and metrics are preserved.');
