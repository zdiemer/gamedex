"use strict";

/* The Hardware tab (#142): consoles and accessories, valued from Gameye.

   Site-only. The items live in the server's own table (src/hardware.py), never in the
   workbook. Everyone can browse them; only the owner can add, edit or remove one, and
   only the owner can search Gameye, since each lookup spends the 500/hour budget the
   game prices run on. Rendering is in components/shelf/hardware.js. */

const HW = { items: null, builds: null, totals: null, gameye: false, market: false, failed: false, kind: "",
             loading: null, marketModels: null };
let hwDialog = null;

function hardwareApply(body) {
  HW.items = body.items || [];
  HW.builds = body.builds || [];
  HW.totals = body.totals || null;
  HW.gameye = !!body.gameye;
  HW.market = !!body.market;
  HW.failed = false;
}

// pcprice.watch's tracked models for the part editor (#149): {models, kinds}, fetched
// once per page. Owner-only on the server; a failure resolves to null and isn't cached.
let hwMarketLoading = null;
function loadMarketModels() {
  if (HW.marketModels) return Promise.resolve(HW.marketModels);
  if (!HW.market) return Promise.resolve(null);
  hwMarketLoading ||= fetchJSON("api/hardware/market/models")
    .then((body) => (HW.marketModels = { models: body.models || [], kinds: body.kinds || {} }))
    .catch(() => null)
    .finally(() => { hwMarketLoading = null; });
  return hwMarketLoading;
}

function loadHardware(force = false) {
  if (HW.loading) return HW.loading;
  if (HW.items && !force) return Promise.resolve();
  HW.loading = fetchJSON("api/hardware")
    .then(hardwareApply)
    .catch(() => { HW.failed = !HW.items; })
    .finally(() => {
      HW.loading = null;
      if (activeTab === "hardware") renderHardware();
      else if (activeTab === "stats" && statsState.section === "purchases") renderStats();
    });
  return HW.loading;
}

// One delegated listener for the tab: the host's contents are rebuilt on every render.
function wireHardware() {
  const host = $("#hardware");
  if (!host || host.dataset.wired) return;
  host.dataset.wired = "1";
  host.addEventListener("click", (e) => {
    const t = e.target.closest("[data-hw-kind], [data-hw], [data-pc-add-to], [data-pc-build-edit], "
      + "#hwAdd, #hwAddEmpty, #pcAddBuild, #pcAddPart");
    if (!t || !host.contains(t)) return;
    if (t.dataset.hwKind != null) { HW.kind = t.dataset.hwKind; renderHardware(); return; }
    if (t.id === "hwAdd" || t.id === "hwAddEmpty") { openHardwareEditor(null); return; }
    if (t.id === "pcAddBuild") { openBuildEditor(null); return; }
    if (t.id === "pcAddPart") { openPartEditor(null); return; }
    if (t.dataset.pcAddTo) { openPartEditor(null, { buildId: Number(t.dataset.pcAddTo) }); return; }
    if (t.dataset.pcBuildEdit) {
      const b = (HW.builds || []).find((x) => String(x.id) === t.dataset.pcBuildEdit);
      if (b) openBuildEditor(b);
      return;
    }
    const item = (HW.items || []).find((i) => String(i.id) === t.dataset.hw);
    if (item) openHardwareDetail(item);
  });
}

TAB_RESET.hardware = () => { HW.kind = ""; };

async function removeHardware(item) {
  hwDialog?.close();
  const ok = await uiConfirm({ title: `Remove ${item.name}?`,
    body: "It comes off the hardware list for good. Nothing else changes.", ok: "Remove", danger: true });
  if (!ok) return;
  try {
    hardwareApply(await fetchJSON(`api/hardware/${encodeURIComponent(item.id)}`, { method: "DELETE" }));
    showToast(`Removed ${item.name}`, "i-trash");
  } catch (err) {
    showToast(apiErrorMessage(err, "Couldn't remove it."), "i-alert");
  }
  renderHardware();
}

// PC parts (#143): install in a build (or null, out to spares). Resolves to the moved part.
async function moveHardwarePart(part, buildId) {
  try {
    const res = await fetchJSON(`api/hardware/${encodeURIComponent(part.id)}/move`, { json: { buildId } });
    hardwareApply(res);
    const to = (HW.builds || []).find((b) => b.id === buildId);
    showToast(`Moved to ${to ? to.name : "spares"}`, "i-check");
    renderHardware();
    return res.item;
  } catch (err) {
    showToast(apiErrorMessage(err, "Couldn't move it."), "i-alert");
    return null;
  }
}

// Remove a build; `parts` is "spare" (move them out) or "delete" (remove them too).
async function removeHardwareBuild(build, parts) {
  hwDialog?.close();
  try {
    hardwareApply(await fetchJSON(`api/hardware/builds/${encodeURIComponent(build.id)}?parts=${parts}`,
                                  { method: "DELETE" }));
    showToast(`Removed ${build.name}`, "i-trash");
  } catch (err) {
    showToast(apiErrorMessage(err, "Couldn't remove it."), "i-alert");
  }
  renderHardware();
}

wireHardware();
