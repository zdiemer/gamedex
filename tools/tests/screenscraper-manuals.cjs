/* ScreenScraper manuals in the manual reader (#40), in a real browser against the live library.

   The Internet Archive stays the reader's first source; ScreenScraper's booklet is offered
   only where the Archive has none. This takes a real shelf game with nothing else in its box
   (no cartridge scan, no disc, no Archive manual) and gives it a German ScreenScraper manual,
   the shape the server sends (shelf row `ssManual`, drawer detail `ssmanual`). Then:

   - the shelf offers "Open the box" for it, and the box says "ScreenScraper · German printing";
   - the reader opens /api/shelf/manual for that box, and labels the source;
   - a booklet ScreenScraper can't send right now (404) says so, instead of showing JSON;
   - the drawer's "In the box" panel offers the same manual for the same copy.

   /api/shelf/manual is answered here (a tiny PDF, or a 404), so nothing is fetched from
   ScreenScraper, and every write is refused.

   Run:  GAMEDEX_UI_URL=http://127.0.0.1:18092 node tools/tests/screenscraper-manuals.cjs */
const assert = require('node:assert/strict');

const BASE = process.env.GAMEDEX_UI_URL;
if (!BASE) {
  console.log('skip: set GAMEDEX_UI_URL to the static/API proxy origin');
  process.exit(0);
}
const { chromium } = require('playwright');
const ready = () => typeof DATA !== 'undefined' && DATA && typeof ENRICH_READY !== 'undefined' && ENRICH_READY;
const PDF = '%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n';

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 1280, height: 900 } });
    const state = { target: null, manual: 'pdf', asked: [] };
    await context.route('**/api/**', async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      if (!['GET', 'HEAD'].includes(req.method())) return route.abort();
      if (url.pathname === '/api/shelf/manual') {
        state.asked.push(url.searchParams.get('key'));
        return state.manual === 'pdf'
          ? route.fulfill({ status: 200, contentType: 'application/pdf', body: PDF })
          : route.fulfill({ status: 404, contentType: 'application/json', body: '{"detail":"no manual"}' });
      }
      if (url.pathname === '/api/enrichment/detail' && state.target && url.searchParams.get('key') === state.target.mk) {
        const res = await route.fetch();
        const body = await res.json();
        body.ssmanual = [{ key: state.target.k, region: 'de', own: false }];
        return route.fulfill({ response: res, json: body });
      }
      return route.continue();
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`${BASE}/?tab=shelf`);
    await page.waitForFunction(ready, null, { timeout: 120000 });
    await page.waitForFunction(() => shelfState.loaded && document.querySelector('.sh-spine'), null, { timeout: 120000 });

    // A box with nothing in it yet, owned as a row on the Games sheet (the drawer needs one).
    const target = await page.evaluate(() => {
      const rows = new Map(DATA.sheets.games.rows.map((r) => [r._k, r]));
      const i = shelfState.games.findIndex((g) => !hasBoxContents(g) && !g.ssManual && rows.has(g.mk)
        && shelfBoxKey(g.mk, rows.get(g.mk)) === g.k);
      if (i < 0) return null;
      const g = shelfState.games[i];
      g.ssManual = { region: 'de', own: false };       // what /api/shelf sends for such a box
      return { i, mk: g.mk, k: g.k, t: g.t };
    });
    assert.ok(target, 'a shelf game with an empty box');
    state.target = target;

    // The shelf: the box opens, and says whose booklet it is.
    await page.evaluate((i) => shelfOpen(i), target.i);
    await page.waitForSelector('#shOpen');
    await page.click('#shOpen');
    await page.waitForSelector('#mdPanel #mdManual');
    assert.match(await page.textContent('#mdPanel'), /ScreenScraper · German printing/);
    await page.click('#mdManual');
    await page.waitForSelector('.md-book iframe');
    const src = await page.getAttribute('.md-book iframe', 'src');
    assert.ok(src.startsWith(`api/shelf/manual?key=${encodeURIComponent(target.k)}`), src);
    assert.match(await page.textContent('.md-book-bar'), /Instruction booklet · ScreenScraper · German printing/);
    assert.equal(await page.getAttribute('.md-book-bar a', 'href'), `api/shelf/manual?key=${encodeURIComponent(target.k)}`);
    await page.waitForFunction((k) => true, target.k);
    await page.click('#mdClose');
    await page.waitForSelector('.md-book', { state: 'detached' });

    // A booklet they can't send right now says so.
    state.manual = '404';
    await page.click('#mdManual');
    await page.waitForSelector('.md-fail', { timeout: 15000 });
    assert.match(await page.textContent('.md-fail'), /couldn't send this booklet/);
    await page.click('#mdClose');
    await page.waitForSelector('.md-book', { state: 'detached' });
    state.manual = 'pdf';
    await page.evaluate(() => shelfClose());

    // The drawer: the same copy's booklet, from "In the box".
    await page.evaluate((mk) => openDrawer(DATA.sheets.games.rows.find((r) => r._k === mk), 'games'), target.mk);
    await page.waitForSelector('[data-read-manual]', { timeout: 60000 });
    const panel = await page.locator('[data-read-manual]').locator('xpath=ancestor::*[contains(@class,"hltb")][1]').textContent();
    assert.match(panel, /ScreenScraper · German printing/);
    await page.click('[data-read-manual]');
    await page.waitForSelector('.md-book iframe');
    assert.ok((await page.getAttribute('.md-book iframe', 'src')).startsWith(`api/shelf/manual?key=${encodeURIComponent(target.k)}`));
    await page.click('#mdClose');

    assert.ok(state.asked.every((k) => k === target.k), `only the target's manual was asked for: ${state.asked}`);
    assert.deepEqual(errors, []);
    console.log(`ScreenScraper manuals: shelf box, reader, unavailable booklet and drawer passed for "${target.t}".`);
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exitCode = 1; });
