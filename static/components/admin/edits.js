"use strict";

// UI components for edits.js. Feature state and orchestration remain in that module.

/* ---- the drawer's quick-log strip ---------------------------------------- */
// Only the Games sheet: the verbs are about a copy you own and are playing.
// Grouped cards have no single row to write to, and a wishlist/recommendation row
// isn't in the collection at all.
function editsQuickHtml(row) {
  if (!IS_ADMIN) return "";
  if (!row || !row._k || row._collection || row._wlOnly) return "";
  if ((drawerSheet || "games") !== "games") return "";
  // A grouped card is several platform copies under one title, and a cell belongs to
  // exactly one of them. Say so rather than silently offering nothing — the copies
  // are listed further down this same drawer.
  if (row._members && row._members.length > 1)
    return `<div class="ql ql-grouped muted">${icon("i-edit", 12)} Open a single copy below
      to log status, hours or a rating against it.</div>`;
  const on = (col, val) => (row[col] === val ? " on" : "");
  const mine = (col) => ((row._edited || []).includes(col) ? ` <i class="ql-dot" title="Not in the spreadsheet yet"></i>` : "");
  const seg = (col, values) => values.map((v) =>
    `<button class="ce-opt${on(col, v)}" data-ql-set="${col}" data-ql-val="${esc(v)}">${esc(v)}</button>`).join("");
  const pct = row.rating != null ? Math.round(row.rating * 100) : "";
  return `<details class="ql" ${row._added ? "open" : ""}>
    <summary>${icon("i-edit", 13)} Quick log${mine("playingStatus")}</summary>
    <div class="ql-body">
      <div class="ql-row"><label>Status</label>
        <div class="ce-seg">${seg("playingStatus", STATUS_VALUES)}
          <button class="ce-opt" data-ql-set="playingStatus" data-ql-val="">Clear</button></div></div>
      <div class="ql-row"><label>Priority</label>
        <div class="ce-seg">${seg("priority", PRIORITY_VALUES)}</div></div>
      <div class="ql-row"><label>Mine</label>
        <div class="ce-seg">
          <button class="ce-opt${row.owned ? " on" : ""}" data-ql-toggle="owned">Owned${mine("owned")}</button>
          <button class="ce-opt${row.completed ? " on" : ""}" data-ql-toggle="completed">Completed${mine("completed")}</button>
          <button class="ce-opt${row.wishlisted ? " on" : ""}" data-ql-toggle="wishlisted">Wishlisted</button>
        </div></div>
      <div class="ql-row"><label>Rating${mine("rating")}</label>
        <span class="field field-inline"><input type="number" min="0" max="100" step="1"
          placeholder="—" value="${pct}" data-ql-num="rating" data-ql-scale="100"><b>%</b></span></div>
      <div class="ql-row"><label>Hours${mine("completionTime")}</label>
        <span class="field field-inline"><input type="number" min="0" step="0.25"
          placeholder="—" value="${row.completionTime ?? ""}" data-ql-num="completionTime"><b>h</b></span></div>
      <div class="ql-row"><label>Dates</label>
        <div class="ce-seg">
          <button class="ce-opt" data-ql-today="dateStarted">Started today</button>
          <button class="ce-opt" data-ql-today="dateCompleted">Finished today</button>
        </div>
        <span class="ql-dates muted">${[["Started", row.dateStarted], ["Finished", row.dateCompleted]]
          .filter(([, v]) => v).map(([l, v]) => `${l} ${esc(fmtDate(v))}`).join(" · ")}</span></div>
      ${row._rowId ? `<div class="ql-note muted">This game was added here and isn’t in the
        spreadsheet yet. ${icon("i-edit", 11)} Its details are saved here until it is.
        <button class="linkbtn danger" data-ql-unadd="${esc(row._rowId)}">Discard it</button></div>` : ""}
    </div></details>`;
}

function editsModal(title, inner, cls) {
  editDialog?.close();
  editDialog = openUiDialog({
    className: `ed ${cls || ""}`, panelClass: "ed-ce", label: title,
    html: `<h3>${esc(title)}</h3><div class="ed-body"></div>`,
    onClose: () => { editDialog = null; },
  });
  const { host, close } = editDialog;
  const body = host.querySelector(".ed-body");
  body.innerHTML = inner;
  return { host, close, body };
}

/* ---- add a game --------------------------------------------------------- */
/* Two ways in, one form. "Link a source" finds the game on IGDB (search) or takes a
   pasted page from IGDB, Steam, LaunchBox, IGN or Keitai Wiki, and that record fills
   the game's fields — each one says where its value came from until you change it.
   "Fill in myself" is the same form, empty, for the games no source knows. Your copy
   (platform, format, what you paid) is its own column, because no source knows that. */

