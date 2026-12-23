"use strict";

/* "Do I own this?" by barcode (#57).

   The global search answers the question by name. This answers it by the box in your hand:
   the barcode button next to the search box opens a dialog that reads the UPC with the
   camera (BarcodeDetector, where the browser has it) or takes the digits typed in. The
   server (src/upc.py) turns the code into a retail title through UPCitemdb and matches
   it against your games and orders. Here we only decide what that means for the copies
   you have: owned, on order, played but not owned, or not here at all.

   When the match is wrong or missing, you pick the right game and the server remembers
   that barcode, so the next scan of it answers straight away without asking UPCitemdb.

   Owner only, like the server route: a fresh lookup spends a small daily allowance.
   Markup lives in components/lists/scan.js. */

const SCAN_FORMATS = ["upc_a", "ean_13", "upc_e", "ean_8"];
const scanState = { dialog: null, stream: null, timer: 0, answer: null, picking: false, last: "", seen: 0, busy: false };

// The barcode as digits if its check digit is right, else "". Same rule as upc.py, so a
// misread frame never reaches the server.
function scanCode(raw) {
  let d = String(raw || "").replace(/\D/g, "");
  if (d.length === 13 && d[0] === "0") d = d.slice(1);
  if (![8, 12, 13].includes(d.length)) return "";
  const body = d.slice(0, -1);
  let sum = 0;
  for (let i = 0; i < body.length; i++) sum += Number(body[body.length - 1 - i]) * (i % 2 === 0 ? 3 : 1);
  return (10 - (sum % 10)) % 10 === Number(d.at(-1)) ? d : "";
}

// What your sheets say about one match key: the copies in My Games and on order.
function scanOwnership(k) {
  const games = ((DATA && DATA.sheets.games && DATA.sheets.games.rows) || []).filter((r) => r._k === k);
  const orders = ((DATA && DATA.sheets.onOrder && DATA.sheets.onOrder.rows) || []).filter((r) => r._k === k);
  return {
    row: games[0] || orders[0] || null,
    sheet: games.length ? "games" : "onOrder",
    owned: games.some((r) => r.owned === true),
    tracked: games.length > 0,
    completed: games.some((r) => r.completed),
    onorder: orders.length > 0,
  };
}

const scanCanUseCamera = () =>
  typeof window.BarcodeDetector === "function" && !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

function scanStopCamera() {
  clearTimeout(scanState.timer);
  scanState.timer = 0;
  if (scanState.stream) scanState.stream.getTracks().forEach((t) => t.stop());
  scanState.stream = null;
  const view = document.getElementById("scanView");
  if (view) view.hidden = true;
}

async function scanStartCamera() {
  const view = document.getElementById("scanView");
  const video = document.getElementById("scanVideo");
  const hint = document.getElementById("scanHint");
  if (!view || !video) return;
  view.hidden = false;
  let formats = SCAN_FORMATS;
  try {
    const supported = await window.BarcodeDetector.getSupportedFormats();
    formats = SCAN_FORMATS.filter((f) => supported.includes(f));
  } catch (_) { /* older builds: ask for all four and let the detector decide */ }
  if (!formats.length) { scanCameraFailed("This browser's barcode reader can't read UPCs. Type the digits instead."); return; }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
  } catch (e) {
    scanCameraFailed(e && e.name === "NotAllowedError"
      ? "Camera access was refused. Type the digits instead, or allow the camera and reopen this."
      : "Couldn't start the camera. Type the digits instead.");
    return;
  }
  if (!scanState.dialog) { stream.getTracks().forEach((t) => t.stop()); return; }   // closed meanwhile
  scanState.stream = stream;
  video.srcObject = stream;
  try { await video.play(); } catch (_) { /* autoplay refusals still show frames once muted */ }
  const detector = new window.BarcodeDetector({ formats });
  scanState.last = ""; scanState.seen = 0;
  const tick = async () => {
    if (!scanState.stream) return;
    try {
      const codes = await detector.detect(video);
      const hit = codes.map((c) => scanCode(c.rawValue)).find(Boolean);
      // The same code in two frames running, so a half-focused misread can't win.
      if (hit && hit === scanState.last) scanState.seen++;
      else { scanState.last = hit || ""; scanState.seen = hit ? 1 : 0; }
      if (hit && scanState.seen >= 2) {
        if (navigator.vibrate) navigator.vibrate(40);
        scanStopCamera();
        scanLookup(hit);
        return;
      }
      if (hint) hint.textContent = hit ? "Hold still…" : "Point the camera at the barcode.";
    } catch (_) { /* a frame the detector couldn't use */ }
    scanState.timer = setTimeout(tick, 180);
  };
  tick();
}

function scanCameraFailed(msg) {
  scanStopCamera();
  if (!scanState.answer) scanPaint({ note: msg });
  document.getElementById("scanCode")?.focus();
}

