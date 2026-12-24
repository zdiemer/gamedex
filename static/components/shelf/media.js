"use strict";

// UI components for media.js. Feature state and orchestration remain in that module.

function objHtml(m, src, kase) {
  // A game card is its own kind: folded into "cart" it wore a cartridge's 13px of edge, so a 3.8mm
  // DS card came out of its box as thick as a Game Boy Advance cartridge.
  const kind = m.kind === "umd" ? "umd" : m.kind === "disc" ? "disc" : m.kind === "card" ? "card" : "cart";
  const seat = mediaSizing(m, kase).seat;
  const cdepth = objDepth(m, seat);
  // One count for both places the object is drawn, taken from whichever is thicker there — the
  // panel keeps OBJ_DEPTH (it is tuned, and it is the view that looks right), the case gets the
  // real millimetres.
  const n = objSlices(Math.max(OBJ_DEPTH[kind], cdepth), kind === "cart" || kind === "card");
  const slices = Array.from({ length: n }, (_, i) =>
    `<i class="md-slice" style="--i:${i + 1}"></i>`).join("");
  // The SIDES of a cartridge or card are four real walls standing at right angles to it. The
  // slices alone are planes parallel to the face, so edge-on — exactly where you look for an
  // object's thickness — every one of them is seen side-on and the object vanished. The walls
  // run round the scan's own rectangle (the scans are cut to the object; media.js measures the
  // aspect once it loads) and the slices only have to fill out the corners and notches.
  const hull = kind === "cart" || kind === "card"
    ? `<span class="md-hull"><b class="md-wall w-t"></b><b class="md-wall w-b"></b><b class="md-wall w-l"></b><b class="md-wall w-r"></b></span>`
    : "";
  // The scan is an <img>, not a background: it decides the object's size (object-fit: contain),
  // and the slices' masks are contain-fitted to the same box, so every layer lines up exactly.
  // --pdepth is the panel's tuned thickness; inside a case CSS swaps in the real one, --cdepth.
  // (It used to be --depth itself, set inline, which no stylesheet rule can override — so the
  // case's "real thickness" rule never applied and every medium wore the panel's depth.)
  // `gcard`, not `card`: .card is the site's poster card, and it framed the game card in a border.
  return `<div class="md-obj ${kind === "card" ? "gcard" : kind}" style="--scan:url('${escapeHtml(src)}');--pdepth:${OBJ_DEPTH[kind]}px;--cdepth:${cdepth.toFixed(2)}px;--n:${n};--base:${OBJ_BASE}px;--seat:${seat.toFixed(3)}">
    <i class="md-plate"></i>${slices}${hull}
    <img class="md-face" src="${escapeHtml(src)}" alt="" draggable="false">
  </div>`;
}

/* The fallback disc, for an optical game with no scan of its own: the cover masked into a ring,
   with a clear hub and a rainbow read side. Not a cheat — a printed disc largely IS the cover in
   a circle — but the panel says it's derived. */
function discHtml(m, art) {
  const face = art.disc || art.cover;
  const kind = m.kind === "umd" ? "md-umd" : "md-disc";
  return `<div class="${kind}${m.mini ? " mini" : ""}"
    style="--ms:${m.size}px;--tint:${m.tint}${face ? `;--face:url('${escapeHtml(face)}')` : ""}">
    ${m.kind === "umd"
      // The UMD is a flat card with nothing behind it, so its sheen can stay a blended child.
      // A DISC cannot afford one — it has a read side to show, and blending flattens the 3D it
      // needs to hide behind the label. Its rainbow lives in its own background (see .md-disc).
      ? `<span class="md-sheen"></span><span class="md-umd-shell"></span>`
      : `<span class="md-hub"></span><span class="md-under"></span>`}
  </div>`;
}

/* The model, whatever it turns out to be: the scan if we have one, else a fallback disc for an
   optical game, else nothing at all — because a cartridge we haven't scanned is a cartridge we
   would have to invent. */
