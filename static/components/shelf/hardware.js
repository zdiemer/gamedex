"use strict";

// UI components for hardware.js (#142): consoles and accessories. PC builds and parts
// (#143) have their own renderers in pc-builds.js, which this page composes. Feature state,
// fetching and the editor's behaviour stay in that module; these only build HTML.
// Item text comes from the owner and Gameye, so every value is escaped here.

// Paints the tab from hardware.js's state (HW), asking for the list on first visit.
function renderHardware() {
  const host = $("#hardware");
  if (!host) return;
  if (!HW.items && !HW.failed) loadHardware();
  host.innerHTML = hardwarePageHtml({ items: HW.items, builds: HW.builds, totals: HW.totals, kind: HW.kind,
                                      admin: IS_ADMIN, failed: HW.failed });
  settleCachedCovers(host);
}

// The shared editor dialog shell (the add-game editor's .ed styles), one at a time.
function hwOpen(title, html, cls = "") {
  hwDialog?.close();
  hwDialog = openUiDialog({
    className: `ed hw-dialog ${cls}`, panelClass: "ed-ce", label: title,
    html: `<h3>${escapeHtml(title)}</h3><div class="ed-body"></div>`,
    onClose: () => { hwDialog = null; },
  });
  const body = hwDialog.host.querySelector(".ed-body");
  body.innerHTML = html;
  return { ...hwDialog, body };
}

const HW_KIND_LABEL = { console: "Console", accessory: "Accessory" };
const HW_COND_LABEL = { loose: "Loose", cib: "Complete in box", new: "New" };

const hwMoney = (v, cents = true) => v == null ? "" :
  "$" + Number(v).toLocaleString(undefined, cents
    ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumFractionDigits: 0 });
const hwMonth = (iso) => {
  const d = iso && new Date(iso + (iso.length === 10 ? "T12:00:00" : ""));
  return d && !isNaN(d) ? d.toLocaleDateString(undefined, { month: "short", year: "numeric" }) : "";
};

// What a card or the detail view says an item is worth. A manual value always says so,
// with the month it was set, so a stale number reads as one.
function hardwareValueHtml(item) {
  if (item.valueSource === "gameye") return `<b>${escapeHtml(hwMoney(item.value))}</b>`;
  if (item.valueSource === "market") {
    // A PC part's pcprice.watch median (#149); the detail view carries the attribution.
    const when = hwMonth((item.marketPrices && item.marketPrices.asOf) || item.marketAt);
    return `<b>${escapeHtml(hwMoney(item.value))}</b> <span class="hw-manual">eBay sold median${
      when ? ", " + escapeHtml(when) : ""}</span>`;
  }
  if (item.valueSource === "manual") {
    const when = hwMonth(item.manualAt);
    return `<b>${escapeHtml(hwMoney(item.value))}</b> <span class="hw-manual">valued by hand${
      when ? ", " + escapeHtml(when) : ""}</span>`;
  }
  return `<span class="hw-manual">${item.gameye ? "No Gameye price yet" : "No value set"}</span>`;
}

const hwSubline = (item) => [HW_KIND_LABEL[item.kind], item.variant, item.region,
  item.quantity > 1 ? `×${item.quantity}` : ""].filter(Boolean).join(" · ");

// One item as the shared poster card. The cover is Gameye's photo through the image
// cache, or the console placeholder for a custom item.
function hardwareCardHtml(item) {
  const row = { title: item.name, platform: hwSubline(item), releaseYear: "" };
  return `<button type="button" class="card hw-card" data-hw="${escapeHtml(String(item.id))}">${
    posterContentHtml(row, posterSummaryHtml(row, { note: hardwareValueHtml(item) }),
      { enrichment: item.image ? { coverUrl: item.image } : {}, placeholder: "i-pad" })}</button>`;
}

