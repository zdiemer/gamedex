"use strict";

// PC hardware (#143): builds made of parts, plus loose spares. The Hardware tab's PC
// section and its dialogs; state, fetching and the move/remove calls stay in
// hardware.js. Parts are hardware items of kind "part" (src/hardware.py), valued from a
// linked pcprice.watch model's eBay sold median (#149) or by hand, and never counted in
// a total, so every sum here says it's an estimate and what it's made of. pcprice.watch
// data is CC BY-NC 4.0: wherever a market value shows, so does its credit link.

const PC_PART_LABEL = {
  cpu: "CPU", gpu: "GPU", motherboard: "Motherboard", ram: "RAM", storage: "Storage",
  psu: "Power supply", case: "Case", cooling: "Cooling", monitor: "Monitor",
  peripheral: "Peripheral", other: "Other",
};
const PC_PART_ORDER = Object.keys(PC_PART_LABEL);
const PC_BUILD_LABEL = { desktop: "Desktop", laptop: "Laptop", handheld: "Handheld PC", server: "Server" };

const PCW_SITE = "https://www.pcprice.watch/";

// The credit pcprice.watch's licence asks for: visible and clickable, to the model's own
// page when there is one. Only links on pcprice.watch itself are used.
function pcwAttributionHtml(url) {
  const href = typeof url === "string" && url.startsWith(PCW_SITE) ? url : PCW_SITE;
  return `Price data: <a href="${escapeHtml(href)}" target="_blank" rel="noopener">pcprice.watch</a> (CC BY-NC 4.0)`;
}

const pcPartTitle = (p) => [p.make, p.name].filter(Boolean).join(" ");
const pcSortParts = (list) => list.slice().sort((a, b) =>
  PC_PART_ORDER.indexOf(a.partKind) - PC_PART_ORDER.indexOf(b.partKind) || a.id - b.id);

// What a set of parts adds up to and where it came from, as words: "≈$1,240 eBay sold
// median", "≈$1,240 manual estimate", or both split out, naming how many parts have no
// value yet so the sum isn't read as whole.
function pcEstimate(parts) {
  const of = (src) => parts.filter((p) => p.valueSource === src);
  const sum = (list) => list.reduce((a, p) => a + p.value, 0);
  const market = of("market"), manual = of("manual");
  const valued = market.length + manual.length;
  const total = sum(market) + sum(manual);
  const m = (v) => hwMoney(v, false);
  let text = "No values set";
  if (market.length && manual.length) text = `≈${m(total)} · ${m(sum(market))} eBay, ${m(sum(manual))} by hand`;
  else if (market.length) text = `≈${m(total)} eBay sold median`;
  else if (manual.length) text = `≈${m(total)} manual estimate`;
  if (valued && parts.length > valued) text += ` · ${parts.length - valued} unvalued`;
  return { text, total, valued, market: market.length };
}

function pcEstimateHtml(parts) {
  return parts.length ? `<span class="pc-est">${escapeHtml(pcEstimate(parts).text)}</span>` : "";
}

// One part as a row of its build. The whole row opens the part.
function pcPartRowHtml(p) {
  const sub = [p.specs, p.quantity > 1 ? `×${p.quantity}` : ""].filter(Boolean).map(escapeHtml).join(" · ");
  return `<button type="button" class="pc-part" data-hw="${escapeHtml(String(p.id))}">
    <span class="pc-part-k">${escapeHtml(PC_PART_LABEL[p.partKind] || "Part")}</span>
    <span class="pc-part-n"><b>${escapeHtml(pcPartTitle(p))}</b>${sub ? `<em>${sub}</em>` : ""}</span>
    <span class="pc-part-v">${p.value != null ? escapeHtml(hwMoney(p.value, false)) : `<span class="muted">—</span>`}${
      p.valueSource === "market" ? `<small class="pc-src" title="eBay sold median from pcprice.watch">eBay</small>` : ""}</span>
  </button>`;
}

// A build, or the spares, as the shared panel: a heading with its estimate, then its parts.
function pcPanelHtml({ title, sub, parts, admin, build }) {
  const actions = admin && build
    ? `<span class="pc-acts">${buttonHtml("Add part", { variant: "ghost", data: { "pc-add-to": build.id } })}${
        buttonHtml("Edit", { variant: "ghost", data: { "pc-build-edit": build.id } })}</span>` : "";
  return panelHtml({
    className: "pc-build", data: build ? { "pc-build": build.id } : { "pc-build": "spares" },
    headingHtml: `<span class="pc-build-t"><b>${escapeHtml(title)}</b>${sub ? `<em>${escapeHtml(sub)}</em>` : ""}${
      pcEstimateHtml(parts)}</span>${actions}`,
    bodyHtml: parts.length ? `<div class="pc-parts">${pcSortParts(parts).map(pcPartRowHtml).join("")}</div>`
      : `<p class="muted pc-none">${build ? "No parts yet." : "Nothing spare."}</p>`,
  });
}

