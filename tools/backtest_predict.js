#!/usr/bin/env node
/* Walk-forward backtest of the rating predictor (static/predict.js).

     node tools/backtest_predict.js --api http://127.0.0.1:8080      # fetch the live library
     node tools/backtest_predict.js --dir /path/to/snapshot           # or read a saved one
     node tools/backtest_predict.js --dir snap --half-life 0,2,2.5,3 --by-year
     node tools/backtest_predict.js --dir snap --eval      # what the Stats panel will quote

   The in-app accuracy figure answers "how well does it predict the games you finish
   next?", so this measures exactly that, year by year: every game you rated in year Y
   is predicted by a model trained only on what you had rated before 1 January of Y
   (plus the undated rows, which can't be placed in time). The encoder and the weights
   are refitted for every year, through the real fitEncoder/fitWeights.

   A snapshot directory holds three files, as the API serves them:
     data.json             GET /api/data
     enrichment_all.json   GET /api/enrichment/all
     gamerankings.json     GET /api/gamerankings
   --save DIR writes what --api fetched, so later runs needn't hit the server.

   The helpers predict.js reads from other files (criticOf, criticSourceOf, igdbRecOf,
   rowsByK) are lifted from their real sources, not restated, so this can't drift from
   what the browser runs.

   Output, per half-life (RECENCY.halfLife; 0 turns the weighting off): MAE, bias
   (predicted minus actual; positive = too generous) and Pearson r, for the test years
   from each --from year onwards (default 2019,2023), in rating points. --by-year breaks
   the first --from down by year, beside your own average that year. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..");
const STATIC = path.join(ROOT, "static");

function arg(name, fallback) {
  const i = process.argv.indexOf("--" + name);
  return i < 0 ? fallback : process.argv[i + 1];
}
const list = (s) => String(s).split(",").map(Number);

// A top-level `function name(...) {...}` from a source file, braces matched.
function lift(file, name) {
  const src = fs.readFileSync(path.join(STATIC, file), "utf8");
  const start = src.search(new RegExp(`^function ${name}\\(`, "m"));
  if (start < 0) throw new Error(`${file} no longer declares function ${name}`);
  let depth = 0, i = src.indexOf("{", start);
  for (; i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}" && --depth === 0) break;
  }
  return src.slice(start, i + 1);
}
// A one-line `const name = ...;` from a source file.
function liftConst(file, name) {
  const src = fs.readFileSync(path.join(STATIC, file), "utf8");
  const m = src.match(new RegExp(`^const ${name} = .*;$`, "m"));
  if (!m) throw new Error(`${file} no longer declares const ${name} on one line`);
  return m[0];
}

async function load() {
  const api = arg("api"), dir = arg("dir");
  const names = { data: "data.json", enrich: "enrichment_all.json", gr: "gamerankings.json" };
  const paths = { data: "api/data", enrich: "api/enrichment/all", gr: "api/gamerankings" };
  const out = {};
  for (const [k, file] of Object.entries(names)) {
    if (api) {
      const res = await fetch(new URL(paths[k], api.replace(/\/?$/, "/")));
      if (!res.ok) throw new Error(`${paths[k]}: HTTP ${res.status}`);
      out[k] = await res.json();
    } else if (dir) {
      out[k] = JSON.parse(fs.readFileSync(path.join(dir, file), "utf8"));
    } else {
      throw new Error("pass --api URL or --dir SNAPSHOT");
    }
  }
  const save = arg("save");
  if (save) {
    fs.mkdirSync(save, { recursive: true });
    for (const [k, file] of Object.entries(names)) fs.writeFileSync(path.join(save, file), JSON.stringify(out[k]));
  }
  return out;
}

function sandbox({ data, enrich, gr }) {
  const ctx = { console };
  vm.createContext(ctx);
  vm.runInContext([
    "var DATA, ENRICH = {}, GR = {};",
    liftConst("enrich.js", "igdbRecOf"),
    lift("data.js", "criticOf"),
    lift("data.js", "criticSourceOf"),
    "let _byK = null, _byKHash = null;",
    lift("drawer.js", "rowsByK"),
  ].join("\n"), ctx);
  vm.runInContext(fs.readFileSync(path.join(STATIC, "predict.js"), "utf8"), ctx);
  ctx.__data = data; ctx.__enrich = enrich.items || {}; ctx.__gr = gr;
  vm.runInContext("DATA = __data; ENRICH = __enrich; GR = __gr;", ctx);
  return ctx;
}

const pearson = (a, b) => {
  const n = a.length, ma = a.reduce((s, v) => s + v, 0) / n, mb = b.reduce((s, v) => s + v, 0) / n;
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < n; i++) { num += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; }
  return num / Math.sqrt(da * db);
};

// Every game rated in a test year, predicted by a model fitted on what came before.
function walkForward(ctx, firstYear) {
  const run = (code) => vm.runInContext(code, ctx);
  run("resetTaste()");
  const done = run("DATA.sheets.completed.rows.filter((r) => r.rating != null)");
  const year = (r) => run("ratedYear")(r);
  const last = Math.max(...done.map((r) => year(r) ?? 0));
  const fitEncoder = run("fitEncoder"), fitWeights = run("fitWeights"), full = run("SCOPES.full");
  const rows = [];
  for (let y = firstYear; y <= last; y++) {
    const train = done.filter((r) => { const ry = year(r); return ry == null || ry < y; });
    const test = done.filter((r) => year(r) === y);
    if (!test.length) continue;
    const enc = fitEncoder(train, full);
    const predict = fitWeights(train, enc);
    for (const r of test) {
      const p = Math.max(0, Math.min(1, predict(enc.featurise(r, null))));
      rows.push({ y, p, actual: r.rating });
    }
  }
  return rows;
}

function summarise(rows, from) {
  const s = rows.filter((r) => r.y >= from);
  const err = s.map((r) => r.p - r.actual);
  return {
    n: s.length,
    mae: 100 * err.reduce((a, e) => a + Math.abs(e), 0) / s.length,
    bias: 100 * err.reduce((a, e) => a + e, 0) / s.length,
    r: pearson(s.map((r) => r.p), s.map((r) => r.actual)),
  };
}

(async () => {
  const snap = await load();
  const ctx = sandbox(snap);
  const run = (code) => vm.runInContext(code, ctx);
  const recency = run("RECENCY");
  const halfLives = arg("half-life") != null ? list(arg("half-life")) : [recency.halfLife];

  // --eval: what the Stats panel and the drawer will quote, via the real evaluateScope.
  if (process.argv.includes("--eval")) {
    for (const hl of halfLives) {
      recency.halfLife = hl;
      for (const name of ["full", "igdb"]) {
        run("resetTaste()");
        const e = run(`evaluateScope(DATA.sheets.completed.rows.filter((r) => r.rating != null), SCOPES.${name})`);
        const pts = (v) => (100 * v).toFixed(2);
        console.log(`half-life ${hl}  ${name.padEnd(4)}  ${e.folds} years from ${e.from}, n ${e.tested}: ` +
          `MAE ${pts(e.mae)}  bias ${e.bias >= 0 ? "+" : ""}${pts(e.bias)}  ` +
          `(your average ${pts(e.maeMean)}, the critics ${pts(e.maeCritic)})`);
      }
    }
    return;
  }

  const froms = list(arg("from", "2019,2023"));
  const first = Math.min(...froms);
  console.log("half-life  " + froms.map((f) => `| ${f}+: n     MAE   bias     r`).join("  "));
  for (const hl of halfLives) {
    recency.halfLife = hl;
    const rows = walkForward(ctx, first);
    const cells = froms.map((f) => {
      const s = summarise(rows, f);
      return `| ${String(s.n).padStart(9)} ${s.mae.toFixed(2).padStart(6)} ${(s.bias >= 0 ? "+" : "") + s.bias.toFixed(2).padStart(5)} ${s.r.toFixed(3)}`;
    });
    console.log(`${String(hl).padStart(9)}  ${cells.join("  ")}`);
    if (process.argv.includes("--by-year")) {
      for (const y of [...new Set(rows.map((r) => r.y))].sort()) {
        const inYear = rows.filter((r) => r.y === y), s = summarise(inYear, y);
        const actual = 100 * inYear.reduce((a, r) => a + r.actual, 0) / s.n;
        console.log(`           ${y}: n ${String(s.n).padStart(3)}  MAE ${s.mae.toFixed(2).padStart(5)}  ` +
          `bias ${(s.bias >= 0 ? "+" : "") + s.bias.toFixed(2)}  your average ${actual.toFixed(1)}`);
      }
    }
  }
})().catch((e) => { console.error(e.message || e); process.exit(1); });
