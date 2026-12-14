"use strict";

// UI components for chrome.js. Feature state and orchestration remain in that module.

function cmdkRender() {
  const host = $("#cmdkResults");
  if (!cmdk.results.length) {
    host.innerHTML = `<div class="cmdk-none">No matches</div>`;
    return;
  }
  host.innerHTML = cmdk.results.map((r, i) => {
    const cover = r.row ? coverSrc(ENRICH[r.row._k], "cover_small") : "";
    const art = r.row
      ? (cover ? `<img src="${escapeHtml(cover)}" alt="">` : `<span class="cmdk-ph">${icon("i-library", 15)}</span>`)
      : "";
    return `<button class="cmdk-item${i === cmdk.sel ? " sel" : ""}" data-i="${i}">
      ${art}<span class="cmdk-txt"><b>${escapeHtml(r.label)}</b>${r.sub ? `<span>${escapeHtml(r.sub)}</span>` : ""}</span>
      <span class="cmdk-kind">${escapeHtml(r.kind)}</span></button>`;
  }).join("");
  const sel = host.querySelector(".cmdk-item.sel");
  if (sel) sel.scrollIntoView({ block: "nearest" });
  host.querySelectorAll(".cmdk-item").forEach((el) => {
    el.onclick = () => cmdkRun(+el.dataset.i);
  });
}

/**
 * @component Show a short status message in the persistent app toast.
 * @param {string} msg - Plain message text.
 * @param {string} [ico] - Optional trusted sprite identifier.
 * @returns {undefined} Updates #toast and schedules its dismissal.
 * @requires $, icon, escapeHtml; persistent #toast element and .toast styles.
 * @events No action events; the toast fades after 2.5 seconds.
 * @cleanup Keep #toast mounted for the app lifetime. The function manages its display timer and returns no disposer.
 * @escaping msg is escaped. ico must be a trusted application icon identifier.
 * @example
 * showToast("Saved", "i-check");
 */
function showToast(msg, ico) {
  const t = $("#toast");
  // An optional site icon in place of text marks like "✓" — status reads as UI,
  // not as punctuation bolted onto the sentence.
  t.innerHTML = (ico ? icon(ico, 14) + " " : "") + escapeHtml(msg);
  t.hidden = false;
  requestAnimationFrame(() => t.classList.add("show"));
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { t.classList.remove("show"); setTimeout(() => (t.hidden = true), 250); }, 2500);
}

function applyAdminUI() {
  const acct = $("#account");
  // Two tiers now that anyone can sign up. IS_USER: a signed-in account, which owns its
  // own library and syncs its own prefs. IS_ADMIN: the instance owner, whose extra
  // controls change what everybody sees or read private infrastructure.
  $("#refresh").hidden = !IS_ADMIN;          // the Dropbox re-poll; the endpoint is gated too
  // Wishlist builds from your own Wishlisted rows (plus the owner's platform wishlists).
  const wl = $("#tabWishlist");
  if (wl) wl.hidden = !IS_USER;
  // Swipe accepts recommendations into your library, so it needs one.
  const swipe = $("#tabSwipe");
  if (swipe) swipe.hidden = !IS_USER;
  // Health is the data-quality dashboard over your own collection.
  const health = $("#tabHealth");
  if (health) health.hidden = !IS_USER;
  const libGrp = $("#navLibrary");
  if (libGrp) libGrp.hidden = !IS_USER;
  // The seasonal-event preview board moves the app's clock; the component library is a
  // workshop. Both stay with the admin.
  const evb = $("#tabEvents");
  if (evb) evb.hidden = !IS_ADMIN;
  const adminGrp = $("#navAdmin");
  if (adminGrp) adminGrp.hidden = !IS_ADMIN;
  // "Pending" is about the owner's spreadsheet catching up. For everyone else the
  // overlay IS the library, so the same list is just what you've added and changed.
  const pend = $("#navPending span");
  if (pend) pend.textContent = IS_ADMIN ? "Pending edits" : "Added & edited";
  const imp = $("#navImport");
  if (imp) imp.hidden = IS_ADMIN;            // the owner's library is the Dropbox workbook
  if (!acct) return;
  if (IS_USER) {
    acct.title = `Signed in as ${ME.username} · account`;
    acct.setAttribute("aria-label", "Account");
    acct.classList.add("signed-in");
    // Your initial in the accent coin — the signed-in state you can see at a glance.
    acct.textContent = String(ME.username || "?").trim().charAt(0).toUpperCase() || "?";
  } else {
    acct.title = "Sign in";
    acct.setAttribute("aria-label", "Sign in");
    acct.classList.remove("signed-in");
    acct.innerHTML = icon("i-user", 16);
  }
}

