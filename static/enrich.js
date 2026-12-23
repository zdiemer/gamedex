"use strict";

/* Lazy IGDB enrichment, and the caches every other file reads.

   The sheet has titles; everything else -- covers, summaries, scores, prices --
   is enrichment, fetched per visible page rather than for 14.7k rows up front.
   The per-source caches (ENRICH, DETAIL, SOURCE_CACHE, ...) live here and are read
   all over the app; a row is keyed by its matchKey (row._k).

   The distinction that matters: a cover is "pending" only while we are still
   LOOKING for it. NO_MATCH is what stops a game we found nothing for from
   shimmering forever. */

// ---- IGDB enrichment (lazy, per visible page) ---------------------------
// Route every third-party image through our PVC-backed cache (/api/img) so the
// second time anyone loads a cover it comes off local disk, not the source CDN —
// which is what shortens the skeleton shimmer. YouTube thumbnails are left
// hotlinked (already fast and Google-cached); anything that isn't an absolute
// http(s) URL (a local /api/... upload, a data: URI) passes through untouched.
const cImg = (u) =>
  (u && /^https?:\/\//.test(u) && !/(^|\.)ytimg\.com$/.test((u.split("/")[2] || "")))
    ? `api/img?u=${encodeURIComponent(u)}`
    : (u || "");
// Same idea for the Internet Archive PDF manuals: proxy them through the PVC so a
// booklet you've opened before comes off local disk, not the Archive.
const cManual = (u) => (u && /^https?:\/\//.test(u) ? `api/manual?u=${encodeURIComponent(u)}` : (u || ""));
const IMG = (id, size) => (id ? cImg(`https://images.igdb.com/igdb/image/upload/t_${size}/${id}.jpg`) : "");

/* Fade each poster cover in as it finishes loading, so a page's worth of images doesn't flash
   in all at once when the proxy catches up (they load lazily and at wildly different speeds).
   ONE delegated listener in the capture phase — load/error don't bubble, so a per-<img> handler
   would mean wiring every render path; this catches them all, present and future, for the cost
   of one listener. Error marks it loaded too, so a dead cover doesn't sit invisible. */
function markCoverLoaded(e) {
  const img = e.target;
  if (img && img.tagName === "IMG" && img.classList.contains("card-cover")) img.classList.add("loaded");
}
document.addEventListener("load", markCoverLoaded, true);
document.addEventListener("error", markCoverLoaded, true);
/* A cover the browser has ALREADY decoded must not fade in again. img.card-cover starts
   at opacity 0 and waits for a load event, which is right the first time a card is built
   and wrong every time it is rebuilt: the <img> element is new, the bytes are not, and
   the event still arrives a frame or more later — so the card blinks. Any surface that
   re-renders cards in place (the picker, which enrichment repaints as sources land) calls
   this straight after writing its HTML. The double rAF restores the transition only once
   the browser has painted the opaque state, so the suppression can't leak into the fade
   of a cover that really is arriving late. */
function settleCachedCovers(root) {
  (root || document).querySelectorAll("img.card-cover:not(.loaded)").forEach((img) => {
    if (!(img.complete && img.naturalWidth)) return;
    const prev = img.style.transitionDuration;
    img.style.transitionDuration = "0s";
    img.classList.add("loaded");
    requestAnimationFrame(() => requestAnimationFrame(() => { img.style.transitionDuration = prev; }));
  });
}
// Cover URL: fallback sources give a full coverUrl; IGDB gives an image id.
// Cover: IGDB image id, else a fallback source's full URL, else the art the
// gated sources bring — an arcade cabinet scan or a VN cover beats a blank box.
// gtdbCover is a real, region-correct box front from GameTDB's CDN, and vgcCover a box
// scan from VGChartz. Both were being fetched and stored already; neither was ever shown.
// They sit at the end of the chain — after IGDB and after the art a gated source brings —
// so they only ever fill a box that would otherwise have been blank.
const coverSrc = (e, size) => (
  !e ? "" :
  e.uploadCover ? e.uploadCover :          // your hand-uploaded art wins everywhere (local, same-origin)
  e.coverUrl ? cImg(e.coverUrl) :
  e.cover ? IMG(e.cover, size) :
  cImg(e.vnCover || e.adbCover || e.thumbyCover || e.gtdbCover || e.vgcCover || ""));
// Thumby art is a 64x64 icon — scale it up with hard edges, not a blur.
const coverIsPixelArt = (e, src) => !!(e && e.thumbyCover && src === e.thumbyCover);
let IS_ADMIN = false;              // set from /api/me on boot; gates every write + sensitive read
let ME = null;                     // {authenticated, username}
let ENRICH_ENABLED = false;
let ENRICH_COMPLETE = false;       // all sources backfilled → stop shimmering covers
let ENRICH_STATS = null;           // last /api/enrichment stats — Health's match dashboard reads it
/* READY is not COMPLETE, and the difference is the whole reason a filter can be
   answered at all. COMPLETE means every source has finished backfilling, which on a
   cold instance is minutes away and on a busy one may not happen this session — a
   filter that waited for it would wait behind a progress bar. READY means the bulk
   map (api/enrichment/all) has answered once, so ENRICH now holds everything the
   server has matched SO FAR. That is the honest moment to filter: it's the best
   answer available, and each later poll refines it (see loadAllEnrichment). */
let ENRICH_READY = false;          // the bulk map has landed once — or failed to
/* Resolves when the FIRST page-scoped batch lands, and boot waits on it before starting the
   whole-library map (app.js). Measured, and not what priority:"low" suggested: the batch POST
   went out at t=1.9s and its 18 KB answer did not come back until t=7.1s — the same
   millisecond the 2.9 MB map finished. A fetch priority is a hint about which request to
   START; it does not stop a multi-MB response already in flight from starving a small one
   behind it. So the covers on the page you are looking at arrived no sooner than if nobody
   had asked for them separately at all. Ask small-then-big instead of hinting. */
let ENRICH_BATCH_DONE = null;
let ENRICH_WAITING = false;        // ...and a render is holding out for it (see renderAll)
let ENRICH_SOURCES = [];           // enabled secondary sources (hltb, metacritic, gameye)
const ENRICH = {};                 // matchKey -> light enrichment

/* The IGDB record behind a row, whichever kind of row it is.

   A sheet row joins to it by match key. A game from the IGDB catalogue (catalogue.js)
   carries its record inline on `_igdb` instead, because there IS no match key for a game
   that isn't on the sheet: `_k` is normalize(title)|platform|year, and a catalogue entry
   has no platform — IGDB keeps one entry per game where the sheet keeps one row per
   platform copy.

   Carrying it on the row rather than in a second global map keeps ENRICH exactly what it
   says it is: criteria.js caches its entire field list against ENRICH_COMPLETE and several
   health checks count this map's contents, so quietly growing it by 25k entries would be
   a very confusing bug.

   It lives HERE, next to the map it falls back to, rather than with its first caller —
   everything downstream of enrich.js may need it, and the <script> order in index.html is
   load-bearing (see the README). */
const igdbRecOf = (row) => (row && row._igdb) || ENRICH[(row || {})._k] || {};
const DETAIL = {};                 // matchKey -> full IGDB detail (drawer cache)
// Per-source drawer caches, keyed by the same wire key /api/enrichment/detail answers
// with: SOURCE_CACHE.vndb[matchKey] is that game's VNDB record (null = looked, none).
// One registry so filling (loadDetail) and invalidating (submitOverride) are loops that
// can't miss a source, and a new source is one entry here plus its server key.
const SOURCE_CACHE = Object.freeze(Object.fromEntries([
  "hltb", "metacritic", "gameye", "arcadedb", "vndb", "vgchartz", "thumby", "steamx",
  "speedrun", "guides", "cooptimus", "manuals", "gametdb", "pcgw", "wikidata", "khinsider",
  // ScreenScraper's manuals for this game's boxes, [{key, region, own}] (see shelf.py).
  "ssmanual",
].map((src) => [src, {}])));
const ENRICH_REQUESTED = new Set();
const UPLOADS = {};                // matchKey -> {url, v} : hand-uploaded box art
const GR = {};                     // matchKey -> {score, n, url} : GameRankings archive
let enrichTimer = null;
// The most keys one POST api/enrichment may carry (ENRICH_BATCH_MAX in app.py). Larger sets go
// in chunks. The pager tops out at 500, but ?ps= in the URL doesn't.
const ENRICH_BATCH_MAX = 500;
// Games the server said are still resolving, from every batch, polled together on one timer.
// Polls that resolve nothing back off (2.5 s up to a minute): signed out, a page no longer
// pushes its games up the crawl queue (#123), so they wait for the background backfill.
const ENRICH_PENDING = new Set();
let enrichIdle = 0;
let drawerRow = null;              // row currently shown in the drawer (for sheet fallback)

// Games we looked up and found NOTHING for. They are absent from ENRICH exactly
// like a game we haven't got to yet, which is why they used to shimmer forever:
// "still looking" and "looked, found nothing" were indistinguishable.
let NO_MATCH = new Set();

// A cover is "pending" only while enrichment is still LOOKING for this row. Once
// it has resolved — with a cover or without one — it is not pending any more.
const coverPending = (row) =>
  ENRICH_ENABLED && !ENRICH_COMPLETE && !(row._k in ENRICH) && !NO_MATCH.has(row._k);

/* The cover-only map from /api/covers, merged in before the first render (app.js). Entries
   are stamped `_cov` so the two readers that care can tell "I have this game's art" from "I
   have this game's data": maybeEnrich must still fetch it — the drawer and the Pick card
   want stores, hltb, the lot — and coverPending must stop shimmering, because the art is
   here and that is the whole question a placeholder is asking. */
async function applyCoverMap() {
  const pre = window.__boot && window.__boot.covers;
  if (window.__boot) window.__boot.covers = null;
  try {
    const res = await (pre || fetch("api/covers"));
    if (!res || !res.ok) return;
    const j = await res.json();
    if (j.enabled === false) return;
    for (const [k, v] of Object.entries(j.items || {})) {
      ENRICH[k] = Object.assign(ENRICH[k] || {}, v, { _cov: 1 });
    }
    if (j.noMatch) NO_MATCH = new Set(j.noMatch);
    _enrichEpoch++;
  } catch (_) { /* a slower page, not a broken one */ }
}

// Queue enrichment for any on-screen rows we haven't asked about yet.
function maybeEnrich(rows) {
  if (!ENRICH_ENABLED) return;
  const need = [...new Set(rows.map((r) => r._k).filter(Boolean))]
    .filter((k) => (!(k in ENRICH) || ENRICH[k]._cov) && !ENRICH_REQUESTED.has(k));
  for (let i = 0; i < need.length; i += ENRICH_BATCH_MAX) postEnrich(need.slice(i, i + ENRICH_BATCH_MAX));
}

// One timer for every batch's pending games. `progress`: the last poll resolved something, or
// a new batch arrived (games just put on screen deserve a quick first look).
function scheduleEnrichPoll(progress) {
  enrichIdle = progress ? 0 : enrichIdle + 1;
  clearTimeout(enrichTimer);
  if (!ENRICH_PENDING.size) return;
  enrichTimer = setTimeout(() => {
    const keys = [...ENRICH_PENDING].slice(0, ENRICH_BATCH_MAX);
    keys.forEach((k) => ENRICH_PENDING.delete(k));
    postEnrich(keys, true);
  }, Math.min(2500 * 1.6 ** enrichIdle, 60000));
}

async function postEnrich(keys, poll = false) {
  keys.forEach((k) => ENRICH_REQUESTED.add(k));
  try {
    const j = await fetchJSON("api/enrichment", { json: { keys } });
    if (j.enabled === false) { ENRICH_ENABLED = false; return; }
    let changed = false;
    // MERGE, don't replace: a hand-uploaded cover (uploadCover) is stamped onto ENRICH[k] by
    // loadUploads, and if this page-scoped response lands after that it would wipe it — the
    // manual box art flashing in then vanishing. Object.assign keeps client-only fields
    // (uploadCover, and any wl:/rec: seed) while taking the server's. Matches loadAllEnrichment.
    for (const [k, v] of Object.entries(j.items || {})) {
      ENRICH[k] = Object.assign(ENRICH[k] || {}, v);
      delete ENRICH[k]._cov;                              // fully hydrated now, not just art
      changed = true;
    }
    updateEnrichStatus(j.stats);
    // In-place: no flicker. patchEnrichedCells only knows #grid/#tbody, so Home — which
    // paints its own cards and has its own patcher — needs saying explicitly, or the
    // covers this batch just fetched sit in the map with nothing to draw them.
    if (changed) {
      _enrichEpoch++;
      resetSearchCache();
      patchEnrichedCells();
      if (activeTab === "home" && typeof patchHomeCovers === "function") patchHomeCovers();
      // Collections paints its own tiles too, and asks for their art (requestGroupCovers).
      else if (activeTab === "groups" && typeof patchGroupCovers === "function") patchGroupCovers();
      /* Pick has no in-place patcher and few cards to draw, so a re-render is the cheap
         option — but ONLY when this batch touched a game the picker is showing. It used
         to fire on every batch, so the background library poll repainted the tab every
         2.5 seconds: covers re-faded on a loop, and a roll in flight was replaced by its
         own result mid-spin. pickShowsKey (pick.js) is the test. */
      else if (activeTab === "pick" && typeof pickEnrichLanded === "function"
               && Object.keys(j.items || {}).some(pickShowsKey)) pickEnrichLanded(true);
      // Plan: same bargain as Pick. Its rows carry a cover and a time to beat, both of
      // which arrive here, and both of which are worth a repaint — but only for a batch
      // that touched a game the page is actually showing (planShowsKey).
      else if (activeTab === "plan" && typeof planEnrichLanded === "function"
               && Object.keys(j.items || {}).some(planShowsKey)) planEnrichLanded();
    }
    if (ENRICH_BATCH_DONE) { const done = ENRICH_BATCH_DONE; ENRICH_BATCH_DONE = null; done(); }
    const pending = j.pending || [];
    pending.forEach((k) => ENRICH_PENDING.add(k));           // still resolving: poll
    if (ENRICH_PENDING.size) scheduleEnrichPoll(!poll || pending.length < keys.length);
  } catch (_) {
    // Transient (offline, a deploy): ask about these again on the next, slower poll.
    keys.forEach((k) => ENRICH_PENDING.add(k));
    scheduleEnrichPoll(false);
  }
}

function updateEnrichStatus(stats) {
  if (!stats) return;
  // The per-source matched counts used to sit in the result bar of every
  // listing, which is plumbing detail on a browsing surface. They live on the
  // Health page now (its match dashboard reads this), and the listing keeps
  // only the progress bar below.
  ENRICH_STATS = stats;
  if (activeTab === "health" && typeof renderHealth === "function") renderHealth();

  // Enrichment progress bar (all sources combined).
  ENRICH_COMPLETE = !!stats.complete;
  const wrap = $("#progress"), bar = $("#progressBar");
  if (wrap && bar && stats.total) {
    const srcs = Object.values(stats.sources || {});
    const done = (stats.resolved || 0) + srcs.reduce((a, s) => a + (s.resolved || 0), 0);
    const total = stats.total * (1 + srcs.length);
    bar.style.width = Math.min(100, Math.round((100 * done) / total)) + "%";
    wrap.hidden = ENRICH_COMPLETE;
  }
}