// The PC section of the Hardware tab: one panel per build, then the spares.
function hardwarePcHtml({ items, builds, admin = false }) {
  const parts = items.filter((i) => i.kind === "part");
  if (!parts.length && !builds.length && !admin) return "";
  const spares = parts.filter((p) => p.buildId == null);
  const panels = builds.map((b) => pcPanelHtml({
    title: b.name, build: b, parts: parts.filter((p) => p.buildId === b.id), admin,
    sub: [PC_BUILD_LABEL[b.type], b.built ? `built ${hwMonth(b.built)}` : ""].filter(Boolean).join(" · "),
  }));
  if (spares.length || builds.length) {
    panels.push(pcPanelHtml({ title: "Spare parts", sub: "In no build", parts: spares, admin }));
  }
  const all = pcEstimate(parts);
  const acts = admin ? `<span class="pc-acts">${buttonHtml("Add build", { id: "pcAddBuild", variant: "ghost" })}${
    buttonHtml("Add part", { id: "pcAddPart", variant: "ghost" })}</span>` : "";
  return `<section class="hw-group hw-pc"><h3 class="hw-group-h"><span>PC</span>
      <em>${builds.length} build${builds.length === 1 ? "" : "s"} · ${parts.length} part${parts.length === 1 ? "" : "s"}${
        all.valued ? ` · ≈${escapeHtml(hwMoney(all.total, false))}, not counted` : ""}</em>${acts}</h3>
    ${panels.length ? `<div class="pc-builds">${panels.join("")}</div>`
      : `<p class="muted pc-none">No PCs yet. Add a build, then its parts, or add loose parts as spares.</p>`}
    ${all.market ? `<p class="muted pc-attr">Parts marked eBay are valued at the model's eBay sold median (US).
      ${pcwAttributionHtml(PCW_SITE)}. PC values are estimates and never added to a total.</p>` : ""}
  </section>`;
}

// The linked pcprice.watch model's figures, with the credit its licence asks for.
function pcMarketHtml(p) {
  if (!p.market) return "";
  const mp = p.marketPrices;
  if (!mp) {
    return `<h4 class="ed-h">eBay sold price</h4><p class="muted pc-mkt-none">Linked to ${escapeHtml(p.market.name)},
      which has too few recent sales to price${p.manualValue != null ? ", so your own value is shown" : ""}.
      ${pcwAttributionHtml(PCW_SITE)}.</p>`;
  }
  const m = (v) => (v == null ? "" : hwMoney(v));
  const facts = [
    ["Model", p.market.name], ["Median, each", m(mp.median)],
    ["Typical range", mp.p25 != null && mp.p75 != null ? `${m(mp.p25)}–${m(mp.p75)}` : ""],
    ["Sales", `${Number(mp.sales).toLocaleString()} in ${mp.window} days (${mp.market || "US"})`],
    ["As of", mp.asOf ? fmtDate(mp.asOf.slice(0, 10)) : ""],
  ].filter(([, v]) => v).map(([l, v]) => `<span><small>${l}</small><b>${escapeHtml(v)}</b></span>`).join("");
  return `<h4 class="ed-h">eBay sold price</h4><div class="ed-pend-meta">${facts}</div>
    <p class="muted pc-attr">${pcwAttributionHtml(mp.url)}. Converted from euros at ${escapeHtml(String(mp.usdPerEur))} $/€.</p>`;
}