function hwSummary(t) {
  if (!t) return "";
  const parts = [];
  if (t.items) {
    parts.push(`${escapeHtml(hwMoney(t.value, false))} across ${t.valued.toLocaleString()} Gameye-valued item${t.valued === 1 ? "" : "s"}`);
    if (t.manualItems) {
      parts.push(`${t.manualItems.toLocaleString()} valued by hand at ${escapeHtml(hwMoney(t.manualValue, false))}, not counted`);
    }
  }
  if (t.pc && t.pc.valued) {
    parts.push(`PC parts ≈${escapeHtml(hwMoney(t.pc.value, false))}, not counted`);
  }
  return parts.join(" · ");
}

// The Hardware tab: totals, the kind filter, the items grouped by platform, then the PCs.
function hardwarePageHtml({ items, builds = [], totals, kind = "", admin = false, failed = false }) {
  builds = builds || [];
  const addBtn = admin ? buttonHtml("Add hardware", { id: "hwAdd" }) : "";
  const head = (sum) => `<div class="hw-head">
      <div><h2 class="hw-title">${icon("i-pad", 20)} Hardware</h2>${sum ? `<p class="hw-sum">${sum}</p>` : ""}</div>
      <div class="hw-acts">${items && (items.length || builds.length) ? `<div class="ce-seg hw-kinds" role="group" aria-label="Show">${
        [["", "All"], ["console", "Consoles"], ["accessory", "Accessories"], ["pc", "PC"]].map(([k, l]) =>
          `<button type="button" class="ce-opt${kind === k ? " on" : ""}" data-hw-kind="${k}" aria-pressed="${kind === k}">${l}</button>`).join("")
      }</div>` : ""}${addBtn}</div></div>`;
  if (failed) return head("") + emptyState("Couldn't load the hardware", "Try again in a minute.");
  if (!items) return head("") + `<div class="hw-grid grid">${'<div class="card hw-card"><div class="card-cover ph skel"></div></div>'.repeat(6)}</div>`;
  if (!items.length && !builds.length) {
    return head("") + emptyState("No hardware yet", admin
      ? "Add a console or accessory. Pick it from Gameye to have it valued, or add it by hand."
      : "No consoles or accessories are tracked yet.",
    admin ? "Add hardware" : undefined, { actionId: "hwAddEmpty" }) + (admin ? hardwarePcHtml({ items, builds, admin }) : "");
  }
  const kit = items.filter((i) => i.kind !== "part");
  const shown = kind === "pc" ? [] : kind ? kit.filter((i) => i.kind === kind) : kit;
  const groups = new Map();
  for (const it of shown) {
    const p = it.platform || "Other";
    if (!groups.has(p)) groups.set(p, []);
    groups.get(p).push(it);
  }
  const names = [...groups.keys()].sort((a, b) =>
    (a === "Other") - (b === "Other") || a.localeCompare(b, undefined, { sensitivity: "base" }));
  const body = names.map((p) => {
    const list = groups.get(p);
    const sub = list.filter((i) => i.valueSource === "gameye").reduce((a, i) => a + i.value, 0);
    return `<section class="hw-group"><h3 class="hw-group-h"><span>${escapeHtml(p)}</span>
        <em>${list.length} item${list.length === 1 ? "" : "s"}${sub ? " · " + escapeHtml(hwMoney(sub, false)) : ""}</em></h3>
      <div class="hw-grid grid">${list.map(hardwareCardHtml).join("")}</div></section>`;
  }).join("");
  const pc = !kind || kind === "pc" ? hardwarePcHtml({ items, builds, admin }) : "";
  return head(hwSummary(totals)) + ((body + pc) || emptyState("Nothing here", "No items of that kind yet."));
}

const hwPriceRows = (prices) => !prices ? "" : [
  ["Loose", prices.priceLoose], ["Complete in box", prices.priceCib], ["New", prices.priceNew],
  ["Box alone", prices.priceBox], ["Manual alone", prices.priceManual],
].filter(([, v]) => v != null).map(([l, v]) => `<span><small>${l}</small><b>${escapeHtml(hwMoney(v))}</b></span>`).join("");

