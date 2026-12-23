"use strict";

/* ---- Subplatform: the platform, split by what makes a copy feel different ----

   One Per Platform doesn't count "NES" once. A Famicom cart is not an NES cart, XBLA is
   not a disc, Steam is not GOG, MAME is not the rest of Arcade. That knowledge used to be
   one hand-written function (platformCompletionId) whose branch order was load-bearing.
   It is a table now: an ordered list of rules, and the first rule a game matches names
   its bucket.

   A rule is
     fb     a criteria tree, the same packed tree the Pick builder edits (criteria.js);
     label  the bucket name, built from parts:
              {t:"text",  v}            literal text
              {t:"field", f, or?}       a Games column's value; `or` stands in when the
                                        cell is blank, and with no `or` a blank cell
                                        leaves the game out of every bucket
              {t:"if", when, v}         text that only appears when one criterion holds
                                        (`when` is a packed criterion, {f, v, n})
     id, name  identity (prefs merge by id) and the words the editor shows.

   The default table below reproduces the old function exactly, row for row; that is
   what tools/tests/subplatform-rules.cjs checks against the whole live library. The
   owner can edit the table (components/collections/subplatform.js), and an edited copy
   rides prefs like the custom challenges do, so it follows them between devices. An
   empty pref means the default table, which is how "reset" is stored.

   Loaded after challenges.js. Nothing here runs at load time beyond declarations;
   platformCompletionId (challenges.js) calls spSubplatform at call time. */

const SP_PREF = "subplatform";

// The console storefronts: what the digital store is called on each platform that has
// one. Branch order put these after the subscriptions and before the accessories.
const SP_STOREFRONT = {
  "Xbox": "Digital", "Xbox 360": "XBLA", "Xbox One": "Digital", "Xbox Series X|S": "Digital",
  "PlayStation 3": "PSN", "PlayStation 4": "PSN", "PlayStation 5": "PSN",
  "PlayStation Vita": "PSN", "Nintendo 3DS": "eShop", "New Nintendo 3DS": "eShop",
  "Nintendo Wii U": "eShop", "Nintendo Switch": "eShop", "Nintendo Switch 2": "eShop",
};
// The storefront platforms whose VR games are a box of their own.
const SP_VR_SPLIT = ["PlayStation 4", "PlayStation 5"];

// The packed-tree format (pickPack, criteria.js) written out by hand, so the table can be
// built without the criteria engine loaded.
const spIs = (f, ...v) => ({ f, v, n: 0 });
const spIsNot = (f, ...v) => ({ f, v, n: 1 });
const spTree = (...k) => JSON.stringify({ o: 0, n: 0, k });
const spText = (v) => ({ t: "text", v });
const spField = (f, or) => (or ? { t: "field", f, or } : { t: "field", f });
const spIf = (when, v) => ({ t: "if", when, v });

/* The default table: every branch of the old platformCompletionId, in its order. A fresh
   copy per call, because the editor edits what it is handed. */
