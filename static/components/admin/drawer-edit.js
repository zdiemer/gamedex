"use strict";

/* The game drawer's edit mode: every field of your copy in one form, and the
   Finished Games log. UI only — the write orchestration (diffing, posting,
   leaving the mode) lives in static/edits.js.

   The spreadsheet is still the source of truth, so every field here is one a
   staged edit can carry (src/edits.py EDITABLE). Title, platform and year are not
   on the form: they are the match key, and changing them would orphan every join
   hanging off the row until the rewrite gives games an id of their own. */

// What the form edits, grouped the way you think about a copy. `kind` decides the
// input and how its value maps to the stored cell: "pct" shows 0–100 and stores
// the sheet's 0..1 fraction; "select" stores the label vocabulary parse.py emits.
const DE_GROUPS = [
  { title: "Playing", fields: [
    ["playingStatus", "Status", "select", () => STATUS_VALUES],
    ["priority", "Priority", "select", () => PRIORITY_VALUES],
    ["rating", "Your rating", "pct"],
    ["playingProgress", "Progress", "pct"],
    ["completionTime", "Hours played", "hours"],
    ["estimatedTime", "Hours to beat", "hours"],
    ["dateStarted", "Started", "date"],
    ["dateCompleted", "Finished", "date"],
  ] },
  { title: "Your copy", fields: [
    ["format", "Format", "text", "format"],
    ["condition", "Condition", "text", "condition"],
    ["purchasePrice", "Price paid", "money"],
    ["datePurchased", "Bought on", "date"],
    ["dateAdded", "Added on", "date"],
    ["playable", "Playable", "select", () => ["Yes", "Unknown", "No"]],
    // Blank is meaningful here: it is how the sheet says "natively English".
    ["english", "Translation", "select", () => ["None", "Partial", "Full"], "Native English"],
    ["fileSize", "File size", "plain"],
    ["mameRomset", "MAME romset", "plain"],
  ] },
];
// The game's other cells: no IGDB counterpart to tag them against.
const DE_GAME_MORE = [
  ["releaseRegion", "Release region", "text", "releaseRegion"],
  ["metacriticRating", "Metacritic", "pct"],
  ["gamefaqsUserRating", "GameFAQs users", "pct"],
];
// On Order, the whole row. Blank estimated release is how the sheet says "N/A".
const DE_ORDER = [
  ["vendor", "Vendor", "text", "vendor"],
  ["status", "Status", "text", "status"],
  ["format", "Format", "select", () => ["Physical", "Digital"]],
  ["price", "Price", "money"],
  ["orderedDate", "Ordered on", "date"],
  ["estimatedRelease", "Estimated release", "date"],
];
// The game's descriptive columns: the sheet holds your word for each, IGDB holds its
// own, and the app reads both (facets union them). [column, label, IGDB list field].
const DE_GAME = [
  ["genre", "Genre", "genres"], ["developer", "Developer", "developers"],
  ["publisher", "Publisher", "publishers"], ["franchise", "Franchise", "franchises"],
];
const DE_FLAGS = [["owned", "Owned"], ["completed", "Completed"], ["wishlisted", "Wishlisted"],
  ["vr", "VR"], ["dlc", "DLC"]];
// The facts the sheet packs into Notes (src/notes.py), shown so you can see what a
// Notes value will be read as. The server derives them; this only names them.
const DE_NOTE_FACTS = [["digitalPlatform", "Storefront"], ["subscription", "Subscription"],
  ["limitedPrint", "Limited print"], ["edition", "Edition"], ["physicalMedia", "Physical media"],
  ["requiredAccessory", "Needs"], ["copiesOwned", "Copies"], ["delisted", "Delisted"],
  ["damaged", "Damaged"]];

/* A field's stored value as the form shows it. */
function deShown(kind, v) {
  if (v === null || v === undefined || v === "") return "";
  if (kind === "pct") return String(Math.round(Number(v) * 100));
  // Excel keeps hours as decimal fractions (17.416666…): show two places, and the
  // diff compares what is shown, so an untouched field never rewrites the cell.
  if (kind === "hours") return String(Math.round(Number(v) * 100) / 100);
  return String(v);
}

/**
 * @component Render the drawer's View / Edit switch for one Games-sheet copy.
 * @param {Object} row - The drawer's row; needs `_k`.
 * @param {"view"|"edit"} mode - Which side is pressed.
 * @returns {string} Switch HTML, or "" for the public and for rows with no single copy to edit.
 * @requires IS_ADMIN, drawerSheet, esc, icon and the .de-mode styles.
 * @events Buttons carry data-de-mode="view|edit" and data-de-log; static/edits.js wires them.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping No row data is interpolated.
 * @example
 * html += drawerModeHtml(row, "view");
 */