function openAuthModal(inner) {
  closeAuthModal();
  authDialog = openUiDialog({ html: inner, className: "auth", panelClass: "ce-narrow",
    onClose: () => { authDialog = null; } });
  return authDialog.host;
}

// One error line per form; every message passed in is escaped where it lands.
function authFail(host, sel, msg) {
  const err = host.querySelector(sel);
  err.textContent = msg;
  err.hidden = false;
}

// POST JSON and return [response, body]. A network failure comes back as [null, {}].
async function authPost(url, body) {
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
                                 body: JSON.stringify(body || {}) });
    return [r, await r.json().catch(() => ({}))];
  } catch (_) { return [null, {}]; }
}

function authMessage(r, j, fallback) {
  if (!r) return "Couldn't reach the server.";
  if (r.status === 429) return "Too many attempts. Wait a few minutes and try again.";
  const m = j.error || j.detail;
  return m ? m.charAt(0).toUpperCase() + m.slice(1) + (/[.!?]$/.test(m) ? "" : ".") : fallback;
}

// A finished dialog that only says what happened next (check your inbox, done).
function openAuthNotice(title, html) {
  const host = openAuthModal(`
      <h3>${escapeHtml(title)}</h3>
      <div class="auth-notice">${html}</div>
      <div class="ce-acts"><span></span><div class="ce-right">
        <button class="sh-btn primary" type="button" id="authOk">OK</button></div></div>`);
  host.querySelector("#authOk").onclick = closeAuthModal;
}

function openLoginDialog() {
  const canSignup = !!(ME && ME.signupOpen);
  const canReset = !!(ME && ME.mailEnabled);
  const host = openAuthModal(`
      <h3>Sign in</h3>
      <div class="ce-sub">Your library, on every device</div>
      <form id="loginForm" class="auth-form" autocomplete="on">
        <label>Username or email<input id="loginUser" type="text" autocomplete="username" autofocus></label>
        <label>Password<input id="loginPass" type="password" autocomplete="current-password"></label>
        <p class="auth-err" id="loginErr" hidden></p>
        <div class="auth-resend" id="loginResend" hidden>
          <button class="linkbtn" type="button" id="loginResendBtn">Send the confirmation email again</button></div>
        <div class="ce-acts"><span>${canReset
          ? `<button class="linkbtn" type="button" id="loginForgot">Forgot password?</button>` : ""}</span>
          <div class="ce-right">
          <button class="sh-btn" type="button" id="loginCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Sign in</button>
        </div></div>
        ${canSignup ? `<p class="auth-alt">New here? <button class="linkbtn" type="button" id="loginSignup">Create an account</button></p>` : ""}
      </form>`);
  const creds = () => ({ username: host.querySelector("#loginUser").value.trim(),
                         password: host.querySelector("#loginPass").value });
  host.querySelector("#loginCancel").onclick = closeAuthModal;
  host.querySelector("#loginForgot")?.addEventListener("click", () => openForgotDialog(creds().username));
  host.querySelector("#loginSignup")?.addEventListener("click", openSignupDialog);
  host.querySelector("#loginResendBtn").onclick = async () => {
    const [r, j] = await authPost("api/verify/resend", creds());
    if (r && r.ok) openAuthNotice("Check your inbox", "<p>We sent a new confirmation link. It works once and expires in 48 hours.</p>");
    else authFail(host, "#loginErr", authMessage(r, j, "Couldn't send the email."));
  };
  host.querySelector("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    host.querySelector("#loginErr").hidden = true;
    host.querySelector("#loginResend").hidden = true;
    const [r, j] = await authPost("api/login", creds());
    if (r && r.ok) { closeAuthModal(); await authSwitched(); return; }
    if (r && r.status === 401) return authFail(host, "#loginErr", "Wrong username or password.");
    if (r && r.status === 403 && j.code === "unverified") {
      host.querySelector("#loginResend").hidden = !canReset;
      return authFail(host, "#loginErr", "Confirm your email first. The link is in your inbox.");
    }
    authFail(host, "#loginErr", authMessage(r, j, "Sign in failed."));
  });
}

