/* The challenge candidate pool is a criteria tree (chCandidateTree, challenges.js). This
   proves, against the live library, that nothing moved when it stopped being a predicate:

   1. the compiled default tree answers exactly what the old isCandidate answered, for every
      row of the Games sheet (and so does isCandidate itself, and the retired "Challenge
      candidate" field that old ?fb= links still carry);
   2. One Per Platform (Unplayable)'s pool tree answers what its old predicate did;
   3. every built-in challenge computes the same result from the tree as from the old
      predicate: the same cleared buckets (and what cleared them), the same remaining
      buckets with the same candidates in the same order, the same paths;
   4. "pick me one" hands Pick readable criteria (no "Challenge candidate" chip) whose
      pool is exactly Pick's backlog ∩ the old candidates ∩ the bucket, and a roll lands
      on one of them;
   5. an old ?fb= link naming __pk_candidate still loads, renders its chip, and filters.

   It also prints how long computing every challenge takes.

   GAMEDEX_UI_URL=http://127.0.0.1:18092 node tools/tests/candidate-criteria.cjs
   Read-only: every non-GET API request is aborted. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

const BASE = process.env.GAMEDEX_UI_URL;
const ready = () => typeof DATA !== 'undefined' && DATA && typeof ENRICH_READY !== 'undefined' && ENRICH_READY;

(async () => {
  assert.ok(BASE, 'Set GAMEDEX_UI_URL to the static/API proxy origin');
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.route('**/api/**', (route) =>
      (['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort()));
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`${BASE}/?tab=challenges`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(ready, null, { timeout: 120000 });

    const out = await page.evaluate(() => {
      // ---- the pool as it was, verbatim from before the tree --------------------------
      const oldIsCandidate = (r) => {
        if (r.completed) return false;
        if (!(priorityRank(r.priority) > 1)) return false;
        if (r.playable !== 'Yes') return false;
        if (r.english === 'None' && CH_TEXT_GENRES.has(r.genre)) return false;
        return !!r.releaseDate && r.releaseDate <= chToday();
      };
      const oldUnplayable = (r) => r.playable !== 'Yes' && !r.completed;

      const rows = ((DATA.sheets.games || {}).rows || []);
      const tree = compilePick(chCandidateTree());
      const legacy = compilePick(pickDecode(JSON.stringify({ o: 0, n: 0, k: [{ f: '__pk_candidate', v: ['Yes'], n: 0 }] })));
      const unplayable = CHALLENGES.find((c) => c.id === 'unplayable');
      const unTree = compilePick(chPoolTree(unplayable));
      const bad = { tree: [], isCandidate: [], legacy: [], unplayable: [] };
      let candidates = 0;
      for (const r of rows) {
        const want = oldIsCandidate(r);
        if (want) candidates++;
        if (tree(r) !== want) bad.tree.push(r.title);
        if (isCandidate(r) !== want) bad.isCandidate.push(r.title);
        if (legacy(r) !== want) bad.legacy.push(r.title);
        if (unTree(r) !== oldUnplayable(r)) bad.unplayable.push(r.title);
      }
      // A blank priority is spelled out, not inherited: such a game is never a candidate.
      const blank = { title: 'x', playable: 'Yes', releaseDate: '2000-01-01' };
      const blankIsOut = !isCandidate(blank) && isCandidate({ ...blank, priority: 'Might Play' });

      // ---- every built-in, from the old predicate and from the tree -------------------
      const shape = (res) => ({
        total: res.total, paths: res.paths.length, pct: res.pct, from: res.pathFrom,
        cleared: [...res.cleared].map(([k, rs]) => [k, rs.length, rs[0] && rs[0].title]),
        remaining: [...res.remaining].map(([k, rs]) => [k, rs.map((r) => `${r._k}|${r.title}|${r.platform}`)]),
        walked: res.paths.map((p) => [p.games, p.cleared.size, p.closer && p.closer.title]),
      });
      const realPoolRows = chPoolRows;
      const oldPool = (c) => (c.id === 'unplayable' ? oldUnplayable : oldIsCandidate);
      const diffs = [];
      const counts = {};
      for (const c of CHALLENGES) {
        chReset();
        chPoolRows = (x) => chRows().filter(oldPool(x));
        const before = JSON.stringify(shape(_computeChallenge(c)));
        chPoolRows = realPoolRows;
        chReset();
        const res = _computeChallenge(c);
        const after = JSON.stringify(shape(res));
        if (before !== after) diffs.push(c.id);
        counts[c.id] = [res.cleared.size, res.remaining.size, [...res.remaining.values()].reduce((n, l) => n + l.length, 0)];
      }
      chPoolRows = realPoolRows;

      // ---- the tab's compute time --------------------------------------------------
      const times = [];
      for (let i = 0; i < 5; i++) {
        chReset();
        const t = performance.now();
        for (const c of chAll()) computeChallenge(c);
        times.push(Math.round(performance.now() - t));
      }

      // ---- "pick me one" -----------------------------------------------------------
      const picks = {};
      const elig = new Set(pickEligible());
      for (const c of CHALLENGES) {
        const res = computeChallenge(c);
        const keys = chPickableKeys(res);
        const t = keys.length ? chPickCriteria(c, keys[0]) : null;
        if (!t) { picks[c.id] = null; continue; }
        const flat = JSON.stringify(t);
        const got = new Set([...elig].filter(compilePick(t)));
        const want = new Set(res.remaining.get(keys[0]).filter((r) => elig.has(r)));
        const same = got.size === want.size && [...got].every((r) => want.has(r));
        picks[c.id] = { key: keys[0], n: got.size, same, legacyChip: flat.includes('__pk_candidate'),
          fields: t.kids.map((k) => (isPickGroup(k) ? '(group)' : k.key)), described: describePicker(t) };
      }
      // ---- the facet memo: "Released" is asked fresh, and an edited row is forgotten ---
      let tick = 0;
      const vcol = { key: '__cc_volatile', kind: 'fn', volatile: true, getVals: () => [String(++tick)] };
      const probe = {};
      const volatileFresh = rowFacetItems(probe, vcol)[0].key !== rowFacetItems(probe, vcol)[0].key;
      const edited = { title: 'x', priority: 'Might Play', playable: 'Yes', releaseDate: '2000-01-01' };
      const wasIn = isCandidate(edited);
      edited.priority = 'Will Not Play';                 // what editApplyLocal does to a row
      rowFacetForget(edited);
      const editSeen = wasIn && !isCandidate(edited);
      return { rows: rows.length, candidates, bad, blankIsOut, diffs, counts, times, picks, volatileFresh, editSeen };
    });

    console.log(`rows ${out.rows}, candidates ${out.candidates}`);
    for (const [k, v] of Object.entries(out.bad)) assert.deepEqual(v.slice(0, 5), [], `${k} disagrees with the old pool on ${v.length} rows`);
    assert.ok(out.candidates > 1000, 'the live library has candidates to compare');
    assert.ok(out.blankIsOut, 'a game with no priority set is not a candidate');
    assert.ok(out.volatileFresh, 'a volatile facet is not memoised');
    assert.ok(out.editSeen, 'an edited row is re-read');
    assert.deepEqual(out.diffs, [], 'every built-in challenge computes the same from the tree');
    console.log('built-ins [cleared, remaining, candidates]:', JSON.stringify(out.counts));
    console.log(`all challenges compute in ${out.times.join(' / ')} ms`);

    assert.equal(out.picks.unplayable, null, 'Pick still cannot reach the unplayable pool');
    assert.equal(out.picks.translation, null, 'a bespoke grouper still offers no roll');
    for (const [id, p] of Object.entries(out.picks)) {
      if (!p) continue;
      assert.ok(p.same, `${id}: Pick's pool for the bucket is the bucket's candidates`);
      assert.ok(!p.legacyChip, `${id}: no Challenge candidate chip`);
      assert.ok(!p.fields.includes('completed') && !p.fields.includes('playable'), `${id}: Pick's own pool conditions are left out`);
    }
    console.log('pick me one (One Per Genre):', out.picks.genre.described);

    // ---- a real roll, through the button --------------------------------------------
    await page.evaluate(() => {
      const res = computeChallenge(CHALLENGES.find((c) => c.id === 'genre'));
      window.__key = chPickableKeys(res)[0];
      window.__want = new Set(res.remaining.get(window.__key));
      chPickFromBucket(res.c, window.__key);
    });
    await page.waitForFunction(() => activeTab === 'pick' && pickState.picked, null, { timeout: 30000 });
    const roll = await page.evaluate(() => ({
      ok: window.__want.has(pickState.picked),
      chips: [...document.querySelectorAll('#pickBuilder .pk-chip-f')].map((e) => e.textContent),
    }));
    assert.ok(roll.ok, 'the roll is one of the bucket\'s candidates');
    assert.ok(roll.chips.length >= 3 && !roll.chips.includes('Challenge candidate'), `readable chips: ${roll.chips}`);
    console.log('rolled from chips:', roll.chips.join(' · '));

    // ---- an old link ------------------------------------------------------------------
    const fb = JSON.stringify({ o: 0, n: 0, k: [{ f: '__pk_candidate', v: ['Yes'], n: 0 }, { f: 'genre', v: ['Puzzle'], n: 0 }] });
    await page.goto(`${BASE}/?tab=pick&fb=${encodeURIComponent(fb)}`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(ready, null, { timeout: 120000 });
    await page.waitForSelector('#pickBuilder .pk-chip');
    const old = await page.evaluate(() => {
      const want = pickEligible().filter((r) => isCandidate(r) && rowFacetItems(r, pickFieldByKey('genre')).some((i) => i.key === 'Puzzle'));
      const got = pickPool();
      return {
        chips: [...document.querySelectorAll('#pickBuilder .pk-chip-f')].map((e) => e.textContent),
        broken: document.querySelectorAll('#pickBuilder .pk-chip.broken').length,
        same: got.length === want.length && got.every((r) => want.includes(r)), n: got.length,
        offered: pkbFields().some((f) => f.key === '__pk_candidate'),
      };
    });
    assert.ok(old.chips.includes('Challenge candidate') && !old.broken, 'the legacy chip still renders');
    assert.ok(old.same && old.n > 0, 'and still filters to the default candidate pool');
    assert.ok(!old.offered, 'but the field list no longer offers it');
    assert.deepEqual(errors, []);
    console.log(`Candidate pool as criteria: exact on ${out.rows} rows and ${Object.keys(out.counts).length} built-ins; old link still filters (${old.n} games).`);
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exitCode = 1; });
