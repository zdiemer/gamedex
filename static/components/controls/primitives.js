"use strict";

// Shared controls. Escape labels and attributes; callers own actions and state.

/**
 * @component Render a text action button; use an anchor for navigation.
 * @param {string|number} label - Visible text; nullish values become an empty label.
 * @param {Object} [options={}] - Optional button attributes.
 * @param {string} [options.id=""] - Unique ID for caller wiring.
 * @param {"default"|"ghost"|"danger"} [options.variant="default"] - Unknown variants throw TypeError.
 * @param {boolean} [options.disabled=false] - Native disabled state.
 * @param {string} [options.title=""] - Optional tooltip.
 * @param {Object<string,*>} [options.data={}] - data-* suffixes and values for delegated wiring of repeated buttons, where an ID can't be unique; keys must match /^[a-z][a-z0-9-]*$/ (invalid keys throw TypeError).
 * @returns {string} HTML for a type="button" control.
 * @requires escapeHtml from foundations/core.js; shared .btn styles.
 * @events None. The caller owns state and event wiring.
 * @cleanup No resources or listeners are allocated; the caller owns any inserted DOM.
 * @escaping Text and attribute values are escaped; do not pass markup as labels.
 * @example
 * host.innerHTML = buttonHtml("Save", { id: "save", disabled: busy });
 * host.querySelector("#save").onclick = save;
 * @example
 * list.innerHTML = rows.map((r) => buttonHtml("Edit", { data: { "row-edit": r.id } })).join("");
 */
function buttonHtml(label, { id = "", variant = "default", disabled = false, title = "", data = {} } = {}) {
  const variants = { default: "btn", ghost: "btn ghost", danger: "btn danger" };
  if (!Object.hasOwn(variants, variant)) throw new TypeError(`Unknown button variant: ${variant}`);
  const attrs = Object.entries(data).map(([key, value]) => {
    if (!/^[a-z][a-z0-9-]*$/.test(key)) throw new TypeError(`Invalid button data key: ${key}`);
    return ` data-${key}="${escapeHtml(String(value))}"`;
  }).join("");
  return `<button type="button" class="${variants[variant]}"${id ? ` id="${escapeHtml(String(id))}"` : ""}${title ? ` title="${escapeHtml(String(title))}"` : ""}${attrs}${disabled ? " disabled" : ""}>${escapeHtml(String(label ?? ""))}</button>`;
}

/**
 * @component Render metadata or a delegated facet chip.
 * @param {string|number} value - Chip text and facet value; nullish values become empty.
 * @param {Object} [options={}] - Chip options.
 * @param {string} [options.facet=""] - Facet key; empty renders a non-interactive span.
 * @returns {string} Chip span, with data-fk/data-fv when a facet is provided.
 * @requires escapeHtml; .chip styles; app facet delegation for interactive chips.
 * @events Facet clicks are handled by app delegation, not this builder.
 * @cleanup No resources or listeners are allocated; the caller owns any inserted DOM.
 * @escaping Text and attribute values are escaped; do not pass markup as labels.
 * @example
 * chipHtml("Adventure", { facet: "genre" });
 */
function chipHtml(value, { facet = "" } = {}) {
  const text = escapeHtml(String(value ?? ""));
  return facet
    ? `<span class="chip facet-link" data-fk="${escapeHtml(String(facet))}" data-fv="${text}">${text}</span>`
    : `<span class="chip">${text}</span>`;
}

/**
 * @component Wrap a collection of metadata or facet chips.
 * @param {Array<string|number>|null} arr - Chip values; absent or empty returns an empty string.
 * @param {string} [fk] - Optional facet key shared by every chip.
 * @returns {string} A .chips wrapper or an empty string.
 * @requires chipHtml from this file.
 * @events Delegated facet behavior is inherited from chipHtml.
 * @cleanup No resources or listeners are allocated; the caller owns any inserted DOM.
 * @escaping Text and attribute values are escaped; do not pass markup as labels.
 * @example
 * chips(["Adventure", "Puzzle"], "genre");
 */
function chips(arr, fk) {
  return arr && arr.length
    ? `<div class="chips">${arr.map((value) => chipHtml(value, { facet: fk })).join("")}</div>` : "";
}

/**
 * @component Render an empty-results message with an optional action.
 * @param {string} title - Main message.
 * @param {string} hint - Supporting message.
 * @param {string|null} [action] - Action label; omitted or empty hides the button.
 * @param {Object} [options={}] - Action options.
 * @param {string} [options.actionId="emptyAction"] - Use a unique ID when multiple empty states coexist.
 * @returns {string} Empty-state HTML.
 * @requires icon, escapeHtml, buttonHtml; i-library sprite symbol and .empty styles.
 * @events None. The caller owns state and event wiring.
 * @cleanup No resources or listeners are allocated; the caller owns any inserted DOM.
 * @escaping Text and attribute values are escaped; do not pass markup as labels.
 * @example
 * host.innerHTML = emptyState("No games", "Try another filter.", "Reset", { actionId: "resetFilters" });
 * host.querySelector("#resetFilters").onclick = resetFilters;
 */
