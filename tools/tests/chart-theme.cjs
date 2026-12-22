/* Charts take their colours from the theme, and stay legible in both themes.

   1. The chart code holds no colour of its own: no hex literals, and no SVG
      presentation attribute fed a variable (fill="${c}" cannot resolve a var()).
   2. Every chart token is defined for dark (:root) and light ([data-theme=light]).
   3. Every step of the magnitude ramp -- mixed in OKLab exactly as the CSS
      color-mix() does -- clears 3:1 against that theme's bar track (--surface-2).
      The dark ramp used to fade into the track: its faintest bar was 1.06:1.

   Run:  node tools/tests/chart-theme.cjs
*/
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');

// ---- 1. no colour lives in the chart code ----------------------------------
const CHART_FILES = ['static/charts.js', 'static/stats.js',
  'static/components/statistics/charts.js', 'static/components/statistics/stats.js'];
for (const f of CHART_FILES) {
  const code = read(f).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  const hex = code.match(/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![0-9a-fA-F])/g) || [];
  // "#fff"-style text/ink colours aren't chart colours, but none are expected here either.
  assert.deepEqual(hex, [], `${f} hardcodes colours ${hex.join(', ')}; use the --chart-* tokens`);
  const attr = code.match(/\b(fill|stroke|stop-color)="\$\{/g) || [];
  assert.deepEqual(attr, [], `${f} feeds a variable colour to an SVG attribute; use style="fill:…"`);
}

// ---- 2. tokens exist in both themes ----------------------------------------
const css = read('static/style.css');
const block = (selector) => {
  const at = css.indexOf(selector + ' {');
  assert.ok(at >= 0, `${selector} block missing`);
  return css.slice(at, css.indexOf('\n}', at));
};
const THEMES = { dark: block(':root'), light: block(':root[data-theme="light"]') };
const TOKENS = ['--chart-ramp-hi', '--chart-ramp-lo', '--surface-2', '--good', '--warn', '--bad',
  ...[1, 2, 3, 4, 5, 6].map((n) => `--chart-${n}`)];
const tok = {};
for (const [theme, body] of Object.entries(THEMES)) {
  tok[theme] = {};
  for (const t of TOKENS) {
    const m = body.match(new RegExp(`${t}:\\s*(#[0-9a-fA-F]{6})\\s*;`));
    assert.ok(m, `${t} is not defined as a hex colour in the ${theme} theme`);
    tok[theme][t] = m[1];
  }
}
const js = read('static/charts.js');
for (const t of ['--chart-ramp-hi', '--chart-ramp-lo']) assert.ok(js.includes(`var(${t})`), `charts.js no longer uses ${t}`);
assert.ok(/var\(--chart-\$\{n\}\)/.test(js), 'charts.js no longer builds FAMILY from --chart-N');

// ---- 3. the ramp stays legible on its track ---------------------------------
const lin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const rgb = (h) => [1, 3, 5].map((i) => lin(parseInt(h.slice(i, i + 2), 16)));
const toLab = ([r, g, b]) => {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s];
};
const fromLab = ([L, a, b]) => {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s].map((v) => Math.min(1, Math.max(0, v)));
};
const Y = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
const ratio = (a, b) => { const [x, y] = [Y(a), Y(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

for (const [theme, t] of Object.entries(tok)) {
  const hi = toLab(rgb(t['--chart-ramp-hi'])), lo = toLab(rgb(t['--chart-ramp-lo']));
  const track = rgb(t['--surface-2']);
  let prev = null;
  for (let i = 0; i <= 20; i++) {
    const w = i / 20;                                    // color-mix(hi w%, lo)
    const lab = hi.map((v, k) => v * w + lo[k] * (1 - w));
    const r = ratio(fromLab(lab), track);
    assert.ok(r >= 3, `${theme} ramp at ${Math.round(w * 100)}% is ${r.toFixed(2)}:1 on the bar track (< 3:1)`);
    // More = more contrast with the surface, monotonically.
    if (prev !== null) assert.ok(r >= prev - 1e-9, `${theme} ramp contrast is not monotonic at ${Math.round(w * 100)}%`);
    prev = r;
  }
}

console.log('Charts: colours come from theme tokens, and every ramp step clears 3:1 on its track in both themes.');
