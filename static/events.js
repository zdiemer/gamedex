"use strict";

/* events.js — the seasonal-event framework.

   Spooktober (spooktober.js, 1.62.0) was the first one, and it hard-wired every piece of
   itself: its own season test, its own banner, its own prefs object, its own pool. That was
   right for n=1. At n=12 the four pieces that were never about horror live here, and each
   event file declares only the part that is genuinely its own — its structure.

   What an event is, in this app:

     a WINDOW   two month/day pairs, compared without building a Date, so the same test
                works in every year. May wrap the new year (24 Doors runs Nov 24 → Jan 6).
                An event may also have no window at all (Endangered), in which case it
                decides for itself whether it has anything to say.
     a BANNER   on Home, above everything, only while it is on. One banner, ever: when
                windows overlap — and they do, seven times a year — the highest priority
                wins, and an event that is past its own core period drops 50 priority so a
                live event always beats one that is only showing you its afterglow.
     a TAB      ?tab=<id>, rendered into the single #event host, with a TAB_RESET entry.
     a STATE    an object under one prefs key ("events"), localStorage always and the
                server when you're the owner, merged PER EVENT on load so two devices that
                each touched a different event both keep their work.

   Everything else — the calendar, the doors, the bracket, the ledger — is the event's own
   business, which is the entire point of the exercise. */

/* ---- the clock -------------------------------------------------------------
   Nothing in an event calls new Date(). They all ask evNow(), because the preview page
   (?tab=events) has to be able to move the whole board to Christmas Eve in September and
   see exactly what Home, the banner and the page will do — and a preview that renders a
   special-cased "as if" version of the page is a preview of nothing. The override lives in
   sessionStorage: it is a debugging lens, so it must not survive a browser restart, and it
   must not follow you onto another device the way a pref would. */
const EV_FAKE_KEY = "gamedex.events.previewDate";
let EV_FAKE = null;
try { EV_FAKE = sessionStorage.getItem(EV_FAKE_KEY) || null; } catch (_) {}