function spDefaultRules() {
  const P = spField("platform");
  const VR = spIf(spIs("vr", "true"), " (VR)");
  const DLC = spIf(spIs("dlc", "true"), " (DLC)");
  const region = spField("releaseRegion", "Unknown");
  const retail = spIs("format", "Physical", "Both");
  const digital = spIs("format", "Digital");
  const store = Object.keys(SP_STOREFRONT);
  const vrStore = store.filter((p) => SP_VR_SPLIT.includes(p));
  const flatStore = store.filter((p) => !SP_VR_SPLIT.includes(p));
  const psp = spIs("platform", "PlayStation Portable");
  const rule = (id, name, fb, label) => ({ id, name, fb, label });

  // One rule per store name, and the VR-split platforms apart from the rest.
  const stores = [];
  for (const name of [...new Set(Object.values(SP_STOREFRONT))]) {
    const ps = store.filter((p) => SP_STOREFRONT[p] === name);
    const vr = ps.filter((p) => SP_VR_SPLIT.includes(p));
    const flat = ps.filter((p) => !SP_VR_SPLIT.includes(p));
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "");
    if (vr.length) stores.push(rule(`store-${slug}-vr`, `${name} downloads, VR apart`,
      spTree(spIs("platform", ...vr), digital), [P, VR, spText(` (${name})`)]));
    if (flat.length) stores.push(rule(`store-${slug}`, `${name} downloads`,
      spTree(spIs("platform", ...flat), digital), [P, spText(` (${name})`)]));
  }

  return [
    // PC storefronts and Playdate sub-platforms.
    rule("storefront", "Storefronts and catalogues", spTree(spIs("__pk_filled", "Digital Platform")),
      [P, spText(" ("), spField("digitalPlatform"), spText(")"), VR, DLC]),
    rule("dlc", "DLC", spTree(spIs("dlc", "true")), [P, spText(" (DLC)")]),
    // LaserDisc, Naomi, Triforce…: the board, as the Notes cell names it.
    rule("arcade-board", "Arcade boards named in Notes",
      spTree(spIs("platform", "Arcade"), spIs("__pk_filled", "Notes")),
      [P, spText(" ("), spField("notes"), spText(")")]),
    rule("arcade-mame", "Arcade on MAME",
      spTree(spIs("platform", "Arcade"), spIs("__pk_filled", "MAME Romset")), [P, spText(" (MAME)")]),
    rule("arcade", "Arcade, everything else", spTree(spIs("platform", "Arcade")), [P, spText(" (Non-MAME)")]),
    rule("famicom", "Famicom", spTree(spIs("platform", "NES"), spIs("releaseRegion", "Japan")),
      [P, spText(" (Famicom)")]),
    rule("bootleg", "Bootlegs", spTree(spIs("platform", "NES", "Game Boy Color"), spIs("__pk_notes", "Bootleg")),
      [P, spText(" (Bootleg)")]),
    // A Japanese cart that needs an accessory (Nintendo Power, Super Scope) is filed under
    // the accessory further down, not under Super Famicom.
    rule("super-famicom", "Super Famicom",
      spTree(spIs("platform", "SNES"), spIs("releaseRegion", "Japan"), spIsNot("__pk_filled", "Required Accessory")),
      [P, spText(" (Super Famicom)")]),
    rule("subscription", "Subscriptions", spTree(spIs("__pk_filled", "Subscription")),
      [P, VR, spText(" ("), spField("subscription"), spText(")")]),
    rule("retail-vr", "Console retail, VR apart", spTree(spIs("platform", ...vrStore), retail),
      [P, VR, spText(" ("), region, spText(" Retail)")]),
    rule("retail", "Console retail", spTree(spIs("platform", ...flatStore), retail),
      [P, spText(" ("), region, spText(" Retail)")]),
    ...stores,
    rule("emulation-vr", "Console emulation, VR apart", spTree(spIs("platform", ...vrStore)),
      [P, VR, spText(" (Emulation)")]),
    rule("emulation", "Console emulation", spTree(spIs("platform", ...flatStore)), [P, spText(" (Emulation)")]),
    rule("accessory", "Required accessories", spTree(spIs("__pk_filled", "Required Accessory")),
      [P, spText(" ("), spField("requiredAccessory"), spText(")")]),
    rule("psp-retail", "PSP retail", spTree(psp, retail), [P, spText(" ("), region, spText(" Retail)")]),
    rule("psp-digital", "PSP downloads", spTree(psp, digital), [P, spText(" (PSN)")]),
    rule("psp", "PSP emulation", spTree(psp), [P, spText(" (Emulation)")]),
    rule("unowned", "Not owned, so emulated", spTree(spIsNot("owned", "true"), spIsNot("platform", "PC", "Browser")),
      [P, spText(" (Emulation)")]),
    rule("platform", "Everything else", spTree(), [P]),
  ];
}

