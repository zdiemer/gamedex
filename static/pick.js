"use strict";

/* ---- "Pick my next game" ------------------------------------------------
   This was ~45 hand-written selectors, one per idea, which works right up until
   you want an idea nobody hand-wrote — "co-op, on the Switch, under 10 hours,
   not a shooter". So the selectors are a starting point now rather than the whole
   vocabulary: each one EXPANDS into criteria you can see and edit (see PRESETS),
   and the + button builds the ones nobody thought of.

   A criterion is a facet field plus the values you ticked, which is the same
   shape the sidebar filters have always had — so the builder inherits the grid's
   entire vocabulary for free: sheet columns, IGDB (themes, keywords, perspective),
   and the constructed facets (predicted rating, playtime, sales). See pickFields().

   The criteria engine (fields, the tree, compilePick and the builder) lives in
   criteria.js, which challenges.js drives too. This file is the Pick tab. */
const pickState = { filter: null, preset: "backlog", picked: null };

// The dice-roll reveal between "Pick for me" and the card. On by default; the
// checkbox in the controls row writes "0" to turn it off, per browser — like the
// theme, it is about this screen rather than about you. Reduced-motion always wins.
const PICK_ANIM_KEY = "gamedex.pickAnim";
const pickAnimOn = () => localStorage.getItem(PICK_ANIM_KEY) !== "0";
const pickReduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/* On a phone the builder, the preset/time selects and the saved pickers all live in a
   bottom sheet ("Build the pool"), opened from the Criteria pill in the pool bar — so the
   picked game owns the screen and every control has one named home. On desktop the sheet
   wrapper dissolves (display: contents) and everything sits inline exactly as it always
   has. This remembers whether the sheet is up, so the re-render every edit causes paints
   it back open instead of dropping it mid-build. */
let pickSheetOpen = false;
let _sheetReturnFocus = null;

// Same breakpoint the stylesheet uses: below it the sheet is a real modal, above it the
// wrapper is display:contents and must not claim to be one — so the dialog role comes and
// goes with the width (renderPicker re-asserts it after every repaint) rather than living
// in the markup, where desktop screen readers would announce a dialog that has no box.
const pickSheetMedia = matchMedia("(max-width: 760px)");
function pickSheetA11y() {
  const sh = $("#pickSheet");
  if (!sh) return;
  if (pickSheetMedia.matches) {
    sh.setAttribute("role", "dialog");
    sh.setAttribute("aria-modal", "true");
    sh.setAttribute("aria-label", "Build the pool");
  } else {
    sh.removeAttribute("role");
    sh.removeAttribute("aria-modal");
    sh.removeAttribute("aria-label");
  }
}
pickSheetMedia.addEventListener("change", pickSheetA11y);