// The game's own fields, in the order the sheet has them.
const AG_GAME_FIELDS = [
  ["title", "Title", "", ""], ["releaseDate", "Release date", 'placeholder="YYYY-MM-DD"', ""],
  ["releaseYear", "Release year", 'inputmode="numeric"', ""], ["genre", "Genre", "", "pick"],
  ["franchise", "Franchise", 'list="agFran"', "franchise"], ["publisher", "Publisher", 'list="agPub"', "publisher"],
  ["developer", "Developer", 'list="agDev"', "developer"], ["releaseRegion", "Release region", "", "pick"],
];
// The game fields picked from a list (pickOrTypeHtml): the sheet's own values, most-used first.
const AG_PICK_VALUES = { genre: () => sheetValues("genre", 200), releaseRegion: () => sheetValues("releaseRegion", 60) };
// The sources the add form's one search box asks, in the order their results list
// (GET /api/games/search?source=…). IGDB answers with full records; the rest are
// resolved (POST /api/games/resolve-link) only when picked.
const AG_SOURCES = [["igdb", "IGDB"], ["steam", "Steam"], ["launchbox", "LaunchBox"],
  ["ign", "IGN"], ["keitai", "Keitai Wiki"]];
const AG_PER_SOURCE = 6;

function agProvHtml(name, value, base, label) {
  const has = (v) => v !== undefined && v !== null && String(v) !== "";
  if (!label || !has(base[name])) return has(value) && label ? `<span class="ag-prov mine">Yours</span>` : "";
  const loose = (v) => String(v ?? "").trim().toLowerCase();
  if (loose(value) === loose(base[name]))
    return `<span class="ag-prov src">${icon("i-external", 10)} ${esc(label)}</span>`;
  return `<button type="button" class="ag-prov mine" data-ag-undo="${name}" title="Put back ${esc(label)}’s value">Yours · undo</button>`;
}

/**
 * @component Render the add form's game fields, each tagged with where its value came from.
 * @param {Object} values - Field values to show (sheet column keys).
 * @param {Object} [base={}] - The linked source's values; a field equal to its base is tagged with the source.
 * @param {string} [label=""] - The source's name ("IGDB", "Steam"…); "" for a game you fill in yourself.
 * @param {string[]} [names] - Only these columns (an order takes just the title); all by default.
 * @returns {string} The fields grid: genre and release region as pick-or-type dropdowns, the rest
 *   text boxes with datalists of the sheet's own vocabulary.
 * @requires esc, icon, dlist, sheetValues, pickOrTypeHtml and the .ag-* / .ed-* styles.
 * @events Text boxes carry name="<column>" and data-ag-field; dropdowns need wirePickOrType;
 *   undo buttons carry data-ag-undo="<column>".
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Every value and label is escaped.
 * @example
 * host.innerHTML = addGameFieldsHtml(hit.fields, hit.fields, "IGDB");
 */
function addGameFieldsHtml(values, base, label, names) {
  const b = base || {};
  const shown = names ? AG_GAME_FIELDS.filter(([n]) => names.includes(n)) : AG_GAME_FIELDS;
  return `<div class="ed-grid ag-fields">${shown.map(([name, text, extra, kind]) =>
    `<label class="ed-f"><span>${esc(text)}</span><span class="ag-in${kind === "pick" ? " ag-in-pick" : ""}">
      ${kind === "pick" ? pickOrTypeHtml(name, AG_PICK_VALUES[name](), { value: String(values[name] ?? "") })
        : `<input name="${name}" data-ag-field value="${esc(values[name] ?? "")}" ${extra} autocomplete="off">`}
      <span class="ag-prov-slot" data-ag-prov="${name}">${agProvHtml(name, values[name], b, label)}</span>
    </span></label>`).join("")}</div>
    ${dlist("agFran", sheetValues("franchise", 200))}
    ${dlist("agPub", sheetValues("publisher", 200))}${dlist("agDev", sheetValues("developer", 200))}`;
}

/**
 * @component Render one add-form candidate (a search hit or a resolved link).
 * @param {Object} hit - A candidate from /api/games/search or /api/games/resolve-link
 *   (`busy` while its page is being read, `err` if that failed).
 * @param {number} i - Its index, written to data-i.
 * @param {Object} [opts={}] - Display state.
 * @param {boolean} [opts.on=false] - The picked result.
 * @returns {string} A result button.
 * @requires esc, icon, IMG and the .ed-hit styles.
 * @events The caller wires clicks on .ed-hit.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Names, years, statuses and platforms are escaped; cover URLs are escaped attributes.
 * @example
 * results.innerHTML = body.results.map(addHitHtml).join("");
 */