// The market-price picker's options: the tracked models of the part's kind, by type,
// or why there are none. `selected` stays listed even if the catalogue dropped it.
function pcMarketOptionsHtml(catalog, partKind, selected) {
  if (!HW.market) return `<option value="">pcprice.watch is off</option>`;
  if (!catalog) return `<option value="${escapeHtml(selected ? selected.id : "")}">${
    selected ? escapeHtml(selected.name) : "Couldn't load the models"}</option>`;
  const types = catalog.kinds[partKind] || [];
  if (!types.length) return `<option value="">Not tracked for this kind of part</option>`;
  const models = catalog.models.filter((m) => types.includes(m.partType));
  if (selected && types.includes(selected.partType) && !models.some((m) => m.id === selected.id)) models.push(selected);
  const opt = (m) => `<option value="${escapeHtml(m.id)}"${selected && m.id === selected.id ? " selected" : ""}>${escapeHtml(m.name)}</option>`;
  const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true });
  const groups = types.map((t) => [t, models.filter((m) => m.partType === t).sort(byName)]).filter(([, l]) => l.length);
  return `<option value="">None, value it by hand</option>${groups.length > 1
    ? groups.map(([t, l]) => `<optgroup label="${escapeHtml(t === "AIGPU" ? "Workstation & datacenter" : t)}">${l.map(opt).join("")}</optgroup>`).join("")
    : (groups[0] ? groups[0][1].map(opt).join("") : "")}`;
}

// A part in full. The owner can move it, edit it or remove it from here.
function pcPartDetailHtml(p, { builds = [], admin = false } = {}) {
  const build = builds.find((b) => b.id === p.buildId);
  const facts = [
    ["Part", PC_PART_LABEL[p.partKind]], ["Make", p.make], ["Model", p.name], ["Specs", p.specs],
    ["Installed in", build ? build.name : "Spares"],
    ["Quantity", p.quantity > 1 ? String(p.quantity) : ""],
    ["Paid", p.paid != null ? hwMoney(p.paid) : ""], ["Bought", p.bought ? fmtDate(p.bought) : ""],
  ].filter(([, v]) => v).map(([l, v]) => `<span><small>${l}</small><b>${escapeHtml(v)}</b></span>`).join("");
  const where = (ref) => (ref ? escapeHtml(ref.name || "a removed build") : "spares");
  const moves = p.moves && p.moves.length
    ? `<h4 class="ed-h">Where it's been</h4><ol class="pc-moves">${p.moves.slice().reverse().map((m) =>
        `<li><span>${escapeHtml(fmtDate(m.at))}</span> ${where(m.from)} → ${where(m.to)}</li>`).join("")}</ol>` : "";
  const moveCtl = admin ? `<label class="ed-f pc-move"><span>Move to</span><select id="pcMoveTo">
      <option value=""${p.buildId == null ? " selected" : ""}>Spares</option>
      ${builds.map((b) => `<option value="${escapeHtml(String(b.id))}"${b.id === p.buildId ? " selected" : ""}>${escapeHtml(b.name)}</option>`).join("")}
    </select></label>` : "";
  return `<div class="hw-d pc-d">
    <div class="hw-d-img ph">${icon("i-server", 40)}</div>
    <div class="hw-d-main">
      <p class="hw-d-value">${hardwareValueHtml(p)}<span class="hw-d-note">PC part values are estimates and never counted in the totals.</span></p>
      <div class="ed-pend-meta hw-d-facts">${facts}</div>
      ${p.notes ? `<p class="hw-d-notes">${escapeHtml(p.notes)}</p>` : ""}
      ${pcMarketHtml(p)}
      ${moves}
    </div>
  </div>
  ${admin ? `<div class="ce-acts">${moveCtl}<div class="ce-right">
    ${buttonHtml("Remove", { id: "hwDel", variant: "danger" })}${buttonHtml("Edit", { id: "hwEdit" })}</div></div>` : ""}`;
}