function scanRender() {
  if (!scanState.answer) return;
  scanPaint({ answer: scanState.answer, ownership: scanOwnership, picking: scanState.picking });
  maybeEnrich([scanState.answer.best].filter(Boolean).map((k) => scanOwnership(k).row).filter(Boolean));
}

async function scanLookup(raw) {
  const code = scanCode(raw);
  if (!scanState.dialog) return;
  if (!code) {
    scanPaint({ note: "That isn't a valid barcode. Check the digits, all of them, including the small ones at each end." });
    return;
  }
  if (scanState.busy) return;
  scanState.busy = true;
  scanState.answer = null; scanState.picking = false;
  const input = document.getElementById("scanCode");
  if (input) input.value = code;
  scanPaint({ note: `Looking up ${code}…` });
  try {
    const r = await fetch(`api/upc/${encodeURIComponent(code)}`, { cache: "no-store" });
    if (r.status === 401) throw new Error("Your session has ended. Sign in again to scan.");
    if (!r.ok) throw new Error(((await r.json().catch(() => null)) || {}).detail || `Lookup failed (${r.status}).`);
    scanState.answer = await r.json();
    scanRender();
  } catch (e) {
    scanPaint({ note: e.message || "Lookup failed." });
  } finally {
    scanState.busy = false;
  }
}

async function scanLearn(k) {
  const a = scanState.answer;
  if (!a || scanState.busy) return;
  scanState.busy = true;
  try {
    const r = await fetch(`api/upc/${encodeURIComponent(a.code)}/learn`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ k: k || null }),
    });
    if (!r.ok) throw new Error(((await r.json().catch(() => null)) || {}).detail || `Couldn't save that (${r.status}).`);
    scanState.answer = await r.json();
    scanState.picking = false;
    scanRender();
  } catch (e) {
    showToast(e.message || "Couldn't remember that barcode.");
  } finally {
    scanState.busy = false;
  }
}

// The picker under "Pick it from your games": the global search's own matcher, games and
// orders, one row per match key.
function scanPick(q) {
  const terms = foldText(q || "").split(/\s+/).filter(Boolean);
  if (!terms.length) { scanPaintPicked(null, scanOwnership); return; }
  const { lists: [games, orders], fuzzy } = searchRowsGated(searchSheetSources(["games", "onOrder"]), terms);
  const seen = new Set();
  const rows = [...games, ...orders].filter((r) => r._k && !seen.has(r._k) && seen.add(r._k))
    .sort((a, b) => searchScore(b, terms, fuzzy) - searchScore(a, terms, fuzzy)).slice(0, 8);
  scanPaintPicked(rows, scanOwnership);
}

function scanAgain() {
  scanState.answer = null; scanState.picking = false;
  scanPaint(null);
  const input = document.getElementById("scanCode");
  if (input) input.value = "";
  if (scanCanUseCamera()) scanStartCamera();
  else input?.focus();
}

function openScan() {
  if (scanState.dialog || !IS_ADMIN) return;
  const camera = scanCanUseCamera();
  scanState.answer = null; scanState.picking = false;
  scanState.dialog = openUiDialog({
    html: scanDialogHtml({ camera }), label: "Scan a barcode", panelClass: "scan-dialog",
    onClose: () => { scanStopCamera(); scanState.dialog = null; scanState.answer = null; },
  });
  const host = scanState.dialog.host;
  host.querySelector("#scanForm").addEventListener("submit", (e) => {
    e.preventDefault();
    scanStopCamera();
    scanLookup(host.querySelector("#scanCode").value);
  });
  host.addEventListener("input", (e) => { if (e.target.id === "scanPick") scanPick(e.target.value); });
  host.addEventListener("click", (e) => {
    const t = e.target.closest("[data-scan-learn],[data-scan-forget],[data-scan-wrong],[data-scan-search],[data-scan-again],[data-scan-open]");
    if (!t) return;
    if (t.dataset.scanLearn) scanLearn(t.dataset.scanLearn);
    else if (t.hasAttribute("data-scan-forget")) scanLearn(null);
    else if (t.hasAttribute("data-scan-wrong")) { scanState.picking = true; scanRender(); host.querySelector("#scanPick")?.focus(); }
    else if (t.hasAttribute("data-scan-again")) scanAgain();
    else if (t.dataset.scanSearch) {
      const q = t.dataset.scanSearch;
      scanState.dialog.close();
      const box = $("#search");
      box.value = q;
      box.dispatchEvent(new Event("input", { bubbles: true }));
    } else if (t.dataset.scanOpen) {
      const st = scanOwnership(t.dataset.scanOpen);
      scanState.dialog.close();
      if (st.row) openDrawer(st.row, st.sheet);
    }
  });
  if (camera) scanStartCamera();
  else host.querySelector("#scanCode").focus();
}

$("#scanBtn")?.addEventListener("click", openScan);