function addHitHtml(hit, i, opts) {
  const cover = hit.cover ? IMG(hit.cover, "cover_small") : (hit.coverUrl || "");
  const on = !!(opts && opts.on);
  return `<button type="button" class="ed-hit${on ? " on" : ""}${hit.busy ? " busy" : ""}" data-i="${i}" aria-pressed="${on}"
    ${hit.busy ? "disabled" : ""}>
    ${cover ? `<img src="${esc(cover)}" alt="" loading="lazy">` : `<span class="ed-nocover">${icon("i-library", 16)}</span>`}
    <span class="ed-hit-t"><b>${esc(hit.name || "")}</b>
      <em>${[hit.year, hit.status, (hit.platforms || []).map((p) => p.sheet || p.igdb).slice(0, 4).join(", ")]
        .filter(Boolean).map(esc).join(" · ")}${hit.err ? ` · <span class="ag-warn">${esc(hit.err)}</span>` : ""}</em></span>
    <span class="ag-hit-src">${esc(hit.sourceLabel || "IGDB")}</span>
  </button>`;
}

// An order is the same dialog switched to On order: the source still finds the game
// (its cover follows the order), but the sheet keeps only title and platform for it,
// so the game fields shrink to the title and the right column becomes the order.
function openAddOrder(prefill) { openAddGame(prefill, { sheet: "onOrder" }); }