function pickSheetSet(open) {
  const was = pickSheetOpen;
  pickSheetOpen = open;
  const sh = $("#pickSheet");
  if (!sh) return;
  // A class flip, not a re-render: the slide animation should play on the tap that asked
  // for it, and never on the wholesale repaints that edits inside the sheet cause.
  sh.classList.toggle("open", open);
  const bk = $("#pickShBack");
  if (bk) bk.hidden = !open;
  const btn = $("#pickCrit");
  if (btn) btn.setAttribute("aria-expanded", String(open));
  // Closing walks away from any half-built criterion, exactly like clicking elsewhere.
  if (!open && pickPop.path !== null) dismissPickPop();
  // The page behind the sheet holds still (drawer.js owns the lock, and knows a desktop
  // "sheet" has no box to lock for).
  syncScrollLock();
  // Modal focus discipline, phones only: in on open, back to the Criteria pill (or
  // whoever opened it) on close.
  if (!pickSheetMedia.matches || open === was) return;
  if (open) {
    _sheetReturnFocus = document.activeElement;
    // Two frames out, not now: the sheet's visibility transition is still at its hidden
    // starting value on this tick, and focus() refuses an unrendered element.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (pickSheetOpen) ($("#pickSheet .pick-shclose") || $("#pickSheet"))?.focus();
    }));
  } else {
    const rf = _sheetReturnFocus;
    _sheetReturnFocus = null;
    if (rf && rf.isConnected) rf.focus({ preventScroll: true });
  }
}
// chrome.js's Escape chain asks this before the drawer: true means "I closed something".
// One layer per press: an open criterion popover first, then the sheet itself.
function pickSheetDismiss() {
  if (activeTab !== "pick" || !pickSheetOpen || !$("#pickSheet")) return false;
  if (pickPop.path !== null) dismissPickPop();
  else pickSheetSet(false);
  return true;
}
// Tab stays inside the open sheet: it's a modal on a phone, and the page behind it is
// scroll-locked but still in the tab order. Escape needs nothing here — the popover's
// keydown handles its own, and chrome.js's chain ends at pickSheetDismiss above.
document.addEventListener("keydown", (e) => {
  if (e.key !== "Tab" || !pickSheetOpen || !pickSheetMedia.matches) return;
  const sh = $("#pickSheet");
  if (!sh) return;
  const f = [...sh.querySelectorAll("button, a[href], input, select, [tabindex]:not([tabindex='-1'])")]
    .filter((el) => !el.hidden && !el.disabled && el.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if (!sh.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
  else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
});
// How many criterion chips the tree holds, for the Criteria pill's badge — a group is its
// kids, a criterion is one, so it reads the same at any nesting depth the builder does.
function pickCritCount(node) {
  if (!node) return 0;
  return node.kids ? node.kids.reduce((n, k) => n + pickCritCount(k), 0) : (node.key ? 1 : 0);
}

/* What Pick is allowed to offer you: the backlog. Pick answers "what do I play tonight",
 * so it draws only from games on your sheet — a game you don't own can't be tonight's answer.
 *
 * Not the unplayable, and not the unknowns. "Playable" is tri-state on the sheet — Yes, No,
 * Unknown — and a picker that lands on a game you can't start (no console for it any more,
 * region-locked, disc rot) has answered the wrong question. Unknown goes too: it doesn't
 * mean "probably fine", it means nobody has checked, and being sent to go and check is not
 * a pick. It's the rule challenges.js already plays by, and the one health.js has been
 * telling people the picker follows. */
const pickEligible = () =>
  ((DATA.sheets.games || {}).rows || []).filter((r) => !r.completed && r.title && r.playable === "Yes");

/* What every game in that pool agrees on: not completed, and Playable is Yes. A criterion
   that reads only these fields therefore says the same thing about every game Pick could
   roll, so it can be settled without looking at a single row: true means Pick's pool
   already guarantees it, false means no game Pick offers can meet it. null means the
   criterion reads something else and has to stay in the tree.

   "Pick me one" (challenges.js) uses this to hand over a challenge's candidate pool
   without restating what Pick already implies. */
const PICK_POOL_FIXED = { completed: false, playable: "Yes" };
function pickPoolSettles(node) {
  const keys = [];
  const walk = (n) => (isPickGroup(n) ? n.kids.forEach(walk) : keys.push(n.key));
  walk(node);
  if (!keys.every((k) => k in PICK_POOL_FIXED)) return null;
  // A fresh object, so the facet memo has nothing to remember it by.
  return compilePick(node)({ ...PICK_POOL_FIXED });
}

// The Pick tab's builder context. What a context is: "builder context" in criteria.js.
const PICK_TAB_BUILDER = {
  sel: "#pickBuilder",
  emptyHint: "every game in the backlog is in play",
  root: () => pickState.filter,
  // What the value counts in the popover are counted over.
  pool: () => pickEligible(),
  changed: () => pickEdited(),
  repaint: () => renderPicker(),
  sync: (replace) => (replace ? syncURL(false) : nav()),
};
pkbUse(PICK_TAB_BUILDER);     // the default context, as soon as there is one

function pickPool(except) {
  // Seed here rather than trusting renderPicker to have run: compilePick(null) would
  // fall through to the criterion branch and deref `null.key`.
  if (!pickState.filter) pickState.filter = pickGroup();
  return pickEligible().filter(compilePick(pickState.filter, except));
}

/* ---- the time budget, as seen by the select -----------------------------
   "I have an hour" is the question people arrive with, so it keeps its own control —
   but the control is a shortcut into the tree, not a second place where state lives.
   It reads the criteria back out and writes them in, and everything downstream only
   ever reads the tree.

   Only un-negated criteria sitting at the top level count. A budget nested inside an OR,
   or turned into "is not", is past what one select can honestly say — so it says "Any
   length" and leaves the chips to speak for themselves. */
const budgetKids = () =>
  pickState.filter.kids.filter((k) => !isPickGroup(k) && k.key === "__pk_budget" && !k.not);
// Two rungs ticked ("30 minutes" or "1 hour") mean the looser one — that IS what the
// union comes to — so the loosest is what the select shows.
function pickBudgetMinutes() {
  const ms = budgetKids().flatMap((k) => k.vals || [])
    .map((v) => (TIME_BUDGETS.find((b) => b.label === v) || {}).m).filter(Boolean);
  return ms.length ? Math.max(...ms) : 0;
}
function pickSetBudget(m) {
  // Rewritten in place, not appended: the select is one control saying one thing, so
  // choosing "2 hours" after "30 minutes" has to MOVE the chip rather than stack a
  // second one next to it and quietly intersect the two.
  const drop = new Set(budgetKids());
  const b = TIME_BUDGETS.find((x) => x.m === m);
  if (!drop.size && !b) return;      // "Any length" over no budget: nothing said, nothing edited
  pickState.filter.kids = pickState.filter.kids.filter((k) => !drop.has(k));
  if (b) pickState.filter.kids.push(pickCond("__pk_budget", [b.label]));
  pickEdited();
}
// Links from when the budget was its own control carry it as its own parameter
// (?mins=45). It's a criterion now, so translate rather than drop it on the floor: the
// link still means what it meant, and what it meant is now something you can see.
function pickAdoptMinutes(m) {
  if (m && TIME_BUDGETS.some((b) => b.m === m) && pickBudgetMinutes() !== m) pickSetBudget(m);
}
/* Which game the picker is showing right now.
   enrich.js re-renders this tab when an enrichment batch lands, and it needs to know
   whether the batch touched anything on screen — every batch used to repaint the tab,
   including the whole-library background poll, which meant the cards redrew every 2.5
   seconds for as long as the library was still resolving and a roll in progress got
   wiped out from under itself. */
/* What the result area was last built for. The cards carry a pop-in animation, and an
   enrichment repaint rebuilds the same games' DOM — which replayed that pop every time a
   source landed, so the picker looked like it was redrawing itself on a loop. The class
   that carries the animation is now only put on when these are actually different games
   from the ones that were on screen a moment ago. */
let _pickDrawnFor = "";
const pickResultKey = () => ((pickState.picked || {})._k || "-");

/* An enrichment batch landed. `mine` is true when the batch carried the game the picker
   is showing, false for the whole-library backfill poll.

   The rule that matters: do NOT rebuild unless something on screen is waiting. A rebuild
   replaces the .card nodes, and preview.js's autoplay tour holds the card it is playing —
   rebuild them mid-tour and the tour stops partway through. The pick card composes
   launchHtml, which reads this game's `stores` — a field the whole-library map drops on
   purpose — so only the game's own batch can supply it, and only a re-render puts the
   button on the card. */
function pickEnrichLanded(mine) {
  if (mine) renderPicker();
}

const pickShowsKey = (k) => !!(pickState.picked && pickState.picked._k === k);

function pickGame(roll) {
  const pool = pickPool();
  pickState.picked = pool.length ? pool[Math.floor(Math.random() * pool.length)] : null;
  // The roll is a reveal, not a re-render: play it into the result slot and let it
  // call renderPicker() when the die lands. Anything that makes it not worth the wait —
  // an empty pool, the toggle off, a reduced-motion preference — falls straight through
  // to the instant card, which is also what every non-user caller of pickGame() gets.
  if (roll && pickState.picked && pickAnimOn() && !pickReduced()) playPickRoll(pickState.picked, pool);
  else renderPicker();
}

/* ---- the dice-roll reveal -----------------------------------------------
   A tumbling die over a slot-reel of covers that decelerates onto the winner, then
   hands off to renderPicker() so the real card pops in exactly as it does without the
   animation. It draws into #pickResult and touches nothing else, so the controls above
   it stay live; a roll token guards against a second click (or a preset change) landing
   an old roll on top of a new state. Covers are the real cover_small art — usually
   already cached from the grid — with a placeholder tile where a game has none. */
const PICK_PIPS = { 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8] };
// The rotation that brings each face to the camera, so the die lands showing a real value.
const PICK_FACE_ROT = { 1: [0, 0], 2: [0, -90], 3: [0, 180], 4: [0, 90], 5: [-90, 0], 6: [90, 0] };
let _pickRollN = 0;

/* ---- presets ------------------------------------------------------------
   The old selectors, rewritten as trees. They're a starting point you can see and
   argue with now: pick "Short & sweet" and the two criteria it means appear as
   chips, so you can widen the playtime or drop the score without starting over.

   Gone from the list, because the builder says them better: the whole "By…" group
   (platform/genre/franchise/developer/publisher are fields — add one), the whole
   Playtime group (the "I have" budget, or the Playtime field), and the Play style
   entries that only ever restated IGDB's Game Mode facet. */
const pkc = (key, ...vals) => pickCond(key, vals);   // a preset criterion, terser
const PRESETS = [
  { id: "backlog", label: "Anything in my backlog", group: "General", build: () => [] },
  // Owned is its own criterion now, so the FIELD is ownership-agnostic — but the
  // preset has always meant "sitting on my shelf, still shrink-wrapped", and a
  // wishlist entry is not that. It says so in chips rather than in a hidden clause.
  { id: "neverstarted", label: "Never started", group: "General", build: () => [pkc("owned", "true"), pkc("__pk_backlog", "Never started")] },
  { id: "unfinished", label: "Started but unfinished", group: "General", build: () => [pkc("__pk_backlog", "Started but unfinished")] },
  { id: "recentadd", label: "Recently added", group: "General", build: () => [pkc("__pk_added", "Last 3 months")] },
  // "How long has this been sitting there" is answered by whichever date exists:
  // the old selector ranked on `datePurchased || dateAdded`, and rows only carry
  // the fields they have — so an OR, or a game bought in 2019 and never given a
  // Date Added drops out of the one preset built to find it.
  { id: "aging", label: "Longest in my backlog", group: "General",
    build: () => [pickGroup("or", [pkc("__pk_added", "Over 3 years ago"), pkc("__pk_bought", "Over 3 years ago")])] },

  { id: "playing", label: "Currently playing", group: "Status", build: () => [pkc("playingStatus", "Playing")] },
  { id: "upnext", label: "Up next", group: "Status", build: () => [pkc("playingStatus", "Up Next")] },
  { id: "onhold", label: "On hold", group: "Status", build: () => [pkc("playingStatus", "On Hold")] },
  { id: "priority", label: "High priority", group: "Status", build: () => [pkc("priority", "Must Play", "Will Play")] },
  { id: "maxpriority", label: "Top priority", group: "Status", build: () => [pkc("priority", "Must Play")] },

  { id: "acclaimed", label: "Critically acclaimed (80+)", group: "Rating", build: () => [pkc("__metacritic", "80–89", "90–100")] },
  { id: "masterpiece", label: "Masterpieces (90+)", group: "Rating", build: () => [pkc("__metacritic", "90–100")] },
  { id: "beloved", label: "Beloved by players (80+)", group: "Rating", build: () => [pkc("__userrating", "80–89", "90–100")] },
  { id: "foryou", label: "Predicted for you (80+)", group: "Rating", build: () => [pkc("__predicted", "80–89", "90–100")] },
  { id: "shortsweet", label: "Short & sweet (< 5h, 80+)", group: "Rating",
    build: () => [pkc("__playtime", "< 2h", "2–5h"), pkc("__metacritic", "80–89", "90–100")] },
  { id: "retrogem", label: "Retro gems (pre-2000, 80+)", group: "Rating",
    build: () => [pkc("__pk_era", "Retro (pre-2000)"), pkc("__metacritic", "80–89", "90–100")] },

  { id: "owned", label: "Owned & unplayed", group: "Ownership & price", build: () => [pkc("owned", "true")] },
  { id: "physical", label: "Physical copies", group: "Ownership & price", build: () => [pkc("owned", "true"), pkc("format", "Physical")] },
  { id: "digital", label: "Digital copies", group: "Ownership & price", build: () => [pkc("owned", "true"), pkc("format", "Digital")] },
  { id: "wishlist", label: "Wishlisted", group: "Ownership & price", build: () => [pkc("wishlisted", "true")] },
  { id: "free", label: "Free games", group: "Ownership & price", build: () => [pkc("owned", "true"), pkc("__pk_price", "Free")] },

  { id: "retro", label: "Retro (before 2000)", group: "Era", build: () => [pkc("__pk_era", "Retro (pre-2000)")] },
  { id: "recent", label: "Recent (last 3 years)", group: "Era", build: () => [pkc("__pk_era", "Last 3 years")] },
  { id: "thisyear", label: "This year's releases", group: "Era", build: () => [pkc("__pk_era", "This year")] },

  { id: "franchise", label: "Continue a franchise I've played", group: "Progress", build: () => [pkc("__pk_franchise", "Continues one I've played")] },

  { id: "birthday", label: "Released on my birthday", group: "For the hell of it", build: () => [pkc("__pk_bday", "Released on my birthday")] },
  { id: "palindrome", label: "Palindrome titles", group: "For the hell of it", build: () => [pkc("__pk_title", "Palindrome")] },
  { id: "longtitle", label: "Absurdly long titles", group: "For the hell of it", build: () => [pkc("__pk_title", "Absurdly long")] },
  { id: "shorttitle", label: "One-word titles", group: "For the hell of it", build: () => [pkc("__pk_title", "One word")] },
  { id: "obscure", label: "Nobody has heard of these", group: "For the hell of it", build: () => [pkc("__pk_obscure", "Nobody has heard of it")] },
  { id: "couch", label: "Co-op on one couch", group: "For the hell of it", build: () => [pkc("__pk_coop", "Local / couch")] },
];
const presetById = (id) => PRESETS.find((p) => p.id === id);

/* A preset names its values by the spelling the sheet is SUPPOSED to use, and some
   columns arrive exactly as they were typed into Excel — Format is not in parse.py's
   _VALUE_LABELS, so "Physical", "physical" and "PHYSICAL" all reach us as-is. The
   old selector lowercased before comparing; a preset naming a literal can't, so it
   would quietly match nothing over a capital letter. Snap each named value onto the
   real facet key instead, which also self-heals if a value gets re-spelled later. */
function snapPresetVals(node) {
  if (isPickGroup(node)) { node.kids.forEach(snapPresetVals); return; }
  const field = pickFieldByKey(node.key);
  if (!field || !node.vals.length) return;
  const real = new Set();
  for (const r of pickEligible()) for (const it of rowFacetItems(r, field)) real.add(it.key);
  if (node.vals.every((v) => real.has(v))) return;           // the usual case
  const byLower = new Map([...real].map((k) => [k.toLowerCase(), k]));
  node.vals = node.vals.map((v) => real.has(v) ? v : (byLower.get(String(v).toLowerCase()) || v));
}
/* ---- reset, and saved pickers -------------------------------------------
   "Reset" has to mean one specific thing, and the thing is this tab's front door: the
   default preset, no time budget, no roll. */
const PICK_DEFAULT_PRESET = "backlog";
const pickDefaultTree = () =>
  pickGroup("and", presetById(PICK_DEFAULT_PRESET).build());
// Compared as trees, not by preset name: build a criterion up and take it apart again and
// you're back at the default, whatever the dropdown has since decided to call it. The name
// is in the test too, so Reset is offered when only the LABEL is off ("Custom filter" over
// a tree that is the default) — resetting puts that right.
const pickIsDefault = () =>
  pickState.preset === PICK_DEFAULT_PRESET &&
  pickEncode(pickPruned(pickState.filter)) === pickEncode(pickDefaultTree());

/* A saved picker is a name and a tree — the same packed tree the ?fb= link carries, so
   there's no second serialization to keep in step. Stored through prefsSave: the server
   when you're signed in, this browser's localStorage when you're not, which is the deal
   saved views and custom challenges already run on.

   PREFS_KEYS is a const in extras.js, which loads AFTER this file — read it at runtime
   (inside these functions) and never at parse time. See the note at extras.js's PREFS_KEYS. */
const savedPickers = () => prefsLocal("pickers");
const storePickers = (l) => prefsSave("pickers", l.slice(0, 24));

function applyPicker(p) {
  closePickPop();
  pickState.filter = pickDecode(p.fb);
  // A saved picker is a tree, so it lands as one: the dropdown reads "Custom filter"
  // rather than naming a preset this may no longer have anything to do with.
  pickState.preset = "";
  pickState.picked = null;
  renderPicker();
  nav();
}

function applyPreset(id) {
  const p = presetById(id) || PRESETS[0];
  pickState.preset = p.id;
  pickState.filter = pickGroup("and", p.build());
  pickState.filter.kids.forEach(snapPresetVals);
  pickState.picked = null;
}

// Any edit means the tree is no longer what the preset said it was. Saying so
// keeps the dropdown honest rather than leaving it pointing at a shape you've
// since taken apart.
function pickEdited() {
  pickState.preset = "";
  pickState.picked = null;
}

function wirePickAnim() {
  const anim = $("#pickAnim");
  if (!anim) return;
  anim.onchange = (e) => {
    if (e.target.checked) localStorage.removeItem(PICK_ANIM_KEY);
    else localStorage.setItem(PICK_ANIM_KEY, "0");
  };
}

/* The saved-picker chips: apply on click, forget on ✕, name the current tree on save.
   Modelled on the saved-views bar down to the class names (extras.js), because it's the
   same idea — a name for a filter you'd otherwise rebuild by hand — and two bars that do
   the same thing should look like they do. Views skip this tab by design (SPECIAL_TABS),
   so there's no second bar here to collide with. */
function wirePickSaved() {
  document.querySelectorAll("#picker .pick-saved [data-pi]").forEach((el) => {
    el.onclick = (e) => {
      if (e.target.dataset.px !== undefined) return;      // the ✕ has its own job
      const p = savedPickers()[+el.dataset.pi];
      if (p) applyPicker(p);
    };
  });
  document.querySelectorAll("#picker .pick-saved [data-px]").forEach((el) => {
    el.onclick = (e) => {
      e.stopPropagation();
      const list = savedPickers();
      list.splice(+el.dataset.px, 1);
      storePickers(list);
      renderPicker();
    };
  });
  const save = $("#pickSave");
  /* Saving from here saves a PICKER. Grouping is a challenge idea and lives only in the
     challenge editor, which runs this same builder for its criteria. */
  if (save) save.onclick = async () => {
    const name = await uiPrompt({ title: "Name this picker", value: describePicker().slice(0, 40) || "My picker", placeholder: "My picker" });
    if (!name) return;
    const list = savedPickers();
    list.unshift({ name: name.slice(0, 40), fb: pickEncode(pickPruned(pickState.filter)), desc: describePicker() });
    storePickers(list);
    renderPicker();
  };
}

// Landing state (core.js). applyPreset rebuilds filter+preset together and clears the
// rolled game — hand-assigning either one leaves the two disagreeing about what's shown.
TAB_RESET.pick = () => {
  closePickPop();
  pickSheetOpen = false;
  // The flag alone isn't enough: the sheet holds the page scroll-locked while its .open
  // class stands, and nothing repaints #picker between leaving the tab and the next
  // visit. Drop the class and tell the lock, or the page stays pinned under a sheet
  // that is no longer showing.
  $("#pickSheet")?.classList.remove("open");
  syncScrollLock();
  applyPreset(PICK_DEFAULT_PRESET);
};
