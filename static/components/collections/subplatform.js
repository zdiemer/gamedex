"use strict";

// The Subplatform rule editor's markup. The table, its draft and the wiring live in
// subplatform.js; this paints them into a standard dialog (openUiDialog), with the shared
// criteria builder (pickGroupHtml) for each rule's tree.

// Open the dialog shell. Its body is painted by spPaintEditor on every repaint.
function spMountEditor(onClose, canDismiss) {
  return openUiDialog({
    className: "spx", panelClass: "spx-ce pk-scroll", label: "Subplatform rules", onClose, canDismiss,
    html: `<h3>Subplatform rules</h3>
      <p class="ce-note">How One Per Platform splits a platform · first match wins</p>
      <div class="spx-main"></div>`,
  });
}

function spPaintEditor(ed) {
  const main = ed.dialog && ed.dialog.host.querySelector(".spx-main");
  if (!main) return;
  // Keep the panel where it was scrolled to: a repaint is an edit, not a navigation.
  const panel = main.closest(".spx-ce");
  const top = panel ? panel.scrollTop : 0;
  main.innerHTML = spEditorHtml(ed);
  if (panel) panel.scrollTop = top;
}

function spEditorHtml(ed) {
  const st = ed.stats || { counts: [], samples: [], buckets: 0, none: 0 };
  const rows = ed.rules.map((r, i) => spRuleRowHtml(r, i, ed, st)).join("");
  return `<p class="spx-sum"><b>${ed.rules.length}</b> rules · <b>${st.buckets.toLocaleString()}</b> subplatforms
      ${st.none ? ` · <b>${st.none.toLocaleString()}</b> game${st.none !== 1 ? "s" : ""} in none` : ""}
      ${ed.dirty ? `<span class="pill">unsaved</span>` : ""}</p>
    <div class="spx-grid">
      <div class="spx-side">
        <ol class="spx-list">${rows}</ol>
        <button type="button" class="btn ghost spx-add" data-sp="add">${icon("i-plus", 12)} Add a rule after this one</button>
      </div>
      ${spRuleEditHtml(ed.rules[ed.sel], ed.sel, ed, st)}
    </div>
    <div class="spx-acts">
      <button type="button" class="btn ghost" data-sp="reset"
        title="Replace this table with the built-in one. Nothing is saved until Save.">Reset to defaults</button>
      <span class="spacer"></span>
      <button type="button" class="btn ghost" data-sp="cancel">Cancel</button>
      <button type="button" class="btn launch" data-sp="save">Save rules</button>
    </div>`;
}

function spRuleRowHtml(r, i, ed, st) {
  const n = st.counts[i] || 0;
  const ex = (st.samples[i] || []).slice(0, 2).join(" · ");
  const last = ed.rules.length - 1;
  return `<li class="spx-rule${i === ed.sel ? " on" : ""}">
    <button type="button" class="spx-pick" data-sp="sel" data-i="${i}"${i === ed.sel ? ` aria-current="true"` : ""}>
      <span class="spx-n">${i + 1}</span>
      <span class="spx-t"><b>${escapeHtml(r.name || "Untitled rule")}</b>
        <span class="muted">${escapeHtml(ex || "no games reach it")}</span></span>
      <span class="spx-cnt${n ? "" : " zero"}" title="Games this rule is the first match for">${n.toLocaleString()}</span>
    </button>
    <span class="spx-moves">
      <button type="button" class="spx-mv" data-sp="up" data-i="${i}" aria-label="Move rule ${i + 1} up"${i ? "" : " disabled"}>↑</button>
      <button type="button" class="spx-mv" data-sp="down" data-i="${i}" aria-label="Move rule ${i + 1} down"${i < last ? "" : " disabled"}>↓</button>
    </span>
  </li>`;
}