function evNow() {
  if (!EV_FAKE) return new Date();
  // Parsed as local midnight, not UTC: "2026-12-24" through the Date constructor is UTC,
  // which is December 23rd for anyone west of Greenwich — and this whole file compares days.
  const [y, m, d] = EV_FAKE.split("-").map(Number);
  return new Date(y, (m || 1) - 1, d || 1, 12, 0, 0);
}
const evPreviewing = () => !!EV_FAKE;
function evSetPreview(iso) {
  EV_FAKE = iso || null;
  try {
    if (EV_FAKE) sessionStorage.setItem(EV_FAKE_KEY, EV_FAKE);
    else sessionStorage.removeItem(EV_FAKE_KEY);
  } catch (_) {}
  evPreviewChrome();
  if (typeof renderAll === "function") renderAll();
}
const evISO = (d = evNow()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/* ---- windows ---------------------------------------------------------------
   A window is { from: [month, day], to: [month, day] }, months 1-based because a bare 8
   meaning September is the trap spooktober.js already warned about. Compared as (m, d)
   pairs rather than by building two Dates, so one definition covers every year. */
const evMD = (d) => d.getMonth() * 100 + d.getDate();          // 1204 = Dec 4
const evPairMD = ([m, d]) => (m - 1) * 100 + d;

function evInWindow(win, d = evNow()) {
  if (!win) return false;
  const now = evMD(d), a = evPairMD(win.from), b = evPairMD(win.to);
  return a <= b ? (now >= a && now <= b) : (now >= a || now <= b);   // wraps the new year
}

/* Which year's edition you are looking at. Only interesting for a window that wraps: on
   January 3rd the doors you want are last December's, so the edition is the year the
   window OPENED in, not the calendar year. */
function evYear(ev, d = evNow()) {
  const win = ev.core || ev.window;
  if (!win) return d.getFullYear();
  const a = evPairMD(win.from), b = evPairMD(win.to);
  if (a <= b) return d.getFullYear();
  return evMD(d) <= b ? d.getFullYear() - 1 : d.getFullYear();
}

/* February has two events and only one banner slot. Make the choice once from the year,
   rather than on every page load, so every device and the preview board agree. The integer
   mix is a deterministic coin flip; it does not alternate predictably year by year. */
function evFebruaryPick(d = evNow()) {
  let x = Math.imul(d.getFullYear(), 0x9e3779b1) >>> 0;
  x ^= x >>> 16;
  return (x & 1) ? "blackhistory" : "twoplayer";
}
const evFebruaryActive = (id, d = evNow()) => evFebruaryPick(d) === id;

/* Where in its own life the event is. Measured against `core` (the thing the event is
   actually about: the 24 doors, the 31 nights, the 30 days) rather than against the banner
   window, which is deliberately wider at both ends.
     before — it hasn't started; days = how many until it does
     during — day N of it
     after  — it's over; what's left is the record */
function evPhase(ev, d = evNow()) {
  const core = ev.core || ev.window;
  if (!core) return { phase: "during", day: d.getDate() };
  const y = evYear(ev, d);
  const start = new Date(y, core.from[0] - 1, core.from[1]);
  const endM = evPairMD(core.to) < evPairMD(core.from) ? y + 1 : y;
  const end = new Date(endM, core.to[0] - 1, core.to[1]);
  const today = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const DAY = 86400000;
  // Midnight to midnight, so "13 days to go" doesn't tick over mid-afternoon.
  if (today < start) return { phase: "before", days: Math.round((start - today) / DAY) };
  if (today > end) return { phase: "after", days: Math.round((today - end) / DAY) };
  return { phase: "during", day: Math.round((today - start) / DAY) + 1,
           left: Math.round((end - today) / DAY) };
}

// How long the core period runs, in days. The doors and the nights both want this and
// neither should count it by hand.
function evCoreDays(ev) {
  const core = ev.core || ev.window;
  if (!core) return 0;
  const y = 2001;                                   // any non-leap year; no February window
  const a = new Date(y, core.from[0] - 1, core.from[1]);
  const b = new Date(evPairMD(core.to) < evPairMD(core.from) ? y + 1 : y, core.to[0] - 1, core.to[1]);
  return Math.round((b - a) / 86400000) + 1;
}

/* ---- the registry ---------------------------------------------------------- */
const EV = { list: [], byId: {} };
const EVENT_TABS = [];        // read by app.js at parse time — events.js loads first

function evRegister(def) {
  const ev = Object.assign({
    priority: 50, structure: "", icon: "i-calendar", cta: "Open",
    blank: () => ({}), merge: null, live: null, active: null, deco: [], skin: "",
  }, def);
  // Most events want the standard banner; one (Spooktober) brought its own, and one day
  // something may want none at all.
  if (!ev.bannerHtml && ev.banner !== false) ev.bannerHtml = () => evBannerHtml(ev);
  EV.list.push(ev);
  EV.byId[ev.id] = ev;
  // Spooktober shipped before this file existed and owns its own tab, host and render path
  // in app.js. It registers here for the things the registry is actually for — the banner
  // ordering and the preview board — and keeps its plumbing.
  if (!ev.external) {
    EVENT_TABS.push(ev.id);
    // app.js parsed before this ran, so its list has to be extended rather than rebuilt:
    // setSpecialMode and applyStateFromURL both test membership by tab id.
    if (typeof SPECIAL_TABS !== "undefined") SPECIAL_TABS.push(ev.id);
  }
  if (ev.reset) TAB_RESET[ev.id] = ev.reset;
  return ev;
}
const evById = (id) => EV.byId[id] || null;
const evIsTab = (id) => !!EV.byId[id];

/* Is this event's banner allowed on Home right now? A windowed event says yes inside its
   window. A windowless one (Endangered) answers for itself — always-on means always
   ELIGIBLE, not always shouting. */
function evBannerOn(ev, d = evNow()) {
  if (typeof ev.active === "function" && !ev.active(d)) return false;
  if (ev.window) return evInWindow(ev.window, d);
  return typeof ev.live === "function" ? !!ev.live() : false;
}

// One banner on Home. Live beats afterglow: an event past its core drops 50, so
// No-Buy November on the 1st outranks Spooktober's "that's a wrap on October".
function evTopBanner(d = evNow()) {
  const on = EV.list.filter((ev) => ev.bannerHtml && evBannerOn(ev, d));
  if (!on.length) return null;
  const rank = (ev) => ev.priority - (evPhase(ev, d).phase === "after" ? 50 : 0);
  return on.sort((a, b) => rank(b) - rank(a))[0];
}

function evWireBanner(scope) {
  (scope || document).querySelectorAll(".ev-banner[data-ev]").forEach((el) => {
    // An event can say where its banner lands (Themes: the open slate, not its landing page).
    const go = () => goTab(el.dataset.ev, EV.byId[el.dataset.ev]?.bannerOpen);
    el.onclick = go;
    // role=button with no key handler is a button only for people holding a mouse.
    el.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
  });
  if (typeof wireSpookBanner === "function") wireSpookBanner(scope);
}

/* ---- sync -----------------------------------------------------------------
   An object pref that follows you between devices, shared by every event here and by
   Spooktober. It replaced a load-once, write-the-whole-file arrangement that looked like
   sync and wasn't, in three ways:

     · A tab left open pulled the server's copy once, at boot, and then wrote its whole
       stale file on every tap. The phone opened door 13; the desktop, open since Tuesday,
       opened door 14 and quietly put door 13 back.
     · The merges only ever ADDED: a slot cleared, a door swapped, a month redrawn, a
       verdict undone, a snooze lifted — none of those could reach another device, because
       "the other copy has something mine doesn't" was the only question asked.
     · Nothing pulled again, so a device that stayed open never heard about anything.

   Now every save says which server revision it was based on (If-Match). The server refuses
   one that is behind, with its current copy, and the merge is three-way: the copy both
   sides last agreed on (`base`, kept in localStorage beside the data) tells a removal on
   one side apart from an addition on the other, so deletions and edits travel as well as
   additions. A pull with nothing unsynced here takes the server's copy outright. Pulls
   happen on boot, on opening an event, on returning to the app, and on a timer while an
   event page is open. */
const evJ = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));
const evIsObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);