function pcPartFormHtml(p, { builds = [], buildId = null, isNew = !p } = {}) {
  const v = p || { partKind: "cpu", quantity: 1, buildId };
  const esc = (x) => escapeHtml(x == null ? "" : String(x));
  const text = (label, name, value, extra = "") =>
    `<label class="ed-f"><span>${label}</span><input name="${name}" value="${esc(value)}" ${extra}></label>`;
  return `
    <div class="ed-grid">
      <label class="ed-f"><span>Part</span><select name="partKind">${PC_PART_ORDER.map((k) =>
        `<option value="${k}"${k === v.partKind ? " selected" : ""}>${PC_PART_LABEL[k]}</option>`).join("")}</select></label>
      ${text("Make", "make", v.make, 'maxlength="200" placeholder="AMD, Corsair…"')}
      ${text("Model *", "name", v.name, 'maxlength="200" required')}
      ${text("Specs", "specs", v.specs, 'maxlength="500" placeholder="16 GB DDR4-3600, 8 cores…"')}
      <label class="ed-f"><span>Installed in</span><select name="buildId">
        <option value=""${v.buildId == null ? " selected" : ""}>Spares</option>
        ${builds.map((b) => `<option value="${esc(b.id)}"${b.id === v.buildId ? " selected" : ""}>${esc(b.name)}</option>`).join("")}
      </select></label>
      ${text("Quantity", "quantity", v.quantity || 1, 'type="number" min="1" max="999" step="1"')}
      <label class="ed-f"><span>Market price</span><select name="marketId" id="pcMkt" disabled>
        <option value="${esc(v.market ? v.market.id : "")}">${v.market ? esc(v.market.name) : "Loading…"}</option></select></label>
      ${text("Value by hand (each)", "manualValue", v.manualValue, 'type="number" min="0" step="0.01" placeholder="Without a market price"')}
      ${text("Paid", "paid", v.paid, 'type="number" min="0" step="0.01"')}
      ${text("Bought on", "bought", v.bought, 'type="date"')}
    </div>
    ${v.manualAt ? `<p class="muted hw-custom">Value last set ${escapeHtml(fmtDate(v.manualAt))}.</p>` : ""}
    <label class="ed-f ed-wide-f"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(v.notes)}</textarea></label>
    <p class="ed-err" id="hwErr" hidden></p>
    <div class="ce-acts"><span class="muted ed-foot">A linked model's eBay sold median, refreshed weekly, or your own value. Never added to a total.</span>
      <div class="ce-right">${buttonHtml("Cancel", { id: "hwCancel", variant: "ghost" })}${
        buttonHtml(isNew ? "Add" : "Save", { id: "hwSave" })}</div></div>`;
}

function pcBuildFormHtml(b, { isNew = !b } = {}) {
  const v = b || { type: "desktop" };
  const esc = (x) => escapeHtml(x == null ? "" : String(x));
  return `
    <div class="ed-grid">
      <label class="ed-f"><span>Name *</span><input name="name" value="${esc(v.name)}" maxlength="200" required
        placeholder="Living room PC"></label>
      <label class="ed-f"><span>Type</span><select name="type">${Object.entries(PC_BUILD_LABEL).map(([k, l]) =>
        `<option value="${k}"${k === v.type ? " selected" : ""}>${l}</option>`).join("")}</select></label>
      <label class="ed-f"><span>Built or bought on</span><input name="built" type="date" value="${esc(v.built)}"></label>
    </div>
    <label class="ed-f ed-wide-f"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(v.notes)}</textarea></label>
    <p class="ed-err" id="hwErr" hidden></p>
    <div class="ce-acts">${isNew ? "<span></span>" : buttonHtml("Remove build", { id: "pcBuildDel", variant: "danger" })}
      <div class="ce-right">${buttonHtml("Cancel", { id: "hwCancel", variant: "ghost" })}${
        buttonHtml(isNew ? "Add build" : "Save", { id: "hwSave" })}</div></div>`;
}

// ---- dialogs ---------------------------------------------------------------------
function openPartDetail(p) {
  const builds = HW.builds || [];
  const d = hwOpen(pcPartTitle(p), pcPartDetailHtml(p, { builds, admin: IS_ADMIN }), "hw-detail");
  const edit = d.body.querySelector("#hwEdit");
  if (edit) edit.onclick = () => openPartEditor(p);
  const del = d.body.querySelector("#hwDel");
  if (del) del.onclick = () => removeHardware({ ...p, name: pcPartTitle(p) });
  const to = d.body.querySelector("#pcMoveTo");
  if (to) to.onchange = async () => {
    to.disabled = true;
    const moved = await moveHardwarePart(p, to.value ? Number(to.value) : null);
    if (moved) openPartDetail(moved);
    else to.disabled = false;
  };
}