function openSignupDialog() {
  const host = openAuthModal(`
      <h3>Create an account</h3>
      <div class="ce-sub">Track your own collection: add games from IGDB or import a spreadsheet</div>
      <form id="suForm" class="auth-form" autocomplete="on">
        <label>Username<input id="suUser" type="text" autocomplete="username" autofocus
          minlength="3" maxlength="24" pattern="[A-Za-z0-9][A-Za-z0-9_\\-]{2,23}"
          spellcheck="false" autocapitalize="none"></label>
        <label>Email<input id="suEmail" type="email" autocomplete="email"></label>
        <label>Password<input id="suPass" type="password" autocomplete="new-password" minlength="8"></label>
        <label>Confirm password<input id="suPass2" type="password" autocomplete="new-password"></label>
        <p class="auth-err" id="suErr" hidden></p>
        <div class="ce-acts"><span><button class="linkbtn" type="button" id="suLogin">I have an account</button></span>
          <div class="ce-right">
          <button class="sh-btn" type="button" id="suCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Create account</button>
        </div></div>
      </form>`);
  host.querySelector("#suCancel").onclick = closeAuthModal;
  host.querySelector("#suLogin").onclick = openLoginDialog;
  host.querySelector("#suForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    host.querySelector("#suErr").hidden = true;
    const username = host.querySelector("#suUser").value.trim();
    const email = host.querySelector("#suEmail").value.trim();
    const password = host.querySelector("#suPass").value;
    if (password.length < 8) return authFail(host, "#suErr", "Use at least 8 characters for the password.");
    if (password !== host.querySelector("#suPass2").value) return authFail(host, "#suErr", "The passwords don't match.");
    const [r, j] = await authPost("api/signup", { username, email, password });
    if (r && r.ok) {
      openAuthNotice("Check your inbox", `<p>We sent a confirmation link to
        <b>${escapeHtml(j.email || email)}</b>. Open it on this device or any other to finish
        creating your account.</p><p class="muted">It expires in 48 hours. No email? Check spam,
        or sign in to send another.</p>`);
      return;
    }
    authFail(host, "#suErr", authMessage(r, j, "Couldn't create the account."));
  });
}

function openForgotDialog(prefill) {
  const host = openAuthModal(`
      <h3>Reset your password</h3>
      <div class="ce-sub">We'll email you a link to choose a new one</div>
      <form id="fgForm" class="auth-form">
        <label>Email<input id="fgEmail" type="email" autocomplete="email" autofocus
          value="${escapeHtml(prefill && prefill.includes("@") ? prefill : "")}"></label>
        <p class="auth-err" id="fgErr" hidden></p>
        <div class="ce-acts"><span></span><div class="ce-right">
          <button class="sh-btn" type="button" id="fgCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Send link</button>
        </div></div>
      </form>`);
  host.querySelector("#fgCancel").onclick = closeAuthModal;
  host.querySelector("#fgForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = host.querySelector("#fgEmail").value.trim();
    const [r, j] = await authPost("api/password/forgot", { email });
    if (r && r.ok) {
      openAuthNotice("Check your inbox", `<p>If <b>${escapeHtml(email)}</b> belongs to an
        account, a reset link is on its way. It works once and expires in an hour.</p>`);
      return;
    }
    authFail(host, "#fgErr", authMessage(r, j, "Couldn't send the link."));
  });
}

