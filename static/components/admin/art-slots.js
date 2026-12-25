/* The drawer's art slots (edit mode): a box's front, spine and back, each replaceable on
 * its own, plus the full scan underneath them. Painted from GET /api/shelf/art; static/
 * edits.js (wireArtSlots) fetches, picks and repaints. A pick saves at once: the picture is
 * a file on the server, not a cell waiting in the save bar. */

const AS_FACES = [["front", "Front"], ["spine", "Spine"], ["back", "Back"]];

// The platform's standard spine as a slot can show it: its brand colour with the title up
// the middle. The shelf draws the real thing (stdSpineHtml); a thumbnail only needs to say
// "this one is printed for you, not scanned".
function asStdSpineHtml(title, platform) {
  const base = typeof spineStyle === "function" ? spineStyle(platform).base : "var(--surface-3)";
  return `<span class="as-std" style="background:${esc(base)}"><span>${esc(title || "")}</span></span>`;
}

function asThumbHtml(face, img, opts) {
  const o = opts || {};
  if (!img) {
    return face === "spine" ? asStdSpineHtml(o.title, o.platform)
      : `<span class="as-none">${esc(o.empty || "No art")}</span>`;
  }
  return `<img src="${esc(img)}" alt="" loading="lazy" decoding="async"${o.blur ? ' class="as-blur"' : ""}>`;
}

/**
 * @component Render a box's art slots: Front, Spine, Back and Full scan tiles, and the
 *   picker for the open slot.
 * @param {Object|null} art - GET /api/shelf/art: {faces: {front|spine|back: {now, img, blur,
 *   options, printings}}, scan: {from, label}}; null paints ui.msg (loading or an error).
 * @param {Object} [ui={}] - View state.
 * @param {string} [ui.open=""] - The slot whose picker is open ("front", "spine", "back").
 * @param {boolean} [ui.physical=true] - false shows the front alone (a digital game's cover).
 * @param {string} [ui.title=""] - The game's title, for the standard spine.
 * @param {string} [ui.platform=""] - The sheet's platform name, for the standard spine.
 * @param {Object[]} [ui.printings] - Other ScreenScraper printings of the open face, once loaded.
 * @param {boolean} [ui.busy=false] - A pick is saving: options are disabled.
 * @param {string} [ui.msg=""] - A status line under the picker.
 * @returns {string} The section's inner HTML.
 * @requires esc, spineStyle (optional), the .as-* styles in style.css.
 * @events Buttons carry data-as-face (open a slot), data-as-src (pick a source),
 *   data-as-auto (back to automatic), data-as-upload (file input), data-as-printings,
 *   data-as-scan and data-as-close; static/edits.js wireArtSlots handles them.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Labels, hints, titles and image URLs are escaped.
 * @example
 * host.innerHTML = artSlotsHtml(art, { open: "spine", title: "Chrono Trigger", platform: "SNES" });
 */
function artSlotsHtml(art, ui) {
  const u = ui || {};
  if (!art) return `<p class="muted as-load" role="status">${esc(u.msg || "Loading the art…")}</p>`;
  const physical = u.physical !== false;
  const faces = art.faces || {};
  const thumbOpts = { title: u.title, platform: u.platform };
  const tiles = AS_FACES.filter(([f]) => physical || f === "front").map(([f, name]) => {
    const s = faces[f] || { now: { label: "" } };
    return `<button type="button" class="as-tile as-${f}${u.open === f ? " on" : ""}" data-as-face="${f}"
        aria-expanded="${u.open === f}" aria-controls="asPick">
      <span class="as-thumb">${asThumbHtml(f, s.img, { ...thumbOpts, blur: s.blur })}</span>
      <b>${physical ? esc(name) : "Cover"}</b>
      <small>${s.now.picked ? `<i class="ql-dot" title="Picked by you"></i><span class="as-sr">Picked by you: </span>` : ""}${esc(s.now.label || "")}</small>
    </button>`;
  }).join("");
  const scan = art.scan || { label: "None" };
  const scanTile = physical ? `<button type="button" class="as-tile as-scan" data-as-scan>
      <span class="as-thumb"><span class="as-none">${icon("i-layers", 18)}</span></span>
      <b>Full scan</b><small>${esc(scan.label || "None")}</small>
    </button>` : "";
  return `<div class="as-slots${physical ? "" : " solo"}">${tiles}${scanTile}</div>
    ${u.open && faces[u.open] ? artPickerHtml(u.open, faces[u.open], u) : ""}`;
}