// ---- the stored table ----------------------------------------------------

const SP_PART_TYPES = new Set(["text", "field", "if"]);
// A rule as it is stored, or null if it isn't one. A hand-mangled pref must not take the
// challenges tab down with it: a bad rule is dropped, and a table with nothing left in it
// is the default table.
function spCleanRule(r) {
  if (!r || typeof r !== "object" || typeof r.fb !== "string" || !Array.isArray(r.label)) return null;
  const label = r.label.filter((p) => p && SP_PART_TYPES.has(p.t)).map((p) => {
    if (p.t === "text") return spText(String(p.v ?? ""));
    if (p.t === "field") return spField(String(p.f || ""), p.or ? String(p.or) : "");
    const w = p.when && typeof p.when === "object" ? p.when : {};
    return spIf({ f: String(w.f || ""), v: Array.isArray(w.v) ? w.v.map(String) : [], n: w.n ? 1 : 0 }, String(p.v ?? ""));
  });
  return { id: String(r.id || ""), name: String(r.name || ""), fb: r.fb, label };
}
const spSaved = () => (typeof prefsLocal === "function" ? prefsLocal(SP_PREF) : [])
  .map(spCleanRule).filter(Boolean);
const spIsCustom = () => spSaved().length > 0;
// The table in force: the saved one, else the default.
function spActiveRules() {
  const saved = spSaved();
  return saved.length ? saved : spDefaultRules();
}

// ---- compiling -----------------------------------------------------------

// A Games cell as label text. Blank is null: the caller decides between the fallback and
// leaving the game out.
function spCell(r, f) {
  const v = r[f];
  if (v === undefined || v === null || v === "") return null;
  return typeof v === "boolean" ? (v ? "Yes" : "No") : String(v);
}

// The packed criterion of an "if" part, as a predicate. Compiled through the criteria
// engine like the rule itself, so "VR is Yes" means what it means in the builder.
const spWhen = (w, read) => compilePick(pickDecode(JSON.stringify(w || {})), null, read);

/* How a compiled table reads a row's values for a field: _rowFacetItems, remembered for
   the one row being bucketed. Several rules ask the same row the same thing ("Filled in"
   is asked by four of them), and the answer can't change in the middle of one lookup. It
   is forgotten at the start of the next (reset), so a row patched in place by an edit (a
   Steam game moved to GOG) is answered from what it says now. The facet memo
   (rowFacetItems) would keep the old answer until the enrichment next moved. */
function spReader() {
  let row = null, memo = null;
  const read = (r, col) => {
    if (r !== row) { row = r; memo = new Map(); }
    let v = memo.get(col.key);
    if (v === undefined) memo.set(col.key, (v = _rowFacetItems(r, col)));
    return v;
  };
  read.reset = () => { row = null; memo = null; };
  return read;
}

function spLabelFn(parts, read) {
  const fns = parts.map((p) => {
    if (p.t === "field") {
      const f = p.f, or = p.or || null;
      return (r) => { const v = spCell(r, f); return v === null ? or : v; };
    }
    const s = String(p.v ?? "");
    if (p.t === "if") { const m = spWhen(p.when, read); return (r) => (m(r) ? s : ""); }
    return () => s;
  });
  return (r) => {
    let out = "";
    for (const f of fns) {
      const s = f(r);
      if (s === null) return null;              // a required cell is blank
      out += s;
    }
    return out || null;
  };
}

/* The platforms a rule can possibly match, when its tree says so at the top: an AND (not
   negated) holding "Platform is one of …". Most of the default table is platform-specific,
   so this turns twenty-odd predicate calls per game into the handful that could answer.
   null means any platform. */
function spPlatformGate(tree) {
  if (!tree || !isPickGroup(tree) || tree.op !== "and" || tree.not) return null;
  for (const k of tree.kids) {
    if (!isPickGroup(k) && k.key === "platform" && !k.not && (k.vals || []).length) return new Set(k.vals);
  }
  return null;
}

