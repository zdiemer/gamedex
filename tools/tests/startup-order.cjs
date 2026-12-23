const { readAppSource } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = readAppSource('static/chrome.js', 'utf8');
const start = source.lastIndexOf('document.addEventListener("DOMContentLoaded"');
assert.ok(start >= 0, 'startup must wait for deferred scripts');
assert.doesNotMatch(source.slice(0, start), /^load\(\)/m, 'no eager startup remains');
let callback, options, calls = 0;
const context = {
  document: { addEventListener(event, fn, opts) { assert.equal(event, 'DOMContentLoaded'); callback = fn; options = opts; } },
  load() { calls++; assert.equal(typeof context.resetCollections, 'function'); return Promise.resolve(); },
};
vm.runInNewContext(source.slice(start), context);
assert.equal(calls, 0, 'warm responses cannot trigger startup before dependent scripts');
context.resetCollections = () => {};
callback();
assert.equal(calls, 1);
assert.equal(options.once, true);
console.log('Startup waits for deferred script dependencies before loading data.');

const html = readAppSource('static/index.html', 'utf8');
const headBoot = html.match(/<script>([\s\S]*?)<\/script>/)[1];
for (const tab of ['home', 'games', 'recs']) {
  const requests = [];
  const ctx = {
    URLSearchParams, location: { search: `?tab=${tab}` }, window: {},
    document: { documentElement: { setAttribute() {} } },
    fetch(url, options) { requests.push({url, options}); return Promise.resolve(null); },
  };
  vm.runInNewContext(headBoot, ctx);
  assert.equal(requests.filter(r => r.url === 'api/enrichment/all').length, tab === 'recs' ? 1 : 0);
  assert.equal(requests.filter(r => r.url === 'api/data').length, 1);
  if (tab === 'recs') assert.equal(requests.at(-1).options.priority, 'low');
}
console.log('Only Recommendations prefetches the full map during startup.');

// chrome.js was split (#88): the command palette is cmdk.js and signing in is auth.js. They
// only declare globals and wire their own controls, so they load right after the component
// that renders them and before chrome.js, which stays last and owns the startup listener.
const deferred = [...html.matchAll(/<script defer src="([^"]+)"/g)].map(m => m[1]);
const at = name => { const i = deferred.indexOf(name); assert.ok(i >= 0, `${name} is loaded`); return i; };
assert.ok(at('components/navigation/chrome.js') < at('cmdk.js'), 'cmdk.js follows its renderer');
assert.ok(at('cmdk.js') < at('auth.js') && at('auth.js') < at('chrome.js'), 'cmdk.js, auth.js, then chrome.js');
for (const name of ['cmdk.js', 'auth.js']) {
  const split = fs.readFileSync(`static/${name}`, 'utf8');
  assert.doesNotMatch(split, /DOMContentLoaded|^load\(\)/m, `${name} must not start the app`);
}
assert.match(readAppSource('static/auth.js', 'utf8'), /^async function loadMe\(\)/m);
assert.match(readAppSource('static/cmdk.js', 'utf8'), /^function cmdkActions\(\)/m);
assert.doesNotMatch(source, /^(async )?function (loadMe|cmdkActions|setCmdk)\(/m, 'moved code is not duplicated');
// A deferred script missing from the worker's shell works online and is absent offline.
const sw = fs.readFileSync('static/sw.js', 'utf8');
const shell = new Set([...sw.match(/const SHELL_URLS = \[([\s\S]*?)\];/)[1].matchAll(/"\.\/([^"]*)"/g)].map(m => m[1]));
assert.deepEqual(deferred.filter(name => !shell.has(name)), [], 'every deferred script is in the offline shell');
console.log('The palette and sign-in scripts load before chrome.js, and every deferred script is cached offline.');