function evEq(a, b) {
  if (a === b) return true;
  if (Array.isArray(a)) return Array.isArray(b) && a.length === b.length && a.every((x, i) => evEq(x, b[i]));
  if (!evIsObj(a) || !evIsObj(b)) return false;
  const ka = Object.keys(a).filter((k) => a[k] !== undefined);
  const kb = Object.keys(b).filter((k) => b[k] !== undefined);
  return ka.length === kb.length && ka.every((k) => evEq(a[k], b[k]));
}

/* Three-way merge of JSON. Whatever only one side changed since `base` takes that side's
   value, deletions included; objects that both changed merge key by key. Where both sides
   changed the same value, this device wins: it is the edit the person just made here. */
function evMerge3(base, mine, theirs) {
  if (evEq(mine, theirs)) return evJ(mine);
  if (evEq(mine, base)) return evJ(theirs);
  if (evEq(theirs, base)) return evJ(mine);
  if (evIsObj(mine) && evIsObj(theirs)) {
    const b = evIsObj(base) ? base : {};
    const out = {};
    for (const k of new Set([...Object.keys(theirs), ...Object.keys(mine)])) {
      const v = evMerge3(b[k], mine[k], theirs[k]);
      if (v !== undefined) out[k] = v;
    }
    return out;
  }
  if (Array.isArray(mine) && Array.isArray(theirs)) {
    return evMergeList(Array.isArray(base) ? base : [], mine, theirs);
  }
  return evJ(mine);
}

/* Lists come in three kinds here, and the data says which:
     sets of plain values   opened doors, lit candles, pinned nights, seen keys — what one
                            side added or removed is applied to the other
     records with a `key`   Under Three's cleared list — matched by key, merged field-wise
     fixed positions        Hearth's shelf, Two-Player's nights (nulls in them, or objects
                            without a key) — merged slot by slot */
function evMergeList(base, mine, theirs) {
  const lists = [base, mine, theirs];
  const plain = (x) => x !== null && typeof x !== "object";
  if (lists.every((l) => l.every(plain))) {
    const id = (x) => JSON.stringify(x);
    const b = new Set(base.map(id)), m = new Set(mine.map(id));
    const out = theirs.filter((x) => !(b.has(id(x)) && !m.has(id(x))));
    const have = new Set(out.map(id));
    for (const x of mine) if (!b.has(id(x)) && !have.has(id(x))) { out.push(x); have.add(id(x)); }
    return out;
  }
  const keyed = (l) => l.every((x) => evIsObj(x) && typeof x.key === "string" && x.key)
    && new Set(l.map((x) => x.key)).size === l.length;
  if (lists.every(keyed)) return evMergeById(base, mine, theirs, (x) => x.key);
  if (mine.length === theirs.length) return mine.map((_, i) => evMerge3(base[i], mine[i], theirs[i]));
  return evJ(mine);
}

