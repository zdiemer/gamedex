"use strict";

/* Everything around the results: the header controls, the mobile sheet, the
   theme toggle and the shared keys. The command palette is cmdk.js and signing in
   is auth.js; both load just before this file.

   Last of app.js's own files. Startup waits for DOMContentLoaded so the later
   feature scripts have defined their shared globals before load() uses them. */

// The top-bar box is the GLOBAL search: it lands on the cross-sheet "search" page (search.js)
// and answers "do I already own this / is it on order?" — separate from each listing's own
// inline filter (#tabsearch, below). First keystroke opens the page (one history entry); typing
// there just refilters (replaceState, so it doesn't flood history). renderSearch() debounces the
// heavy result build itself, so every keystroke coalesces.
$("#search").addEventListener("input", (e) => {
  GLOBAL_SEARCH.q = e.target.value;
  if (activeTab !== "search") { switchTab("search"); syncURL(true); }
  else { renderSearch(); syncURL(false); }
});
$("#search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); e.target.blur(); }   // results are already live
});
// The round ✕ in the box. Clearing goes through the input handler above so the search page
// and URL stay in step; visibility is pure CSS (:placeholder-shown). mousedown is swallowed
// so focus never leaves the input — on a phone that would collapse the keyboard mid-search.
$("#searchClear").addEventListener("mousedown", (e) => e.preventDefault());
$("#searchClear").addEventListener("click", () => {
  const s = $("#search");
  s.value = "";
  s.dispatchEvent(new Event("input", { bubbles: true }));
  s.focus();
});

// The inline per-page filter — the OLD top-bar behaviour, now living on each listing so it's
// clearly "narrow THIS list" rather than a misleadingly global-looking box.
let tabSearchTimer = null;
$("#tabsearch").addEventListener("input", (e) => {
  const st = tabState[activeTab];
  if (!st) return;             // a special tab has no results list to filter
  // Beginning a search is a FRESH query — it shouldn't inherit facets you'd selected before
  // (and then paged away from). Clear them as the search STARTS (empty → typed), not on every
  // keystroke, so you can still add facets to narrow an active search.
  const starting = !st.search && e.target.value;
  st.search = e.target.value;
  st.page = 1;
  if (starting) st.facets = {};
  // Coalesce keystrokes — filtering 14.7k rows and rebuilding every facet is fast, but not
  // fast enough to do between two quick keypresses.
  clearTimeout(tabSearchTimer);
  tabSearchTimer = setTimeout(() => { renderAll(); syncURL(false); }, 140);
});
$("#tabsearch").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); e.target.blur(); }
});
// closest(), not e.target: a tab now contains an <svg> and a <span>, so the click
// lands on the icon and e.target.dataset.tab is undefined. This is exactly what
// broke navigation when the emoji became icons.
$("#tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-tab]");
  if (btn) { goTab(btn.dataset.tab); setNav(false); }
});

