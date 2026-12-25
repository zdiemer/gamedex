"use strict";

/* Writes from the web (see src/edits.py).

   Three surfaces, all admin-only, all optimistic-but-honest:

     * the quick-log strip in the drawer — status, rating, hours, owned, finished;
     * the drawer's edit mode — every field of the copy in one form, saved as a
       batch, and the Finished Games log (a playthrough is a staged row there);
     * "Add a game", which searches IGDB so the metadata arrives with the pick and
       you only type the columns that are yours (owned, format, what you paid);
     * "Pending edits", the reconciliation list: what hasn't been keyed into the
       spreadsheet yet, what the sheet code for it is, and which edits the sheet
       has since contradicted.

   The spreadsheet is still the source of truth. Every write here lands in a side
   table and is overlaid onto the served rows, so a value you see with the "yours"
   dot is one the workbook doesn't know yet. The server retires an overlay the
   moment the sheet agrees with it — nothing here has to remember to clean up.

   Writes are applied to the in-memory row as well as posted, so the table, the
   facets and the drawer agree immediately; the response carries the coerced value
   (the server owns the sheet's types), and that is what gets stored, not what was
   typed. */

let EDIT_COUNTS = { fields: 0, conflicts: 0, orphans: 0, added: 0 };

// The verbs, in the order you'd reach for them. `col` is a Games-sheet column
// from edits.py's allowlist; anything not on that list is refused server-side.
const STATUS_VALUES = ["Playing", "On Hold", "Up Next"];
const PRIORITY_VALUES = ["Must Play", "Will Play", "Want to Play", "Might Play", "Will Not Play"];

const todayISO = () => new Date().toLocaleDateString("en-CA");   // YYYY-MM-DD, local

/* escapeHtml takes a string and calls .replace on it, so a number throws — and a
   throw inside a template literal that is building innerHTML leaves whatever was
   on screen (a skeleton) there forever, which reads as a hang rather than an
   error. Half the values on this screen come off the API as numbers: a release
   year, a price, a rating. So everything interpolated here goes through esc(). */
const esc = (v) => (v === null || v === undefined ? "" : escapeHtml(String(v)));

function editsSyncCounts() {
  const m = (DATA && DATA.meta && DATA.meta.edits) || null;
  if (m) EDIT_COUNTS = m;
  editsPaintBadge();
}

function editsPaintBadge() {
  const btn = document.querySelector("#navPending");
  if (!btn) return;
  const n = (EDIT_COUNTS.fields || 0) + (EDIT_COUNTS.added || 0);
  const bad = EDIT_COUNTS.conflicts || 0;
  const tag = btn.querySelector(".nav-badge");
  if (tag) {
    tag.textContent = bad ? `${n} · ${bad}!` : (n || "");
    tag.hidden = !n && !bad;
    tag.classList.toggle("warn", !!bad);
  }
}

/* ---- posting ------------------------------------------------------------- */
async function editPost(row, column, value, sheet, opts) {
  sheet = sheet || "games";
  // A playthrough is addressed by its own key (edits.playthrough_key), so an edit to
  // one run of a game doesn't land on every run that shares the copy's match key.
  const key = (opts && opts.key) || row._k;
  if (!key) { showToast("That row has no match key yet"); return null; }
  let body;
  try {
    body = await fetchJSON("api/edits", { json: { key, column, value, sheet } });
  } catch (e) {
    showToast(e.status ? apiErrorMessage(e, "The sheet’s schema refused that value")
                       : "Offline — the edit wasn’t saved");
    return null;
  }
  // The server coerced it (0.85 from "85", a label from a code), so take ITS value
  // rather than the typed one — otherwise the row on screen and the row in the
  // overlay would disagree about what was written.
  editApplyLocal(row, column, body.value, body.derived, opts && opts.quiet);
  if (body.counts) { EDIT_COUNTS = body.counts; editsPaintBadge(); }
  if (body.rows > 1) showToast(`Saved — ${body.rows} rows share that match key`, "i-edit");
  return body;
}

