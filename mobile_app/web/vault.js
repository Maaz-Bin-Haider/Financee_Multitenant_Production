/* ============================================================
   vault.js — what a phone with a PIN keeps, locked by it
   (MOBILE_APP_PLAN.md, section 13)

   The answers the server gave, so that the app can show them at once and
   without internet. Each is locked with a key of its own (AES-GCM), under a
   name that says nothing (HMAC). Both keys come from one secret, and that is
   locked twice: by the PIN (PBKDF2), and by a key of this browser's that no
   script can read out. A copy of the files alone is therefore of no use, and
   the PIN is written nowhere, unless a face or a finger may stand for it: then
   it is kept under a key that the phone gives out only after it has seen that
   face or finger (a passkey with the extension PRF), and under the browser's
   own key as well. Passwords are never here.

   door()            whose PIN this phone has: {owner, name}, or null
   set(pin, owner, name)  a PIN for them, or another one. What is kept stays
                     when it is open for the same owner. False where the browser
                     keeps nothing
   open(pin)         -1 once it is open; else how many tries are left. A try is
                     counted before it is made, and after the last wrong one
                     everything is gone. It fails where it cannot be counted
   lock()            the keys are forgotten until the next open()
   faces()           whether this phone may be able to open by face or finger
   faced()           whether it does
   setFace(pin)      it does from now on, while it is open: "done", "no" where the
                     person or the phone declined, "cannot" where the phone gives
                     no key and never will. Another PIN keeps it
   face()            asks for the face or finger: the PIN, or null
   dropFace()        by PIN alone again
   forget()          the PIN and all that is kept are removed
   find(name)        what is kept under a name, or null; null while locked
   keep(name, text), drop(name), clear()
   leaving           whether the last one's sign-in has still to be ended at the
                     server, for which there was no internet
   declined          whether a PIN was offered and not wanted

   Dual-mode like phone.js: tests/test_phone_vault.js drives it in Node.
   ============================================================ */

