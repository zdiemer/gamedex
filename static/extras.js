"use strict";

/* Saved views · keyboard navigation · cover-derived accent colour.

   Loaded after app.js; shares its globals. */

// ---- saved views ---------------------------------------------------------
// The URL already encodes tab + search + facets + sort + view, so a "saved view"
// is just a name and a query string. No new state model needed.
const VIEWS_KEY = "gamedex.views";

const loadViews = () => {
  try { return JSON.parse(localStorage.getItem(VIEWS_KEY) || "[]"); }
  catch (_) { return []; }
};
const storeViews = (v) => prefsSave("views", v.slice(0, 24));

function describeView() {
  const st = tabState[activeTab];
  if (!st) return "";
  const bits = [];
  if (st.search) bits.push(`“${st.search}”`);
  for (const [k, set] of Object.entries(st.facets || {})) {
    if (!set || !set.size) continue;
    const col = facetColByKey(k);
    bits.push(`${col ? col.label : k}: ${[...set].slice(0, 2).join(", ")}${set.size > 2 ? "…" : ""}`);
  }
  return bits.join(" · ");
}

// The tab a view belongs to. New views record it; older ones (saved before this
// existed) fall back to the tab encoded in their query — the URL always carries it.
const viewTab = (v) => v.tab || new URLSearchParams(v.query || "").get("tab") || "games";

// ---- keyboard navigation -------------------------------------------------
// j/k (or arrows) move a selection through the grid, Enter opens it, / focuses
// search, g-then-h/g jumps tabs. Only on the browse tabs, and never while you're
// typing into something.
let kbIdx = -1;

const kbCards = () => [...document.querySelectorAll("#grid .card, #tbody tr")];
const typing = (el) => el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);

function kbSelect(i) {
  const cards = kbCards();
  if (!cards.length) return;
  kbIdx = Math.max(0, Math.min(cards.length - 1, i));
  cards.forEach((c, n) => c.classList.toggle("kb", n === kbIdx));
  cards[kbIdx].scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// How many cards sit on one row of the grid — so up/down move a row, not one card.
function kbColumns() {
  const grid = $("#grid");
  if (!grid || grid.hidden) return 1;
  const cards = grid.querySelectorAll(".card");
  if (cards.length < 2) return 1;
  const top = cards[0].getBoundingClientRect().top;
  let n = 0;
  for (const c of cards) {
    if (Math.abs(c.getBoundingClientRect().top - top) > 4) break;
    n++;
  }
  return Math.max(1, n);
}

document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (typing(document.activeElement)) return;
  if (!$("#overlay").hidden || cmdk.open) return;        // a dialog owns the keys

  if (e.key === "/") { e.preventDefault(); $("#search").focus(); $("#search").select(); return; }
  if (SPECIAL_TABS.includes(activeTab)) return;

  const cols = kbColumns();
  const step = { j: cols, k: -cols, ArrowDown: cols, ArrowUp: -cols,
                 l: 1, h: -1, ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (step !== undefined) {
    e.preventDefault();
    kbSelect(kbIdx < 0 ? 0 : kbIdx + step);
    return;
  }
  if (e.key === "Enter" && kbIdx >= 0) {
    e.preventDefault();
    const card = kbCards()[kbIdx];
    if (card) card.click();
  }
});

// A re-render replaces the cards, so drop the selection with them.
const kbReset = () => { kbIdx = -1; };

// ---- cover-derived accent ------------------------------------------------
// Sample the box art and tint the game's hero with it. IGDB serves
// `access-control-allow-origin: *`, so the canvas isn't tainted; LaunchBox and
// VNDB don't, so those throw on read and we quietly keep the default accent.
const ACCENT_CACHE = new Map();

// Push the sampled colour to something usable as an accent: readable on both
// themes, and never mud.
function boostAccent(r, g, b) {
  let [h, s, l] = rgbToHsl(r, g, b);
  s = Math.min(1, Math.max(0.45, s * 1.35));
  l = Math.min(0.72, Math.max(0.55, l));
  return hslToCss(h, s, l);
}
function rgbToHsl(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h;
  if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
  else if (max === g) h = ((b - r) / d + 2) / 6;
  else h = ((r - g) / d + 4) / 6;
  return [h, s, l];
}
const hslToCss = (h, s, l) => `hsl(${Math.round(h * 360)} ${Math.round(s * 100)}% ${Math.round(l * 100)}%)`;

// Tint the open drawer with its cover's colour.
function applyCoverAccent(row) {
  const drawer = $("#drawer");
  if (!drawer) return;
  drawer.style.removeProperty("--accent");
  drawer.style.removeProperty("--accent-line");
  drawer.style.removeProperty("--accent-soft");
  const src = coverSrc(ENRICH[row._k], "cover_big");
  coverAccent(src, (accent) => {
    drawer.style.setProperty("--accent", accent);
    drawer.style.setProperty("--accent-line", accent.replace(")", " / 45%)").replace("hsl(", "hsl("));
    drawer.style.setProperty("--accent-soft", accent.replace(")", " / 16%)").replace("hsl(", "hsl("));
  });
}