// The row a staged edit points at: its match key, or for one playthrough the
// "<match key>@<finish date>" key edits.py also indexes it under.
function rowForEditKey(sheet, key) {
  const rows = ((DATA.sheets[sheet] || {}).rows) || [];
  return rows.find((r) => r._k === key)
    || (sheet === "completed" && rows.find((r) => r._k && `${r._k}@${r.date || ""}` === key))
    || null;
}

// Patch the in-memory row the same way the server patched the dataset, including
// the `_edited` marker the UI dots read. The row object here IS the one in
// DATA.sheets, so every view sees it.
function editApplyLocal(row, column, value, derived, quiet) {
  if (value === null || value === undefined) delete row[column];
  else row[column] = value;
  editApplyDerived(row, derived);
  rowFacetForget(row);       // its facet values (and so the criteria it meets) just moved
  const edited = row._edited || (row._edited = []);
  if (!edited.includes(column)) edited.push(column);
  if (!quiet) renderAll();      // a batch (the drawer's edit mode) repaints once at the end
}

async function editDrop(sheet, key, column) {
  const q = `sheet=${encodeURIComponent(sheet)}&key=${encodeURIComponent(key)}`
    + `&column=${encodeURIComponent(column)}`;
  const res = await fetch(`api/edits?${q}`, { method: "DELETE" });
  const body = await res.json().catch(() => ({}));
  if (body.counts) { EDIT_COUNTS = body.counts; editsPaintBadge(); }
  // Put the sheet's own value back on the row in memory too.
  const rows = ((DATA.sheets[sheet] || {}).rows) || [];
  for (const r of rows) {
    if (r._k !== key || r._rowId) continue;
    if (body.state === "pending") editUnapplyLocal(r, column, body.base, body.derived);
  }
  renderAll();
  return body;
}

// Fields the server derives from the cell just written — a Notes edit's storefront,
// subscription, accessory and the rest (src/notes.py). The browser takes the
// server's answer rather than keeping its own copy of those rules; null clears one.
function editApplyDerived(row, derived) {
  if (!derived) return;
  for (const [k, v] of Object.entries(derived)) {
    if (v === null || v === undefined) delete row[k];
    else row[k] = v;
  }
}

function editUnapplyLocal(row, column, base, derived) {
  if (base === null || base === undefined) delete row[column];
  else row[column] = base;
  editApplyDerived(row, derived);
  rowFacetForget(row);
  if (row._edited) row._edited = row._edited.filter((c) => c !== column);
}

function wireEditsQuick(body, row) {
  if (!body) return;
  const refresh = () => {
    // Repaint the strip so the pressed state, the dots and the dates all follow the
    // write. Cheap: it's one <details> of markup, not the drawer.
    const host = body.querySelector("details.ql");
    if (!host) return;
    const open = host.open;
    host.outerHTML = editsQuickHtml(row);
    const again = body.querySelector("details.ql");
    if (again) { again.open = open; wireEditsQuick(body, row); }
  };
  body.querySelectorAll("[data-ql-set]").forEach((b) => {
    b.onclick = async () => {
      const col = b.dataset.qlSet;
      const val = b.dataset.qlVal;
      // Pressing the value a row already has clears it — one button, both ways.
      const next = (val && row[col] === val) ? null : (val || null);
      b.disabled = true;
      if (await editPost(row, col, next)) refresh(); else b.disabled = false;
    };
  });
  body.querySelectorAll("[data-ql-toggle]").forEach((b) => {
    b.onclick = async () => {
      const col = b.dataset.qlToggle;
      b.disabled = true;
      if (await editPost(row, col, !row[col])) refresh(); else b.disabled = false;
    };
  });
  body.querySelectorAll("[data-ql-today]").forEach((b) => {
    b.onclick = async () => {
      const col = b.dataset.qlToday;
      b.disabled = true;
      if (await editPost(row, col, todayISO())) refresh(); else b.disabled = false;
    };
  });
  body.querySelectorAll("[data-ql-num]").forEach((inp) => {
    const save = async () => {
      const col = inp.dataset.qlNum;
      const scale = +(inp.dataset.qlScale || 1);
      const raw = inp.value.trim();
      const val = raw === "" ? null : +raw / scale;
      if (raw !== "" && !isFinite(val)) return;
      inp.disabled = true;
      const ok = await editPost(row, col, val);
      inp.disabled = false;
      if (ok) refresh();
    };
    inp.onchange = save;
    inp.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } };
  });
  const unadd = body.querySelector("[data-ql-unadd]");
  if (unadd) unadd.onclick = async () => {
    if (!confirm("Discard this game? It was never written to the spreadsheet.")) return;
    await editsDiscardAdded(unadd.dataset.qlUnadd);
    closeDrawer();
  };
}

