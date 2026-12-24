/* ============================================================
   worker.js — the app's own files on the phone, so that it opens
   at once and without internet (MOBILE_APP_PLAN.md, section 13)

   The browser runs it beside the app. Django gives it out as /mobile/worker
   (mobile/views.py): from there it sees the pages under /mobile/, and no cache
   on the way keeps an old one. The build script fills in the name of its build
   and the files the app opens with, so another build is another worker, which
   fetches its files while the old one still answers.

   It keeps files that are the same for everybody, and nothing else: an answer
   with business data passes it by. Those are vault.js's.
   ============================================================ */

"use strict";

const BUILD = "", FILES = [];
const NAME = `financee-go-${BUILD}`, PAGE = "/mobile/";

/* The start page, only when it is the one of this very build. */
async function page() {
  const answer = await fetch(PAGE, { cache: "no-store", credentials: "same-origin" });
  if (!answer.ok || !(await answer.clone().text()).includes(`data-build="${BUILD}"`)) throw new Error("another build");
  return answer;
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const store = await caches.open(NAME);
    // Chrome and its like draw with an engine of their own, the others with the common one.
    const chrome = Boolean(Intl.v8BreakIterator);
    await store.addAll(FILES.filter((one) => !one.includes("/canvaskit/") || one.includes("/chromium/") === chrome));
    await store.put(PAGE, await page());
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith("financee-go-") && name !== NAME) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

/* What the phone has, or what the server gives, kept for the next time. The
   addresses change with what is behind them: the app's own hold its build, the
   website's scripts the mark of their content. */
async function file(request) {
  const store = await caches.open(NAME);
  const kept = await store.match(request.url, { ignoreVary: true });
  if (kept) return kept;
  const answer = await fetch(request);
  if (answer.ok && answer.type === "basic") store.put(request.url, answer.clone()).catch(() => {});
  return answer;
}

/* The words of the website's scripts have one address for all times. */
async function words(request) {
  const store = await caches.open(NAME);
  try {
    const answer = await fetch(request);
    if (answer.ok) store.put(request.url, answer.clone()).catch(() => {});
    return answer;
  } catch (error) {
    const kept = await store.match(request.url, { ignoreVary: true });
    if (kept) return kept;
    throw error;
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event, address = new URL(request.url);
  if (request.method !== "GET" || address.origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    if (address.pathname === PAGE) {
      event.respondWith(caches.open(NAME).then((store) => store.match(PAGE)).then((kept) => kept || fetch(request)));
    }
  } else if (address.pathname.startsWith("/static/")) {
    event.respondWith(file(request));
  } else if (address.pathname === "/i18n/catalog.js") {
    event.respondWith(words(request));
  }
});