/* ---- prefs: saved views, challenges, pickers, pins, Plan, swipe history ------
   These lived in localStorage, which means they existed on exactly one browser:
   a challenge built on the desktop was invisible on the phone, and clearing site
   data threw the work away.

   The server holds them, with localStorage kept as a MIRROR — this is a PWA, so it
   has to keep working offline, and a failed write should never be a lost edit.
   Reads come from the mirror (synchronous, which is what every call site already
   assumes); writes go to both, and sync below keeps the two honest.
   -------------------------------------------------------------------------- */

// Literal, not the consts: challenges.js loads AFTER this file, so referencing
// CH_CUSTOM_KEY here would hit its temporal dead zone at parse time.
const PREFS_KEYS = {
  views: "gamedex.views", challenges: "gamedex.challenges",
  // IGDB ids dismissed on the Recommendations tab. A list of integers, so it stays far
  // inside the 256KB pref cap even after years of saying "not that one".
  dismissed: "gamedex.dismissed",
  // Every IGDB id acted on in Swipe, regardless of direction, plus that deck's filters.
  // Settings use a one-item list so they share this module's offline migration path.
  swiped: "gamedex.swiped", swipeSettings: "gamedex.swipeSettings",
  // Named filter trees from the Pick tab — {name, fb, desc}, where fb is the same packed
  // tree a ?fb= link carries, so there's no second format to keep in step.
  pickers: "gamedex.pickers",
  // RNG slots pinned to a game you're playing — [{slot, key}], at most one per slot
  // (rng.js). Which playthroughs are under way is the same answer on every device, and
  // it outlives the browser you happened to pin it in.
  pins: "gamedex.pins",
  // The Plan tab's three queues — [{track, key}] in play order (plan.js). The order is
  // the only thing that page records; completion and status are read off the sheet. A
  // queue is a decision, not a view, so it follows you between devices.
  plan: "gamedex.plan",
  // The Pick tab's birthday, ["MM-DD"] or []. A one-item list for the same reason as
  // swipeSettings: it rides this module's mirror and migration rather than a second path.
  birthday: "gamedex.birthday",
  // Light or dark, ["dark"], or [] to follow the OS (chrome.js). Same one-item shape.
  theme: "gamedex.theme",
  // The Subplatform rule table, [{id, name, fb, label}] in match order, or [] for the
  // built-in table (subplatform.js). Merged per rule by id, so a rule edited on the phone
  // and another moved on the desktop both survive.
  subplatform: "gamedex.subplatform",
};

const prefsLocal = (key) => {
  try { return JSON.parse(localStorage.getItem(PREFS_KEYS[key]) || "[]"); }
  catch (_) { return []; }
};
const prefsMirror = (key, val) => {
  try { localStorage.setItem(PREFS_KEYS[key], JSON.stringify(val)); } catch (_) {}
};

/* Every one of these is a list, and sync is the same engine the seasonal events use
   (prefSync, events.js): each write says which server revision it was based on and is
   refused if another device wrote since, and the merge is three-way against the copy both
   last agreed on. Before this, a write sent the whole list unconditionally and the server
   was only read at boot — a Plan tab left open on the desktop for a day would reorder the
   queue back to how it was and undo every game the phone had added.

   What makes two items "the same item" differs per list, and the merge needs to know:
   a view by where it points, a challenge by its id, a picker by its name, a pin by its
   track (one per track), a plan entry by its game (one per game). The single-value lists
   are one item. dismissed and swiped are plain ids and merge as sets. */
const PREFS_ID = {
  views: (v) => [v && v.tab, v && v.name, v && v.query].join("\u0000"),
  challenges: (c) => (c && c.id != null ? c.id : JSON.stringify(c)),
  pickers: (p) => (p && p.name != null ? p.name : JSON.stringify(p)),
  pins: (p) => (p && p.slot) || "",
  plan: (p) => (p && p.key) || "",
  swipeSettings: () => "only",
  birthday: () => "only",
  theme: () => "only",
  subplatform: (r) => (r && r.id != null ? r.id : JSON.stringify(r)),
};

const PREFS_SYNC = {};
function prefsSync(key) {
  if (PREFS_SYNC[key]) return PREFS_SYNC[key];
          // events.js loads first in the page
  const id = PREFS_ID[key];
  return (PREFS_SYNC[key] = prefSync({
    key,
    meta: PREFS_KEYS[key] + ".sync",
    ttl: 30000,
    get: () => prefsLocal(key),
    set: (v) => prefsMirror(key, v),
    blank: () => [],
    normalize: (v) => (Array.isArray(v) ? v : null),
    // A device's first sync since revisions: the server was always the truth on boot,
    // even when cleared, and that stays the rule for this one merge.
    legacy: (mine, theirs) => theirs,
    merge: id ? (base, mine, theirs) => evMergeById(Array.isArray(base) ? base : [], mine, theirs, id) : null,
    changed: () => prefsChanged(key),
  }));
}