function drawerModeHtml(row, mode) {
  if (!IS_ADMIN || !row || !row._k || row._collection || row._wlOnly) return "";
  const sheet = drawerSheet || "games";
  if (sheet !== "games" && sheet !== "onOrder") return "";
  if (row._members && row._members.length > 1) return "";
  const pressed = (m) => (mode === m ? ` aria-pressed="true"` : ` aria-pressed="false"`);
  return `<div class="de-mode">
    <div class="de-seg" role="group" aria-label="Drawer mode">
      <button type="button" data-de-mode="view"${pressed("view")}>View</button>
      <button type="button" data-de-mode="edit"${pressed("edit")}>${icon("i-edit", 12)} Edit</button>
    </div>
    ${mode === "view" && sheet === "games" ? `<button type="button" class="linkbtn" data-de-log>Log a finished game</button>` : ""}
  </div>`;
}

function deFieldHtml(row, [col, label, kind, opt, blank], sheet) {
  const v = row[col];
  const mine = (row._edited || []).includes(col)
    ? ` <i class="ql-dot" title="Not in the spreadsheet yet"></i>` : "";
  const attrs = `data-de="${col}" data-kind="${kind}"`;
  let input;
  if (kind === "select") {
    const values = opt();
    const extra = v && !values.includes(v) ? [v] : [];   // a value the sheet has that we don't list
    input = `<select ${attrs}><option value="">${esc(blank || "—")}</option>${[...values, ...extra]
      .map((x) => `<option${x === v ? " selected" : ""}>${esc(x)}</option>`).join("")}</select>`;
  } else if (kind === "date") {
    // A cell that holds words instead of a day ("N/A") shows as blank, and blank
    // counts as unchanged (deChanges) — so saving something else leaves it alone.
    const day = /^\d{4}-\d{2}-\d{2}$/.test(String(v ?? "")) ? v : "";
    input = `<input type="date" ${attrs} value="${esc(day)}"${!day && v ? ` title="The sheet says ${esc(v)}"` : ""}>`;
  } else if (kind === "text") {
    input = `<input ${attrs} list="de-${col}" value="${esc(deShown(kind, v))}" autocomplete="off">`
      + dlist(`de-${col}`, sheetValues(opt, 60, sheet));
  } else if (kind === "plain") {
    input = `<input data-de="${col}" data-kind="text" value="${esc(v ?? "")}" autocomplete="off">`;
  } else {
    const step = kind === "pct" ? "1" : kind === "money" ? "0.01" : "0.25";
    const unit = kind === "pct" ? "%" : kind === "money" ? "$" : "h";
    input = `<span class="de-unit"><input type="number" min="0"${kind === "pct" ? ` max="100"` : ""}
      step="${step}" inputmode="decimal" ${attrs} value="${esc(deShown(kind, v))}"><b>${unit}</b></span>`;
  }
  return `<label class="ed-f"><span>${esc(label)}${mine}</span>${input}</label>`;
}

/**
 * @component Render edit mode's "The game" section: genre, developer, publisher and
 * franchise, each tagged against the linked source's value with an undo back to it.
 * @param {Object} row - The sheet row being edited.
 * @param {Object} [game={}] - `{ base, label, copies }`: the source's primary value per
 *   column, its name ("IGDB"; "" when unlinked), and the other rows of the same game.
 * @returns {string} A .de-sec section.
 * @requires esc, dlist, sheetValues, agProvHtml and the .ag-in / .ag-prov / .de-* styles.
 * @events Inputs carry data-de="<column>" data-kind="text" data-de-game; undo buttons carry
 *   data-ag-undo="<column>"; the copies checkbox carries data-de-copies.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Values, labels and copy platforms are escaped.
 * @example
 * html += deGameHtml(row, { base: { genre: "Platform" }, label: "IGDB", copies: [] });
 */
