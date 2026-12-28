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

/* A phone that knows a face: it gives a passkey's secret out only when it sees
   that face, another one for each passkey and each question. */
function phone({ late = false, prf = true } = {}) {
  const crypto = require("node:crypto"), known = new Map(), gone = [];
  const one = { sees: true, asked: 0, known, gone };
  const secret = (id, salt) => ({ results: { first: new Uint8Array(crypto.createHmac("sha256", known.get(Buffer.from(id).toString("hex"))).update(salt).digest()).buffer } });
  const look = (options) => {
    one.asked++;
    const who = options.userVerification || options.authenticatorSelection.userVerification;
    assert.equal(who, "required", "never without the face");
    if (!one.sees) throw Object.assign(new Error("no"), { name: "NotAllowedError" });
  };
  one.web = {
    location: { hostname: "shop.test" },
    PublicKeyCredential: {
      isUserVerifyingPlatformAuthenticatorAvailable: async () => true,
      getClientCapabilities: async () => ({ "extension:prf": prf }),
      signalUnknownCredential: async ({ credentialId }) => void gone.push(Buffer.from(credentialId, "base64url").toString("hex")),
    },
    navigator: { credentials: {
      create: async ({ publicKey }) => {
        look(publicKey);
        const id = crypto.randomBytes(20);
        known.set(id.toString("hex"), crypto.randomBytes(32));
        const given = !prf ? {} : { prf: { enabled: true, ...(late ? {} : secret(id, publicKey.extensions.prf.eval.first)) } };
        return { rawId: new Uint8Array(id).buffer, getClientExtensionResults: () => given };
      },
      get: async ({ publicKey }) => {
        look(publicKey);
        return { getClientExtensionResults: () => ({ prf: secret(publicKey.allowCredentials[0].id, publicKey.extensions.prf.eval.first) }) };
      },
    } },
  };
  return one;
}
const faced = async (how) => {
  const store = shelf(), it = phone(how), vault = made(store, ROUNDS, it.web);
  await vault.set("274961", "owner-a", "sara");
  return { store, it, vault, said: await vault.setFace("274961") };
};

test("a face stands for the PIN, also after the app was closed", async () => {
  for (const late of [false, true]) {
    const { store, it, vault, said } = await faced({ late });
    assert.deepEqual([said, await vault.faces(), await vault.faced()], ["done", true, true]);
    await vault.keep("/x/", LEDGER);
    const later = made(store, ROUNDS, it.web);
    assert.equal(await later.find("/x/"), null, "nothing before the face");
    assert.equal(await later.open(await later.face()), -1);
    assert.equal(await later.find("/x/"), LEDGER);
  }
});

test("another face opens nothing, and costs no try of the PIN", async () => {
  const { store, it, vault } = await faced();
  vault.lock();
  it.sees = false;
  for (let n = 0; n < 7; n++) assert.equal(await vault.face(), null);
  assert.deepEqual([store.stores.door.get("pin").wrong, await vault.faced()], [0, true]);
  assert.equal(await vault.open("274961"), -1);
});

test("the PIN cannot be read in the browser's files with a face either", async () => {
  const { store } = await faced();
  const parts = (one) => ArrayBuffer.isView(one) ? [Buffer.from(one).toString("latin1")]
    : one && typeof one === "object" ? Object.values(one).flatMap(parts) : [String(one)];
  assert.ok(!parts(store.stores.door.get("pin")).some((one) => one.includes("274961")));
});

test("another PIN keeps the face, another person does not", async () => {
  const { store, it, vault } = await faced();
  await vault.set("850317", "owner-a", "sara");
  assert.equal(it.asked, 1, "it is not asked for again");
  assert.equal(await vault.face(), "850317");
  await vault.set("850317", "owner-b", "omar");
  assert.deepEqual([await vault.faced(), await vault.face(), it.gone.length], [false, null, 1]);
  assert.equal(store.stores.door.size, 1);
});

test("with the PIN goes the face: turned off, five wrong tries, forgotten", async () => {
  for (const end of [(one) => one.dropFace(), (one) => one.forget(),
    async (one) => { for (let n = 0; n < 5; n++) await one.open("111112"); }]) {
    const { it, vault } = await faced();
    await end(vault);
    assert.deepEqual([await vault.faced(), await vault.face()], [false, null]);
    assert.deepEqual(it.gone, [...it.known.keys()], "the phone may take it off its list");
  }
});

test("a phone that gives no key, or a person who says no, goes on with the PIN", async () => {
  const without = await faced({ prf: false });
  assert.deepEqual([without.said, await without.vault.faces(), await without.vault.faced(), without.it.gone.length], ["cannot", false, false, 1]);
  const { it, vault } = await opened().then(({ store }) => { const it = phone(); return { it, vault: made(store, ROUNDS, it.web) }; });
  assert.equal(await vault.setFace("274961"), "no", "not while it is locked");
  await vault.open("274961");
  it.sees = false;
  assert.deepEqual([await vault.setFace("274961"), await vault.faced()], ["no", false]);
  assert.equal(await made(shelf(), ROUNDS, {}).faces(), false);
});

test("Safari's no to the one question does not hide its yes in the list", async () => {
  const asked = (one, list) => made(shelf(), ROUNDS, { navigator: { credentials: {} }, PublicKeyCredential: {
    isUserVerifyingPlatformAuthenticatorAvailable: async () => one, ...(list && { getClientCapabilities: async () => list }) } }).faces();
  assert.equal(await asked(false, { userVerifyingPlatformAuthenticator: true }), true);
  assert.equal(await asked(true), true, "a phone without the list");
  assert.equal(await asked(false), false);
  assert.equal(await asked(false, { userVerifyingPlatformAuthenticator: false }), false);
  assert.equal(await asked(true, { userVerifyingPlatformAuthenticator: true, "extension:prf": false }), false);
});