/* A list whose items have an identity — a saved view's name, a plan entry's game, a pin's
   track. Each item merges three ways on its own, so an edit, an add and a delete from either
   side all land. Order matters to some of these (the Plan queue IS an order), so it follows
   whichever side actually reordered since `base`, and the other side's new items go in just
   before the item that followed them there — or at the end, if nothing did. */
function evMergeById(base, mine, theirs, id) {
  const by = (l) => { const m = new Map(); for (const x of l) m.set(String(id(x)), x); return m; };
  const B = by(base), M = by(mine), T = by(theirs);
  const items = new Map();
  for (const k of new Set([...T.keys(), ...M.keys()])) {
    const v = evMerge3(B.get(k), M.get(k), T.get(k));
    if (v !== undefined) items.set(k, v);
  }
  const ids = (l) => [...new Set(l.map((x) => String(id(x))))];
  const mineOrder = ids(mine), theirOrder = ids(theirs);
  // Did this device move anything that was already there? Compare the shared items only.
  const reordered = !evEq(mineOrder.filter((k) => B.has(k)), ids(base).filter((k) => M.has(k)));
  const [first, second] = reordered ? [mineOrder, theirOrder] : [theirOrder, mineOrder];
  const out = first.filter((k) => items.has(k));
  const placed = new Set(out);
  second.forEach((k, i) => {
    if (placed.has(k) || !items.has(k)) return;
    let at = out.length;                            // before its nearest placed successor
    for (let j = i + 1; j < second.length; j++) {
      const p = out.indexOf(second[j]);
      if (p >= 0) { at = p; break; }
    }
    out.splice(at, 0, k);
    placed.add(k);
  });
  return out.map((k) => items.get(k));
}

/* One synced pref. The caller owns the data and hands over accessors:
     key      the prefs key on the server
     meta     localStorage key for { rev, base } — the last copy both sides agreed on
     get/set  read and replace the whole local object (set also writes the local mirror)
     blank    what "nothing here yet" looks like, so an empty file is never uploaded
     normalize(remote)        → a valid object or null (the server may hold an old shape)
     legacy(mine, theirs)     → merged; the first sync on a device that predates `base`
     after(out, base, mine, theirs) → fix-ups a generic merge cannot know about
     strip(doc) / keep(out, mine)   remove / restore parts that stay on this device
     merge(base, mine, theirs) → merged; replaces the generic evMerge3 (lists with an identity)
     changed(first)          repaint after a pull or a conflict brought something in
   pull() fetches api/prefs/<key>; feed({value, rev}) takes an answer fetched some other way
   (extras.js reads every list pref in one /api/prefs request). */
