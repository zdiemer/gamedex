/* The Subplatform rule table (static/subplatform.js) against the function it replaced.

   One Per Platform buckets every game by its subplatform, and has been walked for years:
   a table that is merely CLOSE would silently rewrite that history. So the default table
   is checked against a frozen copy of the old hand-written platformCompletionId:

   1. Offline, in a VM running the real criteria engine (criteria.js) and the real
      facet reader (_rowFacetItems, launch.js): every branch by name, then 20,000 seeded
      random rows built from the values each branch tests (blank and odd ones included).
   2. Live, when GAMEDEX_UI_URL points at a static/API proxy (run-tests.sh sets it): every
      row of the real library and every collection entry, compared one by one, and the
      One Per Platform, One Per Platform (Unplayable) and One Per Fan Translation results
      computed both ways. Then the editor: it opens, a reordered table moves buckets,
      Reset restores them, and a combined-fields challenge groups as "SNES (Japan)".
      /api/prefs is stubbed in the browser: nothing is written to the real account.

   Run:  node tools/tests/subplatform-rules.cjs
         GAMEDEX_UI_URL=http://127.0.0.1:18092 node tools/tests/subplatform-rules.cjs
*/
const assert = require('node:assert/strict');
const { subplatformSandbox, SUBPLATFORM_COLUMNS } = require('./app-source.cjs');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');

// ---- the old function, frozen (static/challenges.js before the rule table) ----------
// A factory, so its source can also be handed to the page as-is (frozen.toString()).
const frozen = () => {
  const CH_STOREFRONT = {
    "Xbox": "Digital", "Xbox 360": "XBLA", "Xbox One": "Digital", "Xbox Series X|S": "Digital",
    "PlayStation 3": "PSN", "PlayStation 4": "PSN", "PlayStation 5": "PSN",
    "PlayStation Vita": "PSN", "Nintendo 3DS": "eShop", "New Nintendo 3DS": "eShop",
    "Nintendo Wii U": "eShop", "Nintendo Switch": "eShop", "Nintendo Switch 2": "eShop",
  };
  const CH_VR_SPLIT = new Set(["PlayStation 4", "PlayStation 5"]);
  return function platformCompletionId(r) {
    const p = r.platform;
    if (!p) return null;
    const notes = r.notes || null;
    if (r.digitalPlatform) {
      return `${p} (${r.digitalPlatform})${r.vr ? " (VR)" : ""}${r.dlc ? " (DLC)" : ""}`;
    }
    if (r.dlc) return `${p} (DLC)`;
    if (p === "Arcade") {
      if (notes) return `${p} (${notes})`;
      return `${p} (${r.mameRomset ? "MAME" : "Non-MAME"})`;
    }
    if (p === "NES" && r.releaseRegion === "Japan") return `${p} (Famicom)`;
    if ((p === "NES" || p === "Game Boy Color") && notes === "Bootleg") return `${p} (Bootleg)`;
    if (p === "SNES" && r.releaseRegion === "Japan" && !r.requiredAccessory) return `${p} (Super Famicom)`;
    if (r.subscription) return `${p}${r.vr ? " (VR)" : ""} (${r.subscription})`;
    const store = CH_STOREFRONT[p];
    if (store) {
      const vr = r.vr && CH_VR_SPLIT.has(p) ? " (VR)" : "";
      if (r.format === "Physical" || r.format === "Both") {
        return `${p}${vr} (${r.releaseRegion || "Unknown"} Retail)`;
      }
      if (r.format === "Digital") return `${p}${vr} (${store})`;
      return `${p}${vr} (Emulation)`;
    }
    if (r.requiredAccessory) return `${p} (${r.requiredAccessory})`;
    if (p === "PlayStation Portable") {
      if (r.format === "Physical" || r.format === "Both") return `${p} (${r.releaseRegion || "Unknown"} Retail)`;
      if (r.format === "Digital") return `${p} (PSN)`;
      return `${p} (Emulation)`;
    }
    if (!r.owned && p !== "PC" && p !== "Browser") return `${p} (Emulation)`;
    return p;
  };
};
const old = frozen();