/**
 * @component Render the picker for one art slot: its candidate sources as picture cards,
 *   an upload card, other ScreenScraper printings and a way back to automatic.
 * @param {string} face - "front", "spine" or "back".
 * @param {Object} slot - That face's entry from GET /api/shelf/art.
 * @param {Object} [ui={}] - As artSlotsHtml: title, platform, printings, busy, msg.
 * @returns {string} Picker HTML (#asPick).
 * @requires esc, icon, the .as-* styles.
 * @events As artSlotsHtml.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Labels, hints and image URLs are escaped.
 * @example
 * artPickerHtml("front", art.faces.front, { printings: [] });
 */
function artPickerHtml(face, slot, ui) {
  const u = ui || {};
  const now = slot.now || {};
  const dis = u.busy ? " disabled" : "";
  const card = (o, current) => `<button type="button" class="as-opt${current ? " on" : ""}"
      data-as-src="${esc(o.from)}" aria-pressed="${current}"${dis}>
      <span class="as-thumb">${asThumbHtml(face, o.img, { title: u.title, platform: u.platform, empty: "Loading…" })}</span>
      <b>${esc(o.label)}</b><small>${esc(o.hint || "")}</small></button>`;
  const picked = !!now.picked;
  const opts = (slot.options || []).map((o) => card(o, picked ? now.from === o.from : !picked && now.from === o.from && o.from !== "printing"));
  // The printing chosen automatically is already the ScreenScraper card above.
  const prints = (u.printings || []).filter((p) => !p.current).map((p) => card({ from: p.from,
    label: p.label, hint: "another printing", img: p.img },
    picked && now.from === "printing" && now.label === p.label));
  const name = { front: "front", spine: "spine", back: "back" }[face] || face;
  return `<div class="as-pick" id="asPick" role="region" aria-label="Replace the ${esc(name)}">
    <div class="as-pick-h"><b>Replace the ${esc(name)}</b>
      <button type="button" class="sh-btn" data-as-close>Close</button></div>
    <div class="as-opts as-opts-${face}">
      ${opts.join("")}${prints.join("")}
      <label class="as-opt as-up${u.busy ? " busy" : ""}"><input type="file" accept="image/*" data-as-upload hidden${dis}>
        <span class="as-thumb"><span class="as-none">${icon("i-plus", 18)}</span></span>
        <b>Upload a picture</b><small>just this ${esc(name)}</small></label>
    </div>
    <div class="as-pick-f">
      ${slot.printings && !u.printings ? `<button type="button" class="sh-btn" data-as-printings${dis}>Other printings on ScreenScraper</button>` : ""}
      ${picked ? `<button type="button" class="sh-btn" data-as-auto${dis}>Back to automatic</button>` : ""}
      <span class="as-msg muted" role="status">${esc(u.msg || (face === "front"
        ? "Need to crop it, or line up a whole wrap? Use Full scan." : ""))}</span>
    </div>
  </div>`;
}

/**
 * @component Paint the art slots into their section.
 * @param {Element} host - The #deArt section's slot host.
 * @param {Object} art - GET /api/shelf/art.
 * @param {Object} [ui={}] - As artSlotsHtml.
 * @returns {void}
 * @requires artSlotsHtml.
 * @events None; wireArtSlots delegates clicks on the host.
 * @cleanup Replaces the host's markup.
 * @escaping As artSlotsHtml.
 * @example
 * paintArtSlots(body.querySelector("#deArtHost"), art, state);
 */
function paintArtSlots(host, art, ui) {
  host.innerHTML = artSlotsHtml(art, ui);
}

/**
 * @component The art section's frame in the edit form, before its data arrives.
 * @param {Object} row - The copy being edited (its format decides box or cover).
 * @returns {string} Section HTML with an empty #deArtHost.
 * @requires esc.
 * @events None.
 * @cleanup No listeners or resources are allocated by the builder.
 * @escaping Static text only.
 * @example
 * html += artSectionHtml(row);
 */
function artSectionHtml(row) {
  const physical = /^(physical|both)$/i.test(String((row && row.format) || "").trim());
  return `<section class="de-sec de-art" id="deArt" data-physical="${physical}">
    <h3>${physical ? "Box art" : "Cover"} <span class="muted">· a pick saves straight away</span></h3>
    <div id="deArtHost"><p class="muted as-load">Loading the art…</p></div>
  </section>`;
}
