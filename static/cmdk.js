"use strict";

/* The command palette (⌘K / Ctrl-K): its candidates, filtering, and keys. Its markup and
   renderer (cmdkRender) live in components/navigation/chrome.js; the Escape and ⌘K
   shortcuts are in chrome.js's document keydown handler, which owns every global key.

   Loads after the component and before chrome.js; nothing here runs anything at load
   time beyond wiring its own controls. */

// The shortcut differs by platform, so the keycap should too.
{
  const mod = $("#cmdkMod");
  if (mod && /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent)) mod.textContent = "\u2318";
}

// ---- command palette (⌘K / Ctrl-K) ---------------------------------------
// 14.7k games is too many to browse to. Type a few letters, hit enter.
const cmdk = { open: false, sel: 0, results: [] };

// Read the tab list from the live header, so the palette can never go stale — adding
// or removing a tab (Shelf in, Reviews out) updates it for free.
function cmdkTabs() {
  // Skip hidden tabs (e.g. Wishlist for the public) — the palette shouldn't reach what
  // the nav deliberately doesn't show.
  const tabs = [...document.querySelectorAll("#tabs button[data-tab]")].filter((b) => !b.hidden).map((b) => ({
    id: b.dataset.tab,
    label: (b.querySelector("span") || {}).textContent || b.dataset.tab,
    icon: ((b.querySelector("use") || {}).getAttribute?.("href") || "#i-home").slice(1),
  }));
  // Picross has no nav button on purpose — it's a once-a-day thing, and the nav is already
  // ten deep. It lives on Home. But it must still be REACHABLE, so the palette knows it,
  // and goTab gives it a real ?tab=picross URL you can link, reload and go Back out of.
  tabs.push({ id: "picross", label: "Daily Picross", icon: "i-target" });
  tabs.push({ id: "dexle", label: "Dexle — guess the game", icon: "i-dice" });
  tabs.push({ id: "hilo", label: "Daily Hi-Lo — higher or lower", icon: "i-trend" });
  tabs.push({ id: "daily", label: "Daily games", icon: "i-dice" });
  // Seasonal, so it comes and goes: in season the palette reaches the event page like any
  // other, out of season it isn't offered (the URL still works — a link people saved in
  // October shouldn't 404 in March).
  if (spookInSeason())
    tabs.push({ id: "spooktober", label: "Spooktober — your October calendar", icon: "i-pumpkin" });
  // The rest of the seasonal events, on the same terms: offered while they're on, always
  // reachable by URL. Out of season they'd be eleven dead entries in a palette that already
  // lists twenty (events.js owns the windows).
  for (const ev of EV.list) {
    if (ev.external || !evBannerOn(ev)) continue;
    tabs.push({ id: ev.id, label: `${ev.name}: ${ev.blurb || ev.structure}`, icon: ev.icon });
  }
  if (IS_ADMIN)
    tabs.push({ id: "events", label: "Seasonal events: the preview board", icon: "i-calendar" });
  // Home lost its nav button (the logo goes there now), but the palette should still reach it.
  tabs.unshift({ id: "home", label: "Home", icon: "i-home" });
  return tabs;
}

// Menu entries that aren't tabs — they DO something rather than switch a section.
// Attract mode lives in the nav foot, so the tab scan misses it; list it here so the
// palette still reaches every corner of the menu.
function cmdkActions() {
  const acts = [];
  acts.push({ kind: "Action", label: "Attract mode", run: () => openAttract() });
  // The write surfaces (edits.js) are dialogs rather than tabs, so the tab scan
  // misses them the same way it misses Attract mode. Admin-only, like their buttons.
  if (IS_ADMIN) {
    acts.push({ kind: "Action", label: "Add a game", run: () => openAddGame() });
    acts.push({ kind: "Action", label: "Add an order", run: () => openAddOrder() });
    acts.push({ kind: "Action", label: "Pending edits", run: () => openPendingEdits() });
  }
  return acts;
}

