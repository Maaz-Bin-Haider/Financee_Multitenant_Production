/* What a phone with a PIN keeps, and how it is locked (mobile_app/web/vault.js):
 * nothing of it can be read without the PIN or without this browser's own key,
 * five wrong tries remove it, and nothing is said of what it is about.
 *
 *     node tests/test_phone_vault.js
 */
"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { vault: made } = require("../mobile_app/web/vault.js");

/* The browser's database, as a page of plain objects. */
function shelf() {
  const stores = { door: new Map(), kept: new Map() };
  return {
    stores,
    get: async (store, key) => stores[store].get(key),
    put: async (store, key, value) => void stores[store].set(key, structuredClone(value)),
    remove: async (store, key) => void stores[store].delete(key),
    clear: async (store) => stores[store].clear(),
    before: async (store, time) => {
      for (const [key, value] of stores[store]) if (value.at <= time) stores[store].delete(key);
    },
  };
}
const ROUNDS = 1000; // the real number is for a thief, not for a test
const opened = async () => {
  const store = shelf(), vault = made(store, ROUNDS);
  assert.equal(await vault.set("274961", "owner-a", "sara"), true);
  return { store, vault };
};
const LEDGER = JSON.stringify([{ party_name: "BASALT TRADERS", running_balance: "1250.00" }]);
const text = (store) => Buffer.concat([...store.stores.kept].flatMap(([key, value]) => [Buffer.from(key), Buffer.from(value.bytes)]))
  .toString("latin1") + JSON.stringify([...store.stores.door.values()].map((one) => ({ ...one, device: 0 })));

test("a phone without a PIN keeps nothing", async () => {
  const store = shelf(), vault = made(store, ROUNDS);
  assert.equal(await vault.door(), null);
  await vault.keep("/x/", LEDGER);
  assert.equal(store.stores.kept.size, 0);
  assert.equal(await vault.find("/x/"), null);
  assert.equal(await vault.open("274961"), 0);
});

test("with one, what is kept is found again, also after it was closed", async () => {
  const { store, vault } = await opened();
  assert.deepEqual(await vault.door(), { owner: "owner-a", name: "sara" });
  const long = JSON.stringify(Array(500).fill(JSON.parse(LEDGER)[0]));
  await vault.keep("/ledger/?party=BASALT", LEDGER);
  await vault.keep("/long/", long);
  assert.equal(await vault.find("/ledger/?party=BASALT"), LEDGER);
  const later = made(store, ROUNDS);
  assert.equal(await later.find("/long/"), null, "nothing before the PIN");
  assert.equal(await later.open("274961"), -1);
  assert.equal(await later.find("/long/"), long);
  assert.ok([...store.stores.kept.values()].some((one) => one.pressed && one.bytes.length < long.length / 10), "a long one is pressed");
  later.lock();
  assert.equal(await later.find("/long/"), null, "nor once it is locked again");
});

test("neither the answers nor their names, nor the PIN, can be read in the browser's files", async () => {
  const { store, vault } = await opened();
  await vault.keep("/ledger/?party=BASALT", LEDGER);
  const all = text(store);
  for (const word of ["BASALT", "ledger", "1250", "274961"]) assert.ok(!all.includes(word), word);
  const [record] = store.stores.door.values();
  assert.equal(record.device.extractable, false, "the browser's own key cannot be read out");
});

test("a wrong PIN says how many tries are left, the right one starts again", async () => {
  const { store, vault } = await opened();
  vault.lock();
  assert.deepEqual([await vault.open("111112"), await vault.open("111113")], [4, 3]);
  assert.equal(await vault.open("274961"), -1);
  vault.lock();
  assert.equal(await vault.open("111112"), 4);
  assert.equal(store.stores.door.size, 1);
});

test("on a phone that is full no try is made that is not counted, and a right one that was opens it", async () => {
  const { store, vault } = await opened();
  await vault.keep("/x/", LEDGER);
  vault.lock();
  const put = store.put, full = async () => { throw new Error("QuotaExceededError"); };
  store.put = full;
  await assert.rejects(vault.open("274961"));
  assert.equal(await vault.find("/x/"), null, "it stays locked");
  store.put = async (...what) => { store.put = full; return put(...what); }; // room for one more
  assert.equal(await vault.open("274961"), -1);
  assert.equal(await vault.find("/x/"), LEDGER);
});

test("the fifth wrong one removes everything", async () => {
  const { store, vault } = await opened();
  await vault.keep("/x/", LEDGER);
  vault.lock();
  const left = [];
  for (let n = 0; n < 5; n++) left.push(await vault.open("111112"));
  assert.deepEqual(left, [4, 3, 2, 1, 0]);
  assert.deepEqual([store.stores.door.size, store.stores.kept.size], [0, 0]);
  assert.equal(await vault.open("274961"), 0);
});

test("a try is counted before it is made: closing the app in between does not take it back", async () => {
  const { store, vault } = await opened();
  vault.lock();
  const put = store.put;
  let written;
  store.put = async (...given) => { written ??= structuredClone(given[2]); return put(...given); };
  await vault.open("111112");
  assert.equal(written.wrong, 1);
});

test("another PIN keeps what is there, another person does not", async () => {
  const { store, vault } = await opened();
  await vault.keep("/x/", LEDGER);
  assert.equal(await vault.set("850317", "owner-a", "sara"), true);
  vault.lock();
  assert.equal(await vault.open("274961"), 4);
  assert.equal(await vault.open("850317"), -1);
  assert.equal(await vault.find("/x/"), LEDGER);
  assert.equal(await vault.set("850317", "owner-b", "omar"), true);
  assert.equal(await vault.find("/x/"), null);
  assert.equal(store.stores.kept.size, 0);
});

test("what is taken off, cleared or a month old is gone", async () => {
  const { store, vault } = await opened();
  await Promise.all(["/a/", "/b/", "/c/"].map((name) => vault.keep(name, LEDGER)));
  await vault.drop("/a/");
  assert.deepEqual([await vault.find("/a/"), await vault.find("/b/")], [null, LEDGER]);
  store.stores.kept.values().next().value.at -= 40 * 24 * 60 * 60 * 1000;
  vault.lock();
  await vault.open("274961");
  await new Promise(setImmediate);
  assert.equal(store.stores.kept.size, 1);
  await vault.clear();
  assert.equal(await vault.find("/c/"), null);
  assert.deepEqual(await vault.door(), { owner: "owner-a", name: "sara" });
  await vault.forget();
  assert.equal(await vault.door(), null);
});

test("an answer that comes after the PIN was locked or forgotten is not kept", async () => {
  const { store, vault } = await opened();
  const late = vault.keep("/x/", LEDGER);
  await vault.forget();
  await late;
  assert.equal(store.stores.kept.size, 0);
});

test("a browser that keeps nothing says so", async () => {
  const store = shelf();
  store.put = async () => { throw new Error("private window"); };
  assert.equal(await made(store, ROUNDS).set("274961", "owner-a", "sara"), false);
});