async function editsDiscardAdded(rowId) {
  const res = await fetch(`api/games/${encodeURIComponent(rowId)}`, { method: "DELETE" });
  const body = await res.json().catch(() => ({}));
  if (body.counts) { EDIT_COUNTS = body.counts; editsPaintBadge(); }
  for (const sheet of Object.values(DATA.sheets || {})) {
    if (sheet.rows) sheet.rows = sheet.rows.filter((r) => r._rowId !== rowId);
  }
  renderAll();
  showToast("Discarded", "i-trash");
  return body;
}

/* ---- the drawer's edit mode --------------------------------------------- */
// The row the drawer is editing, or null in view mode. Only one drawer exists, so
// one slot is enough; openDrawer clears it (deReset) whenever it repaints.
let DE_ROW = null;

function deReset() { DE_ROW = null; }

// Finished Games rows for this copy: same match key, as historyOf joins them.
function playthroughsOf(row) {
  return (((DATA.sheets.completed || {}).rows) || []).filter((r) => r._k && r._k === row._k);
}

function wireDrawerMode(body, row) {
  if (!body) return;
  const edit = body.querySelector('[data-de-mode="edit"]');
  if (edit) edit.onclick = () => openDrawerEdit(row);
  body.querySelectorAll(".de-mode [data-de-log]").forEach((b) => {
    b.onclick = () => openDrawerEdit(row, { logOpen: true });
  });
}

// What the linked source says for the four game columns (its first entry: the sheet
// keeps one value where IGDB keeps a list), and the other copies of the same game.
function deGameCtx(row) {
  const rec = igdbRecOf(row);
  const label = rec.igdbId ? "IGDB" : (rec.source || "");
  const base = {};
  if (label) for (const [col, , list] of DE_GAME) {
    const first = (rec[list] || []).find(Boolean);
    if (first) base[col] = first;
  }
  const copies = rec.igdbId
    ? (((DATA.sheets.games || {}).rows) || []).filter((r) => r !== row && igdbRecOf(r).igdbId === rec.igdbId)
    : [];
  return { base, label, copies };
}

function openDrawerEdit(row, opts) {
  if (!IS_ADMIN || !row) return;
  const o = opts || {};
  const body = $("#drawerBody");
  const cols = ((DATA.sheets.games || {}).columns) || [];
  const title = String(row[(cols[0] || {}).key || "title"] ?? row.title ?? "Untitled");
  if ((drawerSheet || "games") === "onOrder") {
    mountDrawerEdit(body, row, title, { sheet: "onOrder" });
    DE_ROW = row;
    wireDrawerEdit(body, row, null, null, "onOrder");
    $("#drawer").scrollTop = 0;
    return;
  }
  const hours = typeof playtimeOf === "function" ? playtimeOf(row) : null;
  const game = deGameCtx(row);
  mountDrawerEdit(body, row, title, { playthroughs: playthroughsOf(row), logOpen: !!o.logOpen, hours, game });
  DE_ROW = row;
  wireDrawerEdit(body, row, hours, game);
  wireDeGame(body, game);
  wireArtSlots(body, row, title);
  if (o.logOpen) {
    const log = body.querySelector("#deLog");
    if (log && log.scrollIntoView) log.scrollIntoView({ block: "start" });
  } else {
    $("#drawer").scrollTop = 0;
  }
}