// ---- nav drawer (the tab strip, now behind the ☰) ------------------------
function setNav(open) {
  $("#navdrawer").hidden = !open;
  $("#navToggle").setAttribute("aria-expanded", open ? "true" : "false");
  syncScrollLock();                 // lock the page behind the drawer (it's a full overlay)
}
$("#navToggle").addEventListener("click", () => setNav(true));
$("#navClose").addEventListener("click", () => setNav(false));
$("#navBackdrop").addEventListener("click", () => setNav(false));
// Attract mode sits at the foot of the menu now — close the drawer, then take the screen.
$("#navAttract").addEventListener("click", () => { setNav(false); openAttract(); });
$("#navJukebox").addEventListener("click", () => { setNav(false); jbToggle(); });
$("#clear").addEventListener("click", () => {
  const st = tabState[activeTab];
  st.search = ""; st.facets = {}; st.page = 1;
  $("#tabsearch").value = "";
  renderAll();
  nav();
});
$("#resetsort").addEventListener("click", () => {
  tabState[activeTab].sort = null;
  tabState[activeTab].page = 1;
  renderAll();
  nav();
});
$("#pagesize").addEventListener("change", (e) => {
  const st = tabState[activeTab];
  if (st) st.pageSize = parseInt(e.target.value, 10) || PAGE_SIZE_DEFAULT;
  tabState[activeTab].page = 1;
  renderTable(currentFiltered);
  nav();
});
function setView(mode) {
  tabState[activeTab].view = mode;      // renderTable paints the active state
  renderTable(currentFiltered);
}
$("#viewTable").addEventListener("click", () => { setView("table"); nav(); });
$("#viewGrid").addEventListener("click", () => { setView("grid"); nav(); });
$("#viewTimeline").addEventListener("click", () => { setView("timeline"); nav(); });
// ---- Mobile floating controls ------------------------------------------
// On mobile the page is one scroller, so the result bar scrolls away. Move the
// sort/per-page/view cluster into a bottom sheet and reach it from a FAB.
const MOBILE = window.matchMedia("(max-width: 760px)");
function placeControls() {
  const ctrls = $("#rbControls");
  const home = MOBILE.matches ? $("#sheetBody") : $(".resultbar");
  if (ctrls.parentElement !== home) home.appendChild(ctrls);
  if (!MOBILE.matches) setSheet(false);
  // One phrase both widths: names what you're searching without naming the
  // data behind it. Short enough for the mobile bar as-is.
  const s = $("#search");
  if (s) s.placeholder = "Search my games…";
}
function setSheet(open) {
  $("#sheet").hidden = !open;
  $("#sheetBackdrop").hidden = !open;
}
MOBILE.addEventListener("change", placeControls);
placeControls();

$("#fabFilters").addEventListener("click", () => setFacets(true));
$("#fabSort").addEventListener("click", () => setSheet(true));
$("#fabTop").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
// Mobile: the floating filter bar is fixed at the bottom and sits over the pager.
// Tuck it away on scroll-down (you're heading for the page controls), bring it
// back on scroll-up. Desktop never sees it (.fab is display:none > 760px).
//
// The class is flipped ONCE per sustained direction change, never per frame: we
// accumulate travel in the current direction and only cross a threshold decides
// it, with hysteresis so a fast fling (or iOS momentum's end-of-scroll bounce)
// can't thrash it. That keeps the CSS transition on its own clock — the slide
// always plays out fully, at the same pace, no matter how fast you scrolled.
(() => {
  const fab = $("#fab");
  if (!fab) return;
  const HIDE_AT = 48, SHOW_AT = 24, TOP = 80, BOTTOM = 96;   // px thresholds
  let lastY = Math.max(0, window.scrollY), acc = 0, tucked = false, ticking = false;
  const set = (v) => { if (v !== tucked) { tucked = v; fab.classList.toggle("fab-tucked", v); } acc = 0; };
  /* "Jump to top" earns its spot by there being somewhere to jump FROM, and by the jump
     being on your mind — which is when you're heading UP. At the top it's dead weight (and
     on tabs where Filters/Sort are hidden it was the bar's ONLY button, a lone ↑ over a
     page you haven't scrolled). Revealed only on an upward delta, so scrolling down past
     the threshold doesn't pop it into the still-visible bar just to tuck it away again. */
  const top = $("#fabTop");
  top.hidden = lastY <= TOP;
  const update = () => {
    ticking = false;
    const y = Math.max(0, window.scrollY), dy = y - lastY;
    lastY = y;
    if (y <= TOP) top.hidden = true;
    else if (dy < 0) top.hidden = false;
    const maxY = document.documentElement.scrollHeight - window.innerHeight;
    // Near the bottom the pager is on screen, so the bar must not be. Force it
    // hidden — but only when the page scrolls enough that you can bring it back
    // by scrolling up; on a short page just hold state so the controls aren't
    // stranded. This also absorbs iOS's end-of-scroll bounce (a phantom upward
    // delta that would otherwise re-show it right over the pager).
    if (maxY - y <= BOTTOM) { if (maxY > 240) set(true); else acc = 0; return; }
    if (y <= TOP) { set(false); return; }          // always reveal near the top
    if (!dy) return;
    if ((dy > 0) !== (acc > 0)) acc = 0;           // direction flipped — reset run
    acc += dy;
    if (!tucked && acc > HIDE_AT) set(true);
    else if (tucked && acc < -SHOW_AT) set(false);
  };
  window.addEventListener("scroll", () => {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }, { passive: true });
})();
$("#sheetClose").addEventListener("click", () => setSheet(false));
$("#sheetBackdrop").addEventListener("click", () => setSheet(false));
// Picking a sort/view is the whole point of the sheet — dismiss it so the
// results are visible immediately. (The controls' own handlers still run.)
$("#sheetBody").addEventListener("change", () => setSheet(false));
$("#sheetBody").addEventListener("click", (e) => {
  if (e.target.closest(".viewtoggle, .dirbtn")) setSheet(false);
});