function deGameHtml(row, game) {
  const g = game || {}, base = g.base || {}, label = g.label || "", copies = g.copies || [];
  const plats = [...new Set(copies.map((r) => r.platform).filter(Boolean))];
  const dot = (col) => (row._edited || []).includes(col) ? ` <i class="ql-dot" title="Not in the spreadsheet yet"></i>` : "";
  return `<section class="de-sec de-game"><h3>The game${label
      ? ` <span class="muted">· your word sits on top of ${esc(label)}</span>` : ""}</h3>
    <div class="ed-grid">${DE_GAME.map(([col, text]) => `<label class="ed-f"><span>${esc(text)}${dot(col)}</span>
      <span class="ag-in"><input data-de="${col}" data-kind="text" data-de-game list="de-${col}"
        value="${esc(row[col] ?? "")}" autocomplete="off">
        <span class="ag-prov-slot" data-de-prov="${col}">${agProvHtml(col, row[col], base, label)}</span></span>
      ${dlist(`de-${col}`, sheetValues(col, 200))}</label>`).join("")}</div>
    <div class="ed-grid de-game-more">${DE_GAME_MORE.map((f) => deFieldHtml(row, f)).join("")}</div>
    ${copies.length ? `<label class="de-copies"><input type="checkbox" data-de-copies checked>
      Change these on your ${esc(plats.length ? plats.join(", ") : "other")} cop${copies.length === 1 ? "y" : "ies"} too</label>` : ""}
  </section>`;
}

/**
 * @component Repaint one "The game" field's provenance tag after its value changes.
 * @param {Element} sec - The .de-game section.
 * @param {string} col - The column (genre, developer, publisher, franchise).
 * @param {string} value - The field's current text.
 * @param {Object} game - `{ base, label }` as given to deGameHtml.
 * @returns {void}
 * @requires agProvHtml.
 * @events None; the caller wires data-ag-undo clicks by delegation.
 * @cleanup Replaces the slot's markup.
 * @escaping As agProvHtml.
 * @example
 * paintDeProv(sec, "genre", input.value, game);
 */
function paintDeProv(sec, col, value, game) {
  const slot = sec.querySelector(`[data-de-prov="${col}"]`);
  if (slot) slot.innerHTML = agProvHtml(col, value, (game || {}).base || {}, (game || {}).label || "");
}

// How the page refers to one playthrough: a staged row by its id, a sheet row by
// "<match key>@<finish date>" — the key edits.py indexes it under.
const playthroughId = (p) => p._rowId || `${p._k || ""}@${p.date || ""}`;

function playthroughRowHtml(p) {
  const range = [p.started, p.date].filter(Boolean).map((d) => fmtDate(d)).join(" → ") || "No dates";
  const flags = [p.steamDeck && "Steam Deck", p.emulated && "Emulated", p.vr && "VR", p.collection]
    .filter(Boolean).join(" · ");
  return `<div class="de-pt${p._rowId ? " staged" : ""}">
    <span class="de-pt-d">${esc(range)}</span>
    <span>${p.playTime != null ? esc(fmtHours(p.playTime)) : "—"}</span>
    <b class="${p.rating != null ? ratingClass(p.rating) : ""}">${p.rating != null ? esc(Math.round(p.rating * 100)) : "—"}</b>
    <span class="de-pt-n">${esc(p.notes ? String(p.notes) : flags || "")}</span>
    <span class="de-pt-a">${p._rowId || (p._edited || []).length ? `<i class="ql-dot" title="Not in the spreadsheet yet"></i>` : ""}
      <button type="button" class="linkbtn" data-de-pt-edit="${esc(playthroughId(p))}">Edit</button>
      ${p._rowId ? `<button type="button" class="linkbtn danger" data-de-unlog="${esc(p._rowId)}">Discard</button>` : ""}</span>
  </div>`;
}

/**
 * @component Render a copy's Finished Games playthroughs, newest first.
 * @param {Object[]} rows - Finished Games rows sharing one match key.
 * @returns {string} The list, or a one-line empty state.
 * @requires esc, fmtDate, fmtHours, ratingClass and the .de-pt styles.
 * @events Staged rows carry data-de-unlog="<rowId>"; static/edits.js wires Discard.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Dates, reviews and collection names are escaped.
 * @example
 * host.innerHTML = playthroughListHtml(playthroughsOf(row));
 */
function playthroughListHtml(rows) {
  const pts = (rows || []).slice()
    .sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
  return pts.length ? `<div class="de-pts">${pts.map(playthroughRowHtml).join("")}</div>`
    : `<p class="muted de-hint">No finished playthroughs logged yet.</p>`;
}