const SP_NO_PLATFORM = "\u0000";
/* Rules in, a matcher out: first(r) is the first rule the row matches, with its index and
   label function (call it on the same row before asking first() about another). */
function spCompile(rules) {
  const read = spReader();
  const compiled = rules.map((rule, i) => {
    const tree = pickDecode(rule.fb || "");
    return { i, rule, match: compilePick(tree, null, read), label: spLabelFn(rule.label || [], read),
             gate: spPlatformGate(tree) };
  });
  const byPlat = new Map();
  const candidates = (p) => {
    let list = byPlat.get(p);
    if (!list) byPlat.set(p, (list = compiled.filter((c) => !c.gate || c.gate.has(p))));
    return list;
  };
  return {
    rules: compiled,
    first(r) {
      read.reset();
      const p = r.platform;
      for (const c of candidates(p === undefined || p === null || p === "" ? SP_NO_PLATFORM : String(p))) {
        if (c.match(r)) return c;
      }
      return null;
    },
  };
}

let _spActive = null;
function spActive() {
  if (!_spActive || _spActive.data !== DATA) _spActive = { data: DATA, table: spCompile(spActiveRules()) };
  return _spActive.table;
}

// A game's subplatform under the table in force, or null (no platform, no rule matched).
function spSubplatform(r) {
  const c = spActive().first(r);
  return c ? c.label(r) : null;
}

/* The table changed (saved here, or synced in from another device): drop the compiled
   table, the facet memo that holds the Subplatform column's answers, and every challenge
   result computed from them. */
function spRulesChanged() {
  _spActive = null;
  if (typeof rowFacetsInvalidate === "function") rowFacetsInvalidate();
  if (typeof chReset === "function") chReset();
}

// Save a table. One equal to the default is stored as the default (an empty list), so a
// later fix to the default table reaches it.
function spStore(rules) {
  const norm = (list) => JSON.stringify(list.map((r) => spCleanRule(r)));
  const same = norm(rules) === norm(spDefaultRules());
  prefsSave(SP_PREF, same ? [] : rules.map(spCleanRule).filter(Boolean).slice(0, 200));
  spRulesChanged();
}

// ---- the editor ----------------------------------------------------------

/* The table as a draft: one rule selected, and its tree in the shared criteria builder.
   The builder has one context at a time (pkb, criteria.js), so the dialog points it at
   the selected rule's tree and repaints itself after every edit, as the challenge editor
   does with its own tree. Nothing is saved until Save. */
const spEd = { dialog: null, rules: null, sel: 0, dirty: false, stats: null, vals: null };
const spEditorOpen = () => !!spEd.dialog;

const spDraftRule = (r) => ({ id: r.id, name: r.name, tree: pickDecode(r.fb || ""),
                               label: JSON.parse(JSON.stringify(r.label)) });
const spStoredRule = (d) => ({ id: d.id, name: d.name, fb: pickEncode(pickPruned(d.tree)), label: d.label });
const spDraftStored = () => spEd.rules.map(spStoredRule);
const spNewId = () => "rule-" + Math.random().toString(36).slice(2, 9);

const SP_BUILDER = {
  sel: "#spBuilder",
  emptyHint: "every game reaching this rule matches it",
  root: () => spEd.rules[spEd.sel].tree,
  // Counted over the whole library: a subplatform is a fact about every game, played or not.
  pool: () => chRows(),
  changed: () => { spEd.dirty = true; },
  repaint: () => spRepaint(),
  sync: () => {},
};

/* What the draft does to the library: for each rule, how many games it is the first match
   for and a few of the bucket names it hands out; and how many buckets there are in all. */