function prefSync(o) {
  const S = { rev: null, base: undefined, at: 0, tried: 0, pull: null, push: null, again: false };
  try {
    const m = JSON.parse(localStorage.getItem(o.meta) || "null");
    if (m && typeof m.rev === "number" && m.base !== undefined) { S.rev = m.rev; S.base = m.base; }
  } catch (_) {}
  const persist = () => {
    try { localStorage.setItem(o.meta, JSON.stringify({ rev: S.rev, base: S.base })); } catch (_) {}
  };
  const admin = () => typeof IS_USER === "undefined" || !!IS_USER;   // signed in: prefs sync
  const shared = (doc) => (o.strip ? o.strip(evJ(doc)) : doc);
  const unsynced = (doc) => (S.base === undefined
    ? !evEq(shared(doc), shared(o.blank()))
    : !evEq(shared(doc), shared(S.base)));
  const norm = (v) => (v == null ? null : (o.normalize ? o.normalize(v) : v));

  // Fold the server's copy (at `rev`) into the local one. Returns whether local changed.
  function adopt(theirs, rev) {
    if (S.rev != null && rev < S.rev) return false;        // an older answer arriving late
    const mine = o.get();
    let next;
    if (S.base === undefined) {
      next = o.legacy ? o.legacy(evJ(mine), evJ(theirs)) : evJ(theirs);
    } else if (!unsynced(mine)) {
      next = evJ(theirs);
    } else {
      next = o.merge ? o.merge(S.base, mine, theirs) : evMerge3(S.base, mine, theirs);
      if (o.after) next = o.after(next, S.base, mine, theirs) || next;
    }
    if (o.keep) next = o.keep(next, mine) || next;
    S.base = evJ(theirs); S.rev = rev; persist();
    if (evEq(next, mine)) return false;
    o.set(next);
    return true;
  }

  function push() {
    if (!admin()) return Promise.resolve();
    S.again = true;
    if (S.push) return S.push;
    S.push = (async () => {
      for (let tries = 0; S.again && tries < 8; tries++) {
        S.again = false;
        const body = evJ(o.get());
        try {
          const headers = { "Content-Type": "application/json" };
          if (S.rev != null) headers["If-Match"] = String(S.rev);
          const r = await fetch(`api/prefs/${o.key}`, { method: "PUT", headers, body: JSON.stringify(body) });
          if (r.status === 409) {
            // Someone else saved first. Take their copy in, then send the merge.
            const j = await r.json();
            const theirs = norm(j.value);
            if (theirs == null) { S.rev = j.rev; S.base = undefined; persist(); }
            else if (adopt(theirs, j.rev) && o.changed) o.changed(false);
            S.again = true;
            continue;
          }
          if (!r.ok) throw new Error(await r.text());
          const j = await r.json();
          if (typeof j.rev === "number") { S.rev = j.rev; S.base = body; persist(); }
        } catch (_) {
          // Offline or the server is down. The edit is in the local mirror, and `base` is
          // untouched, so the next pull or save sees it as unsynced and sends it.
          S.again = false;
          if (typeof showToast === "function") showToast("Saved on this device, couldn't reach the server");
          return;
        }
      }
    })().finally(() => {
      S.push = null;
      if (S.again) push();               // a save landed after the loop's last check
    });
    return S.push;
  }

  // A server answer {value, rev}, however it was fetched.
  function receive(j) {
    const first = !S.at;
    S.at = S.tried = Date.now();
    const theirs = norm(j && j.value);
    const rev = j && typeof j.rev === "number" ? j.rev : 0;
    let changed = false;
    if (theirs == null) {
      // The server has never held this pref. Anything here is new to it.
      if (S.rev == null || rev >= S.rev) { S.rev = rev; S.base = undefined; persist(); }
    } else {
      changed = adopt(theirs, rev);
    }
    if (unsynced(o.get())) push();
    return { changed, first };
  }

  // feed: for a caller that fetched the value itself. Repaints like a pull would.
  function feed(j) {
    if (!admin()) return false;
    const r = receive(j);
    if ((r.changed || r.first) && o.changed) o.changed(r.first);
    return r.changed;
  }

  /* force: fetch even if the last pull was recent. Without it a pull younger than `ttl` is
     skipped, so rendering a page on every tap does not mean a request on every tap. */
  function pull(force = false) {
    if (!admin()) return Promise.resolve(false);
    if (S.pull) return S.pull;
    // Measured from the last ATTEMPT, so an offline device whose failed pull repaints the
    // page does not pull again from inside that repaint, forever.
    if (!force && S.tried && Date.now() - S.tried < (o.ttl || 30000)) return Promise.resolve(false);
    S.tried = Date.now();
    let outcome = null;
    S.pull = (async () => {
      let j;
      try {
        const r = await fetch(`api/prefs/${o.key}`, { cache: "no-store" });
        if (!r.ok) throw new Error(`api/prefs/${o.key} returned ${r.status}`);
        j = await r.json();
      } catch (_) {
        // Offline: the local mirror stands in. A page that was waiting on this first answer
        // (24 Doors holds its Draw button) still needs to hear that none is coming.
        if (!S.at) outcome = { first: true };
        S.tried = Date.now() - (o.ttl || 30000) + 5000;     // retry sooner than a success would
        return false;
      }
      const r = receive(j);
      if (r.changed || r.first) outcome = { first: r.first };
      return r.changed;
    })().finally(() => {
      S.pull = null;
      // After clearing S.pull, so a repaint asking pending() gets the settled answer.
      if (outcome && o.changed) o.changed(outcome.first);
    });
    return S.pull;
  }

  return {
    pull, push, feed,
    loaded: () => S.at > 0,
    pending: () => admin() && !S.at && !!S.pull,
  };
}