/**
 * @component Render the playthrough form: log a new one for a copy, or edit one already logged.
 * @param {Object} row - The Games-sheet row being finished.
 * @param {Object} [hints={}] - Optional prefill hints.
 * @param {number} [hints.hours] - A play-time suggestion shown as the placeholder (HowLongToBeat).
 * @param {Object} [pt] - A Finished Games row to edit instead of logging a new one. A sheet
 *   row's finish date is shown but locked: it is how the row is told apart from other runs.
 * @returns {string} Form HTML with inputs named by data-pt="<Finished Games column>".
 * @requires esc, todayISO, dlist, sheetValues, deShown and the .de-log / .ed-f styles.
 * @events Buttons carry data-pt-save and data-pt-cancel; an edit form carries data-pt-edit
 *   with the playthrough's id; static/edits.js wires them.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Every prefilled value is escaped.
 * @example
 * host.innerHTML = playthroughFormHtml(row, { hours: 27 });
 * host.innerHTML = playthroughFormHtml(row, {}, playthrough);
 */
function playthroughFormHtml(row, hints, pt) {
  const h = hints || {};
  const editing = !!pt;
  const src = pt || {};
  const pctOf = (v) => (v != null && v !== "" ? Math.round(v * 100) : "");
  const pct = editing ? pctOf(src.rating) : pctOf(row.rating);
  const collections = [...new Set((((DATA.sheets.completed || {}).rows) || [])
    .map((r) => r.collection).filter((c) => typeof c === "string" && c))].sort().slice(0, 200);
  const checked = (k, dflt) => ((editing ? src[k] : dflt) ? " checked" : "");
  const lockDate = editing && !src._rowId;
  const more = editing ? `<details class="de-pt-more"><summary>The game on this row</summary>
      <div class="ed-grid">
        ${[["region", "Region", "releaseRegion"], ["genre", "Genre", "genre"], ["franchise", "Franchise", "franchise"],
           ["publisher", "Publisher", "publisher"], ["developer", "Developer", "developer"]].map(([k, label, vocab]) =>
          `<label class="ed-f"><span>${esc(label)}</span><input data-pt="${k}" list="de-pt-${k}" value="${esc(src[k] ?? "")}"
            autocomplete="off">${dlist(`de-pt-${k}`, sheetValues(vocab, 120))}</label>`).join("")}
        <label class="ed-f"><span>Critic score</span><span class="de-unit"><input type="number" min="0" max="100" step="1"
          inputmode="numeric" data-pt="criticScore" value="${esc(pctOf(src.criticScore))}"><b>%</b></span></label>
      </div></details>` : "";
  return `<div class="de-log" id="deLog"${editing ? ` data-pt-edit="${esc(playthroughId(pt))}"` : ""}>
    <h4 class="ed-h">${editing ? "Edit playthrough" : "Log a finished game"}${editing && src.col != null
      ? ` <span class="muted">· #${esc(src.col)}</span>` : ""}</h4>
    <div class="ed-grid">
      <label class="ed-f"><span>Started</span><input type="date" data-pt="started"
        value="${esc((editing ? src.started : row.dateStarted) || "")}"></label>
      <label class="ed-f"><span>Finished</span><input type="date" data-pt="date"
        value="${esc(editing ? src.date || "" : todayISO())}"${lockDate
          ? ` disabled title="It tells this run apart from your others; change it in the spreadsheet"` : ""}></label>
      <label class="ed-f"><span>Play time</span><span class="de-unit"><input type="number" min="0" step="0.25"
        inputmode="decimal" data-pt="playTime" value="${esc(deShown("hours", editing ? src.playTime : row.completionTime))}"
        placeholder="${h.hours != null ? esc(`HowLongToBeat: ${Math.round(h.hours)}`) : ""}"><b>h</b></span></label>
      <label class="ed-f"><span>Rating</span><span class="de-unit"><input type="number" min="0" max="100" step="1"
        inputmode="numeric" data-pt="rating" value="${esc(pct)}"><b>%</b></span></label>
    </div>
    <div class="ed-f ed-checks de-pt-flags"><span>
      <label><input type="checkbox" data-pt="emulated"${checked("emulated", false)}> Emulated</label>
      <label><input type="checkbox" data-pt="steamDeck"${checked("steamDeck", false)}> Steam Deck</label>
      <label><input type="checkbox" data-pt="vr"${checked("vr", row.vr)}> VR</label>
      <label class="de-coll">Part of <input data-pt="collection" list="de-coll" placeholder="No collection"
        value="${esc(editing ? src.collection ?? "" : "")}" autocomplete="off"></label>
      ${dlist("de-coll", collections)}
    </span></div>
    <label class="ed-f ed-wide-f"><span>Review</span>
      <textarea data-pt="notes" rows="4" placeholder="What did you make of it? Long reviews are fine.">${esc(
        editing ? src.notes ?? "" : "")}</textarea></label>
    ${more}
    ${editing ? "" : `<label class="de-also"><input type="checkbox" data-pt-mark checked> Also mark this copy completed, finished on that date</label>`}
    <p class="ed-err" id="ptErr" hidden></p>
    <div class="ce-acts"><span class="muted ed-foot">${editing
      ? (src._rowId ? "Not in the spreadsheet yet: every field can change." : "Staged until the spreadsheet has it, like any edit.")
      : "Adds a row to Finished Games. A second playthrough of the same game is fine."}</span>
      <div class="ce-right"><button type="button" class="sh-btn" data-pt-cancel>Cancel</button>
      <button type="button" class="btn" data-pt-save>Save playthrough</button></div></div>
  </div>`;
}

/**
 * @component Render the drawer's edit mode for one On Order row.
 * @param {Object} row - The order row; its cells prefill the form.
 * @returns {string} The edit panel and its sticky save bar, in the same shape as drawerEditHtml.
 * @requires esc, icon, deFieldHtml, dlist, sheetValues and the .de-* / .ed-* styles.
 * @events Inputs carry data-de="<column>"; the bar has data-de-save and data-de-discard.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Every value is escaped by deFieldHtml.
 * @example
 * body.innerHTML = orderEditHtml(orderRow);
 */
function orderEditHtml(row) {
  return `<div class="de" id="drawerEdit">
    ${row._rowId ? `<p class="de-note muted">${icon("i-edit", 11)} Added here — not in the spreadsheet yet.</p>` : ""}
    <section class="de-sec"><h3>The order</h3>
      <div class="ed-grid">${DE_ORDER.map((f) => deFieldHtml(row, f, "onOrder")).join("")}</div>
      <p class="de-hint muted">When it arrives, add it to your library with Add a game; the order row
        stays until it leaves the spreadsheet's On Order sheet.</p>
    </section>
    <div class="de-bar">
      <span class="de-count muted" id="deCount">No changes</span>
      <div class="ce-right"><button type="button" class="sh-btn" data-de-discard>Done</button>
        <button type="button" class="btn" data-de-save disabled>Save changes</button></div>
    </div>
  </div>`;
}

/**
 * @component Render the drawer's edit mode for one Games-sheet copy.
 * @param {Object} row - The row being edited; its current cells prefill the form.
 * @param {Object} [ctx={}] - Optional render context.
 * @param {Object[]} [ctx.playthroughs=[]] - Finished Games rows sharing the row's match key.
 * @param {boolean} [ctx.logOpen=false] - Open the "Log a finished game" form.
 * @param {number} [ctx.hours] - A HowLongToBeat hint for the log form.
 * @returns {string} The edit panel and its sticky save bar.
 * @requires esc, icon, fmtDate, fmtHours, ratingClass, dlist, sheetValues, STATUS_VALUES,
 * PRIORITY_VALUES and the .de-* / .ed-* styles.
 * @events Inputs carry data-de="<column>"; the bar has data-de-save and data-de-discard;
 * static/edits.js diffs, posts and leaves the mode.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Every cell value is escaped; Notes and reviews are shown as text.
 * @example
 * body.innerHTML = heroHtml(row, title) + drawerEditHtml(row, { playthroughs });
 */
function drawerEditHtml(row, ctx) {
  const c = ctx || {};
  const pts = c.playthroughs || [];
  const facts = DE_NOTE_FACTS.filter(([k]) => row[k] !== undefined && row[k] !== null && row[k] !== false)
    .map(([k, label]) => `<span class="pill">${esc(label)}${row[k] === true ? "" : `: ${esc(row[k])}`}</span>`).join("");
  return `<div class="de" id="drawerEdit">
    ${row._rowId ? `<p class="de-note muted">${icon("i-edit", 11)} Added here — not in the spreadsheet yet.</p>` : ""}
    ${row._k && typeof artSectionHtml === "function" ? artSectionHtml(row) : ""}
    ${DE_GROUPS.map((g) => `${g.title === "Your copy" ? deGameHtml(row, c.game) : ""}<section class="de-sec"><h3>${esc(g.title)}</h3>
      <div class="ed-grid">${g.fields.map((f) => deFieldHtml(row, f)).join("")}</div>
      ${g.title === "Your copy" ? `<div class="ed-f ed-checks de-flags"><span>${DE_FLAGS.map(([col, label]) =>
        `<label><input type="checkbox" data-de="${col}" data-kind="bool"${row[col] ? " checked" : ""}> ${esc(label)}${
          (row._edited || []).includes(col) ? ` <i class="ql-dot" title="Not in the spreadsheet yet"></i>` : ""}</label>`).join("")}</span></div>` : ""}
    </section>`).join("")}
    <section class="de-sec"><h3>Notes</h3>
      <label class="ed-f"><span>Notes${(row._edited || []).includes("notes") ? ` <i class="ql-dot" title="Not in the spreadsheet yet"></i>` : ""}</span>
        <input data-de="notes" data-kind="text" list="de-notes" value="${esc(row.notes ?? "")}" autocomplete="off"
          placeholder="Steam, Limited Run Games, Collector's Edition, Two copies owned…"></label>
      ${dlist("de-notes", sheetValues("notes", 150))}
      <p class="de-hint muted">The sheet's Notes cell also records the storefront, limited print, edition,
        accessory and the rest. ${facts ? `It reads as: ${facts}` : "This one reads as plain notes."}</p>
    </section>
    <section class="de-sec"><h3>Playthroughs <span class="muted">· rows on Finished Games</span></h3>
      <div id="dePtsHost">${playthroughListHtml(pts)}</div>
      <div id="deLogHost">${c.logOpen ? playthroughFormHtml(row, { hours: c.hours })
        : logButtonHtml()}</div>
    </section>
    <div class="de-bar">
      <span class="de-count muted" id="deCount">No changes</span>
      <div class="ce-right"><button type="button" class="sh-btn" data-de-discard>Done</button>
        <button type="button" class="btn" data-de-save disabled>Save changes</button></div>
    </div>
  </div>`;
}

function logButtonHtml() {
  return `<button type="button" class="sh-btn de-logbtn" data-de-log>+ Log a finished game</button>`;
}

/**
 * @component Paint the drawer body in edit mode: hero, View / Edit switch and the form.
 * @param {Element} body - The drawer body (#drawerBody); its content is replaced.
 * @param {Object} row - The copy being edited.
 * @param {string} title - Its display title, unescaped.
 * @param {Object} [ctx={}] - Passed to drawerEditHtml (playthroughs, logOpen, hours, game);
 *   `ctx.sheet === "onOrder"` paints orderEditHtml instead.
 * @returns {void}
 * @requires heroHtml, drawerModeHtml, drawerEditHtml.
 * @events None; static/edits.js wires the painted controls (wireDrawerEdit).
 * @cleanup Replaces the body's markup; the drawer's own lifecycle owns the host.
 * @escaping The title is escaped here; everything else by the builders.
 * @example
 * mountDrawerEdit($("#drawerBody"), row, row.title, { playthroughs });
 */
function mountDrawerEdit(body, row, title, ctx) {
  const form = (ctx || {}).sheet === "onOrder" ? orderEditHtml(row) : drawerEditHtml(row, ctx);
  body.innerHTML = heroHtml(row, esc(title)) + drawerModeHtml(row, "edit") + form;
}

/**
 * @component Repaint a copy's playthrough list in place.
 * @param {Element} host - The #dePtsHost element.
 * @param {Object[]} rows - Finished Games rows for the copy.
 * @returns {void}
 * @requires playthroughListHtml.
 * @events None; the caller re-wires data-de-unlog buttons.
 * @cleanup Replaces the host's markup.
 * @escaping As playthroughListHtml.
 * @example
 * paintPlaythroughs(list, playthroughsOf(row));
 */
function paintPlaythroughs(host, rows) {
  host.innerHTML = playthroughListHtml(rows);
}

/**
 * @component Show the "Log a finished game" form, or the button that opens it.
 * @param {Element} host - The #deLogHost element.
 * @param {Object} row - The copy being finished.
 * @param {boolean} open - The form (true) or the button (false).
 * @param {Object} [hints={}] - Passed to playthroughFormHtml.
 * @param {Object} [pt] - A playthrough to edit instead of logging a new one.
 * @returns {void}
 * @requires playthroughFormHtml.
 * @events None; the caller wires data-de-log, data-pt-save and data-pt-cancel.
 * @cleanup Replaces the host's markup, discarding anything typed into a closed form.
 * @escaping As playthroughFormHtml.
 * @example
 * paintLogHost(host, row, true, { hours: 27 });
 */
function paintLogHost(host, row, open, hints, pt) {
  host.innerHTML = open ? playthroughFormHtml(row, hints, pt) : logButtonHtml();
}