function mediaModelHtml(g) {
  const m = mediaFor(g.p);
  if (!m) return "";
  const art = mediaArt(g);
  // The box's fitted width when it has one — see shFitCase; the table's, until then.
  if (art.scan) return objHtml(m, art.scan, { w: g.fitW ?? g.case?.w, h: g.case?.h });
  return (m.kind === "disc" || m.kind === "umd") ? discHtml(m, art) : "";
}

/* The panel that appears when you open a box. */
function mediaPanelHtml(g) {
  const m = mediaFor(g.p);
  const art = mediaArt(g);
  const archive = !!(art.manual || art.manualPdf);
  if (!m && !archive && !art.ssManual) return "";

  const model = mediaModelHtml(g);

  // Say where the object came from. A derived disc is a guess and shouldn't pretend otherwise.
  const provenance = !m ? ""
    : art.scan ? `<span class="md-src real">Real ${mediaWord(m)} scan · ScreenScraper</span>`
    : art.disc ? `<span class="md-src real">Real disc scan · GameTDB</span>`
    : model ? `<span class="md-src derived">Disc face from the box art</span>`
    : `<span class="md-src none">No scan of the ${mediaWord(m)} yet</span>`;

  // No stage at all for a platform with no physical medium (a PC game with a manual): an empty
  // case is only worth drawing where there is something that should have been in it.
  return `<div class="md-panel" id="mdPanel">
    ${!m ? "" : `<div class="md-stage${model ? "" : " empty"}">${model || `<span class="md-nothing">Empty case</span>`}</div>`}
    <div class="md-side">
      ${m ? `<div class="md-what">${escapeHtml(mediaName(m, g.p))}</div>${provenance}` : ""}
      ${archive || art.ssManual
        ? `<button class="sh-btn primary" id="mdManual">${icon("i-review", 14)} Read the manual</button>
           <span class="md-src">${archive
             ? `Internet Archive${art.manualPages ? ` · ${art.manualPages} pages` : ""}`
             : `ScreenScraper${art.ssManualNote ? ` · ${escapeHtml(art.ssManualNote)}` : ""}`}</span>`
        : `<span class="md-src none">No manual found</span>`}
    </div>
  </div>`;
}

/* The manual itself. The Internet Archive's BookReader pages, zooms and searches a scan already —
   building a PDF viewer to re-render something they already render would be daft.

   Three sources, best first: the Archive's PDF (our cached copy), their BookReader, and only
   when the Archive has neither, ScreenScraper's PDF (also served off our volume once fetched).
   g is a shelf row, or {mk, t, k} from the drawer. */