function openAddGame(prefill, opts) {
  if (!IS_ADMIN) return;
  const st = { order: (opts || {}).sheet === "onOrder", mode: "link", hits: [], hit: null, groups: null, term: "",
    base: {}, label: "", keep: {}, copy: {} };
  const sheetName = () => (st.order ? "onOrder" : "games");
  const selRow = (label, name, values, value) =>
    `<label class="ed-f"><span>${esc(label)}</span><select name="${name}"><option value=""></option>
      ${values.map((v) => `<option${v === value ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`;
  const textRow = (label, name, value, extra) =>
    `<label class="ed-f"><span>${esc(label)}</span><input name="${name}" value="${esc(value ?? "")}" ${extra || ""}></label>`;
  // Platforms as a dropdown: the picked game's own first, then the ones this sheet
  // uses most, then every other platform in the library alphabetically.
  const platOptions = (offered) => {
    const mine = sheetValues("platform", 12, sheetName());
    const rest = sheetValues("platform", 400).filter((p) => !mine.includes(p)).sort((a, b) => a.localeCompare(b));
    return offered && offered.length
      ? [{ label: "This game", values: offered }, { label: "Yours", values: [...mine, ...rest].filter((p) => !offered.includes(p)) }]
      : [...mine, ...rest];
  };
  const platRow = () => `<label class="ed-f"><span>Platform *</span>
            <span id="agPlatPick" class="ag-pot">${pickOrTypeHtml("platform", platOptions())}</span></label>`;
  const potRow = (label, name, values, value) =>
    `<label class="ed-f"><span>${esc(label)}</span>${pickOrTypeHtml(name, values, { value })}</label>`;
  const copyColHtml = () => st.order ? `
        <div class="ed-grid">
          ${platRow()}
          ${potRow("Vendor", "vendor", sheetValues("vendor", 60, "onOrder"))}
          ${selRow("Format", "format", ["Physical", "Digital"], "Physical")}
          ${textRow("Price", "price", "", 'type="number" min="0" step="0.01" inputmode="decimal"')}
          ${textRow("Ordered on", "orderedDate", todayISO(), 'type="date"')}
          ${potRow("Status", "status", sheetValues("status", 20, "onOrder"), sheetValues("status", 1, "onOrder")[0] || "Pending")}
          ${textRow("Estimated release", "estimatedRelease", "", 'type="date"')}
        </div>` : `
        <div class="ed-grid">
          ${platRow()}
          ${potRow("Format", "format", sheetValues("format"))}
          ${potRow("Condition", "condition", sheetValues("condition"))}
          ${textRow("Paid", "purchasePrice", "", 'type="number" min="0" step="0.01" inputmode="decimal"')}
          ${textRow("Bought on", "datePurchased", "", 'type="date"')}
          ${textRow("Added on", "dateAdded", todayISO(), 'type="date"')}
          ${selRow("Status", "playingStatus", STATUS_VALUES)}
          ${selRow("Priority", "priority", PRIORITY_VALUES)}
          ${textRow("Rating %", "rating", "", 'type="number" min="0" max="100" step="1" inputmode="numeric"')}
          ${textRow("Hours", "completionTime", "", 'type="number" min="0" step="0.25" inputmode="decimal"')}
        </div>
        <div class="ed-f ed-checks ag-flags"><span>
          <label><input type="checkbox" name="owned" checked> Owned</label>
          <label><input type="checkbox" name="completed"> Completed</label>
          <label><input type="checkbox" name="wishlisted"> Wishlisted</label>
        </span></div>
        <label class="ed-f ed-wide-f"><span>Notes</span>
          <input name="notes" list="agNotes" autocomplete="off" placeholder="Steam, Limited Run Games, Collector’s Edition…"></label>
        ${dlist("agNotes", sheetValues("notes", 150))}`;
  const saveLabel = () => (st.order ? "Add the order" : "Add to library");
  const m = editsModal("Add a game", `
    <div class="ag">
      <div class="ag-game">
        <div class="de-seg ag-mode" role="group" aria-label="How to add it">
          <button type="button" data-ag-mode="link" aria-pressed="true">Search</button>
          <button type="button" data-ag-mode="custom" aria-pressed="false">Fill in myself</button>
        </div>
        <div id="agLink">
          <div class="ed-search" id="agSearchBox">
            <span class="field field-inline">${icon("i-search", 14)}
              <input id="agQ" type="search" placeholder="Title or link" autocomplete="off" spellcheck="false"
                     aria-label="Search by title, or paste a game page" value="${esc(prefill || "")}"></span>
            <button type="button" class="btn" id="agGo">Search</button>
          </div>
          <div id="agResults" class="ed-results" aria-live="polite"></div>
        </div>
        <h4 class="ed-h" id="agGameH" hidden>The game</h4>
        <div id="agForm"></div>
      </div>
      <div class="ag-copy">
        <div class="de-seg ag-kind" role="group" aria-label="Where it goes">
          <button type="button" data-ag-kind="games" aria-pressed="${!st.order}">Library</button>
          <button type="button" data-ag-kind="onOrder" aria-pressed="${st.order}">On order</button>
        </div>
        <div id="agCopy">${copyColHtml()}</div>
      </div>
    </div>
    <p class="ed-err" id="agErr" hidden></p>
    <div class="ce-acts ag-foot"><span class="muted ed-foot" id="agDup"></span>
      <div class="ce-right"><button type="button" class="sh-btn" id="agCancel">Cancel</button>
      <button type="button" class="btn" id="agSave">${saveLabel()}</button></div></div>`, "ed-wide ag-dialog");

  const $m = (sel) => m.body.querySelector(sel);
  const q = $m("#agQ"), results = $m("#agResults"), formHost = $m("#agForm");
  const err = $m("#agErr"), dup = $m("#agDup");
  let seq = 0;

  const fail = (msg) => { err.hidden = false; err.textContent = msg; };
  const val = (n) => String(($m(`[name="${n}"]`) || {}).value || "").trim();

  // "You already have it": the same title on any platform, from the collection in memory.
  // The server refuses an exact duplicate (same title, platform and year) on its own.
  const fold = (t) => String(t || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
  const checkDup = () => {
    const t = fold(val("title")), plat = val("platform");
    if (!t) { dup.textContent = ""; return; }
    if (st.order) {
      const onOrder = (((DATA.sheets.onOrder || {}).rows) || []).filter((r) => fold(r.title) === t);
      const owned = (((DATA.sheets.games || {}).rows) || []).filter((r) => fold(r.title) === t && r.owned);
      dup.className = `muted ed-foot ${onOrder.length || owned.length ? "ag-warn" : "ag-ok"}`;
      dup.textContent = onOrder.some((r) => r.platform === plat) ? `Already on order for ${plat}.`
        : owned.length ? `You already own it on ${[...new Set(owned.map((r) => r.platform))].slice(0, 3).join(", ")}.`
        : onOrder.length ? `On order for ${onOrder[0].platform} already.` : "";
      return;
    }
    const same = (((DATA.sheets.games || {}).rows) || []).filter((r) => fold(r.title) === t);
    if (!same.length) { dup.textContent = ""; return; }
    const onPlat = same.filter((r) => r.platform === plat);
    dup.className = "muted ed-foot ag-warn";
    dup.textContent = onPlat.length
      ? `Already in your library on ${plat}.`
      : `Also on ${[...new Set(same.map((r) => r.platform))].slice(0, 3).join(", ")}.`;
  };

  const paintFields = (values, base, label) => {
    st.base = base; st.label = label;
    formHost.innerHTML = addGameFieldsHtml(values, base, label, st.order ? ["title"] : null);
    // A field's tag follows its value: the source's name while it matches, "Yours" once changed.
    const changed = (name) => {
      const slot = formHost.querySelector(`[data-ag-prov="${name}"]`);
      if (slot) slot.innerHTML = agProvHtml(name, val(name), base, label);
      wireUndo();
      if (name === "title") checkDup();
    };
    formHost.querySelectorAll("[data-ag-field]").forEach((inp) => { inp.oninput = () => changed(inp.name); });
    wirePickOrType(formHost, changed);
    const wireUndo = () => formHost.querySelectorAll("[data-ag-undo]").forEach((b) => {
      b.onclick = () => {
        const inp = formHost.querySelector(`[name="${b.dataset.agUndo}"]`);
        if (!inp) return;
        inp.value = base[b.dataset.agUndo] ?? "";
        changed(b.dataset.agUndo);
      };
    });
    wireUndo();
    checkDup();
  };
  // The game fields as they stand, so switching Library / On order or modes keeps them.
  const fieldValues = () => Object.fromEntries(AG_GAME_FIELDS.map(([n]) => [n, val(n)]).filter(([, v]) => v));

  const choose = (hit) => {
    st.hit = hit; st.keep = {};
    paintResults();
    const gh = $m("#agGameH");
    gh.hidden = false; gh.textContent = "The game";
    paintFields(hit.fields || {}, hit.fields || {}, hit.sourceLabel || "IGDB");
    paintPlatform();
  };

  // The platform dropdown, with the picked game's own platforms (in the sheet's words) first.
  // Keeps a platform already picked or typed; otherwise preselects the only one it shipped on.
  const paintPlatform = (keep) => {
    const hit = st.mode === "link" ? st.hit : null;
    const offered = hit ? (hit.platforms || []).map((p) => p.sheet).filter(Boolean) : [];
    const was = keep ?? val("platform");
    const preset = was || (offered.length === 1 ? offered[0] : hit && hit.source === "steam" ? "PC" : "");
    const host = $m("#agPlatPick");
    host.innerHTML = pickOrTypeHtml("platform", platOptions(offered), { value: preset });
    if (preset) $m('[name="platform"]').value = preset;
    wirePickOrType(host, checkDup);
    checkDup();
  };

  // Library or On order: the right column and the button change; the game, the platform
  // and anything typed in the game fields stay.
  const setKind = (kind) => {
    const order = kind === "onOrder";
    if (order === st.order) return;
    const plat = val("platform"), shown = !!formHost.innerHTML;
    st.keep = { ...st.keep, ...fieldValues() };   // an order shows only the title; the rest wait
    // Whatever was set in the right column comes back when you switch back (format is in both).
    $m("#agCopy").querySelectorAll("[name]").forEach((i) => {
      if (i.name !== "platform") st.copy[i.name] = i.type === "checkbox" ? i.checked : i.value;
    });
    st.order = order;
    m.body.querySelectorAll("[data-ag-kind]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.agKind === kind)));
    $m("#agCopy").innerHTML = copyColHtml();
    $m("#agCopy").querySelectorAll("[name]").forEach((i) => {
      if (st.copy[i.name] === undefined || st.copy[i.name] === "") return;   // an empty one keeps the default
      if (i.type === "checkbox") i.checked = st.copy[i.name];
      else if (i.tagName !== "SELECT" || [...i.options].some((o) => o.value === st.copy[i.name])) i.value = st.copy[i.name];
    });
    wirePickOrType($m("#agCopy"), (name) => { if (name === "platform") checkDup(); });
    paintPlatform(plat);   // a typed one too: an off-list value is added to the list
    if (shown) paintFields({ ...st.base, ...st.keep }, st.base, st.label);
    $m("#agSave").textContent = saveLabel();
  };

  // A hit from anywhere but IGDB is a name and a link until picked; its full record
  // (fields, platforms) is read now, once, and kept in place of the stub.
  const pick = async (hit) => {
    if (!hit.resolve) return choose(hit);
    const mine = seq;
    hit.busy = true; paintResults();
    let body;
    try {
      body = await fetchJSON("api/games/resolve-link", { json: { url: hit.linkUrl } });
    } catch (e) {
      hit.busy = false; hit.err = apiErrorMessage(e, "couldn’t read that page");
      if (mine === seq) paintResults();
      return;
    }
    if (mine !== seq) return;
    const full = { ...body.result, linkUrl: hit.linkUrl };
    Object.keys(hit).forEach((k) => delete hit[k]);
    Object.assign(hit, full);
    choose(hit);
  };

  const paintResults = () => {
    const g = st.groups;
    if (!g) { results.innerHTML = ""; return; }
    st.hits = AG_SOURCES.flatMap(([src]) => g[src].hits);
    const pending = AG_SOURCES.filter(([src]) => g[src].state === "loading").map(([, label]) => label);
    const failed = AG_SOURCES.filter(([src]) => g[src].state === "error").map(([, label]) => label);
    const tail = pending.length ? `<div class="muted ag-pending">${icon("i-search", 12)} ${esc(pending.join(", "))}…</div>`
      : !st.hits.length ? `<div class="muted">No results.
          <button type="button" class="linkbtn" id="agManual">Fill in myself</button></div>` : "";
    results.innerHTML = st.hits.map((h, i) => addHitHtml(h, i, { on: h === st.hit })).join("") + tail
      + (failed.length ? `<div class="muted ag-pending">${esc(failed.join(", "))} didn’t answer.</div>` : "");
    results.querySelectorAll(".ed-hit").forEach((b) => { b.onclick = () => pick(st.hits[+b.dataset.i]); });
    const manual = results.querySelector("#agManual");
    if (manual) manual.onclick = () => setMode("custom", { title: st.term });
  };

  const search = () => {
    const term = q.value.trim();
    if (term.length < 2) return;
    if (/^https?:\/\//i.test(term)) return lookup(term);
    const mine = ++seq;
    st.term = term; st.hit = null;
    st.groups = Object.fromEntries(AG_SOURCES.map(([src]) => [src, { state: "loading", hits: [] }]));
    paintResults();
    AG_SOURCES.forEach(([src, label]) => {
      fetchJSON(`api/games/search?q=${encodeURIComponent(term)}&source=${src}`)
        .then((body) => {
          if (mine !== seq) return;
          st.groups[src] = { state: "done", hits: (body.results || []).slice(0, src === "igdb" ? 10 : AG_PER_SOURCE)
            .map((r) => ({ ...r, source: src, sourceLabel: r.sourceLabel || label })) };
          paintResults();
        })
        .catch(() => { if (mine === seq) { st.groups[src] = { state: "error", hits: [] }; paintResults(); } });
    });
  };

  // A pasted game page: resolved straight away, and picked.
  const lookup = async (link) => {
    const mine = ++seq;
    st.groups = null; st.hit = null;
    results.innerHTML = `<div class="skel skel-line"></div>`;
    let body;
    try {
      body = await fetchJSON("api/games/resolve-link", { json: { url: link } });
    } catch (e) {
      if (mine === seq) results.innerHTML = `<div class="muted">${esc(apiErrorMessage(e, e.status ? "that link didn’t resolve" : String(e.message || e)))}</div>`;
      return;
    }
    if (mine !== seq) return;
    const hit = { ...body.result, linkUrl: link };
    st.groups = Object.fromEntries(AG_SOURCES.map(([src]) => [src, { state: "done", hits: [] }]));
    (st.groups[hit.source] || st.groups.igdb).hits.push(hit);
    choose(hit);
  };

  const setMode = (mode, seed) => {
    st.mode = mode;
    m.body.querySelectorAll("[data-ag-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.agMode === mode)));
    $m("#agLink").hidden = mode !== "link";
    const gh = $m("#agGameH");
    if (mode === "custom") {
      gh.hidden = false; gh.textContent = "The game";
      paintFields({ ...fieldValues(), ...(seed || {}) }, {}, "");
    } else if (st.hit) {
      choose(st.hit);
    } else {
      gh.hidden = true;
      formHost.innerHTML = "";
    }
  };

  m.body.querySelectorAll("[data-ag-mode]").forEach((b) => { b.onclick = () => setMode(b.dataset.agMode); });
  m.body.querySelectorAll("[data-ag-kind]").forEach((b) => { b.onclick = () => setKind(b.dataset.agKind); });
  wirePickOrType(m.body, (name) => { if (name === "platform") checkDup(); });
  $m("#agCancel").onclick = m.close;
  $m("#agGo").onclick = search;
  q.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } };

  $m("#agSave").onclick = async () => {
    err.hidden = true;
    const platform = val("platform");
    if (!val("title")) return fail("Give it a title.");
    if (!platform) return fail("Pick a platform.");
    const num = (n) => { const v = val(n); return v === "" ? null : +v; };
    const text = (n) => val(n) || null;
    const checked = (n) => !!($m(`[name="${n}"]`) || {}).checked;
    const pct = num("rating");
    if (pct !== null && !(pct >= 0 && pct <= 100)) return fail("A rating is 0 to 100.");
    const order = st.order, sheet = sheetName();
    const fields = order ? {
      title: text("title"), vendor: text("vendor"), format: text("format"), price: num("price"),
      orderedDate: text("orderedDate"), status: text("status"), estimatedRelease: text("estimatedRelease"),
    } : {
      title: text("title"), releaseDate: text("releaseDate"), releaseYear: num("releaseYear"),
      genre: text("genre"), franchise: text("franchise"), publisher: text("publisher"),
      developer: text("developer"), releaseRegion: text("releaseRegion"),
      format: text("format"), condition: text("condition"),
      purchasePrice: num("purchasePrice"), datePurchased: text("datePurchased"),
      dateAdded: text("dateAdded"), playingStatus: text("playingStatus"),
      priority: text("priority"), completionTime: num("completionTime"), notes: text("notes"),
      owned: checked("owned"), completed: checked("completed"), wishlisted: checked("wishlisted"),
      // The sheet stores a 0..1 fraction; the form asks for the percent you'd say out loud.
      rating: pct == null ? null : pct / 100,
    };
    const linked = st.mode === "link" ? st.hit : null;
    const save = $m("#agSave");
    save.disabled = true; save.textContent = "Adding…";
    let body;
    try {
      body = await fetchJSON("api/games", { json: {
        igdbId: linked && linked.igdbId ? linked.igdbId : null,
        linkUrl: linked && !linked.igdbId && linked.linkUrl ? linked.linkUrl : null,
        platform, sheet, fields } });
    } catch (e) {
      save.disabled = false; save.textContent = order ? "Add the order" : "Add to library";
      return fail(e.status ? apiErrorMessage(e, "That didn’t go in.") : "You’re offline, so nothing was saved.");
    }
    // Put it in the live dataset so it's searchable and faceted without a reload,
    // shaped exactly like the row the server injected.
    const row = { ...body.fields, _rowId: body.rowId, _added: true, _k: body.matchKey };
    (DATA.sheets[sheet] || (DATA.sheets[sheet] = { columns: [], rows: [] })).rows.push(row);
    if (body.counts) { EDIT_COUNTS = body.counts; editsPaintBadge(); }
    m.close();
    renderAll();
    showToast(order ? "Order added" : "Added", "i-check");
    // Straight into its drawer: the next thing you want is to see what came back.
    openDrawer(row, sheet);
  };

  q.focus();
  if (prefill) search();
}

/* ---- pending edits ------------------------------------------------------ */
function openPendingEdits() {
  if (!IS_ADMIN) return;
  const m = editsModal("Pending edits", `<div class="muted">Loading…</div>`, "ed-wide");
  const render = async () => {
    let body;
    try {
      body = await fetchJSON("api/edits");
    } catch (err) {
      m.body.innerHTML = `<div class="muted">${esc(apiErrorMessage(err, err.status ? "couldn’t load" : String(err.message || err)))}</div>`;
      return;
    }
    EDIT_COUNTS = body.counts || EDIT_COUNTS;
    editsPaintBadge();
    const titleOf = (sheet, key) => {
      const r = rowForEditKey(sheet, key);
      if (!r) return key;
      const t = r.title || r.game || key;
      // A playthrough edit says which run: the finish date is in its key.
      const run = sheet === "completed" && key.includes("@") ? fmtDate(r.date) : null;
      return [t, r.platform, run].filter(Boolean).join(" · ");
    };
    const labelOf = (sheet, col) => {
      const cols = ((DATA.sheets[sheet] || {}).columns) || [];
      const c = cols.find((x) => x.key === col);
      return c ? c.label : col;
    };
    const typeOf = (sheet, col) => {
      const cols = ((DATA.sheets[sheet] || {}).columns) || [];
      const c = cols.find((x) => x.key === col);
      return c ? c.type : "text";
    };
    const show = (sheet, col, v) =>
      v === null || v === undefined ? `<span class="muted">(empty)</span>` : fmtCell(v, typeOf(sheet, col));

    const conflicts = body.fields.filter((f) => f.state === "conflict");
    const orphans = body.fields.filter((f) => f.state === "orphan");
    const plain = body.fields.filter((f) => f.state === "pending");

    const fieldRow = (f) => `<div class="ed-pend" data-sheet="${esc(f.sheet)}"
        data-key="${esc(f.matchKey)}" data-col="${esc(f.column)}">
      <div class="ed-pend-t"><b>${esc(titleOf(f.sheet, f.matchKey))}</b>
        <em>${esc(labelOf(f.sheet, f.column))}</em></div>
      <div class="ed-pend-v">
        ${f.state === "conflict"
          ? `<span class="ed-vs"><span>sheet now</span>${show(f.sheet, f.column, f.sheetValue)}</span>
             <span class="ed-vs"><span>yours</span>${show(f.sheet, f.column, f.value)}</span>`
          : `<span class="ed-vs"><span>was</span>${show(f.sheet, f.column, f.base)}</span>
             <span class="ed-vs"><span>now</span>${show(f.sheet, f.column, f.value)}</span>`}
        ${f.sheetCode ? `<span class="ed-code" title="What to type into the spreadsheet cell">type <b>${esc(f.sheetCode)}</b></span>` : ""}
      </div>
      <div class="ed-pend-a">
        ${f.state === "conflict" ? `<button class="linkbtn" data-keep>Keep mine</button>` : ""}
        <button class="linkbtn danger" data-drop>${f.state === "conflict" ? "Take the sheet’s" : "Discard"}</button>
      </div></div>`;

    const addedRow = (a) => {
      const fields = a.fields || {};
      const title = fields.title || fields.game || a.rowId;
      const enriched = (typeof ENRICH !== "undefined" && a.matchKey && ENRICH[a.matchKey]) || {};
      const igdbUrl = a.igdbUrl || enriched.url
        || `https://www.igdb.com/search?type=1&q=${encodeURIComponent(title)}`;
      const metadata = [
        ["Platform", fields.platform],
        ["Release date", fields.releaseDate || fields.releaseYear],
        ["Developer", fields.developer],
        ["Publisher", fields.publisher],
        ["Franchise / series", fields.franchise],
        ["Genre", fields.genre],
      ];
      return `<div class="ed-pend ed-pend-added" data-row="${esc(a.rowId)}">
      <div class="ed-pend-t"><b>${esc(title)}</b>
        <em>New spreadsheet row · ${Object.keys(fields).length} cells</em></div>
      <div class="ed-pend-v ed-pend-meta">${metadata.map(([label, value]) =>
        `<span><small>${esc(label)}</small><b>${value == null || value === "" ? "—" : esc(value)}</b></span>`).join("")}
        ${a.igdbId ? `<span><small>Source</small><a class="ed-igdb" href="${esc(igdbUrl)}"
          target="_blank" rel="noopener">IGDB ${esc(a.igdbId)} ↗</a></span>` : ""}</div>
      <div class="ed-pend-a"><button class="linkbtn" data-open>Open</button>
        <button class="linkbtn danger" data-unadd>Discard</button></div></div>`;
    };

    const section = (title, hint, html) => !html ? "" :
      `<h4 class="ed-h">${esc(title)}</h4><p class="ce-note">${hint}</p>${html}`;

    m.body.innerHTML =
      (body.fields.length || body.added.length
        ? `<p class="ce-note">Nothing here has been written to the workbook. Type it into the
             spreadsheet when you’re next in it. Each edit drops off this list by itself once
             the sheet matches.</p>`
        : `<p class="ce-note">Nothing staged. Everything on the site matches the spreadsheet.</p>`)
      + section("Conflicts", "The spreadsheet changed under these after you edited them here, so the sheet is winning. Keep yours to re-apply it over the new value.", conflicts.map(fieldRow).join(""))
      + section("Edits", "Staged cell changes, newest first.", plain.map(fieldRow).join(""))
      + section("Orphans", "The row these belonged to is no longer in the sheet. It was renamed, moved to another platform or deleted.", orphans.map(fieldRow).join(""))
      + section("Added games", "Rows that exist only here. They step aside automatically once the same game turns up in the sheet.", body.added.filter((a) => !a.retiredAt).map(addedRow).join(""));

    m.body.querySelectorAll(".ed-pend[data-col]").forEach((el) => {
      const { sheet, key, col } = el.dataset;
      const drop = el.querySelector("[data-drop]");
      if (drop) drop.onclick = async () => { drop.disabled = true; await editDrop(sheet, key, col); render(); };
      const keep = el.querySelector("[data-keep]");
      if (keep) keep.onclick = async () => {
        // Re-stage the same value. The server reads the sheet's CURRENT value as the
        // new base, so the conflict is resolved by accepting it as the starting point.
        const row = rowForEditKey(sheet, key);
        const f = body.fields.find((x) => x.matchKey === key && x.column === col && x.sheet === sheet);
        if (!row || !f) return;
        keep.disabled = true;
        await editPost(row, col, f.value, sheet, { key });
        render();
      };
    });
    m.body.querySelectorAll(".ed-pend[data-row]").forEach((el) => {
      const rowId = el.dataset.row;
      el.querySelector("[data-unadd]").onclick = async () => {
        if (!confirm("Discard this staged game?")) return;
        await editsDiscardAdded(rowId);
        render();
      };
      el.querySelector("[data-open]").onclick = () => {
        const pending = body.added.find((a) => a.rowId === rowId);
        if (!pending) return;
        const rows = (((DATA.sheets[pending.sheet] || {}).rows) || []);
        const row = rows.find((r) => r._rowId === rowId)
          || rows.find((r) => pending.matchKey && r._k === pending.matchKey)
          || { ...pending.fields, _rowId: rowId, _added: true, _k: pending.matchKey,
               _igdbId: pending.igdbId };
        m.close();
        openDrawer(row, pending.sheet || "games", false,
          { label: "Pending edits", open: openPendingEdits });
      };
    });
  };
  render();
}