function openResetDialog(token) {
  const host = openAuthModal(`
      <h3>Choose a new password</h3>
      <form id="rsForm" class="auth-form">
        <label>New password<input id="rsPass" type="password" autocomplete="new-password" autofocus minlength="8"></label>
        <label>Confirm new password<input id="rsPass2" type="password" autocomplete="new-password"></label>
        <p class="auth-err" id="rsErr" hidden></p>
        <div class="ce-acts"><span></span><div class="ce-right">
          <button class="sh-btn" type="button" id="rsCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Save and sign in</button>
        </div></div>
      </form>`);
  host.querySelector("#rsCancel").onclick = closeAuthModal;
  host.querySelector("#rsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = host.querySelector("#rsPass").value;
    if (password.length < 8) return authFail(host, "#rsErr", "Use at least 8 characters.");
    if (password !== host.querySelector("#rsPass2").value) return authFail(host, "#rsErr", "The passwords don't match.");
    const [r, j] = await authPost("api/password/reset", { token, password });
    if (r && r.ok) { closeAuthModal(); await authSwitched(); return; }
    authFail(host, "#rsErr", authMessage(r, j, "Couldn't reset the password."));
  });
}

function openAccountMenu() {
  const host = openAuthModal(`
      <h3>${escapeHtml(ME.username)}</h3>
      <div class="ce-sub">${escapeHtml(ME.email || (IS_ADMIN ? "Owner" : "Signed in"))}</div>
      <div class="auth-menu">
        ${IS_ADMIN ? `<button class="sh-btn" id="acctPlat" type="button">${icon("i-play", 14)} Linked platforms</button>` : ""}
        ${IS_ADMIN ? "" : `<button class="sh-btn" id="acctImport" type="button">${icon("i-package", 14)} Import games</button>`}
        <button class="sh-btn" id="acctPw" type="button">${icon("i-lock", 14)} Change password</button>
        ${ME.mailEnabled ? `<button class="sh-btn" id="acctEmail" type="button">Change email</button>` : ""}
        <button class="sh-btn" id="acctExport" type="button">Download my data</button>
        <button class="sh-btn" id="acctOut" type="button">Log out</button>
        ${IS_ADMIN ? "" : `<button class="linkbtn danger" id="acctDelete" type="button">Delete account…</button>`}
      </div>`);
  host.querySelector("#acctPlat")?.addEventListener("click", openPlatformsDialog);
  host.querySelector("#acctImport")?.addEventListener("click", openImportDialog);
  host.querySelector("#acctPw").onclick = openPasswordDialog;
  host.querySelector("#acctEmail")?.addEventListener("click", openEmailDialog);
  host.querySelector("#acctDelete")?.addEventListener("click", openDeleteDialog);
  host.querySelector("#acctExport").onclick = () => { location.href = "api/account/export"; };
  host.querySelector("#acctOut").onclick = async () => {
    try { await fetch("api/logout", { method: "POST" }); } catch (_) {}
    closeAuthModal();
    await authSwitched();
  };
}

function openEmailDialog() {
  const host = openAuthModal(`
      <h3>Change email</h3>
      <div class="ce-sub">Now: ${escapeHtml(ME.email || "none")}</div>
      <form id="emForm" class="auth-form">
        <label>New email<input id="emNew" type="email" autocomplete="email" autofocus></label>
        <label>Password<input id="emPass" type="password" autocomplete="current-password"></label>
        <p class="auth-err" id="emErr" hidden></p>
        <div class="ce-acts"><span></span><div class="ce-right">
          <button class="sh-btn" type="button" id="emCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Send confirmation</button>
        </div></div>
      </form>`);
  host.querySelector("#emCancel").onclick = closeAuthModal;
  host.querySelector("#emForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = host.querySelector("#emNew").value.trim();
    const [r, j] = await authPost("api/account/email",
      { email, password: host.querySelector("#emPass").value });
    if (r && r.ok) {
      openAuthNotice("Confirm the new address", `<p>We sent a link to <b>${escapeHtml(email)}</b>.
        Your account keeps the old address until you open it.</p>`);
      return;
    }
    authFail(host, "#emErr", authMessage(r, j, "Couldn't change the email."));
  });
}

