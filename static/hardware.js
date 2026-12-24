"use strict";

/* The Hardware tab (#142): consoles and accessories, valued from Gameye.

   Site-only. The items live in the server's own table (src/hardware.py), never in the
   workbook. Everyone can browse them; only the owner can add, edit or remove one, and
   only the owner can search Gameye, since each lookup spends the 500/hour budget the
   game prices run on. Rendering is in components/shelf/hardware.js. */

const HW = { items: null, totals: null, gameye: false, failed: false, kind: "", loading: null };
let hwDialog = null;

function hardwareApply(body) {
  HW.items = body.items || [];
  HW.totals = body.totals || null;
  HW.gameye = !!body.gameye;
  HW.failed = false;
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
    const t = e.target.closest("[data-hw-kind], [data-hw], #hwAdd, #hwAddEmpty");
    if (!t || !host.contains(t)) return;
    if (t.dataset.hwKind != null) { HW.kind = t.dataset.hwKind; renderHardware(); return; }
    if (t.id === "hwAdd" || t.id === "hwAddEmpty") { openHardwareEditor(null); return; }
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

wireHardware();