// ---- the art slots (components/admin/art-slots.js) ----
// One box's front, spine and back, each replaceable on its own. A pick saves at once and
// returns the box's new art, so the slots repaint from the server's answer, never a guess.
const artKeyOf = (row) => `${row._k}#${String(row.releaseRegion || "").trim()}`;

async function artSend(url, method, file) {
  const r = await fetch(url, { method, body: file || undefined });
  if (!r.ok) {
    // HTTP/2 sends no statusText; read the JSON error, then the body (as the cover editor does).
    let msg = "";
    try { msg = apiErrorMessage(await r.clone().json()); } catch { try { msg = await r.text(); } catch {} }
    throw new Error(msg || `HTTP ${r.status}`);
  }
  return r.json();
}

// The shelf and every cover in the app read the same faces; tell them the art moved.
function artChanged() {
  if (typeof shelfState !== "undefined" && shelfState) shelfState.loaded = false;
  if (typeof loadUploads === "function") loadUploads();
}

function wireArtSlots(body, row, title) {
  const sec = body.querySelector("#deArt");
  const host = body.querySelector("#deArtHost");
  if (!sec || !host || !row._k) return;
  const key = artKeyOf(row);
  const base = `api/shelf/art?key=${encodeURIComponent(key)}`;
  const ui = { open: "", physical: sec.dataset.physical === "true", title, platform: row.platform,
    printings: null, busy: false, msg: "" };
  let art = null;
  const paint = () => { if (host.isConnected) paintArtSlots(host, art, ui); };
  const load = () => fetchJSON(base).then((a) => { art = a; paint(); })
    .catch((e) => { ui.msg = `Couldn't load the art: ${e.message}`; paint(); });

  async function change(method, src, file) {
    ui.busy = true; ui.msg = "Saving…"; paint();
    try {
      art = await artSend(`${base}&face=${ui.open}${src ? `&src=${encodeURIComponent(src)}` : ""}`, method, file);
      ui.msg = method === "DELETE" ? "Back on automatic." : "Saved.";
      artChanged();
    } catch (e) {
      ui.msg = `Couldn't save: ${e.message}`;
    }
    ui.busy = false; paint();
  }

  host.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t || !host.contains(t) || t.disabled) return;
    if (t.dataset.asFace) {
      ui.open = ui.open === t.dataset.asFace ? "" : t.dataset.asFace;
      ui.printings = null; ui.msg = ""; paint();
    } else if (t.hasAttribute("data-as-close")) {
      ui.open = ""; ui.printings = null; ui.msg = ""; paint();
    } else if (t.dataset.asSrc) {
      change("POST", t.dataset.asSrc);
    } else if (t.hasAttribute("data-as-auto")) {
      change("DELETE");
    } else if (t.hasAttribute("data-as-printings")) {
      ui.msg = "Asking ScreenScraper…"; ui.busy = true; paint();
      fetchJSON(`api/shelf/art/printings?key=${encodeURIComponent(key)}&face=${ui.open}`)
        .then((d) => {
          ui.printings = d.printings || [];
          ui.msg = ui.printings.some((p) => !p.current) ? "Pictures can take a few seconds each: ScreenScraper sends one a second."
            : "ScreenScraper has no other printings of this.";
        })
        .catch((err) => { ui.msg = `ScreenScraper: ${err.message}`; })
        .finally(() => { ui.busy = false; paint(); });
    } else if (t.hasAttribute("data-as-scan") && art) {
      openCoverEditor({ key, platform: row.platform, title, hasUpload: art.scan.from === "upload",
        caseDefault: art.case, existing: art.scan.upload,
        onDone: () => { artChanged(); load(); } });
    }
  });
  host.addEventListener("change", (e) => {
    const input = e.target.closest("[data-as-upload]");
    if (input && input.files && input.files[0]) change("POST", "upload", input.files[0]);
  });
  // A candidate is fetched on first look and may not be there yet: try once more, then say so.
  host.addEventListener("error", (e) => {
    const img = e.target;
    if (!(img instanceof HTMLImageElement) || !host.contains(img)) return;
    const thumb = img.closest(".as-thumb");
    if (!img.dataset.retried) {
      img.dataset.retried = "1";
      setTimeout(() => { if (img.isConnected) img.src = img.src + (img.src.includes("?") ? "&" : "?") + "r=1"; }, 4000);
    } else if (thumb) {
      img.hidden = true;
      thumb.dataset.missing = "1";
    }
  }, true);
  load();
}