function cmdkCandidates(q) {
  const out = [];
  const needle = q.toLowerCase().trim();
  if (!needle) {
    return [
      ...cmdkTabs().map((t) => ({ kind: "Tab", label: t.label, icon: t.icon, run: () => goTab(t.id) })),
      ...cmdkActions(),
    ];
  }
  // Tabs
  for (const t of cmdkTabs()) {
    if (t.label.toLowerCase().includes(needle))
      out.push({ kind: "Tab", label: t.label, icon: t.icon, run: () => goTab(t.id) });
  }
  // Actions (Attract mode, …)
  for (const a of cmdkActions()) {
    if (a.label.toLowerCase().includes(needle)) out.push(a);
  }
  // Games — prefix matches first, then substring. Capped, so typing stays fast.
  const rows = (DATA.sheets.games || {}).rows || [];
  const pre = [], sub = [];
  for (const r of rows) {
    const t = String(r.title || "").toLowerCase();
    if (!t) continue;
    const i = t.indexOf(needle);
    if (i === 0) pre.push(r);
    else if (i > 0) sub.push(r);
    if (pre.length >= 30) break;
  }
  for (const r of [...pre, ...sub].slice(0, 24)) {
    out.push({
      kind: "Game", label: String(r.title), sub: [r.platform, r.releaseYear].filter(Boolean).join(" · "),
      // No nav() — openDrawer calls syncURL itself, and it writes the freshly-reset
      // tab along with ?game=. A nav() here would push a duplicate history entry.
      row: r, run: () => { resetTab("games"); switchTab("games"); openDrawer(r, "games"); },
    });
  }
  // Facet values on the current tab (platform / genre / franchise / …)
  for (const f of cmdkFacetIndex()) {
    if (out.length > 40) break;
    if (!f.lower.includes(needle)) continue;
    out.push({
      kind: f.label, label: f.val,
      run: () => {
        const st = tabState[activeTab];
        st.facets[f.key] = new Set([f.val]);
        st.page = 1;
        renderAll(); nav();
      },
    });
  }
  return out.slice(0, 40);
}

// Distinct facet values for the active tab, computed once. Scanning 14.7k rows
// on every keystroke would make the palette crawl.
const _cmdkFacets = {};
function cmdkFacetIndex() {
  if (_cmdkFacets[activeTab]) return _cmdkFacets[activeTab];
  // Special tabs (Home, Stats, Shelf…) have no sheet, so columns()/facetCols() throw —
  // which is exactly why the palette worked on All Games and Completed but broke the
  // moment you typed anywhere else. No sheet, no facet values.
  if (!DATA.sheets[activeTab]) return (_cmdkFacets[activeTab] = []);
  const out = [];
  const rows = (sheet() || { rows: [] }).rows || [];
  for (const col of facetCols()) {
    if (col.virtual) continue;
    const seen = new Set();
    for (const row of rows) {
      for (const it of rowFacetItems(row, col)) {
        if (seen.has(it.key)) continue;
        seen.add(it.key);
        out.push({ key: col.key, label: col.label, val: String(it.key), lower: String(it.key).toLowerCase() });
      }
    }
  }
  return (_cmdkFacets[activeTab] = out);
}

function cmdkSearch() {
  cmdk.results = DATA ? cmdkCandidates($("#cmdkInput").value) : [];
  cmdk.sel = 0;
  cmdkRender();
}
function cmdkRun(i) {
  const r = cmdk.results[i];
  setCmdk(false);
  if (r) r.run();
}
function setCmdk(open) {
  cmdk.open = open;
  $("#cmdkOverlay").hidden = !open;
  if (open) {
    $("#cmdkInput").value = "";
    cmdkSearch();
    $("#cmdkInput").focus();
  }
  syncScrollLock();
}
$("#cmdk").addEventListener("click", () => setCmdk(true));
$("#cmdkOverlay").addEventListener("click", (e) => { if (e.target === $("#cmdkOverlay")) setCmdk(false); });
$("#cmdkInput").addEventListener("input", cmdkSearch);
$("#cmdkInput").addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown") { e.preventDefault(); cmdk.sel = Math.min(cmdk.results.length - 1, cmdk.sel + 1); cmdkRender(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); cmdk.sel = Math.max(0, cmdk.sel - 1); cmdkRender(); }
  else if (e.key === "Enter") { e.preventDefault(); cmdkRun(cmdk.sel); }
});