function openDeleteDialog() {
  const host = openAuthModal(`
      <h3>Delete account</h3>
      <div class="auth-notice"><p>This removes <b>${escapeHtml(ME.username)}</b> and its whole
        library: every game you added, every edit, streak and saved view. It can't be undone.
        Download your data first if you want a copy.</p></div>
      <form id="delForm" class="auth-form">
        <label>Password<input id="delPass" type="password" autocomplete="current-password" autofocus></label>
        <p class="auth-err" id="delErr" hidden></p>
        <div class="ce-acts"><span></span><div class="ce-right">
          <button class="sh-btn" type="button" id="delCancel">Cancel</button>
          <button class="sh-btn danger" type="submit">Delete everything</button>
        </div></div>
      </form>`);
  host.querySelector("#delCancel").onclick = closeAuthModal;
  host.querySelector("#delForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const [r, j] = await authPost("api/account/delete", { password: host.querySelector("#delPass").value });
    if (r && r.ok) { closeAuthModal(); await authSwitched(); return; }
    authFail(host, "#delErr", authMessage(r, j, "Couldn't delete the account."));
  });
}

function openImportDialog() {
  const host = openAuthModal(`
      <h3>Import games</h3>
      <div class="ce-sub">Bring a collection you already keep somewhere else</div>
      <div class="auth-import">
        <section>
          <h4>From a CSV</h4>
          <p class="muted">Any export with a <b>Title</b> (or Name) and a <b>Platform</b> column.
            Year, Owned, Completed, Rating, Hours, Status, Format and Notes are picked up when
            present. Each line becomes a game; duplicates are skipped.</p>
          <label class="sh-btn"><input id="impCsv" type="file" accept=".csv,text/csv" hidden>Choose CSV…</label>
        </section>
        <section>
          <h4>From a workbook</h4>
          <p class="muted">An .xlsx laid out like this site's own sheet: <b>Games</b>, then
            optionally <b>Games On Order</b> and <b>Finished Games</b>. It becomes the base of
            your library, and games you add here stay on top of it. Importing again replaces it.</p>
          <label class="sh-btn"><input id="impXlsx" type="file" accept=".xlsx" hidden>Choose workbook…</label>
          ${ME.library === "workbook" ? `<button class="linkbtn danger" type="button" id="impDrop">Remove the imported workbook</button>` : ""}
        </section>
        <p class="auth-err" id="impErr" hidden></p>
        <div class="auth-notice" id="impOut" hidden></div>
      </div>
      <div class="ce-acts"><span></span><div class="ce-right">
        <button class="sh-btn" type="button" id="impClose">Close</button></div></div>`);
  const out = host.querySelector("#impOut");
  const done = async (html) => {
    out.innerHTML = html;
    out.hidden = false;
    await reloadLibrary();
  };
  const send = async (url, file) => {
    host.querySelector("#impErr").hidden = true;
    out.hidden = true;
    let r, j = {};
    try {
      r = await fetch(url, { method: "POST", body: file });
      j = await r.json().catch(() => ({}));
    } catch (_) { r = null; }
    if (!r || !r.ok) { authFail(host, "#impErr", authMessage(r, j, "The import failed.")); return null; }
    return j;
  };
  host.querySelector("#impClose").onclick = closeAuthModal;
  host.querySelector("#impCsv").onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const j = await send("api/library/csv", f);
    if (!j) return;
    const rej = (j.rejected || []).slice(0, 12).map((x) =>
      `<li>Line ${escapeHtml(String(x.line))}: ${escapeHtml(x.reason)}</li>`).join("");
    await done(`<p><b>${j.added}</b> added${j.duplicates ? `, ${j.duplicates} already in your library` : ""}${
      j.rejectedCount ? `, <b>${j.rejectedCount}</b> skipped` : ""}.</p>${rej ? `<ul class="muted">${rej}</ul>` : ""}`);
  };
  host.querySelector("#impXlsx").onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const j = await send("api/library/workbook", f);
    if (!j) return;
    const c = j.counts || {};
    ME.library = "workbook";
    await done(`<p>Imported <b>${c.games || 0}</b> games${c.completed ? `, ${c.completed} finished` : ""}${
      c.onOrder ? `, ${c.onOrder} on order` : ""}.</p>`);
  };
  host.querySelector("#impDrop")?.addEventListener("click", async () => {
    try { await fetch("api/library/workbook", { method: "DELETE" }); } catch (_) {}
    ME.library = "empty";
    await done("<p>The imported workbook is gone. Games you added here are still in your library.</p>");
  });
}

