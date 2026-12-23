/* "Do I own this?" by barcode (#57), in a real browser against the live library.

   /api/upc is answered here, built from real rows of the library, so the dialog is
   driven end to end without spending UPCitemdb lookups. /api/me is answered too, so the
   scan button's owner-only visibility can be checked both ways. Every other write is
   refused (POST /api/enrichment, the
   app's batch read, is let through).

   1. Signed out: no scan button.
   2. Camera path: a stand-in BarcodeDetector and a canvas "camera". The code has to be
      read in two frames running, then the camera is released and the answer shows
      "You own this" with the game's card. The card opens the game's drawer.
   3. Typed path (no BarcodeDetector): a bad check digit never reaches the server; an
      unknown game says "Not in your collection on <platform>"; "Not this game?" lists
      alternatives and a library picker; picking one teaches the barcode (POST learn) and
      shows "remembered"; "Forget this barcode" clears it; a spent quota says so; "Search"
      hands the cleaned title to the global search.

   Run:  GAMEDEX_UI_URL=http://127.0.0.1:18092 node tools/tests/barcode-scan.cjs */
const assert = require('node:assert/strict');

const BASE = process.env.GAMEDEX_UI_URL;
if (!BASE) {
  console.log('skip: set GAMEDEX_UI_URL to the static/API proxy origin');
  process.exit(0);
}
const { chromium } = require('playwright');
const ready = () => typeof DATA !== 'undefined' && DATA && typeof ENRICH_READY !== 'undefined' && ENRICH_READY;

const OWNED = '045496870010';       // answered as a confident match to an owned game
const MISS = '045496590420';        // a product with no confident match
const QUOTA = '045496590741';       // today's lookups are spent

async function newPage(browser, { admin, camera }) {
  const context = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const state = { lookups: [], learns: [], writes: [], answers: {} };
  await context.route('**/api/**', async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.pathname === '/api/me') return route.fulfill({ json: admin ? { authenticated: true, username: 'Test' } : { authenticated: false } });
    if (url.pathname === '/api/prefs' && req.method() === 'GET') return route.fulfill({ json: { prefs: {}, revs: {} } });
    let m = url.pathname.match(/^\/api\/upc\/(\d+)$/);
    if (m && req.method() === 'GET') {
      state.lookups.push(m[1]);
      return route.fulfill({ json: state.answers[m[1]] });
    }
    m = url.pathname.match(/^\/api\/upc\/(\d+)\/learn$/);
    if (m && req.method() === 'POST') {
      const k = JSON.parse(req.postData()).k;
      state.learns.push([m[1], k]);
      const a = { ...state.answers[m[1]], learned: k, best: k || state.answers[m[1]].best };
      return route.fulfill({ json: a });
    }
    // POST /api/enrichment is the app's batch READ of per-game detail; everything else is a write.
    if (url.pathname === '/api/enrichment' && req.method() === 'POST') return route.continue();
    if (!['GET', 'HEAD'].includes(req.method())) { state.writes.push(url.pathname); return route.abort(); }
    return route.continue();
  });
  if (camera) {
    await context.addInitScript((code) => {
      window.BarcodeDetector = class {
        static async getSupportedFormats() { return ['upc_a', 'ean_13', 'qr_code']; }
        constructor() { window.__detects = 0; }
        async detect() { window.__detects++; return window.__detects >= 3 ? [{ rawValue: code }] : []; }
      };
      navigator.mediaDevices.getUserMedia = async () => {
        const c = document.createElement('canvas'); c.width = 320; c.height = 240;
        const g = c.getContext('2d');
        setInterval(() => { g.fillStyle = `hsl(${Date.now() % 360} 50% 50%)`; g.fillRect(0, 0, 320, 240); }, 50);
        const s = c.captureStream(15);
        window.__camera = s;
        return s;
      };
    }, OWNED);
  } else {
    await context.addInitScript(() => { delete window.BarcodeDetector; });
  }
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(`${BASE}/?tab=games`);
  await page.waitForFunction(ready, null, { timeout: 120000 });
  return { context, page, state, errors };
}