/* ---- state ----------------------------------------------------------------
   One prefs key for all of them ("events"), because a pref key is an allowlist entry on
   the server and twelve of those to store twelve small objects is a schema, not a feature.
   The client holds the whole file and each event owns one branch of it. An event may name
   `localKeys` in its branch that stay on this device (which theme is open, where the Class
   of dial points), and an `after` hook for merge rules a generic merge cannot know. */
const EV_LOCAL = "gamedex.events";
const EV_V = 1;
let EV_FILE = null;

const evValidFile = (raw) => (evIsObj(raw) && evIsObj(raw.ev) ? raw : null);

function evFile() {
  if (EV_FILE) return EV_FILE;
  let raw = null;
  try { raw = JSON.parse(localStorage.getItem(EV_LOCAL) || "null"); } catch (_) {}
  return (EV_FILE = evValidFile(raw) || { v: EV_V, ev: {} });
}

// An event's own branch, created on demand. Never write to the returned object without
// calling evSave — nothing here watches for changes.
function evState(id) {
  const f = evFile();
  const ev = evById(id);
  if (!f.ev[id]) f.ev[id] = (ev && ev.blank) ? ev.blank() : {};
  return f.ev[id];
}

const evWriteLocal = () => {
  try { localStorage.setItem(EV_LOCAL, JSON.stringify(evFile())); } catch (_) { /* private mode */ }
};

function evEachLocal(f, fn) {
  for (const [id, branch] of Object.entries((f && f.ev) || {})) {
    const keys = (evById(id) || {}).localKeys;
    if (keys && evIsObj(branch)) for (const k of keys) fn(id, branch, k);
  }
}

const EV_SYNC = prefSync({
  key: "events",
  meta: "gamedex.events.sync",
  ttl: 30000,
  get: () => evFile(),
  set: (f) => { EV_FILE = f; evWriteLocal(); },
  blank: () => ({ v: EV_V, ev: {} }),
  normalize: evValidFile,
  strip: (f) => { evEachLocal(f, (id, b, k) => { delete b[k]; }); return f; },
  keep: (out, mine) => {
    evEachLocal(mine, (id, b, k) => {
      if (!(k in b)) return;
      if (!evIsObj(out.ev[id])) out.ev[id] = {};
      out.ev[id][k] = evJ(b[k]);
    });
    return out;
  },
  // A device's first sync since `base` existed: each event's own additive rule, exactly as
  // before. It runs once per device; the merged file is uploaded and is the base from then.
  legacy: (mine, theirs) => {
    for (const [id, t] of Object.entries(theirs.ev || {})) {
      if (!evIsObj(t)) continue;
      const ev = evById(id);
      const m = mine.ev[id];
      if (!m) { mine.ev[id] = t; continue; }
      if (ev && typeof ev.merge === "function") {
        try { ev.merge(m, t); } catch (_) { mine.ev[id] = t; }   // a malformed branch: take the server's
      } else for (const [k, v] of Object.entries(t)) if (!(k in m)) m[k] = v;
    }
    return mine;
  },
  after: (out, base, mine, theirs) => {
    for (const id of Object.keys(out.ev || {})) {
      const ev = evById(id);
      if (ev && typeof ev.after === "function" && evIsObj(out.ev[id])) {
        const at = (f) => (evIsObj(f) && evIsObj(f.ev) && evIsObj(f.ev[id]) ? f.ev[id] : {});
        ev.after(out.ev[id], at(base), at(mine), at(theirs));
      }
    }
    return out;
  },
  changed: () => evRepaint(),
});

function evSave() {
  evWriteLocal();
  // Signed out the server refuses the write by design (prefs are the owner's). Their events
  // are real, they just live in this browser — don't fire a request to be told so.
  return EV_SYNC.push();
}

// On boot, on opening an event, and on coming back to the app (below).
function evLoadPrefs(force = false) {
  return EV_SYNC.pull(force);
}
const evSyncPending = () => EV_SYNC.pending();