function openPasswordDialog() {
  const host = openAuthModal(`
      <h3>Change password</h3>
      <div class="ce-sub">${escapeHtml(ME.username)}</div>
      <form id="pwForm" class="auth-form">
        <label>Current password<input id="pwCur" type="password" autocomplete="current-password" autofocus></label>
        <label>New password<input id="pwNew" type="password" autocomplete="new-password"></label>
        <label>Confirm new password<input id="pwNew2" type="password" autocomplete="new-password"></label>
        <p class="auth-err" id="pwErr" hidden></p>
        <div class="ce-acts"><span></span><div class="ce-right">
          <button class="sh-btn" type="button" id="pwCancel">Cancel</button>
          <button class="sh-btn primary" type="submit">Update</button>
        </div></div>
      </form>`);
  const err = host.querySelector("#pwErr");
  const fail = (m) => { err.textContent = m; err.hidden = false; };
  host.querySelector("#pwCancel").onclick = closeAuthModal;
  host.querySelector("#pwForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    err.hidden = true;
    const cur = host.querySelector("#pwCur").value;
    const nw = host.querySelector("#pwNew").value;
    const nw2 = host.querySelector("#pwNew2").value;
    if (nw.length < 8) return fail("New password must be at least 8 characters.");
    if (nw !== nw2) return fail("The new passwords don't match.");
    try {
      const r = await fetch("api/account/password", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ current_password: cur, new_password: nw }),
      });
      if (r.ok) { closeAuthModal(); showToast("Password changed", "i-check"); return; }
      if (r.status === 403) return fail("Your current password is wrong.");
      const j = await r.json().catch(() => ({}));
      fail(j.detail || "Couldn't change the password.");
    } catch (_) { fail("Couldn't reach the server."); }
  });
}

/**
 * @component Invite a signed-out visitor to start their own library.
 * @param {object|null} me - The /api/me answer (reads `authenticated` and `signupOpen`).
 * @returns {string} Banner HTML, or "" when the visitor is signed in or sign-ups are closed.
 * @requires icon; .signup-cta styles; a delegated click handler for [data-signup-cta].
 * @events [data-signup-cta] buttons ask the consumer to open the sign-up dialog.
 * @cleanup Stateless markup; the consumer owns the host and its listeners.
 * @escaping No data is interpolated; the copy is static.
 * @example
 * host.insertAdjacentHTML("afterbegin", signupCtaHtml(ME));
 */
function signupCtaHtml(me) {
  if (!me || me.authenticated || !me.signupOpen) return "";
  return `<div class="signup-cta">${icon("i-library", 18)}
    <span><b>This is one collector's library.</b> Start your own: add games from IGDB or import a spreadsheet.</span>
    <button class="sh-btn primary" type="button" data-signup-cta>Create an account</button></div>`;
}

/**
 * @component First-run panel for a signed-in account whose library has no games yet.
 * @param {boolean} hasWorkbook - Whether an imported workbook is the library's base.
 * @returns {string} Panel HTML with add and import actions.
 * @requires icon; .lib-empty styles; delegated click handlers for [data-lib-add] and [data-lib-import].
 * @events [data-lib-add] opens Add a game; [data-lib-import] opens the import dialog.
 * @cleanup Stateless markup; the consumer owns the host and its listeners.
 * @escaping No data is interpolated.
 * @example
 * home.innerHTML = libraryEmptyHtml(false);
 */
function libraryEmptyHtml(hasWorkbook) {
  return `<section class="lib-empty">
    ${icon("i-library", 28)}
    <h2>Your library is empty</h2>
    <p>${hasWorkbook ? "Your imported workbook has no games on its first sheet." : "Add your first game, or bring a collection you already keep somewhere else."}
      Covers, playtimes, prices and the rest fill themselves in once a game is here.</p>
    <div class="lib-empty-acts">
      <button class="sh-btn primary" type="button" data-lib-add>${icon("i-plus", 14)} Add a game</button>
      <button class="sh-btn" type="button" data-lib-import>${icon("i-package", 14)} Import a CSV or workbook</button>
    </div></section>`;
}