// One item in full, for the detail dialog. Admin actions sit at the foot.
function hardwareDetailHtml(item, { admin = false } = {}) {
  const cover = item.image
    ? `<img class="hw-d-img" src="${escapeHtml(cImg(item.image))}" alt="">`
    : `<div class="hw-d-img ph">${icon("i-pad", 40)}</div>`;
  const facts = [
    ["Kind", HW_KIND_LABEL[item.kind]], ["Platform", item.platform], ["Variant", item.variant],
    ["Region", item.region], ["Condition", HW_COND_LABEL[item.condition]],
    ["Box", item.condition === "loose" ? (item.hasBox ? "Yes" : "No") : ""],
    ["Manual", item.condition === "loose" ? (item.hasManual ? "Yes" : "No") : ""],
    ["Quantity", item.quantity > 1 ? String(item.quantity) : ""],
    ["Paid", item.paid != null ? hwMoney(item.paid) : ""], ["Bought", item.bought ? fmtDate(item.bought) : ""],
  ].filter(([, v]) => v).map(([l, v]) => `<span><small>${l}</small><b>${escapeHtml(v)}</b></span>`).join("");
  const link = item.gameye && /^https:\/\/www\.gameye\.app\//.test(item.gameye.url || "")
    ? `<a href="${escapeHtml(item.gameye.url)}" target="_blank" rel="noopener">${escapeHtml(item.gameye.title || "Gameye")} ${icon("i-external", 12)}</a>`
    : "";
  const priced = item.prices && item.gameye;
  return `<div class="hw-d">
    ${cover}
    <div class="hw-d-main">
      <p class="hw-d-value">${hardwareValueHtml(item)}${item.valueSource === "manual"
        ? `<span class="hw-d-note">Set by hand, so it isn't in the hardware total.</span>` : ""}</p>
      <div class="ed-pend-meta hw-d-facts">${facts}</div>
      ${item.notes ? `<p class="hw-d-notes">${escapeHtml(item.notes)}</p>` : ""}
      ${priced ? `<h4 class="ed-h">Gameye prices${item.pricedAt ? ` <span class="muted">· ${escapeHtml(fmtDate(item.pricedAt.slice(0, 10)))}</span>` : ""}</h4>
        <div class="ed-pend-meta">${hwPriceRows(item.prices)}</div>` : ""}
      ${link ? `<p class="hw-d-link">${link}</p>` : ""}
    </div>
  </div>
  ${admin ? `<div class="ce-acts"><span></span><div class="ce-right">
    ${buttonHtml("Remove", { id: "hwDel", variant: "danger" })}${buttonHtml("Edit", { id: "hwEdit" })}</div></div>` : ""}`;
}

// Gameye records to pick from, with each one's photo so colour variants can be told apart.
function hardwareCandidatesHtml(results, selectedId) {
  if (!results.length) return `<div class="muted">Nothing on Gameye for that. Save it as a custom item instead.</div>`;
  return results.map((r, i) => {
    const meta = [r.platform, r.region, r.year].filter(Boolean).map((x) => escapeHtml(String(x))).join(" · ");
    const price = r.prices
      ? [["Loose", r.prices.priceLoose], ["CIB", r.prices.priceCib], ["New", r.prices.priceNew]]
        .filter(([, v]) => v != null).map(([l, v]) => `${l} ${escapeHtml(hwMoney(v, false))}`).join(" · ")
      : "No price on Gameye";
    const img = gameyeThumb(r.image);
    return `<button type="button" class="ed-hit hw-hit${r.id === selectedId ? " on" : ""}" data-i="${i}">
      ${img ? `<img src="${escapeHtml(cImg(img))}" alt="" loading="lazy">` : `<span class="ed-nocover">${icon("i-pad", 16)}</span>`}
      <span class="ed-hit-t"><b>${escapeHtml(r.title)}</b>
        <em>${[meta, r.note ? escapeHtml(r.note) : ""].filter(Boolean).join(" · ")}</em>
        <em>${price}</em></span></button>`;
  }).join("");
}

// Mirrors gameye.image_url: a relative image path from a Gameye record, as its thumbnail URL.
function gameyeThumb(file) {
  return typeof file === "string" && /^[A-Za-z0-9_][A-Za-z0-9_-]*(\/[A-Za-z0-9_][A-Za-z0-9_-]*)*\.(webp|jpe?g|png)$/.test(file)
    ? "https://dt.gameye.app/data/streaming/images/items/v1/thumbs/med/" + file : "";
}

// The editor's form. `link` is the Gameye record the item is (or will be) linked to.
function hardwareFormHtml(item, { link = null, platforms = [], isNew = !item } = {}) {
  const v = item || { kind: "console", condition: "loose", quantity: 1 };
  const esc = (x) => escapeHtml(x == null ? "" : String(x));
  const text = (label, name, value, extra = "") =>
    `<label class="ed-f"><span>${label}</span><input name="${name}" value="${esc(value)}" ${extra}></label>`;
  const sel = (label, name, opts, value) =>
    `<label class="ed-f"><span>${label}</span><select name="${name}">${
      opts.map(([k, l]) => `<option value="${k}"${k === value ? " selected" : ""}>${l}</option>`).join("")}</select></label>`;
  const complete = v.condition !== "loose";
  const linkHtml = link
    ? `<div class="hw-link">${gameyeThumb(link.image) ? `<img src="${esc(cImg(gameyeThumb(link.image)))}" alt="">`
        : `<span class="ed-nocover">${icon("i-pad", 16)}</span>`}
        <span class="ed-hit-t"><b>${esc(link.title)}</b><em>${[link.platform, link.region, link.year].filter(Boolean).map(esc).join(" · ")}</em></span>
        ${buttonHtml("Unlink", { id: "hwUnlink", variant: "ghost", title: "Search for another record, or keep it as a custom item" })}</div>`
    : `<div class="ed-search">
        <label class="ed-f hw-kindpick"><span>Look in</span><select id="hwQKind">
          <option value="console"${v.kind !== "accessory" ? " selected" : ""}>Consoles</option>
          <option value="accessory"${v.kind === "accessory" ? " selected" : ""}>Accessories</option></select></label>
        <span class="field field-inline">${icon("i-search", 14)}
          <input id="hwQ" type="search" placeholder="Search Gameye, or paste its link…" autocomplete="off" spellcheck="false"
                 value="${esc(item ? item.name : "")}"></span>
        ${buttonHtml("Search", { id: "hwGo" })}</div>
      <div id="hwResults" class="ed-results"></div>`;
  return `
    <h4 class="ed-h">Gameye record</h4>
    ${linkHtml}
    ${link ? "" : `<p class="muted hw-custom">Not on Gameye? Leave this empty and set a value by hand below.
      It's shown on the item but not added to the hardware total.</p>`}
    <h4 class="ed-h">The item</h4>
    <div class="ed-grid">
      ${sel("Kind", "kind", [["console", "Console"], ["accessory", "Accessory"]], v.kind)}
      ${text("Name *", "name", v.name, 'maxlength="200" required')}
      ${text("Platform", "platform", v.platform, 'list="hwPlat" maxlength="200"')}
      <datalist id="hwPlat">${platforms.map((p) => `<option value="${esc(p)}">`).join("")}</datalist>
      ${text("Variant", "variant", v.variant, 'maxlength="200" placeholder="Colour, edition, bundle"')}
      ${text("Region", "region", v.region, 'maxlength="200"')}
      ${sel("Condition", "condition", Object.entries(HW_COND_LABEL), v.condition)}
      <label class="ed-f ed-checks"><span>Has</span><span>
        <label><input type="checkbox" name="hasBox"${v.hasBox || complete ? " checked" : ""}${complete ? " disabled" : ""}> Box</label>
        <label><input type="checkbox" name="hasManual"${v.hasManual || complete ? " checked" : ""}${complete ? " disabled" : ""}> Manual</label>
      </span></label>
      ${text("Quantity", "quantity", v.quantity || 1, 'type="number" min="1" max="999" step="1"')}
      ${text("Paid", "paid", v.paid, 'type="number" min="0" step="0.01"')}
      ${text("Bought on", "bought", v.bought, 'type="date"')}
      ${link ? "" : text("Value (each)", "manualValue", v.manualValue, 'type="number" min="0" step="0.01" placeholder="Set by hand"')}
    </div>
    ${!link && v.manualAt ? `<p class="muted hw-custom">Value last set ${escapeHtml(fmtDate(v.manualAt))}.</p>` : ""}
    <label class="ed-f ed-wide-f"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(v.notes)}</textarea></label>
    <p class="ed-err" id="hwErr" hidden></p>
    <div class="ce-acts"><span class="muted ed-foot">${link
      ? "Valued from Gameye by condition and quantity, refreshed weekly with the games."
      : "A custom item. Its value is yours to keep current."}</span>
      <div class="ce-right">${buttonHtml("Cancel", { id: "hwCancel", variant: "ghost" })}${
        buttonHtml(isNew ? "Add" : "Save", { id: "hwSave" })}</div></div>`;
}

// ---- dialogs ---------------------------------------------------------------------
// The item in full, for everyone; Edit and Remove for the owner.
function openHardwareDetail(item) {
  if (item.kind === "part") { openPartDetail(item); return; }
  const d = hwOpen(item.name, hardwareDetailHtml(item, { admin: IS_ADMIN }), "hw-detail");
  const edit = d.body.querySelector("#hwEdit");
  if (edit) edit.onclick = () => openHardwareEditor(item);
  const del = d.body.querySelector("#hwDel");
  if (del) del.onclick = () => removeHardware(item);
}

// Platforms to suggest: the ones already used here first, then the library's own.
function hwPlatforms() {
  const mine = (HW.items || []).map((i) => i.platform).filter(Boolean);
  const sheet = typeof sheetValues === "function" ? sheetValues("platform", 200) : [];
  return [...new Set([...mine, ...sheet])];
}

// Add or edit an item. Picking a Gameye record links it (the server fetches the record
// itself rather than trusting prices from here); leaving it empty makes a custom item.
function openHardwareEditor(item) {
  if (!IS_ADMIN) return;
  const d = hwOpen(item ? `Edit ${item.name}` : "Add hardware", "", "ed-wide");
  let link = item && item.gameye ? { ...item.gameye } : null;
  let draft = item ? { ...item } : null;
  let results = [];
  let seq = 0;

  // Whatever has been typed, so switching between search and a link keeps it.
  const read = () => {
    const f = (n) => d.body.querySelector(`[name="${n}"]`);
    const val = (n) => (f(n) ? f(n).value.trim() : "");
    const num = (n) => (val(n) === "" ? null : Number(val(n)));
    return {
      ...(draft || {}),
      kind: val("kind") || "console", name: val("name"), platform: val("platform") || null,
      variant: val("variant") || null, region: val("region") || null, condition: val("condition") || "loose",
      hasBox: !!(f("hasBox") && f("hasBox").checked), hasManual: !!(f("hasManual") && f("hasManual").checked),
      quantity: num("quantity") || 1, paid: num("paid"), bought: val("bought") || null,
      notes: val("notes") || null,
      manualValue: f("manualValue") ? num("manualValue") : (draft ? draft.manualValue : null),
    };
  };

  const paint = () => {
    d.body.innerHTML = hardwareFormHtml(draft, { link, platforms: hwPlatforms(), isNew: !item });
    wire();
  };

  const search = async () => {
    const q = d.body.querySelector("#hwQ");
    const out = d.body.querySelector("#hwResults");
    const term = q.value.trim();
    if (term.length < 2) return;
    const kind = d.body.querySelector("#hwQKind").value;
    const mine = ++seq;
    out.innerHTML = `<div class="skel skel-line"></div><div class="skel skel-line"></div>`;
    let body;
    try {
      body = await fetchJSON(`api/hardware/gameye?q=${encodeURIComponent(term)}&kind=${kind}`);
    } catch (err) {
      if (mine === seq) out.innerHTML = `<div class="muted">${escapeHtml(apiErrorMessage(err, "Gameye didn't answer."))}</div>`;
      return;
    }
    if (mine !== seq) return;
    results = body.results || [];
    out.innerHTML = hardwareCandidatesHtml(results, null);
  };

  const pick = (r) => {
    const typed = read();
    link = r;
    // Fill what the record knows and the owner hasn't typed yet.
    draft = { ...typed, kind: r.kind || typed.kind, name: typed.name || r.title,
              platform: typed.platform || r.platform, region: typed.region || r.region };
    paint();
  };

  function wire() {
    const $b = (sel) => d.body.querySelector(sel);
    const q = $b("#hwQ");
    if (q) {
      q.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
      $b("#hwGo").onclick = search;
      $b("#hwResults").addEventListener("click", (e) => {
        const hit = e.target.closest(".hw-hit");
        if (hit) pick(results[+hit.dataset.i]);
      });
      if (!HW.gameye) {
        $b("#hwResults").innerHTML = `<div class="muted">Gameye is off on this server, so this will be a custom item.</div>`;
        q.disabled = true; $b("#hwGo").disabled = true;
      }
    }
    const unlink = $b("#hwUnlink");
    if (unlink) unlink.onclick = () => { draft = read(); link = null; results = []; paint(); };
    // Complete and new mean the box and manual are there; the server says so too.
    const cond = $b('[name="condition"]');
    cond.onchange = () => {
      const complete = cond.value !== "loose";
      for (const n of ["hasBox", "hasManual"]) {
        const c = $b(`[name="${n}"]`);
        c.disabled = complete;
        if (complete) c.checked = true;
      }
    };
    $b("#hwCancel").onclick = () => d.close();
    $b("#hwSave").onclick = save;
  }

  async function save() {
    const err = d.body.querySelector("#hwErr");
    const btn = d.body.querySelector("#hwSave");
    const v = read();
    if (!v.name) { err.hidden = false; err.textContent = "Give it a name."; return; }
    const body = {
      kind: v.kind, name: v.name, platform: v.platform, variant: v.variant, region: v.region,
      condition: v.condition, hasBox: v.hasBox, hasManual: v.hasManual, quantity: v.quantity,
      paid: v.paid, bought: v.bought, notes: v.notes, gameyeId: link ? link.id : null,
    };
    if (!link || v.manualValue != null) body.manualValue = v.manualValue;
    btn.disabled = true; err.hidden = true;
    let res;
    try {
      res = await fetchJSON(item ? `api/hardware/${encodeURIComponent(item.id)}` : "api/hardware",
                            { method: item ? "PUT" : "POST", json: body });
    } catch (e) {
      btn.disabled = false; err.hidden = false;
      err.textContent = e.status ? apiErrorMessage(e, "That didn't save.") : "Offline. Nothing was saved.";
      return;
    }
    hardwareApply(res);
    d.close();
    showToast(item ? `Saved ${res.item.name}` : `Added ${res.item.name}`, "i-check");
    renderHardware();
  }

  paint();
  const first = d.body.querySelector("#hwQ") || d.body.querySelector('[name="name"]');
  if (first) first.focus();
}