function spRuleEditHtml(r, i, ed, st) {
  const ex = st.samples[i] || [];
  const n = st.counts[i] || 0;
  const preview = n
    ? `${n.toLocaleString()} game${n !== 1 ? "s" : ""} in ${ex.length.toLocaleString()} bucket${ex.length !== 1 ? "s" : ""}:
       ${ex.slice(0, 6).map((k) => `<b>${escapeHtml(k)}</b>`).join(" · ")}${ex.length > 6 ? " …" : ""}`
    : "No game gets this far and matches. A rule above takes them first, or nothing matches.";
  return `<section class="spx-edit" aria-label="Rule ${i + 1}">
    <label class="spx-f"><span>Rule ${i + 1}</span>
      <input id="spName" type="text" value="${escapeHtml(r.name || "")}" maxlength="60" placeholder="What this rule is for"></label>
    <div class="spx-f"><span>Games that match</span>
      <div class="pick-builder" id="spBuilder">${pickGroupHtml(r.tree, [])}</div>
      <em>Only games no rule above has already taken.</em>
    </div>
    <div class="spx-f"><span>Bucket name</span>
      <ol class="spx-parts">${r.label.map((p, j) => spPartHtml(p, j, r.label.length, ed)).join("")}</ol>
      <div class="spx-padd">
        <button type="button" class="btn ghost" data-sp="padd" data-t="text">${icon("i-plus", 12)} Text</button>
        <button type="button" class="btn ghost" data-sp="padd" data-t="field">${icon("i-plus", 12)} Field</button>
        <button type="button" class="btn ghost" data-sp="padd" data-t="if">${icon("i-plus", 12)} Text, only if…</button>
      </div>
      <p class="spx-prev">${preview}</p>
    </div>
    <div class="spx-ruleacts">
      <button type="button" class="linkbtn danger" data-sp="del" data-i="${i}"${ed.rules.length > 1 ? "" : " disabled"}>Delete this rule</button>
    </div>
  </section>`;
}

const spOpt = (v, label, sel) =>
  `<option value="${escapeHtml(v)}"${v === sel ? " selected" : ""}>${escapeHtml(label)}</option>`;
// A select's options, keeping the current value even when the list no longer offers it.
const spOpts = (list, sel) =>
  (sel && !list.some((o) => o.key === sel) ? [{ key: sel, label: sel }, ...list] : list)
    .map((o) => spOpt(o.key, o.label, sel)).join("");

function spPartHtml(p, j, n, ed) {
  let body;
  if (p.t === "field") {
    const cols = ((DATA.sheets.games || {}).columns || [])
      .map((c) => ({ key: c.key, label: c.label }))
      .sort((a, b) => a.label.localeCompare(b.label, undefined, { sensitivity: "base" }));
    body = `<span class="spx-kind">Field</span>
      <select data-spp="${j}" data-k="f" aria-label="Field">${spOpts(cols, p.f)}</select>
      <input type="text" data-spp="${j}" data-k="or" value="${escapeHtml(p.or || "")}" placeholder="If blank…"
        title="Text to use when the cell is blank. Left empty, a blank cell leaves the game out of every bucket."
        aria-label="If the cell is blank, use">`;
  } else if (p.t === "if") {
    const w = p.when || { f: "", v: [], n: 0 };
    // The fields a builder offers by default (pickFields is the whole registry, retired
    // and context-only fields included).
    const fields = pickFields().filter((f) => !f.retired && !PICK_SKIP_FIELDS.has(f.key))
      .map((f) => ({ key: f.key, label: f.label }))
      .sort((a, b) => a.label.localeCompare(b.label, undefined, { sensitivity: "base" }));
    const vals = spFieldValuesCached(ed, w.f);
    body = `<span class="spx-kind">Text</span>
      <input type="text" data-spp="${j}" data-k="v" value="${escapeHtml(p.v || "")}" placeholder=" (VR)" aria-label="Text">
      <span class="spx-when">only if</span>
      <select data-spp="${j}" data-k="wf" aria-label="Condition field">${spOpts(fields, w.f)}</select>
      <select data-spp="${j}" data-k="wn" aria-label="Condition">${spOpt("is", "is", w.n ? "not" : "is")}${spOpt("not", "is not", w.n ? "not" : "is")}</select>
      <select data-spp="${j}" data-k="wv" aria-label="Condition value">${spOpts(vals, (w.v || [])[0] || "")}</select>`;
  } else {
    body = `<span class="spx-kind">Text</span>
      <input type="text" data-spp="${j}" data-k="v" value="${escapeHtml(p.v || "")}" placeholder=" (Retail)" aria-label="Text">`;
  }
  return `<li class="spx-part">${body}
    <span class="spx-moves">
      <button type="button" class="spx-mv" data-sp="pup" data-i="${j}" aria-label="Move part ${j + 1} earlier"${j ? "" : " disabled"}>↑</button>
      <button type="button" class="spx-mv" data-sp="pdown" data-i="${j}" aria-label="Move part ${j + 1} later"${j < n - 1 ? "" : " disabled"}>↓</button>
      <button type="button" class="spx-mv" data-sp="pdel" data-i="${j}" aria-label="Remove part ${j + 1}">✕</button>
    </span></li>`;
}