// Something from another device arrived. Repaint what shows it — unless the person is typing
// into this page (Two-Player's names, a picker search), where a repaint would eat the caret.
// The data is already merged; the next render shows it.
function evRepaint() {
  if (typeof activeTab === "undefined") return;
  if (evIsTab(activeTab) && !(EV.byId[activeTab] || {}).external) {
    const a = typeof document !== "undefined" ? document.activeElement : null;
    const host = typeof $ === "function" ? $("#event") : null;
    if (a && host && host.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return;
    evRenderPage(activeTab);
  } else if (activeTab === "events") {
    if (typeof evRenderAdmin === "function") evRenderAdmin();
  } else if (activeTab === "home" && typeof evPatchBanner === "function") evPatchBanner();
}

// Is anything on screen reading event state? Then it is worth asking the server.
const evWatching = () => typeof activeTab !== "undefined" && (
  (evIsTab(activeTab) && !(EV.byId[activeTab] || {}).external)
  || activeTab === "events" || (activeTab === "home" && !!evTopBanner()));

/* Coming back to the app is when another device is most likely to have done something —
   the phone was in your pocket while you used the desktop. And while an event page stays
   open, ask every so often: two screens side by side should not need a reload to agree. */
if (typeof window !== "undefined" && typeof document !== "undefined" && window.addEventListener) {
  const refresh = () => { if (evWatching()) evLoadPrefs(true); };
  window.addEventListener("focus", refresh);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") refresh();
  });
  setInterval(() => {
    if (document.visibilityState === "visible" && evWatching() && activeTab !== "home") evLoadPrefs(true);
  }, 20000);
}

/* ---- pools -----------------------------------------------------------------
   Spooktober's three-rung horror test is the model every pool here follows, and its lesson
   is the important part: match on what a game IS (a genre, a subgenre, a game mode), never
   on a noun that merely appears in it. "ghosts" put Animal Crossing on the horror calendar;
   a regex for "destiny" puts Tales of Destiny on the always-online queue.

   Cached against the enrichment epoch, because rungs that read ENRICH genuinely change as
   enrichment lands and re-walking 14.9k rows on every keystroke is not how to notice. */
// Defensive about DATA because two callers run early: the Home banner's own line (which is
// built out of the collection) and the boot-time decision about whether to fetch prefs.
const evRows = () => (((typeof DATA !== "undefined" && DATA && DATA.sheets && DATA.sheets.games) || {}).rows || []);
const evEnrich = (r) => (typeof ENRICH !== "undefined" && ENRICH[r._k]) || null;

const _evPools = new Map();
function evPool(name, pred, opts) {
  const hit = _evPools.get(name);
  if (hit && hit.epoch === _enrichEpoch) return hit.rows;
  let rows = evRows().filter((r) => r.title && pred(r));
  if (!opts || opts.group !== false) rows = typeof groupByGame === "function" ? groupByGame(rows) : rows;
  _evPools.set(name, { epoch: _enrichEpoch, rows });
  return rows;
}
const evOwnedUnfinished = (r) => !!r.owned && !r.completed;

// IGDB's game_modes, which the enricher already stores for every matched game (enrich.py).
// Only trustworthy behind an igdbId: a fallback match fills these arrays with free text
// from whatever site answered, the same reason unifiedGenreVals ignores it (data.js).
function evModes(r) {
  const e = evEnrich(r);
  return e && e.igdbId ? (e.gameModes || []).map((m) => String(m).toLowerCase()) : [];
}
const evHasMode = (r, ...want) => { const m = evModes(r); return want.some((w) => m.includes(w)); };

/* Resolving a saved key has to look at the RAW rows. Grouping happens per pool, and two
   pools can pick different representatives for the same title, so a key saved from one
   grouped list would not be found in another. */
let _evIdx = null, _evIdxRows = null;
function evRow(key) {
  const rows = evRows();
  if (!_evIdx || _evIdxRows !== rows) {
    _evIdxRows = rows;
    _evIdx = new Map();
    for (const r of rows) { const k = String(r._k || ""); if (k && !_evIdx.has(k)) _evIdx.set(k, r); }
  }
  return _evIdx.get(String(key)) || null;
}
const evKey = (r) => String((r && r._k) || "");

