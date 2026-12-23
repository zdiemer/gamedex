"use strict";

// UI components for scan.js: "do I own this?" by barcode (#57). State, the camera and
// fetching stay in that module; these only turn its state into markup.

/**
 * @component Render the barcode scan dialog's shell: viewfinder, typed-digits form and answer area.
 * @param {Object} options - Shell options.
 * @param {boolean} options.camera - True when this browser can read barcodes from the camera; false shows only the digits form with a note.
 * @returns {string} Dialog inner HTML for openUiDialog (family "modal").
 * @requires escapeHtml, icon; .scan-* styles in style.css.
 * @events Caller wires #scanForm submit, #scanCode input and the [data-scan-*] buttons rendered into #scanAnswer.
 * @cleanup No resources; the caller stops the camera stream when the dialog closes.
 * @escaping Static markup only.
 * @example
 * openUiDialog({ html: scanDialogHtml({ camera: "BarcodeDetector" in window }), label: "Scan a barcode" });
 */
function scanDialogHtml({ camera }) {
  return `<h3 class="scan-h">${icon("i-barcode", 18)} Do I own this?</h3>
    ${camera
      ? `<div class="scan-view" id="scanView"><video id="scanVideo" playsinline muted></video>
           <div class="scan-aim" aria-hidden="true"></div>
           <p class="scan-hint" id="scanHint">Point the camera at the barcode.</p></div>`
      : `<p class="scan-note">This browser can't read barcodes with the camera. Type the numbers under the bars instead.</p>`}
    <form class="scan-form" id="scanForm" autocomplete="off">
      <label class="scan-lbl" for="scanCode">${camera ? "Or type the barcode" : "Barcode"}</label>
      <div class="scan-row">
        <input id="scanCode" inputmode="numeric" pattern="[0-9 ]*" maxlength="16" placeholder="e.g. 045496870010" />
        <button type="submit" class="btn">Look up</button>
      </div>
    </form>
    <div class="scan-answer" id="scanAnswer" aria-live="polite"></div>`;
}

/**
 * @component Render a one-line status note in the scan dialog (looking up, errors, empty picker).
 * @param {string} msg - Plain text.
 * @param {Object} [options={}] - Note options.
 * @param {string} [options.tag="p"] - "p" for the answer area, "li" inside a .scan-cands list.
 * @returns {string} A .scan-note element.
 * @requires escapeHtml; .scan-note styles.
 * @events None.
 * @cleanup None.
 * @escaping msg is escaped.
 * @example
 * host.innerHTML = scanNoteHtml("Looking up 045496870010…");
 */
function scanNoteHtml(msg, { tag = "p" } = {}) {
  const t = tag === "li" ? "li" : "p";
  return `<${t} class="scan-note">${escapeHtml(String(msg ?? ""))}</${t}>`;
}

/**
 * @component Render the status chips for one game in your collection (Owned / Tracked / Completed / On order).
 * @param {Object} st - Ownership summary: {owned, tracked, completed, onorder} booleans.
 * @returns {string} Chip HTML using the global search's .s-chip styles; empty when nothing applies.
 * @requires .s-chip styles (global search).
 * @events None.
 * @cleanup None.
 * @escaping Static labels only.
 * @example
 * scanChipsHtml({ owned: true, completed: true });
 */
function scanChipsHtml(st) {
  const chips = [];
  if (st.owned) chips.push(`<span class="s-chip owned">Owned</span>`);
  else if (st.tracked) chips.push(`<span class="s-chip tracked">Tracked</span>`);
  if (st.completed) chips.push(`<span class="s-chip done">Completed</span>`);
  if (st.onorder) chips.push(`<span class="s-chip order">On order</span>`);
  return chips.length ? `<div class="s-chips">${chips.join("")}</div>` : "";
}

/**
 * @component Render one possible game for a scanned barcode, with a button to teach it.
 * @param {Object} c - {k, title, platform} for the game.
 * @param {Object} st - Ownership summary for scanChipsHtml.
 * @param {string} [action="It's this one"] - Button label.
 * @returns {string} A .scan-cand row with a [data-scan-learn] button carrying the match key.
 * @requires escapeHtml, scanChipsHtml; .scan-cand styles.
 * @events Caller handles clicks on [data-scan-learn] (value: match key).
 * @cleanup None.
 * @escaping Title, platform, key and label are escaped.
 * @example
 * scanCandidateHtml({ k: "halo2|xbox|2004", title: "Halo 2", platform: "Xbox" }, { owned: true });
 */
function scanCandidateHtml(c, st, action = "It's this one") {
  return `<li class="scan-cand">
      <div class="scan-cand-t"><b>${escapeHtml(c.title || "Untitled")}</b>
        <span class="muted">${escapeHtml(c.platform || "")}</span>${scanChipsHtml(st)}</div>
      <button type="button" class="btn ghost" data-scan-learn="${escapeHtml(c.k)}">${escapeHtml(action)}</button>
    </li>`;
}

/**
 * @component Render the answer for one scanned barcode: the verdict, the matched game and the alternatives.
 * @param {Object} a - The /api/upc answer: {code, learned, status, product, query, platform, candidates, best}.
 * @param {function(string):Object} ownership - Match key to {row, sheet, owned, tracked, completed, onorder}.
 * @param {Object} [options={}] - View state.
 * @param {boolean} [options.picking=false] - Show the alternatives and the library picker even when there is a confident match.
 * @returns {string} Answer HTML for #scanAnswer.
 * @requires escapeHtml, posterCardHtml, scanChipsHtml, scanCandidateHtml; .scan-* styles.
 * @events Caller handles [data-scan-learn], [data-scan-forget], [data-scan-wrong], [data-scan-search], [data-scan-again], [data-scan-open] and #scanPick input.
 * @cleanup None.
 * @escaping Product titles, codes, queries and game fields are escaped; poster markup comes from posterCardHtml.
 * @example
 * host.innerHTML = scanAnswerHtml(answer, scanOwnership);
 */
function scanAnswerHtml(a, ownership, { picking = false } = {}) {
  const product = a.product
    ? `<p class="scan-product"><span class="muted">${escapeHtml(a.code)} ·</span> ${escapeHtml(a.product.title)}</p>`
    : `<p class="scan-product muted">${escapeHtml(a.code)}</p>`;
  const trouble = {
    unknown: "UPCitemdb doesn't know this barcode.",
    busy: "Too many lookups in a row. Try again in a minute.",
    quota: "Today's free lookups are used up. Try again tomorrow, or search by name.",
    error: "Couldn't reach UPCitemdb just now.",
  }[a.status];
  const best = a.best ? ownership(a.best) : null;
  let verdict;
  if (best && best.row) {
    const [cls, text] = best.owned ? ["is-yes", "You own this"]
      : best.onorder ? ["is-yes", "It's on order"]
      : best.completed ? ["is-maybe", "You've played it, but don't own a copy"]
      : ["is-maybe", "It's in your games, but not owned"];
    verdict = `<div class="scan-verdict ${cls}">${escapeHtml(text)}${a.learned ? ` <span class="scan-learned">remembered</span>` : ""}</div>
      ${posterCardHtml(best.row, { cls: "scan-card", attrs: `data-scan-open="${escapeHtml(a.best)}"`,
        note: scanChipsHtml(best) })}`;
  } else if (a.product) {
    const where = a.platform ? ` on ${escapeHtml(a.platform)}` : "";
    verdict = `<div class="scan-verdict is-no">Not in your collection${where}</div>`;
  } else {
    verdict = `<div class="scan-verdict is-maybe">${escapeHtml(trouble || "No answer for this barcode.")}</div>`;
  }
  const others = (a.candidates || []).filter((c) => c.k !== a.best);
  const showOthers = !a.best || picking;
  const list = showOthers && others.length
    ? `<h4 class="scan-sub">${a.best ? "Other games it could be" : "Closest in your collection"}</h4>
       <ul class="scan-cands">${others.map((c) => scanCandidateHtml(c, ownership(c.k))).join("")}</ul>` : "";
  const picker = showOthers
    ? `<label class="scan-lbl" for="scanPick">${a.best ? "Or pick it from your games" : "In your collection under another name? Pick it"}</label>
       <input id="scanPick" type="search" placeholder="Search your games and orders…" autocomplete="off" />
       <ul class="scan-cands" id="scanPicked"></ul>` : "";
  const acts = [];
  if (a.best && !picking) acts.push(`<button type="button" class="btn ghost" data-scan-wrong>Not this game?</button>`);
  if (a.learned) acts.push(`<button type="button" class="btn ghost" data-scan-forget>Forget this barcode</button>`);
  if (a.query) acts.push(`<button type="button" class="btn ghost" data-scan-search="${escapeHtml(a.query)}">Search “${escapeHtml(a.query)}”</button>`);
  acts.push(`<button type="button" class="btn" data-scan-again>Scan another</button>`);
  return `${product}${verdict}${list}${picker}<div class="scan-acts">${acts.join("")}</div>`;
}

/**
 * @component Paint the scan dialog's answer area: a note, an answer, or nothing.
 * @param {Object|null} content - {note: string} for a status line, {answer, ownership, picking} for an answer, or null to clear.
 * @returns {void}
 * @requires #scanAnswer from scanDialogHtml; scanNoteHtml and scanAnswerHtml.
 * @events Caller's delegated listener on the dialog host keeps working across repaints.
 * @cleanup None; a missing #scanAnswer (dialog closed) is a no-op.
 * @escaping Delegates to scanNoteHtml / scanAnswerHtml.
 * @example
 * scanPaint({ note: "Looking up 045496870010…" });
 */
function scanPaint(content) {
  const host = document.getElementById("scanAnswer");
  if (!host) return;
  host.innerHTML = !content ? ""
    : content.answer ? scanAnswerHtml(content.answer, content.ownership, { picking: !!content.picking })
    : scanNoteHtml(content.note);
}

/**
 * @component Paint the library picker's results under "Pick it from your games".
 * @param {Array<Object>|null} rows - Sheet rows ({_k, title|game, platform}) best first; null clears the list; [] says nothing matched.
 * @param {function(string):Object} ownership - Match key to the summary scanChipsHtml reads.
 * @returns {void}
 * @requires #scanPicked from scanAnswerHtml; scanCandidateHtml, scanNoteHtml.
 * @events Rows carry [data-scan-learn]; the caller's delegated listener handles them.
 * @cleanup None; a missing #scanPicked is a no-op.
 * @escaping Delegates to scanCandidateHtml / scanNoteHtml.
 * @example
 * scanPaintPicked(rows.slice(0, 8), scanOwnership);
 */
function scanPaintPicked(rows, ownership) {
  const host = document.getElementById("scanPicked");
  if (!host) return;
  host.innerHTML = !rows ? ""
    : rows.length ? rows.map((r) => scanCandidateHtml({ k: r._k, title: r.title || r.game, platform: r.platform },
      ownership(r._k), "This one")).join("")
    : scanNoteHtml("Nothing in your games or orders matches.", { tag: "li" });
}