(function (root, factory) {
  const api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.FinanceeVault = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const TRIES = 5, ROUNDS = 300000, OLD = 35 * 24 * 60 * 60 * 1000;
  const code = new TextEncoder(), decode = new TextDecoder();

  /* ── The browser's database ─────────────────────────────── */

  const done = (request) => new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

  /* "door" has the PIN's record, "kept" the answers. */
  function database() {
    let opening = null;
    const open = () => (opening ||= new Promise((resolve, reject) => {
      const request = root.indexedDB.open("financee-go", 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore("door");
        request.result.createObjectStore("kept").createIndex("at", "at");
      };
      request.onsuccess = () => {
        // Another window removes or renews it: this one lets go.
        request.result.onversionchange = () => { request.result.close(); opening = null; };
        request.result.onclose = () => { opening = null; };
        resolve(request.result);
      };
      request.onerror = () => { opening = null; reject(request.error); };
    }));
    const at = async (store, mode, work) => {
      const change = (await open()).transaction(store, mode);
      const whole = new Promise((resolve, reject) => {
        change.oncomplete = resolve;
        change.onerror = change.onabort = () => reject(change.error);
      });
      const [result] = await Promise.all([work(change.objectStore(store)), whole]);
      return result;
    };
    return {
      get: (store, key) => at(store, "readonly", (one) => done(one.get(key))),
      put: (store, key, value) => at(store, "readwrite", (one) => done(one.put(value, key))),
      remove: (store, key) => at(store, "readwrite", (one) => done(one.delete(key))),
      clear: (store) => at(store, "readwrite", (one) => done(one.clear())),
      before: (store, time) => at(store, "readwrite", (one) => new Promise((resolve, reject) => {
        const old = one.index("at").openCursor(root.IDBKeyRange.upperBound(time));
        old.onerror = () => reject(old.error);
        old.onsuccess = () => {
          if (!old.result) return resolve();
          old.result.delete();
          old.result.continue();
        };
      })),
    };
  }

  /* ── The locks ──────────────────────────────────────────── */

  function vault(store = database(), rounds = ROUNDS, web = root) {
    const crypto = root.crypto;
    let keys = null; // while it is open: {secret, owner, words, names}

    const AES = "AES-GCM";
    const random = (length) => crypto.getRandomValues(new Uint8Array(length));
    const lockWith = async (key, bytes) => {
      const iv = random(12);
      return { iv, bytes: new Uint8Array(await crypto.subtle.encrypt({ name: AES, iv }, key, bytes)) };
    };
    const unlock = async (key, { iv, bytes }) => new Uint8Array(await crypto.subtle.decrypt({ name: AES, iv }, key, bytes));

    async function pinKey(pin, salt, times) {
      const typed = await crypto.subtle.importKey("raw", code.encode(pin), "PBKDF2", false, ["deriveKey"]);
      return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt, iterations: times }, typed,
        { name: AES, length: 256 }, false, ["encrypt", "decrypt"]);
    }

    async function keysOf(secret, owner) {
      const whole = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
      const from = (what) => ({ name: "HKDF", hash: "SHA-256", salt: new Uint8Array(32), info: code.encode(what) });
      return {
        secret,
        owner,
        words: await crypto.subtle.deriveKey(from("answers"), whole, { name: AES, length: 256 }, false, ["encrypt", "decrypt"]),
        names: await crypto.subtle.deriveKey(from("names"), whole, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]),
      };
    }

    async function nameOf(name, held) {
      const bytes = new Uint8Array(await crypto.subtle.sign("HMAC", held.names, code.encode(name)));
      return Array.from(bytes.subarray(0, 16), (one) => one.toString(16).padStart(2, "0")).join("");
    }

    /* A ledger is a tenth as long like this. An older browser keeps it as it is. */
    async function through(bytes, Stream) {
      const made = new Blob([bytes]).stream().pipeThrough(new Stream("deflate-raw"));
      return new Uint8Array(await new Response(made).arrayBuffer());
    }
    const { CompressionStream, DecompressionStream, Blob, Response } = root;
    const presses = () => Boolean(CompressionStream && DecompressionStream);

    const door = async () => {
      const record = await store.get("door", "pin");
      return record ? { owner: record.owner, name: record.name } : null;
    };

    /* ── By face or finger ── */

    const PRF = { name: "HKDF", hash: "SHA-256", salt: new Uint8Array(32), info: code.encode("face") };
    let asking = null; // the phone's window that is open now

    async function faces() {
      const Passkey = web.PublicKeyCredential;
      if (!Passkey || !web.navigator?.credentials) return false;
      try {
        // Safari may say no to the first question and yes in the list: one yes is enough,
        // since setFace finds out for certain.
        const can = await Passkey.getClientCapabilities?.();
        if (can?.["extension:prf"] === false) return false;
        return Boolean(can?.userVerifyingPlatformAuthenticator || (await Passkey.isUserVerifyingPlatformAuthenticatorAvailable()));
      } catch {
        return false;
      }
    }

    /* The secret of a passkey, given out after the phone has seen its owner. */
    async function secretOf(id, salt) {
      asking?.abort();
      const mine = (asking = new AbortController());
      try {
        const got = await web.navigator.credentials.get({ signal: mine.signal, publicKey: {
          challenge: random(32), userVerification: "required", timeout: 60000,
          allowCredentials: [{ type: "public-key", id, transports: ["internal"] }],
          extensions: { prf: { eval: { first: salt } } },
        } });
        const first = got.getClientExtensionResults().prf?.results?.first;
        return first ? new Uint8Array(first) : null;
      } finally {
        if (asking === mine) asking = null;
      }
    }

    /* The PIN under the passkey's secret and the browser's key; and that secret
       under the vault's, so that another PIN can take the old one's place. */
    async function faceOf({ id, salt }, secret, pin, device, held) {
      const whole = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
      const key = await crypto.subtle.deriveKey(PRF, whole, { name: AES, length: 256 }, false, ["encrypt"]);
      const inner = await lockWith(key, code.encode(pin));
      return { id, salt, iv: inner.iv, outer: await lockWith(device, inner.bytes), own: await lockWith(held.words, secret) };
    }

    /* The phone may take a passkey that is of no more use off its list. */
    function unknown(id) {
      const text = btoa(String.fromCharCode(...id)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
      try {
        web.PublicKeyCredential?.signalUnknownCredential?.({ rpId: web.location.hostname, credentialId: text })?.catch(() => {});
      } catch { /* an older phone: it stays on the list, and opens nothing */ }
    }

    const faced = async () => Boolean((await store.get("door", "pin"))?.face);

    async function setFace(pin) {
      const held = keys;
      if (!held) return "no";
      const salt = random(32);
      let id = null;
      try {
        const made = await web.navigator.credentials.create({ publicKey: {
          challenge: random(32), timeout: 60000,
          rp: { name: "Financee Go" },
          // One for each phone: the same id would take the place of another phone's.
          user: { id: random(16), name: (await store.get("door", "pin")).name || "Financee Go", displayName: "Financee Go" },
          pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
          authenticatorSelection: { authenticatorAttachment: "platform", residentKey: "required", userVerification: "required" },
          extensions: { prf: { eval: { first: salt } } },
        } });
        id = new Uint8Array(made.rawId);
        const prf = made.getClientExtensionResults().prf;
        const now = prf?.results?.first;
        // Some phones give it only when they are asked a second time.
        const secret = now ? new Uint8Array(now) : prf?.enabled ? await secretOf(id, salt) : null;
        if (!secret) {
          unknown(id);
          return "cannot";
        }
        const record = await store.get("door", "pin");
        if (!record || keys !== held) throw new Error("locked meanwhile");
        const face = await faceOf({ id, salt }, secret, pin, record.device, held);
        await store.put("door", "pin", { ...record, face });
        if (record.face) unknown(record.face.id);
        return "done";
      } catch (error) {
        if (id) unknown(id);
        return error?.name === "NotSupportedError" ? "cannot" : "no";
      }
    }

    async function face() {
      const kept = (await store.get("door", "pin"))?.face;
      if (!kept) return null;
      let secret;
      try {
        secret = await secretOf(kept.id, kept.salt);
      } catch {
        return null; // not they, or not now
      }
      if (!secret) return null;
      // Read again: another window may have changed the PIN meanwhile.
      const record = await store.get("door", "pin");
      if (!record?.face) return null;
      try {
        const whole = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
        const key = await crypto.subtle.deriveKey(PRF, whole, { name: AES, length: 256 }, false, ["decrypt"]);
        const inner = await unlock(record.device, record.face.outer);
        return decode.decode(await unlock(key, { iv: record.face.iv, bytes: inner }));
      } catch {
        await dropFace(); // it will never open
        return null;
      }
    }

    async function dropFace() {
      const record = await store.get("door", "pin");
      if (!record?.face) return;
      const { face: old, ...rest } = record;
      await store.put("door", "pin", rest);
      unknown(old.id);
    }

    async function set(pin, owner, name) {
      try {
        const before = await store.get("door", "pin");
        const held = keys && keys.owner === owner ? keys : await keysOf(random(32), owner);
        if (held !== keys) await store.clear("kept");
        const salt = random(16);
        const device = await crypto.subtle.generateKey({ name: AES, length: 256 }, false, ["encrypt", "decrypt"]);
        const inner = await lockWith(await pinKey(pin, salt, rounds), held.secret);
        const outer = await lockWith(device, inner.bytes);
        const record = { owner, name, salt, rounds, device, iv: inner.iv, outer, wrong: 0 };
        if (before?.face && held === keys) {
          try {
            record.face = await faceOf(before.face, await unlock(held.words, before.face.own), pin, device, held);
          } catch { /* by PIN alone then */ }
        }
        await store.put("door", "pin", record);
        if (before?.face && !record.face) unknown(before.face.id);
        keys = held;
        root.navigator?.storage?.persist?.().catch(() => {}); // not to be cleared away when the phone is short of room
        return true;
      } catch {
        return false; // a private window, or a phone that is full
      }
    }

    async function open(pin) {
      asking?.abort(); // they typed it
      const record = await store.get("door", "pin");
      if (!record) return 0;
      if (record.wrong >= TRIES) {
        await forget();
        return 0;
      }
      await store.put("door", "pin", { ...record, wrong: record.wrong + 1 });
      try {
        const inner = await unlock(record.device, record.outer);
        const secret = await unlock(await pinKey(pin, record.salt, record.rounds), { iv: record.iv, bytes: inner });
        keys = await keysOf(secret, record.owner);
      } catch {
        const left = TRIES - record.wrong - 1;
        if (left <= 0) await forget();
        return left;
      }
      await store.put("door", "pin", { ...record, wrong: 0 }).catch(() => {}); // it is open all the same
      store.before("kept", Date.now() - OLD).catch(() => {});
      return -1;
    }

    const lock = () => { keys = null; };

    async function forget() {
      keys = null;
      asking?.abort();
      const old = await store.get("door", "pin").catch(() => null);
      await store.remove("door", "pin");
      if (old?.face) unknown(old.face.id);
      await store.clear("kept");
    }

    async function find(name) {
      const held = keys;
      if (!held) return null;
      try {
        const one = await store.get("kept", await nameOf(name, held));
        if (!one) return null;
        const bytes = await unlock(held.words, one);
        return keys === held ? decode.decode(one.pressed ? await through(bytes, DecompressionStream) : bytes) : null;
      } catch {
        return null; // of an earlier PIN, or damaged: it is asked for again
      }
    }

    async function keep(name, text) {
      const held = keys;
      if (!held) return;
      try {
        const pressed = text.length > 1000 && presses(), plain = code.encode(text);
        const locked = await lockWith(held.words, pressed ? await through(plain, CompressionStream) : plain);
        const under = await nameOf(name, held);
        // Locked or forgotten meanwhile: nothing of it may stay.
        if (keys === held) await store.put("kept", under, { ...locked, pressed, at: Date.now() });
      } catch { /* The phone is full: it is asked for the next time. */ }
    }

    async function drop(name) {
      if (keys) await store.remove("kept", await nameOf(name, keys));
    }

    const clear = () => store.clear("kept");

    /* Two words that are no secret. */
    const flag = (name) => ({
      get: () => { try { return root.localStorage.getItem(name) === "1"; } catch { return false; } },
      set: (on) => { try { on ? root.localStorage.setItem(name, "1") : root.localStorage.removeItem(name); } catch { /* kept nowhere */ } },
    });
    const api = { door, set, open, lock, forget, find, keep, drop, clear, faces, faced, setFace, face, dropFace };
    Object.defineProperty(api, "leaving", flag("financee-go-leaving"));
    Object.defineProperty(api, "declined", flag("financee-go-no-pin"));
    return api;
  }

  let own = null;
  return {
    vault,
    /* The one of this window, made when it is first asked for. */
    get here() { return (own ||= vault()); },
  };
});