function openManual(g) {
  const art = mediaArt(g);
  const archive = !!(art.manual || art.manualPdf);
  if (!archive && !art.ssManual) return;
  // Prefer our PVC-cached PDF in the browser's own viewer: a booklet opened before
  // comes off local disk in a blink. Only when the Archive item has no PDF do we
  // fall back to their BookReader embed (which boots over the network every time).
  const ss = !archive;
  const pdf = art.manualPdf ? cManual(art.manualPdf) : ss ? art.ssManual : "";
  const src = pdf ? `${pdf}#view=FitH` : art.manual;
  const say = ss ? "Fetching the booklet from ScreenScraper…"
    : pdf ? "Loading the booklet…" : "Fetching the booklet from the Internet Archive…";
  const from = ss ? `ScreenScraper${art.ssManualNote ? ` · ${art.ssManualNote}` : ""}` : "Internet Archive";
  const out = ss
    ? `<a class="sh-btn" href="${escapeHtml(art.ssManual)}" target="_blank" rel="noopener">Open the PDF ↗</a>`
    : `<a class="sh-btn" href="${escapeHtml(art.manualUrl)}" target="_blank" rel="noopener">Open at the Archive ↗</a>`;
  const host = document.createElement("div");
  host.className = "md-scrim";
  host.innerHTML = `
    <div class="md-book" role="dialog" aria-label="Manual for ${escapeHtml(g.t)}">
      <div class="md-book-bar">
        <b>${escapeHtml(g.t)}</b>
        <span class="muted">Instruction booklet · ${escapeHtml(from)}</span>
        ${out}
        <button class="sh-btn" id="mdClose">Close</button>
      </div>
      <div class="md-book-body">
        <div class="md-skel" aria-hidden="true">
          <div class="md-skel-page"><i></i><i></i><i></i><i></i><i></i></div>
          <div class="md-skel-page"><i></i><i></i><i></i><i></i><i></i></div>
          <span class="md-skel-say">${say}</span>
        </div>
        <iframe src="${escapeHtml(src)}" allowfullscreen frameborder="0"></iframe>
      </div>
    </div>`;
  let skeletonTimer;
  const { close } = mountUiDialog(host, { onClose: () => clearTimeout(skeletonTimer) });
  /* The Archive's BookReader takes a few seconds to boot, and until it does the iframe is a blank
     white rectangle that reads as broken. Hold a pair of skeleton pages over it until it loads —
     and drop them on `load` whether or not it succeeded, so a failure shows the reader's own error
     rather than a shimmer that never ends. */
  const frame = host.querySelector("iframe");
  const skel = host.querySelector(".md-skel");
  frame.addEventListener("load", () => {
    skel.classList.add("gone");
    /* ScreenScraper's booklet is fetched the first time anyone opens it, so it can be missing
       for a while: their quota is spent for the day, or the fetch permits are busy. The route
       says so with a 404, which would otherwise sit in the frame as a line of JSON. Same
       origin, so the frame's document type can be read; a PDF viewer won't report JSON. */
    let failed = false;
    try { failed = ss && /json|text\/plain/.test(frame.contentDocument?.contentType || ""); } catch (_) {}
    if (failed) {
      host.querySelector(".md-book-body").innerHTML = `<p class="md-src none md-fail">ScreenScraper couldn't send this booklet just now. Try again later.</p>`;
    }
  }, { once: true });
  skeletonTimer = setTimeout(() => skel.classList.add("gone"), 12000);      // never shimmer forever
  host.querySelector("#mdClose").onclick = () => close();
}

/* The average colour of the object's outermost opaque pixels: for each row and column of a
   small copy, the first and last pixel that is really there. That's the shell's moulded edge
   on nearly every scan; the label is further in. Null if the canvas can't be read. */
function mediaRimColour(img) {
  const N = 40;
  try {
    const cv = document.createElement("canvas");
    cv.width = N; cv.height = N;
    const cx = cv.getContext("2d", { willReadFrequently: true });
    cx.drawImage(img, 0, 0, N, N);
    const d = cx.getImageData(0, 0, N, N).data;
    const on = (x, y) => d[(y * N + x) * 4 + 3] > 200;
    let r = 0, g = 0, b = 0, n = 0;
    const take = (x, y) => { const i = (y * N + x) * 4; r += d[i]; g += d[i + 1]; b += d[i + 2]; n++; };
    for (let y = 0; y < N; y++) {
      let x0 = 0; while (x0 < N && !on(x0, y)) x0++;
      let x1 = N - 1; while (x1 > x0 && !on(x1, y)) x1--;
      if (x0 < N) { take(x0, y); if (x1 > x0) take(x1, y); }
    }
    for (let x = 0; x < N; x++) {
      let y0 = 0; while (y0 < N && !on(x, y0)) y0++;
      let y1 = N - 1; while (y1 > y0 && !on(x, y1)) y1--;
      if (y0 < N) { take(x, y0); if (y1 > y0) take(x, y1); }
    }
    if (n < 8) return null;
    const hex = (k) => "#" + [r, g, b].map((v) => Math.round(Math.min(255, (v / n) * k))
      .toString(16).padStart(2, "0")).join("");
    // The sides a shade under the rim (the rim is lit, the wall faces away), the back darker.
    return { edge: hex(0.86), plate: hex(0.7) };
  } catch (_) { return null; }
}