// ---- theme ---------------------------------------------------------------
// An explicit choice wins and persists; otherwise follow the OS. The choice is a pref
// (extras.js), so picking dark on the desktop makes the phone dark too. Stored as a
// one-item list, ["dark"], because that is the shape every list pref's mirror has.
const THEME_KEY = "gamedex.theme";
// The per-browser era stored the bare word. Rewrite it in the mirror's shape before boot
// reads prefs, so loadPrefs finds it and uploads it like any other pref.
try {
  const raw = localStorage.getItem(THEME_KEY);
  if (raw === "light" || raw === "dark") localStorage.setItem(THEME_KEY, JSON.stringify([raw]));
} catch (_) {}
function themeChoice() {
  try {
    const v = JSON.parse(localStorage.getItem(THEME_KEY) || "[]")[0];
    return v === "light" || v === "dark" ? v : null;
  } catch (_) { return null; }
}
// data-theme is ALWAYS set explicitly. Leaving it off means "dark" to the CSS
// but "whatever the OS says" to JS, and the two disagree the moment the OS
// prefers light — the toggle then computes light→dark and appears to do nothing.
function currentTheme() {
  return themeChoice()
    || (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
}
// Make an explicit choice: saved (and synced when signed in), applied, charts recoloured.
function setThemeChoice(t) {
  prefsSave("theme", [t]);
  applyTheme(t);
  if (activeTab === "stats") renderStats();   // recolour the charts' text
}
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  // Light the segment for the mode you're IN (sun = light, moon = dark) — the control shows
  // your current theme rather than making you decode a lone glyph.
  document.querySelectorAll("#themeToggle .th-opt").forEach((b) =>
    b.classList.toggle("on", b.dataset.setTheme === t));
}
applyTheme(currentTheme());
// The whole control is one toggle button: a click anywhere in the pill flips to the
// other theme — the two segments just show which mode you're in, they aren't targets.
{
  const seg = $("#themeToggle");
  if (seg) seg.addEventListener("click", () => {
    setThemeChoice(currentTheme() === "dark" ? "light" : "dark");
  });
}