// Write-through. The mirror updates first so the UI is never waiting on a round-trip,
// then the server catches up. Anonymous visitors keep these local-only — the server
// refuses their writes (admin-only), and prefSync doesn't ask.
function prefsSave(key, val) {
  prefsMirror(key, val);
  const sync = prefsSync(key);
  return sync ? sync.push() : Promise.resolve();
}

/* Repaint what shows a pref that just changed under it. During a load several can land at
   once, so they are collected and painted together. Skipped while the caret is in a field:
   the data is merged already, and the next render shows it. */
let PREFS_BATCH = null;
function prefsChanged(key) {
  if (PREFS_BATCH) { PREFS_BATCH.add(key); return; }
  prefsRepaint(new Set([key]));
}
function prefsRepaint(keys) {
  if (!keys.size) return;
  // The theme is not a repaint of anything you might be typing in, so it goes first.
  if (keys.has("theme") && typeof currentTheme === "function") {
    const t = currentTheme();
    if (document.documentElement.getAttribute("data-theme") !== t) {
      applyTheme(t);
      if (activeTab === "stats") renderStats();
    }
  }
  // A new rule table moves every subplatform bucket, whatever is on screen. Dropped before
  // the caret check below, so the next render computes with it.
  if (keys.has("subplatform") && typeof spRulesChanged === "function") spRulesChanged();
  const a = typeof document !== "undefined" ? document.activeElement : null;
  if (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return;
  const has = (...k) => k.some((x) => keys.has(x));
  if (has("views")) renderViews();
  // Not under the rule editor: it is painting its own draft and holds the builder, and
  // closing it repaints the tab.
  if (activeTab === "challenges" && has("challenges", "subplatform")
    && !(typeof spEditorOpen === "function" && spEditorOpen())) renderChallenges();
  // Landing straight on ?tab=pick renders the tab before this lands, and the saved-picker
  // bar reads the mirror synchronously — so without this it paints an empty bar and keeps
  // it until you touch something.
  if (activeTab === "pick" && has("pickers", "birthday")) renderPicker();
  // Same for Plan, whose lanes also show the pinned "now playing" games.
  if (activeTab === "plan" && has("plan", "pins")) renderPlan();
  // Dismissed recommendations are account preferences too.
  if (activeTab === "swipe" && has("swiped", "swipeSettings", "dismissed")) renderSwipe();
  else if (activeTab === "recs" && has("dismissed")) renderAll();
}

/* On boot, on coming back to the app, and every so often on a page that shows these:
   one request for all of them, each fed to its own sync. A list this browser has and the
   server has never seen (the localStorage era) is pushed up by its sync. */
let PREFS_LOAD = null, PREFS_LOADED_AT = 0;
function loadPrefs(force = false) {
  if (!IS_ADMIN) return Promise.resolve();
  if (PREFS_LOAD) return PREFS_LOAD;
  if (!force && PREFS_LOADED_AT && Date.now() - PREFS_LOADED_AT < 30000) return Promise.resolve();
  PREFS_LOAD = (async () => {
    let j;
    try {
      j = await fetchJSON("api/prefs", { cache: "no-store" });
    } catch (_) {
      return;                    // offline: carry on with whatever is in the mirror
    }
    PREFS_LOADED_AT = Date.now();
    const remote = (j && j.prefs) || {}, revs = (j && j.revs) || {};
    PREFS_BATCH = new Set();
    try {
      for (const key of Object.keys(PREFS_KEYS)) {
        const sync = prefsSync(key);
        if (!sync) continue;
        const held = Object.prototype.hasOwnProperty.call(remote, key);
        sync.feed({ value: held ? remote[key] : null, rev: held ? (+revs[key] || 0) : 0 });
      }
    } finally {
      const keys = PREFS_BATCH;
      PREFS_BATCH = null;
      prefsRepaint(keys);
    }
  })().finally(() => { PREFS_LOAD = null; });
  return PREFS_LOAD;
}

const PREFS_TABS = new Set(["plan", "pick", "swipe", "recs", "challenges"]);
if (typeof window !== "undefined" && typeof document !== "undefined" && window.addEventListener) {
  window.addEventListener("focus", () => loadPrefs(true));
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") loadPrefs(true);
  });
  setInterval(() => {
    if (document.visibilityState === "visible"
      && PREFS_TABS.has(activeTab)) loadPrefs(true);
  }, 30000);
}
const log = (m) => console.info("[gamedex] " + m);