// Real rows: an owned game for the confident answer, and two others for alternatives.
async function fixtures(page) {
  return page.evaluate(() => {
    const rows = DATA.sheets.games.rows.filter((r) => r._k && r.platform && r.title);
    const owned = rows.find((r) => r.owned === true && !r.completed);
    const other = rows.find((r) => r._k !== owned._k && r.platform !== owned.platform && r.owned === true);
    const third = rows.find((r) => r._k !== owned._k && r._k !== other._k && r.owned !== true);
    const c = (r, score, same) => ({ k: r._k, sheet: 'games', title: r.title, platform: r.platform, score, samePlatform: same });
    return { owned: { k: owned._k, title: owned.title, platform: owned.platform },
             other: { k: other._k, title: other.title, platform: other.platform },
             third: { k: third._k, title: third.title },
             cOwned: c(owned, 1, true), cOther: c(other, 0.8, false), cThird: c(third, 0.7, false) };
  });
}

function answers(f) {
  return {
    [OWNED]: { code: OWNED, learned: null, status: 'ok', product: { title: `${f.owned.title} - ${f.owned.platform}`, brand: '' },
      query: f.owned.title, platform: f.owned.platform, candidates: [f.cOwned, f.cOther], best: f.owned.k },
    [MISS]: { code: MISS, learned: null, status: 'ok', product: { title: 'Some Game Nobody Has - Sega Saturn', brand: '' },
      query: 'Some Game Nobody Has', platform: 'Sega Saturn', candidates: [f.cOther, f.cThird], best: null },
    [QUOTA]: { code: QUOTA, learned: null, status: 'quota', product: null, query: '', platform: null, candidates: [], best: null },
  };
}

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    // 1. Signed out: the button stays hidden.
    {
      const { context, page, errors } = await newPage(browser, { admin: false, camera: false });
      assert.equal(await page.isHidden('#scanBtn'), true, 'no scan button for the public');
      assert.deepEqual(errors, []);
      await context.close();
    }

    // 2. The camera path.
    {
      const { context, page, state, errors } = await newPage(browser, { admin: true, camera: true });
      const f = await fixtures(page);
      state.answers = answers(f);
      await page.waitForSelector('#scanBtn:not([hidden])');
      await page.click('#scanBtn');
      await page.waitForSelector('.scan-dialog #scanVideo');
      await page.waitForSelector('.scan-verdict', { timeout: 20000 });
      assert.deepEqual(state.lookups, [OWNED], 'one lookup, after the code was read twice');
      assert.ok(await page.evaluate(() => window.__detects >= 4), 'needed two matching frames');
      assert.equal(await page.evaluate(() => window.__camera.getTracks().every((t) => t.readyState === 'ended')), true, 'camera released');
      assert.equal(await page.isHidden('#scanView'), true);
      assert.equal((await page.textContent('.scan-verdict')).trim(), 'You own this');
      assert.match(await page.textContent('.scan-card'), new RegExp(f.owned.title.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
      assert.match(await page.textContent('.scan-card'), /Owned/);
      assert.equal(await page.inputValue('#scanCode'), OWNED);
      // The card opens the game.
      await page.click('.scan-card');
      await page.waitForSelector('.scan-dialog', { state: 'detached' });
      await page.waitForFunction((k) => typeof drawerRow !== 'undefined' && drawerRow && drawerRow._k === k, f.owned.k);
      assert.deepEqual(state.writes, []);
      assert.deepEqual(errors, []);
      await context.close();
    }

    // 3. The typed path.
    {
      const { context, page, state, errors } = await newPage(browser, { admin: true, camera: false });
      const f = await fixtures(page);
      state.answers = answers(f);
      await page.waitForSelector('#scanBtn:not([hidden])');
      await page.click('#scanBtn');
      await page.waitForSelector('.scan-dialog .scan-note');
      assert.match(await page.textContent('.scan-dialog'), /can't read barcodes with the camera/);
      assert.equal(await page.evaluate(() => document.activeElement.id), 'scanCode');

      // A misread digit never reaches the server.
      await page.fill('#scanCode', '045496870011');
      await page.press('#scanCode', 'Enter');
      await page.waitForSelector('#scanAnswer .scan-note');
      assert.match(await page.textContent('#scanAnswer'), /isn't a valid barcode/);
      assert.deepEqual(state.lookups, []);

      // Not in the collection on that platform, with the closest games offered.
      await page.fill('#scanCode', `0${MISS}`);                 // the EAN-13 spelling folds to UPC-A
      await page.click('.scan-form button[type="submit"]');
      await page.waitForSelector('.scan-verdict');
      assert.deepEqual(state.lookups, [MISS]);
      assert.equal((await page.textContent('.scan-verdict')).trim(), 'Not in your collection on Sega Saturn');
      assert.equal(await page.locator('.scan-cand').count(), 2);
      assert.match(await page.textContent('.scan-cands'), /Owned/);
      // Teach it: pick a game from the library search.
      await page.fill('#scanPick', f.third.title);
      await page.waitForSelector(`#scanPicked [data-scan-learn="${f.third.k}"]`);
      await page.click(`#scanPicked [data-scan-learn="${f.third.k}"]`);
      await page.waitForSelector('.scan-learned');
      assert.deepEqual(state.learns, [[MISS, f.third.k]]);
      assert.match(await page.textContent('.scan-card'), new RegExp(f.third.title.slice(0, 12).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
      // Forget it again.
      await page.click('[data-scan-forget]');
      await page.waitForFunction(() => !document.querySelector('.scan-learned'));
      assert.deepEqual(state.learns.at(-1), [MISS, null]);

      // A confident answer can still be corrected.
      await page.fill('#scanCode', OWNED);
      await page.press('#scanCode', 'Enter');
      await page.waitForFunction(() => /You own this/.test(document.querySelector('.scan-verdict')?.textContent || ''));
      assert.equal(await page.locator('.scan-cand').count(), 0, 'alternatives hidden behind "Not this game?"');
      await page.click('[data-scan-wrong]');
      await page.waitForSelector('.scan-cand');
      assert.equal(await page.evaluate(() => document.activeElement.id), 'scanPick');
      await page.click(`.scan-cands [data-scan-learn="${f.other.k}"]`);
      await page.waitForSelector('.scan-learned');
      assert.deepEqual(state.learns.at(-1), [OWNED, f.other.k]);

      // A spent quota says so.
      await page.click('[data-scan-again]');
      assert.equal(await page.inputValue('#scanCode'), '');
      await page.fill('#scanCode', QUOTA);
      await page.press('#scanCode', 'Enter');
      await page.waitForSelector('.scan-verdict');
      assert.match(await page.textContent('.scan-verdict'), /free lookups are used up/);

      // Search by name hands over to the global search.
      await page.fill('#scanCode', `0${MISS}`);
      await page.press('#scanCode', 'Enter');
      await page.waitForSelector('[data-scan-search]');
      await page.click('[data-scan-search]');
      await page.waitForSelector('.scan-dialog', { state: 'detached' });
      await page.waitForFunction(() => activeTab === 'search' && GLOBAL_SEARCH.q === 'Some Game Nobody Has');

      // Escape closes it.
      await page.click('#scanBtn');
      await page.waitForSelector('.scan-dialog');
      await page.keyboard.press('Escape');
      await page.waitForSelector('.scan-dialog', { state: 'detached' });

      assert.deepEqual(state.writes, []);
      assert.deepEqual(errors, []);
      await context.close();
    }
    console.log('Barcode scan: owner-only button, camera read, typed codes, verdicts, teaching, forgetting, quota and search passed.');
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exitCode = 1; });