function emptyState(title, hint, action, { actionId = "emptyAction" } = {}) {
  return `<div class="empty">
    <div class="empty-art">${icon("i-library", 40)}</div>
    <h3>${escapeHtml(String(title ?? ""))}</h3>
    <p>${escapeHtml(String(hint ?? ""))}</p>
    ${action ? buttonHtml(action, { id: actionId }) : ""}
  </div>`;
}

// The value a pick-or-type dropdown's "Other…" option carries; never a real value.
const PICK_OTHER = "__pick-other__";

/**
 * @component Render a dropdown of known values that can switch to a text box for a new one.
 * @param {string} name - The form name; the select holds it, or the text box once "Other…" is picked.
 * @param {Array<string|{label:string,values:string[]}>} values - Options in order; an object is an optgroup.
 *   Blanks and repeats are dropped (the first occurrence wins).
 * @param {Object} [options={}] - Display state.
 * @param {string} [options.value=""] - Selected value; one not in the list is added as the first option.
 * @param {boolean} [options.blank=true] - Start with an empty option.
 * @param {string} [options.placeholder=""] - Placeholder for the text box.
 * @returns {string} A select and a hidden text box, to sit inside the field's label.
 * @requires escapeHtml from foundations/core.js; wirePickOrType on the inserted DOM; .ed-f styles.
 * @events wirePickOrType swaps the name to the text box on "Other…" and back when it is left empty.
 * @cleanup No resources are allocated; listeners live on the inserted nodes.
 * @escaping Values, labels and the placeholder are escaped.
 * @example
 * host.innerHTML = `<label class="ed-f"><span>Vendor</span>${pickOrTypeHtml("vendor", vendors)}</label>`;
 * wirePickOrType(host, () => validate());
 */
function pickOrTypeHtml(name, values, { value = "", blank = true, placeholder = "" } = {}) {
  const seen = new Set(value ? [] : [""]);
  const opt = (v) => {
    const s = String(v ?? "");
    if (!s || seen.has(s)) return "";
    seen.add(s);
    return `<option value="${escapeHtml(s)}"${s === value ? " selected" : ""}>${escapeHtml(s)}</option>`;
  };
  const known = values.flatMap((v) => (v && typeof v === "object" ? v.values : [v])).map(String);
  const body = (value && !known.includes(value) ? opt(value) : "") + values.map((v) => {
    if (!v || typeof v !== "object") return opt(v);
    const inner = v.values.map(opt).join("");
    return inner ? `<optgroup label="${escapeHtml(v.label)}">${inner}</optgroup>` : "";
  }).join("");
  const n = escapeHtml(name);
  return `<select name="${n}" data-pot="${n}">${blank ? `<option value=""${value ? "" : " selected"}></option>` : ""}${body}
      <option value="${PICK_OTHER}">Other…</option></select>
    <input data-pot-text="${n}" hidden autocomplete="off" placeholder="${escapeHtml(placeholder)}">`;
}

/**
 * @component Wire every pick-or-type dropdown under a root.
 * @param {Element} root - Holds controls rendered by pickOrTypeHtml.
 * @param {Function} [onChange] - Called with the form name after any pick or edit.
 * @returns {void}
 * @requires Markup from pickOrTypeHtml.
 * @events "Other…" hides the select, names and focuses the text box; leaving it empty goes back to the list.
 * @cleanup Listeners are on the controls and go with them.
 * @escaping Reads values only; writes no markup.
 * @example
 * wirePickOrType(dialog.body, (name) => name === "platform" && checkDup());
 */
function wirePickOrType(root, onChange) {
  root.querySelectorAll("select[data-pot]").forEach((sel) => {
    const name = sel.dataset.pot;
    const text = root.querySelector(`[data-pot-text="${name}"]`);
    if (!text) return;
    const toList = () => {
      text.hidden = true; text.removeAttribute("name"); text.value = "";
      sel.hidden = false; sel.name = name; sel.value = "";
      if (onChange) onChange(name);
    };
    sel.onchange = () => {
      if (sel.value === PICK_OTHER) {
        sel.hidden = true; sel.removeAttribute("name");
        text.hidden = false; text.name = name; text.focus();
      }
      if (onChange) onChange(name);
    };
    text.oninput = () => { if (onChange) onChange(name); };
    text.onblur = () => { if (!text.value.trim()) toList(); };
    text.onkeydown = (e) => { if (e.key === "Escape" && !text.value) { e.stopPropagation(); toList(); sel.focus(); } };
  });
}