// ---- 1. offline: the real engine in a VM --------------------------------------------
let saved = [];
const ctx = subplatformSandbox(SUBPLATFORM_COLUMNS, () => saved);
const COLUMNS = SUBPLATFORM_COLUMNS;
const neu = (r) => ctx.spSubplatform(r);

// The table names only platforms the sheet spells, and only "Filled in" values that are
// column labels (a typo there would match nothing, silently).
const rules = ctx.spDefaultRules();
const labels = new Set(COLUMNS.map((c) => c.label));
for (const r of rules) {
  const walk = (n) => (n.k ? n.k.forEach(walk) : n.f === '__pk_filled' && n.v.forEach((v) =>
    assert.ok(labels.has(v), `rule ${r.id}: "Filled in" ${v} is not a column label`)));
  walk(JSON.parse(r.fb));
}
assert.equal(new Set(rules.map((r) => r.id)).size, rules.length, 'rule ids are unique (prefs merge by id)');
// …and only platforms the sheet spells (ExcelPlatform, as platform-keys.cjs reads it).
const enumSrc = read('src/excel_game.py').split('class ExcelPlatform')[1].split('\nclass ')[0];
const SHEET = new Set([...enumSrc.matchAll(/^\s+\w+\s*=\s*"([^"]*)"/gm)].map((m) => m[1]));
for (const r of rules) {
  const walk = (n) => (n.k ? n.k.forEach(walk) : n.f === 'platform' && n.v.forEach((v) =>
    assert.ok(SHEET.has(v), `rule ${r.id}: the sheet never spells the platform ${v}`)));
  walk(JSON.parse(r.fb));
}

const NAMED = [
  [{ platform: 'PC', digitalPlatform: 'Steam', owned: true }, 'PC (Steam)'],
  [{ platform: 'PC', digitalPlatform: 'Steam', vr: true, dlc: true }, 'PC (Steam) (VR) (DLC)'],
  [{ platform: 'Playdate', digitalPlatform: 'Playdate Season 1' }, 'Playdate (Playdate Season 1)'],
  [{ platform: 'Xbox One', subscription: 'Xbox Game Pass', format: 'Digital' }, 'Xbox One (Xbox Game Pass)'],
  [{ platform: 'PlayStation 5', subscription: 'PlayStation Plus', vr: true, format: 'Digital' }, 'PlayStation 5 (VR) (PlayStation Plus)'],
  [{ platform: 'SNES', notes: 'Super Scope', requiredAccessory: 'Super Scope', releaseRegion: 'Japan', owned: true }, 'SNES (Super Scope)'],
  [{ platform: 'SNES', requiredAccessory: 'Nintendo Power', releaseRegion: 'Japan' }, 'SNES (Nintendo Power)'],
  [{ platform: 'SNES', releaseRegion: 'Japan', owned: true }, 'SNES (Super Famicom)'],
  [{ platform: 'Arcade', notes: 'LaserDisc' }, 'Arcade (LaserDisc)'],
  [{ platform: 'Arcade', mameRomset: 'xmen' }, 'Arcade (MAME)'],
  [{ platform: 'Arcade' }, 'Arcade (Non-MAME)'],
  [{ platform: 'NES', notes: 'Bootleg', owned: true }, 'NES (Bootleg)'],
  [{ platform: 'NES', notes: 'Bootleg', releaseRegion: 'Japan' }, 'NES (Famicom)'],
  [{ platform: 'Game Boy Color', notes: 'Bootleg', owned: true }, 'Game Boy Color (Bootleg)'],
  [{ platform: 'PlayStation 4', vr: true, format: 'Physical', releaseRegion: 'Japan' }, 'PlayStation 4 (VR) (Japan Retail)'],
  [{ platform: 'PlayStation 3', vr: true, format: 'Both' }, 'PlayStation 3 (Unknown Retail)'],
  [{ platform: 'Xbox 360', format: 'Digital' }, 'Xbox 360 (XBLA)'],
  [{ platform: 'PlayStation 5', vr: true, format: 'Digital' }, 'PlayStation 5 (VR) (PSN)'],
  [{ platform: 'PlayStation 5', vr: true }, 'PlayStation 5 (VR) (Emulation)'],
  [{ platform: 'Nintendo Switch', owned: true }, 'Nintendo Switch (Emulation)'],
  [{ platform: 'PlayStation Portable', format: 'Physical' }, 'PlayStation Portable (Unknown Retail)'],
  [{ platform: 'PlayStation Portable', format: 'Digital' }, 'PlayStation Portable (PSN)'],
  [{ platform: 'PlayStation Portable', owned: true }, 'PlayStation Portable (Emulation)'],
  [{ platform: 'Sega Saturn', owned: false }, 'Sega Saturn (Emulation)'],
  [{ platform: 'Sega Saturn', owned: true }, 'Sega Saturn'],
  [{ platform: 'Browser' }, 'Browser'],
  [{ platform: 'PC', dlc: true }, 'PC (DLC)'],
  [{ platform: '', digitalPlatform: 'Steam' }, null],
  [{ digitalPlatform: 'Steam' }, null],
  // A Notes value with no served field is just text, never a storefront.
  [{ platform: 'PC', notes: 'Steam', owned: true }, 'PC'],
];
for (const [row, want] of NAMED) {
  assert.equal(old(row), want, `frozen copy disagrees with itself: ${JSON.stringify(row)}`);
  assert.equal(neu(row), want, JSON.stringify(row));
}

// Seeded, so a failure reproduces.
let seed = 44;
const rand = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
const pick = (xs) => xs[Math.floor(rand() * xs.length)];
const POOLS = {
  platform: [...Object.keys(ctx.SP_STOREFRONT), 'PlayStation Portable', 'Arcade',
    'NES', 'Game Boy Color', 'SNES', 'PC', 'Browser', 'Playdate', 'Sega Saturn', '', undefined],
  releaseRegion: ['Japan', 'North America', 'Europe', '', undefined],
  format: ['Physical', 'Both', 'Digital', 'Other', '', undefined],
  owned: [true, false, undefined], vr: [true, false, undefined], dlc: [true, false, undefined],
  notes: ['Bootleg', 'LaserDisc', 'Steam', '', undefined, undefined],
  digitalPlatform: ['Steam', 'GOG', '', undefined, undefined, undefined],
  subscription: ['PlayStation Plus', '', undefined, undefined, undefined],
  requiredAccessory: ['Super Scope', 'Nintendo Power', '', undefined, undefined, undefined],
  mameRomset: ['xmen', '', undefined],
};
let diffs = 0;
const seen = new Set();
for (let i = 0; i < 20000; i++) {
  const row = {};
  for (const [k, vals] of Object.entries(POOLS)) { const v = pick(vals); if (v !== undefined) row[k] = v; }
  const a = old(row), b = neu(row);
  seen.add(a);
  if (a !== b) { if (++diffs <= 5) console.error('DIFF', JSON.stringify(row), a, b); }
}
assert.equal(diffs, 0, `${diffs} random rows bucket differently`);
console.log(`ok offline: ${NAMED.length} named rows, 20000 random rows (${seen.size} distinct buckets), no differences`);

// A saved table is the one in force, and a bad entry in it is dropped rather than fatal.
saved = [{ id: 'x', name: 'x', fb: '{"o":0,"n":0,"k":[]}', label: [{ t: 'text', v: 'All' }] }, { nonsense: 1 }];
ctx.spRulesChanged();
assert.equal(neu({ platform: 'PC' }), 'All', 'the saved table applies');
saved = [{ nonsense: 1 }];
ctx.spRulesChanged();
assert.equal(neu({ platform: 'PC', digitalPlatform: 'GOG' }), 'PC (GOG)', 'an unusable table falls back to the default');
// A field part with a fallback stands in for a blank cell; without one, blank leaves the game out.
saved = [{ id: 'y', name: 'y', fb: '{"o":0,"n":0,"k":[]}', label: [{ t: 'field', f: 'platform' },
  { t: 'text', v: ' / ' }, { t: 'field', f: 'releaseRegion', or: '?' },
  { t: 'if', when: { f: 'vr', v: ['true'], n: 0 }, v: ' VR' }] }];
ctx.spRulesChanged();
assert.equal(neu({ platform: 'PC', vr: true }), 'PC / ? VR');
assert.equal(neu({ releaseRegion: 'Japan' }), null);
// A row edited in place is answered from what it says now (no stale memo).
saved = [];
ctx.spRulesChanged();
const edited = { platform: 'PC', digitalPlatform: 'Steam' };
assert.equal(neu(edited), 'PC (Steam)');
edited.digitalPlatform = 'GOG';
assert.equal(neu(edited), 'PC (GOG)');
delete edited.digitalPlatform; edited.subscription = 'Xbox Game Pass';
assert.equal(neu(edited), 'PC (Xbox Game Pass)');
console.log('ok saved tables, fallbacks and in-place edits');

// ---- 2. live: the real library -----------------------------------------------------
const BASE = process.env.GAMEDEX_UI_URL;
if (!BASE) {
  console.log('skip live: set GAMEDEX_UI_URL to the static/API proxy origin');
  process.exit(0);
}
const { chromium } = require('playwright');
const ready = () => typeof DATA !== 'undefined' && DATA && typeof ENRICH_READY !== 'undefined' && ENRICH_READY;

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 1280, height: 900 } });
    // Nothing reaches the real account: prefs are answered here, and any other write is refused.
    const puts = [];
    await context.route('**/api/**', (route) => {
      const req = route.request();
      if (/\/api\/prefs/.test(req.url())) {
        if (req.method() === 'GET') return route.fulfill({ status: 200, contentType: 'application/json', body: '{"prefs":{},"revs":{}}' });
        puts.push(req.url());
        return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true,"rev":1}' });
      }
      if (!['GET', 'HEAD'].includes(req.method())) return route.abort();
      return route.continue();
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`${BASE}/?tab=challenges`);
    await page.waitForFunction(ready, null, { timeout: 120000 });
    await page.evaluate(`window.__oldPCID = (${frozen.toString()})()`);

    const live = await page.evaluate(() => {
      const old = window.__oldPCID;
      const rows = [...chRows(), ...chHistory()];
      const diffs = [];
      for (const r of rows) {
        const a = old(r), b = platformCompletionId(r);
        if (a !== b) diffs.push([r.title, r.platform, a, b]);
      }
      const sum = (res) => JSON.stringify({
        total: res.total,
        cleared: [...res.cleared].map(([k, rs]) => [k, rs.map((r) => r.title)]),
        remaining: [...res.remaining].map(([k, rs]) => [k, rs.map((r) => r.title)]),
        paths: res.paths.map((p) => [...p.cleared].map(([k, rs]) => [k, rs[0].title])),
      });
      const out = {};
      for (const id of ['platform', 'unplayable', 'translation']) {
        const c = CHALLENGES.find((x) => x.id === id);
        const was = id === 'translation'
          ? { ...c, id: id + '-old', group: (r) => { const p = old(r); return p ? `${p} (${r.english === 'Full' ? 'Translated' : 'Untranslated'})` : null; } }
          : { ...c, id: id + '-old', groupBy: undefined, group: old };
        const a = computeChallenge(was), b = computeChallenge(c);
        out[id] = { same: sum(a) === sum(b), total: b.total, cleared: b.cleared.size, paths: b.paths.length };
      }
      return { rows: rows.length, diffs: diffs.slice(0, 10), ndiff: diffs.length, out,
               buckets: new Set(chRows().map(platformCompletionId).filter(Boolean)).size };
    });
    assert.ok(live.rows > 1000, `only ${live.rows} rows: is the library loaded?`);
    assert.equal(live.ndiff, 0, `rows bucket differently: ${JSON.stringify(live.diffs)}`);
    for (const [id, r] of Object.entries(live.out)) {
      assert.ok(r.same, `${id}: the challenge result moved`);
      console.log(`ok live ${id}: ${r.cleared}/${r.total} buckets, ${r.paths} paths, identical`);
    }
    console.log(`ok live: ${live.rows} rows, ${live.buckets} subplatforms, no differences`);

    // ---- the editor ----
    await page.evaluate(() => { chState.open = 'platform'; renderChallenges(); });
    const buckets = () => page.evaluate(() => {
      const res = computeChallenge(CHALLENGES.find((x) => x.id === 'platform'));
      return [...res.universeKeys].sort();
    });
    const before = await buckets();
    await page.click('#chSubRules');
    await page.waitForSelector('.spx-ce .spx-rule');
    const nRules = await page.locator('.spx-rule').count();
    assert.equal(nRules, await page.evaluate(() => spDefaultRules().length), 'the dialog lists the default table');
    const sumText = await page.textContent('.spx-sum');
    assert.ok(sumText.includes(String(live.buckets)), `the dialog counts ${live.buckets} subplatforms: ${sumText}`);

    // Move "Famicom" above every Arcade rule and below DLC: nothing changes (they are disjoint).
    // Then move "Console retail" to the very end: every retail copy falls to the emulation rule.
    const idx = (id) => page.evaluate((id) => spEd.rules.findIndex((r) => r.id === id), id);
    let at = await idx('retail');
    const last = nRules - 1;
    while (at < last) { await page.click(`.spx-mv[data-sp="down"][data-i="${at}"]`); at++; }
    assert.equal(await idx('retail'), last, 'the rule moved to the end');
    await page.click('[data-sp="save"]');
    await page.waitForSelector('.spx-ce', { state: 'detached' });
    const moved = await buckets();
    assert.notDeepEqual(moved, before, 'reordering the table moves buckets');
    // Every storefront console's retail copy now falls to the emulation rule above it
    // (PSP retail is a rule of its own, and PS4/PS5 have theirs).
    const strays = moved.filter((k) => / Retail\)$/.test(k) && !/^PlayStation (4|5|Portable)\b/.test(k));
    assert.deepEqual(strays, [], 'no other console retail bucket survives a rule moved past the catch-all');
    assert.ok(moved.includes('Nintendo Switch (Emulation)'));
    assert.ok(puts.some((u) => /\/api\/prefs\/subplatform$/.test(u)) || await page.evaluate(() => !IS_ADMIN),
      'saving writes the subplatform pref (to the stub)');
    assert.ok(await page.evaluate(() => prefsLocal('subplatform').length > 0), 'the edited table is stored');

    // Edit a rule: rename the Famicom bucket by changing its text part.
    await page.click('#chSubRules');
    await page.waitForSelector('.spx-ce .spx-rule');
    await page.click(`.spx-pick[data-i="${await idx('famicom')}"]`);
    const part = page.locator('.spx-part input[data-k="v"]').first();
    await part.fill(' (Family Computer)');
    await part.dispatchEvent('change');
    await page.click('[data-sp="add"]');            // add a rule after it…
    assert.equal(await page.locator('.spx-rule').count(), nRules + 1, 'a rule was added');
    await page.click(`[data-sp="del"][data-i="${await page.evaluate(() => spEd.sel)}"]`);   // …and delete it again
    assert.equal(await page.locator('.spx-rule').count(), nRules, 'the rule was deleted');
    await page.click('[data-sp="save"]');
    await page.waitForSelector('.spx-ce', { state: 'detached' });
    const renamed = await buckets();
    assert.ok(renamed.includes('NES (Family Computer)') && !renamed.includes('NES (Famicom)'), 'the edited label is the bucket');

    // Reset: back to exactly the buckets we started with, stored as "no table".
    await page.click('#chSubRules');
    await page.waitForSelector('.spx-ce .spx-rule');
    await page.click('[data-sp="reset"]');
    await page.click('[data-sp="save"]');
    await page.waitForSelector('.spx-ce', { state: 'detached' });
    assert.deepEqual(await buckets(), before, 'reset restores every bucket');
    assert.deepEqual(await page.evaluate(() => prefsLocal('subplatform')), [], 'the default is stored as an empty table');

    // Closing with unsaved edits asks first; an untouched draft just closes.
    const confirmQ = '.np-scrim [role="alertdialog"]';
    await page.click('#chSubRules');
    await page.waitForSelector('.spx-ce .spx-rule');
    await page.keyboard.press('Escape');
    await page.waitForSelector('.spx-ce', { state: 'detached' });
    assert.equal(await page.locator(confirmQ).count(), 0, 'an untouched draft closes without asking');
    await page.click('#chSubRules');
    await page.waitForSelector('.spx-ce .spx-rule');
    await page.fill('#spName', 'Unsaved name');
    for (const how of ['Escape', 'backdrop', 'x', 'cancel']) {
      if (how === 'Escape') await page.keyboard.press('Escape');
      else if (how === 'backdrop') await page.mouse.click(3, 3);
      else if (how === 'x') await page.click('.spx .ce-x');
      else await page.click('[data-sp="cancel"]');
      await page.waitForSelector(confirmQ);
      await page.click('.np-scrim [data-np="cancel"]');          // Keep editing
      await page.waitForSelector(confirmQ, { state: 'detached' });
      assert.equal(await page.locator('.spx-ce').count(), 1, `${how}: keeping the edits keeps the dialog`);
      assert.equal(await page.inputValue('#spName'), 'Unsaved name', `${how}: the edit survives`);
    }
    await page.keyboard.press('Escape');
    await page.waitForSelector(confirmQ);
    await page.keyboard.press('Escape');                          // Escape on the question keeps editing too
    await page.waitForSelector(confirmQ, { state: 'detached' });
    assert.equal(await page.locator('.spx-ce').count(), 1, 'Escape on the question keeps the dialog');
    await page.click('[data-sp="cancel"]');
    await page.waitForSelector(confirmQ);
    await page.click('.np-scrim [data-np="ok"]');                // Discard
    await page.waitForSelector('.spx-ce', { state: 'detached' });
    assert.deepEqual(await page.evaluate(() => prefsLocal('subplatform')), [], 'discarding stores nothing');
    assert.deepEqual(await buckets(), before, 'discarding leaves the buckets alone');

    // A custom challenge grouped by two fields combined.
    const combo = await page.evaluate(() => {
      const res = computeChallenge(chFromCustom({ id: 'combo-test', name: 'combo', groupBy: 'platform+releaseRegion', fb: '' }));
      const keys = [...res.universeKeys];
      const row = chRows().find((r) => r.platform === 'SNES' && r.releaseRegion === 'Japan');
      return { n: keys.length, snesJp: keys.includes('SNES (Japan)'), label: chGroupCol('platform+releaseRegion').label,
               rowKeys: row ? chFacetVals(row, chGroupCol('platform+releaseRegion')) : null,
               single: chGroupCol('dateAdded|month') && chGroupCol('dateAdded|month').label };
    });
    assert.ok(combo.snesJp, 'Platform × Release Region has an "SNES (Japan)" bucket');
    assert.deepEqual(combo.rowKeys, ['SNES (Japan)']);
    assert.equal(combo.label, 'Platform × Release Region');
    assert.ok(combo.single, 'a stored single-field key still resolves');
    console.log(`ok editor: reorder, edit, add, delete, reset and discard-confirm; combined grouping has ${combo.n} buckets`);
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exitCode = 1; });