// A field's value as the stored cell: what editPost would send.
function deValue(el) {
  const kind = el.dataset.kind;
  if (kind === "bool") return !!el.checked;
  const raw = String(el.value || "").trim();
  if (raw === "") return null;
  if (kind === "pct") return +raw / 100;
  if (kind === "hours" || kind === "money") return +raw;
  return raw;
}

// Changed fields only. A percent or an hour count compares as shown — 0.955 displays
// as 96, and re-saving an untouched 96 must not rewrite the cell as 0.96.
function deChanges(body, row) {
  const out = [];
  body.querySelectorAll("#drawerEdit [data-de]").forEach((el) => {
    const col = el.dataset.de, kind = el.dataset.kind;
    const cur = row[col] === undefined ? null : row[col];
    const next = deValue(el);
    let same;
    if (kind === "bool") same = !!cur === next;
    else if (kind === "date" && next === null && cur !== null && !/^\d{4}-\d{2}-\d{2}$/.test(String(cur)))
      same = true;                     // "N/A" shows blank; leaving it blank keeps it
    else if (kind === "pct" || kind === "hours") same = deShown(kind, cur) === String(el.value || "").trim();
    else if (kind === "money")
      same = cur === null || cur === "" ? next === null : next !== null && Math.abs(+cur - next) < 1e-9;
    else same = String(cur ?? "") === String(next ?? "");
    if (!same) out.push({ col, value: next });
  });
  return out;
}

// Write a batch of cells to one row: staged edits for a sheet row, a PATCH for a row
// that only exists in the overlay (field edits never apply to those — edits.py).
async function deWrite(row, changes, sheet) {
  if (!changes.length) return true;
  if (row._rowId) {
    let body;
    try {
      body = await fetchJSON(`api/games/${encodeURIComponent(row._rowId)}`, {
        method: "PATCH", json: Object.fromEntries(changes.map((c) => [c.col, c.value])) });
    } catch (e) {
      showToast(e.status ? apiErrorMessage(e, "The sheet’s schema refused that") : "Offline — nothing was saved");
      return false;
    }
    for (const k of Object.keys(row)) if (!k.startsWith("_")) delete row[k];
    Object.assign(row, body.fields || {});
    rowFacetForget(row);
    if (body.counts) { EDIT_COUNTS = body.counts; editsPaintBadge(); }
    return true;
  }
  for (const c of changes) {
    if (!(await editPost(row, c.col, c.value, sheet || "games", { quiet: true }))) return false;
  }
  return true;
}

function wireDrawerEdit(body, row, hours, game, sheet) {
  sheet = sheet || "games";
  const form = body.querySelector("#drawerEdit");
  if (!form) return;
  const save = form.querySelector("[data-de-save]");
  const count = form.querySelector("#deCount");
  const done = form.querySelector("[data-de-discard]");
  const recount = () => {
    const n = deChanges(body, row).length;
    count.textContent = n ? `${n} unsaved change${n === 1 ? "" : "s"}` : "No changes";
    count.classList.toggle("dirty", n > 0);
    save.disabled = n === 0;
    done.textContent = n ? "Discard" : "Done";
  };
  form.addEventListener("input", recount);
  form.addEventListener("change", recount);

  const leave = () => openDrawer(row, sheet, true);   // repaint the view, keep the drawer's history
  const view = body.querySelector('[data-de-mode="view"]');
  if (view) view.onclick = () => { if (deConfirmLeave()) leave(); };
  done.onclick = () => { if (deConfirmLeave()) leave(); };
  save.onclick = async () => {
    const changes = deChanges(body, row);
    save.disabled = true; save.textContent = "Saving…";
    // Copies first: they are matched on what THIS row says before its own write lands.
    const copies = sheet === "games" ? await deWriteCopies(body, row, changes, game || deGameCtx(row)) : 0;
    const ok = await deWrite(row, changes, sheet);
    renderAll();
    if (!ok) { save.textContent = "Save changes"; recount(); return; }
    showToast(`Saved ${changes.length} change${changes.length === 1 ? "" : "s"}${
      copies ? ` · ${copies} other cop${copies === 1 ? "y" : "ies"}` : ""}`, "i-check");
    leave();
  };
  if (sheet === "games") wirePlaythroughs(body, row, hours, recount);
}