function spDraftStats() {
  const table = spCompile(spDraftStored());
  const counts = table.rules.map(() => 0);
  const samples = table.rules.map(() => new Map());
  const all = new Set();
  let none = 0;
  for (const r of chRows()) {
    const c = table.first(r);
    const k = c ? c.label(r) : null;
    if (k === null) { none++; continue; }
    counts[c.i]++;
    all.add(k);
    const s = samples[c.i];
    s.set(k, (s.get(k) || 0) + 1);
  }
  return {
    counts, buckets: all.size, none,
    samples: samples.map((m) => [...m.entries()].sort((a, b) => b[1] - a[1]).map(([k]) => k)),
  };
}

function spOpenEditor() {
  if (spEd.dialog) return;
  spEd.rules = spActiveRules().map(spDraftRule);
  spEd.sel = 0;
  spEd.dirty = false;
  spEd.vals = new Map();
  spEd.stats = spDraftStats();
  closePickPop();
  spEd.dialog = spMountEditor(() => {
    // Leaving: the builder goes back to whoever had it, and the tab repaints with
    // whatever table is now in force.
    window.removeEventListener("keydown", spEscape, true);
    spEd.dialog = null; spEd.rules = null; spEd.stats = null; spEd.vals = null;
    closePickPop();
    pkbUse(null);
    if (activeTab === "challenges") renderChallenges();
  }, spConfirmDiscard);
  window.addEventListener("keydown", spEscape, true);
  spRepaint();
}

// Escape, the backdrop, ✕ and Cancel all mean "throw the draft away". An untouched draft
// just goes; an edited one asks first, so a stray click outside the panel can't lose a
// table you spent ten minutes on. Save and leaving the tab close without asking.
async function spConfirmDiscard() {
  if (!spEd.dirty) return true;
  closePickPop();
  return uiConfirm({ title: "Discard your changes?",
    body: "Your edits to the subplatform rules haven't been saved.",
    ok: "Discard", cancel: "Keep editing", danger: true });
}

/* Escape belongs to an open criteria popover before it belongs to the dialog: the dialog
   listens on the document in the capture phase, so this runs ahead of it, on the window. */
function spEscape(e) {
  if (e.key !== "Escape" || !spEd.dialog || !document.querySelector("#spBuilder .pk-pop")) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  dismissPickPop();
}

function spRepaint(recount = true) {
  if (!spEd.dialog) return;
  if (recount) spEd.stats = spDraftStats();
  spEd.sel = Math.max(0, Math.min(spEd.sel, spEd.rules.length - 1));
  pkbUse(SP_BUILDER);
  _pkVals = null;                 // the tree under the popover may be another rule's now
  spPaintEditor(spEd);
  pkbUse(SP_BUILDER);
  wirePickBuilder();
  spWireEditor();
  if (pickPop.path !== null) positionPickPop();
}

function spSelect(i) {
  closePickPop();
  spEd.sel = i;
  spRepaint(false);
  // One column on a phone: the rule's editor is below the list, out of sight.
  if (matchMedia("(max-width: 760px)").matches) {
    spEd.dialog.host.querySelector(".spx-edit")?.scrollIntoView({ block: "start", behavior: "smooth" });
  }
}

function spMoveRule(i, d) {
  const j = i + d;
  if (j < 0 || j >= spEd.rules.length) return;
  const [r] = spEd.rules.splice(i, 1);
  spEd.rules.splice(j, 0, r);
  if (spEd.sel === i) spEd.sel = j;
  else if (spEd.sel === j) spEd.sel = i;
  spEd.dirty = true;
  closePickPop();
  spRepaint();
}