// Fisher-Yates over a copy, then take n. Shared because four events roll something.
function evDraw(pool, n, taken) {
  const skip = new Set((taken || []).map(String));
  const pick = pool.filter((r) => !skip.has(evKey(r)));
  for (let i = pick.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [pick[i], pick[j]] = [pick[j], pick[i]];
  }
  return pick.slice(0, n);
}

/* Most events are called the same thing every year. One is not: the anniversary dial is
   the Class of '01 this year and the Class of '02 next, and under a preview date it has to
   say whichever year the preview is in. The tab keeps ev.name; the poster asks. */
const evName = (ev) => (typeof ev.title === "function" ? ev.title() : ev.name);

const EV_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
                   "August", "September", "October", "November", "December"];
const evDateText = ([m, d]) => `${EV_MONTHS[m - 1]} ${d}`;
const evWindowText = (ev) => ev.window ? `${evDateText(ev.window.from)} to ${evDateText(ev.window.to)}` : "all year";

/* ---- a game card, and a picker ---------------------------------------------
   Three events (Hearth, Two-Player February, the bracket's manual seeding) need the same
   thing: search a pool, tap a game, put it in a slot. It lived inside spooktober.js as
   thirty lines of markup and a keystroke handler that repaints only the results, and that
   part is genuinely general, so it is here. The behaviour it preserves: typing repaints the
   LIST, never the input, and the caret only comes back if it was in the box to begin with —
   focusing it unconditionally re-opens the keyboard of anyone tapping covers on a phone. */
const EVP = { host: null, slot: null, q: "", all: false, pool: null, onPick: null, title: "" };

function evPickerOpen(o) {
  Object.assign(EVP, { slot: o.slot, q: "", all: false, pool: o.pool, onPick: o.onPick, title: o.title || "" });
  o.repaint();
}
function evPickerClose(repaint) {
  EVP.slot = null; EVP.q = ""; EVP.all = false;
  if (repaint) repaint();
}
const evPickerOpenOn = (slot) => EVP.slot != null && String(EVP.slot) === String(slot);

function evAllGames() {
  return evPool("__all", (r) => !!r.title);
}

function evRepaintKeepingCaret(repaint) {
  const q0 = document.getElementById("evQ");
  const typing = !!q0 && document.activeElement === q0;
  repaint();
  if (!typing) return;
  const q = document.getElementById("evQ");
  if (q) { q.focus(); q.selectionStart = q.selectionEnd = q.value.length; }
}

function evWireTiles(host) {
  host.querySelectorAll("[data-evopen]").forEach((el) => {
    el.onclick = (e) => {
      e.stopPropagation();
      const r = evRow(el.dataset.evopen);
      if (r) openDrawer(r, "games");
    };
  });
}

const evHours = (h) => h == null ? "" : (h >= 10 ? Math.round(h) : Math.round(h * 10) / 10) + "h";
const evPlural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/* ---- routing ---------------------------------------------------------------
   app.js owns one branch for all of this: evRenderTab(tab) claims the tab or it doesn't. */
function evRenderTab(tab) {
  if (tab === "events") { setSpecialMode("events"); evRenderAdmin(); return true; }
  if (!evIsTab(tab) || EV.byId[tab].external) return false;
  setSpecialMode("event");
  evRenderPage(tab);
  return true;
}

function evRenderPage(id) {
  const ev = evById(id);
  const host = $("#event");
  if (!ev || !host || !DATA) return;
  evLoadPrefs();
  // "evp-", not "ev-": the content classes in this section are all ev-*, and a host called
  // .ev-doors collided head-on with the doors grid (.ev-doors { display: grid }), which laid
  // the whole page out as one column of the calendar.
  host.className = "evpage evp-" + ev.id;
  /* The skin goes on the HOST as well as on the hero, because the page below the hero
     wants one thing out of it: --ev-k, the event's accent, on its buttons, its meters and
     the game it just marked. Without this every page borrowed the app's violet and eleven
     events looked like one. The rest of the properties are inert here — only .ev-banner
     and .ev-hero read --ev-art. */
  host.setAttribute("style", ev.skin || "");
  ev.render(host);
  evWireTiles(host);
  evPreviewChrome();
}

TAB_RESET.events = () => {};