// The provenance tags follow what you type; "Yours · undo" puts the source's value back.
function wireDeGame(body, game) {
  const sec = body.querySelector("#drawerEdit .de-game");
  if (!sec) return;
  const retag = (inp) => paintDeProv(sec, inp.dataset.de, inp.value, game);
  sec.addEventListener("input", (e) => { if (e.target.matches("[data-de-game]")) retag(e.target); });
  sec.addEventListener("click", (e) => {
    const undo = e.target.closest("[data-ag-undo]");
    if (!undo) return;
    e.preventDefault();
    const inp = sec.querySelector(`[data-de="${undo.dataset.agUndo}"]`);
    if (!inp) return;
    inp.value = game.base[undo.dataset.agUndo] ?? "";
    retag(inp);
    inp.dispatchEvent(new Event("input", { bubbles: true }));   // the save bar recounts
  });
}

// Your word for a game column belongs to the game, not one copy: carry it to the
// other copies that still say what this one said before (a copy you gave its own
// word keeps it).
async function deWriteCopies(body, row, changes, game) {
  const box = body.querySelector("[data-de-copies]");
  if (!box || !box.checked || !game || !game.copies.length) return 0;
  const cols = new Set(DE_GAME.map(([c]) => c));
  const mine = changes.filter((c) => cols.has(c.col));
  let n = 0;
  for (const copy of game.copies) {
    const todo = mine.filter((c) => String(copy[c.col] ?? "") === String(row[c.col] ?? "")
      && String(copy[c.col] ?? "") !== String(c.value ?? ""));
    if (todo.length && await deWrite(copy, todo)) n++;
  }
  return n;
}

// The guard for leaving edit mode with unsaved changes (View, Done, closing the drawer).
function deConfirmLeave() {
  const body = $("#drawerBody");
  if (!DE_ROW || !body || !body.querySelector("#drawerEdit")) return true;
  const n = deChanges(body, DE_ROW).length;
  return !n || confirm(`Discard ${n} unsaved change${n === 1 ? "" : "s"}?`);
}

