"use strict";

/* Who is signed in. loadMe() asks once at boot (app.js's load()) and decides which
   admin controls show; the dialogs themselves and applyAdminUI() live in
   components/navigation/chrome.js.

   Loads after the component and before chrome.js. */

/* ---- admin login -----------------------------------------------------------
   One privileged account. The public gets a read-only app; signing in reveals the
   write controls (fix mappings, box art, refresh) and the sensitive reads (NAS, RomM),
   which the server gates too — this only decides what's shown. */
async function loadMe() {
  try {
    // The head already asked (index.html). Take that answer once; any later call — the
    // login/logout paths re-run this — goes to the network as before.
    const pre = window.__boot && window.__boot.me;
    if (pre) window.__boot.me = null;
    const r = (await pre) || await fetch("api/me");
    if (r.ok) { ME = await r.json(); IS_ADMIN = !!ME.authenticated; }
  } catch (_) { /* offline: stay public */ }
  applyAdminUI();
}

let authDialog = null;
function closeAuthModal() { authDialog?.close(); }

$("#account").addEventListener("click", () => {
  if (IS_ADMIN) openAccountMenu(); else openLoginDialog();
});