function spWireEditor() {
  const host = spEd.dialog && spEd.dialog.host;
  if (!host) return;
  const rule = spEd.rules[spEd.sel];
  const change = (recount = true) => { spEd.dirty = true; spRepaint(recount); };

  for (const el of host.querySelectorAll("[data-sp]")) {
    const act = el.dataset.sp, i = Number(el.dataset.i);
    if (act === "sel") el.onclick = () => spSelect(i);
    else if (act === "up") el.onclick = () => spMoveRule(i, -1);
    else if (act === "down") el.onclick = () => spMoveRule(i, 1);
    else if (act === "del") el.onclick = () => {
      if (spEd.rules.length <= 1) return;
      closePickPop();
      spEd.rules.splice(i, 1);
      if (spEd.sel >= i && spEd.sel > 0) spEd.sel--;
      change();
    };
    else if (act === "add") el.onclick = () => {
      closePickPop();
      // A new rule goes right after the selected one, and starts as the bare platform:
      // matching nothing yet would be a rule that does nothing, so it matches everything
      // that reaches it and the criteria narrow it from there.
      spEd.rules.splice(spEd.sel + 1, 0,
        { id: spNewId(), name: "New rule", tree: pickGroup(), label: [spField("platform")] });
      spEd.sel++;
      change();
    };
    else if (act === "reset") el.onclick = () => {
      closePickPop();
      spEd.rules = spDefaultRules().map(spDraftRule);
      spEd.sel = 0;
      change();
    };
    else if (act === "cancel") el.onclick = () => spEd.dialog.dismiss();
    else if (act === "save") el.onclick = () => {
      spStore(spDraftStored());
      showToast(spIsCustom() ? "Subplatform rules saved" : "Subplatform rules back to the defaults");
      spEd.dialog.close();
    };
    else if (act === "padd") el.onclick = () => {
      const t = el.dataset.t;
      rule.label.push(t === "text" ? spText("")
        : t === "field" ? spField("platform")
        : spIf(spIs("vr", "true"), ""));
      change();
    };
    else if (act === "pup" || act === "pdown") el.onclick = () => {
      const j = i + (act === "pup" ? -1 : 1);
      if (j < 0 || j >= rule.label.length) return;
      [rule.label[i], rule.label[j]] = [rule.label[j], rule.label[i]];
      change();
    };
    else if (act === "pdel") el.onclick = () => { rule.label.splice(i, 1); change(); };
  }

  // Typing edits the draft without repainting, which would take the caret away; the
  // counts and samples catch up when the field is left.
  const name = host.querySelector("#spName");
  if (name) {
    name.oninput = () => { rule.name = name.value; spEd.dirty = true; };
    name.onchange = () => change(false);
  }
  for (const el of host.querySelectorAll("[data-spp]")) {
    const part = rule.label[Number(el.dataset.spp)], k = el.dataset.k;
    if (!part) continue;
    if (k === "v" || k === "or") {
      el.oninput = () => { part[k] = el.value; spEd.dirty = true; };
      el.onchange = () => change();
    } else if (k === "f") {
      el.onchange = () => { part.f = el.value; change(); };
    } else if (k === "wf") {
      // Another field: the old value means nothing to it, so take its first.
      el.onchange = () => {
        const vals = spFieldValuesCached(spEd, el.value);
        part.when = { f: el.value, v: vals.length ? [vals[0].key] : [], n: part.when.n };
        change();
      };
    } else if (k === "wn") {
      el.onchange = () => { part.when.n = el.value === "not" ? 1 : 0; change(); };
    } else if (k === "wv") {
      el.onchange = () => { part.when.v = [el.value]; change(); };
    }
  }
}

// The values a criteria field takes across the library, for an "if" part's value select.
const SP_VALUES_CAP = 300;
function spFieldValues(key) {
  const col = pickFieldByKey(key);
  if (!col) return [];
  const seen = new Map();
  for (const r of chRows()) {
    for (const it of _rowFacetItems(r, col)) {
      if (!seen.has(it.key)) seen.set(it.key, facetLabel(col, it.raw));
    }
  }
  return [...seen.entries()].map(([k, label]) => ({ key: k, label }))
    .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true, sensitivity: "base" }))
    .slice(0, SP_VALUES_CAP);
}
// Per dialog session: the library doesn't change while the dialog is open.
function spFieldValuesCached(ed, key) {
  const m = ed.vals || (ed.vals = new Map());
  if (!m.has(key)) m.set(key, spFieldValues(key));
  return m.get(key);
}