function wirePlaythroughs(body, row, hours, recount) {
  const host = body.querySelector("#deLogHost");
  const list = body.querySelector("#dePtsHost");
  if (!host || !list) return;
  const repaintList = () => {
    paintPlaythroughs(list, playthroughsOf(row));
    wireUnlog();
  };
  const wireUnlog = () => {
    list.querySelectorAll("[data-de-unlog]").forEach((b) => {
      b.onclick = async () => {
        if (!confirm("Discard this playthrough? It was never written to the spreadsheet.")) return;
        await editsDiscardAdded(b.dataset.deUnlog);
        _byK = null;
        repaintList();
      };
    });
    list.querySelectorAll("[data-de-pt-edit]").forEach((b) => {
      b.onclick = () => {
        const pt = playthroughsOf(row).find((p) => playthroughId(p) === b.dataset.dePtEdit);
        if (pt) editing(pt);
      };
    });
  };
  const editing = (pt) => {
    paintLogHost(host, row, true, {}, pt);
    wireEditForm(pt);
    const form = host.querySelector("#deLog");
    if (form && form.scrollIntoView) form.scrollIntoView({ block: "nearest" });
  };
  // Changed fields only, written to that one playthrough: a PATCH for a row that
  // only exists here, staged edits under its playthrough key for a sheet row.
  const wireEditForm = (pt) => {
    const get = (n) => host.querySelector(`[data-pt="${n}"]`);
    const err = host.querySelector("#ptErr");
    const fail = (msg) => { err.hidden = false; err.textContent = msg; };
    host.querySelector("[data-pt-cancel]").onclick = closed;
    const btn = host.querySelector("[data-pt-save]");
    btn.onclick = async () => {
      err.hidden = true;
      const text = (n) => { const el = get(n); const v = el ? String(el.value || "").trim() : ""; return v || null; };
      const num = (n) => { const v = text(n); return v === null ? null : +v; };
      const pctIn = (n) => {
        const v = num(n);
        if (v !== null && !(v >= 0 && v <= 100)) throw new Error("A score is 0 to 100.");
        return v === null ? null : v / 100;
      };
      let next;
      try {
        next = {
          started: text("started"), playTime: num("playTime"), rating: pctIn("rating"),
          emulated: !!get("emulated").checked, steamDeck: !!get("steamDeck").checked, vr: !!get("vr").checked,
          collection: text("collection"), notes: text("notes"),
          region: text("region"), genre: text("genre"), franchise: text("franchise"),
          publisher: text("publisher"), developer: text("developer"), criticScore: pctIn("criticScore"),
        };
      } catch (e) { return fail(e.message); }
      if (next.playTime !== null && !(next.playTime >= 0)) return fail("Play time can’t be negative.");
      if (pt._rowId) {
        next.date = text("date");
        if (!next.date) return fail("Pick the day you finished it.");
      }
      const near = (a, b) => (a == null || a === "") ? (b == null || b === "")
        : b != null && (typeof a === "number" ? Math.abs(a - +b) < 1e-6 : String(a) === String(b));
      const bools = new Set(["emulated", "steamDeck", "vr"]);
      const changes = Object.entries(next)
        .filter(([k, v]) => (bools.has(k) ? !!pt[k] !== v : !near(v, pt[k])))
        .map(([col, value]) => ({ col, value }));
      if (!changes.length) return closed();
      btn.disabled = true; btn.textContent = "Saving…";
      let ok = true;
      if (pt._rowId) {
        ok = await deWrite(pt, changes);
      } else {
        const key = `${pt._k}@${pt.date || ""}`;
        for (const c of changes) {
          if (!(await editPost(pt, c.col, c.value, "completed", { quiet: true, key }))) { ok = false; break; }
        }
      }
      _byK = null;
      renderAll();
      if (!ok) { btn.disabled = false; btn.textContent = "Save playthrough"; return; }
      showToast(`Playthrough updated · ${changes.length} change${changes.length === 1 ? "" : "s"}`, "i-check");
      repaintList();
      closed();
    };
  };
  const closed = () => {
    paintLogHost(host, row, false);
    host.querySelector("[data-de-log]").onclick = opened;
  };
  const opened = () => {
    paintLogHost(host, row, true, { hours });
    wireLogForm();
  };
  const wireLogForm = () => {
    const get = (n) => host.querySelector(`[data-pt="${n}"]`);
    const err = host.querySelector("#ptErr");
    const fail = (msg) => { err.hidden = false; err.textContent = msg; };
    host.querySelector("[data-pt-cancel]").onclick = closed;
    const btn = host.querySelector("[data-pt-save]");
    btn.onclick = async () => {
      err.hidden = true;
      const text = (n) => { const v = String(get(n).value || "").trim(); return v || null; };
      const num = (n) => { const v = text(n); return v === null ? null : +v; };
      const date = text("date");
      if (!date) return fail("Pick the day you finished it.");
      const pct = num("rating");
      if (pct !== null && !(pct >= 0 && pct <= 100)) return fail("A rating is 0 to 100.");
      const hrs = num("playTime");
      if (hrs !== null && !(hrs >= 0)) return fail("Play time can’t be negative.");
      const rating = pct === null ? null : pct / 100;
      // The game's own cells, so the row joins its All Games copy (same match key)
      // and reads like every other Finished Games row in stats and the timeline.
      const release = /^\d{4}-\d{2}-\d{2}$/.test(String(row.releaseDate || "")) ? row.releaseDate : null;
      const fields = {
        game: row.title, release, releaseYear: row.releaseYear ?? null,
        region: row.releaseRegion || null, genre: row.genre || null, franchise: row.franchise || null,
        publisher: row.publisher || null, developer: row.developer || null,
        criticScore: row.metacriticRating ?? null,
        rating, date, started: text("started"), playTime: hrs,
        emulated: !!get("emulated").checked, steamDeck: !!get("steamDeck").checked, vr: !!get("vr").checked,
        collection: text("collection"), notes: text("notes"),
      };
      btn.disabled = true; btn.textContent = "Saving…";
      let res;
      try {
        res = await fetchJSON("api/games", {
          json: { igdbId: null, platform: row.platform, sheet: "completed", fields } });
      } catch (e) {
        btn.disabled = false; btn.textContent = "Save playthrough";
        return fail(e.status ? apiErrorMessage(e, "That didn’t go in.") : "Offline — nothing was saved.");
      }
      (DATA.sheets.completed || (DATA.sheets.completed = { columns: [], rows: [] })).rows
        .push({ ...res.fields, _rowId: res.rowId, _added: true, _k: res.matchKey });
      _byK = null;                                   // historyOf's join index is stale now
      if (res.counts) { EDIT_COUNTS = res.counts; editsPaintBadge(); }
      if (host.querySelector("[data-pt-mark]").checked) {
        const marks = [];
        if (!row.completed) marks.push({ col: "completed", value: true });
        if (!row.dateCompleted || String(row.dateCompleted) < date) marks.push({ col: "dateCompleted", value: date });
        if (row.rating == null && rating !== null) marks.push({ col: "rating", value: rating });
        await deWrite(row, marks);
        // The form above still shows the old cells; bring them up to date, or the
        // diff would read them as you changing the values back.
        for (const m of marks) {
          const el = body.querySelector(`#drawerEdit [data-de="${m.col}"]`);
          if (!el) continue;
          if (el.dataset.kind === "bool") el.checked = !!row[m.col];
          else el.value = deShown(el.dataset.kind, row[m.col]);
        }
      }
      renderAll();
      showToast("Playthrough logged", "i-check");
      repaintList();
      closed();
      recount();
    };
  };
  wireUnlog();
  const log = host.querySelector("[data-de-log]");
  if (log) log.onclick = opened;
  else if (host.querySelector("#deLog")) wireLogForm();
}

/* ---- a modal ------------------------------------------------------------- */
let editDialog = null;

// Distinct values a Games column already uses, most common first — so the add
// form offers the vocabulary this spreadsheet actually speaks instead of inventing
// a new spelling of "Cartridge".
function sheetValues(column, limit, sheet) {
  const counts = new Map();
  for (const r of ((DATA.sheets[sheet || "games"] || {}).rows) || []) {
    const v = r[column];
    if (typeof v !== "string" || !v) continue;
    counts.set(v, (counts.get(v) || 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, limit || 60).map((e) => e[0]);
}

const dlist = (id, values) =>
  `<datalist id="${id}">${values.map((v) => `<option value="${esc(v)}"></option>`).join("")}</datalist>`;

/* ---- menu wiring -------------------------------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
  const add = document.querySelector("#navAddGame");
  if (add) add.onclick = () => { setNav(false); openAddGame(); };
  const addOrder = document.querySelector("#navAddOrder");
  if (addOrder) addOrder.onclick = () => { setNav(false); openAddOrder(); };
  const pend = document.querySelector("#navPending");
  if (pend) pend.onclick = () => { setNav(false); openPendingEdits(); };
  editsPaintBadge();
});