// Wordmark = home: back to the landing page with nothing filtered/sorted.
$("#brand").addEventListener("click", () => {
  // Every tab, not just Home: the wordmark is the "put it all back" affordance. resetTab
  // covers the special tabs' own state too (TAB_RESET, core.js), so the picker/challenge/
  // shelf state this used to clear by hand is now cleared by the tabs that own it.
  for (const t of TABS) resetTab(t);
  for (const t of Object.keys(TAB_RESET)) resetTab(t);
  $("#search").value = "";
  setFacets(false);
  switchTab("home");
  nav();
});
$("#facetToggle").addEventListener("click", () => setFacets(!$("#facets").classList.contains("open")));
$("#facetBackdrop").addEventListener("click", () => setFacets(false));
$("#gridsort").addEventListener("change", (e) => {
  const st = tabState[activeTab];
  const k = e.target.value;
  const def = DEFAULT_SORT[activeTab];
  if (def && def[0].key === k) {
    st.sort = null;          // picking the tab's default column just restores the default
                             // (e.g. games' releaseDateDesc, which ranks "Early Access" newest)
  } else {
    const c = sortMeta(k);
    st.sort = [{ key: k, dir: c && c.type === "text" ? "asc" : "desc",
                 type: c && c.type, kind: c && c.kind }];
  }
  st.page = 1;
  renderTable(currentFiltered);
  nav();
});
$("#gridsortdir").addEventListener("click", () => {
  const st = tabState[activeTab];
  if (st.sort && st.sort.length) {
    st.sort[0].dir = st.sort[0].dir === "asc" ? "desc" : "asc";
    st.page = 1;
    renderTable(currentFiltered);
    nav();
  }
});
$("#drawerBack").addEventListener("click", drawerBack);
$("#drawerClose").addEventListener("click", () => closeDrawer());
$("#overlay").addEventListener("click", (e) => { if (e.target.id === "overlay") closeDrawer(); });
$("#drawerBody").addEventListener("click", (e) => {
  // "+N more" on the Tags row reveals the collapsed tail in place. Handle it before the
  // facet-link path — the button carries the .chip class but must not filter anything.
  const more = e.target.closest(".tag-more");
  if (more) {
    e.preventDefault(); e.stopPropagation();
    const wrap = more.closest(".tag-chips");
    if (wrap) wrap.classList.remove("collapsed");
    more.remove();
    return;
  }
  // "Not interested" on a recommendation: dismiss it and close the drawer.
  const rn = e.target.closest(".rec-dismiss");
  if (rn) {
    e.preventDefault(); e.stopPropagation();
    recsDismiss(+rn.dataset.recNo);
    closeDrawer();
    return;
  }
  const a = e.target.closest(".facet-link");
  if (!a) return;
  e.preventDefault(); e.stopPropagation();
  applyDrawerFacet(a.dataset.fk, a.dataset.fv);
});
$("#lbClose").addEventListener("click", closeLightbox);
$("#lbPrev").addEventListener("click", (e) => { e.stopPropagation(); lbShow(-1); });
$("#lbNext").addEventListener("click", (e) => { e.stopPropagation(); lbShow(1); });
$("#lightbox").addEventListener("click", (e) => { if (e.target.id === "lightbox") closeLightbox(); });
document.addEventListener("keydown", (e) => {
  if (lightboxOpen()) {                       // lightbox owns the keys while open
    if (e.key === "Escape") closeLightbox();
    else if (e.key === "ArrowLeft") lbShow(-1);
    else if (e.key === "ArrowRight") lbShow(1);
    return;
  }
  if ((e.key === "k" || e.key === "K") && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    setCmdk(!cmdk.open);
    return;
  }
  if (e.key !== "Escape") return;
  if (cmdk.open) setCmdk(false);
  else if (!$("#navdrawer").hidden) setNav(false);
  else if (!$("#sheet").hidden) setSheet(false);
  else if (pickSheetDismiss()) { /* Pick's criteria sheet */ }
  // Esc unwinds the drawer history one step at a time, then closes.
  else if (drawerCanBack() && !$("#overlay").hidden) drawerBack();
  else closeDrawer();
});

// The admin-only "re-read the spreadsheet" button in the header (applyAdminUI shows it).
$("#refresh").addEventListener("click", async () => {
  const btn = $("#refresh");
  btn.classList.add("spinning"); btn.disabled = true;
  try {
    const j = await fetchJSON("api/refresh", { method: "POST" });
    const dres = await fetch("api/data", { cache: "no-store" });
    if (dres.ok) {
      DATA = await dres.json();
      resetDerived();
      buildWishlistSheet();
      const en = DATA.meta && DATA.meta.enrichment;
      ENRICH_ENABLED = !!(en && en.enabled !== false);
      setFreshness(); renderAll(); loadAllEnrichment();
    }
    showToast(j.changed ? "Library updated" : "Already up to date", j.changed ? "i-check" : null);
  } catch (e) {
    showToast(e.status ? "Refresh failed: " + apiErrorMessage(e, String(e.status)) : "Refresh failed");
  }
  finally { btn.classList.remove("spinning"); btn.disabled = false; }
});

// A warm API response can resume load() before later deferred scripts have
// defined resetCollections/resetTaste/etc. DOMContentLoaded follows all of them;
// the head's data and cover fetches still run in parallel with script loading.
document.addEventListener("DOMContentLoaded", () => {
  load().catch((err) => { console.error(err); $("#count").textContent = "Error: " + err.message; });
}, { once: true });