// Add or edit a part. `buildId` preselects the build an "Add part" button belongs to.
function openPartEditor(p, { buildId = null } = {}) {
  if (!IS_ADMIN) return;
  const d = hwOpen(p ? `Edit ${pcPartTitle(p)}` : "Add a PC part", pcPartFormHtml(p, { builds: HW.builds || [], buildId }));
  const $b = (sel) => d.body.querySelector(sel);
  // The picker fills once the catalogue arrives. Until then (or if it can't load) the
  // part keeps the link it has, so saving never unlinks it by accident.
  const mkt = $b("#pcMkt");
  const kindSel = $b('[name="partKind"]');
  let catalog = null;
  let chosen = p && p.market ? p.market : null;
  const paintMarket = () => {
    mkt.innerHTML = pcMarketOptionsHtml(catalog, kindSel.value, chosen);
    mkt.disabled = !catalog || mkt.options.length < 2;
  };
  mkt.onchange = () => {
    chosen = mkt.value ? catalog.models.find((m) => m.id === mkt.value) || chosen : null;
  };
  kindSel.addEventListener("change", () => {
    if (chosen && catalog && !(catalog.kinds[kindSel.value] || []).includes(chosen.partType)) chosen = null;
    paintMarket();
  });
  loadMarketModels().then((c) => { catalog = c; if (d.host.isConnected) paintMarket(); });
  $b("#hwCancel").onclick = () => d.close();
  $b("#hwSave").onclick = async () => {
    const val = (n) => $b(`[name="${n}"]`).value.trim();
    const num = (n) => (val(n) === "" ? null : Number(val(n)));
    const err = $b("#hwErr");
    if (!val("name")) { err.hidden = false; err.textContent = "Give it a model name."; return; }
    const body = {
      kind: "part", partKind: val("partKind"), make: val("make") || null, name: val("name"),
      specs: val("specs") || null, buildId: num("buildId"), quantity: num("quantity") || 1,
      manualValue: num("manualValue"), paid: num("paid"), bought: val("bought") || null, notes: val("notes") || null,
      marketId: chosen ? chosen.id : null,
    };
    $b("#hwSave").disabled = true; err.hidden = true;
    let res;
    try {
      res = await fetchJSON(p ? `api/hardware/${encodeURIComponent(p.id)}` : "api/hardware",
                            { method: p ? "PUT" : "POST", json: body });
    } catch (e) {
      $b("#hwSave").disabled = false; err.hidden = false;
      err.textContent = e.status ? apiErrorMessage(e, "That didn't save.") : "Offline. Nothing was saved.";
      return;
    }
    hardwareApply(res);
    d.close();
    showToast(`${p ? "Saved" : "Added"} ${pcPartTitle(res.item)}`, "i-check");
    renderHardware();
  };
  $b('[name="name"]').focus();
}

function openBuildEditor(b) {
  if (!IS_ADMIN) return;
  const d = hwOpen(b ? `Edit ${b.name}` : "Add a build", pcBuildFormHtml(b));
  const $b = (sel) => d.body.querySelector(sel);
  $b("#hwCancel").onclick = () => d.close();
  const del = $b("#pcBuildDel");
  if (del) del.onclick = () => openBuildRemove(b);
  $b("#hwSave").onclick = async () => {
    const val = (n) => $b(`[name="${n}"]`).value.trim();
    const err = $b("#hwErr");
    if (!val("name")) { err.hidden = false; err.textContent = "Give it a name."; return; }
    const body = { name: val("name"), type: val("type"), built: val("built") || null, notes: val("notes") || null };
    $b("#hwSave").disabled = true; err.hidden = true;
    let res;
    try {
      res = await fetchJSON(b ? `api/hardware/builds/${encodeURIComponent(b.id)}` : "api/hardware/builds",
                            { method: b ? "PUT" : "POST", json: body });
    } catch (e) {
      $b("#hwSave").disabled = false; err.hidden = false;
      err.textContent = e.status ? apiErrorMessage(e, "That didn't save.") : "Offline. Nothing was saved.";
      return;
    }
    hardwareApply(res);
    d.close();
    showToast(`${b ? "Saved" : "Added"} ${res.build.name}`, "i-check");
    renderHardware();
  };
  $b('[name="name"]').focus();
}

// Removing a build asks what happens to what's in it. An empty build just confirms.
function openBuildRemove(b) {
  const n = (HW.items || []).filter((i) => i.kind === "part" && i.buildId === b.id).length;
  const d = hwOpen(`Remove ${b.name}?`, `
    <p class="pc-remove">${n
      ? `It has ${n} part${n === 1 ? "" : "s"} in it. Move ${n === 1 ? "it" : "them"} to spares, or remove ${n === 1 ? "it" : "them"} too?`
      : "It has no parts in it."}</p>
    <div class="ce-acts"><span></span><div class="ce-right">${buttonHtml("Cancel", { id: "hwCancel", variant: "ghost" })}${
      n ? buttonHtml(`Remove the build and ${n === 1 ? "its part" : `its ${n} parts`}`, { id: "pcDelAll", variant: "danger" }) : ""}${
      buttonHtml(n ? "Move to spares" : "Remove build", { id: "pcDelSpare", variant: n ? "default" : "danger" })}</div></div>`, "pc-remove-d");
  d.body.querySelector("#hwCancel").onclick = () => d.close();
  d.body.querySelector("#pcDelSpare").onclick = () => removeHardwareBuild(b, "spare");
  const all = d.body.querySelector("#pcDelAll");
  if (all) all.onclick = () => removeHardwareBuild(b, "delete");
}
