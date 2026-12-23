/* fetchJSON / apiErrorMessage (static/core.js): the one way the frontend reads an API answer.
   Runs the real helpers from core.js against a stubbed fetch. */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { coreFetch } = require('./app-source.cjs');

// A minimal Response: what fetch resolves to, with a body that is JSON, text or nothing.
function response(status, body) {
  const text = body === undefined ? '' : typeof body === 'string' ? body : JSON.stringify(body);
  return { ok: status >= 200 && status < 300, status, json: async () => JSON.parse(text), text: async () => text };
}

function sandbox(reply) {
  const calls = [];
  const context = vm.createContext({
    fetch: async (url, init) => { calls.push({ url, init }); return typeof reply === 'function' ? reply() : reply; },
  });
  vm.runInContext(coreFetch(), context);
  return { context, calls, run: (code) => vm.runInContext(code, context) };
}

const rejects = async (promise) => {
  try { await promise; } catch (e) { return e; }
  assert.fail('expected a rejection');
};

(async () => {
  // 2xx: the parsed body, and fetch sees the init it was given.
  {
    const s = sandbox(response(200, { ok: true, n: 3 }));
    assert.deepEqual({ ...(await s.run('fetchJSON("api/x", { cache: "no-store" })')) }, { ok: true, n: 3 });
    assert.equal(s.calls[0].url, 'api/x');
    assert.equal(s.calls[0].init.cache, 'no-store');
    console.log('ok   a 2xx resolves to its parsed body');
  }
  // `json` becomes a POSTed JSON body; an explicit method and extra headers survive.
  {
    const s = sandbox(response(200, {}));
    await s.run('fetchJSON("api/y", { json: { a: 1 } })');
    assert.equal(s.calls[0].init.method, 'POST');
    assert.equal(s.calls[0].init.headers['Content-Type'], 'application/json');
    assert.equal(s.calls[0].init.body, '{"a":1}');
    assert.ok(!('json' in s.calls[0].init), 'json is not passed through to fetch');
    await s.run('fetchJSON("api/y", { json: [1], method: "PUT", headers: { "If-Match": "4" } })');
    assert.equal(s.calls[1].init.method, 'PUT');
    assert.equal(s.calls[1].init.headers['If-Match'], '4');
    assert.equal(s.calls[1].init.headers['Content-Type'], 'application/json');
    console.log('ok   json: sends a JSON body, POST unless told otherwise');
  }
  // 204: nothing to parse.
  {
    const s = sandbox(response(204));
    assert.equal(await s.run('fetchJSON("api/z", { method: "DELETE" })'), null);
    console.log('ok   a 204 resolves to null');
  }
  // An HTTPException body: the server's message, the status and the body all reach the caller.
  {
    const s = sandbox(response(401, { detail: 'authentication required' }));
    const e = await rejects(s.run('fetchJSON("api/edits")'));
    assert.equal(e.status, 401);
    assert.equal(e.detail, 'authentication required');
    assert.equal(e.message, 'authentication required');
    assert.equal(e.body.detail, 'authentication required');
    assert.equal(s.run('apiErrorMessage')(e, 'fallback'), 'authentication required');
    console.log('ok   an HTTPException detail becomes the error message, with .status and .body');
  }
  // Extra fields on an error body (the 409s) stay readable.
  {
    const s = sandbox(response(409, { detail: 'conflict', value: { a: 1 }, rev: 7 }));
    const e = await rejects(s.run('fetchJSON("api/prefs/k", { json: {}, method: "PUT" })'));
    assert.equal(e.status, 409);
    assert.equal(e.body.rev, 7);
    console.log('ok   a structured error keeps its other fields on .body');
  }
  // A proxy's HTML error page: no server message, so the caller's fallback applies.
  {
    const s = sandbox(response(502, '<html>Bad gateway</html>'));
    const e = await rejects(s.run('fetchJSON("api/refresh")'));
    assert.equal(e.status, 502);
    assert.equal(e.detail, '');
    assert.equal(e.body, null);
    assert.match(e.message, /api\/refresh answered 502/);
    assert.equal(s.run('apiErrorMessage')(e, 'Refresh failed'), 'Refresh failed');
    console.log('ok   a non-JSON error falls back to the caller\'s message');
  }
  // A 2xx that is not JSON is a failure too, not a silent {}.
  {
    const s = sandbox(response(200, 'not json'));
    const e = await rejects(s.run('fetchJSON("api/a")'));
    assert.equal(e.status, 200);
    assert.equal(e.detail, '');
    console.log('ok   a 2xx that is not JSON rejects');
  }
  // A network failure is fetch's own error: no .status, so callers can tell "offline" apart.
  {
    const s = sandbox(() => { throw new TypeError('Failed to fetch'); });
    const e = await rejects(s.run('fetchJSON("api/b")'));
    assert.equal(e.status, undefined);
    assert.equal(e.message, 'Failed to fetch');
    assert.equal(s.run('apiErrorMessage')(e, 'Offline'), 'Offline');
    console.log('ok   a network failure rejects without a status');
  }
  // The accessor on raw bodies: detail string, validation list, the legacy error key, nothing.
  {
    const msg = sandbox(response(200, {})).run('apiErrorMessage');
    assert.equal(msg({ detail: 'not linked' }), 'not linked');
    assert.equal(msg({ detail: [{ msg: 'field required' }, { msg: 'too short' }] }), 'field required; too short');
    assert.equal(msg({ error: 'older server' }), 'older server');
    assert.equal(msg({ detail: 'wins', error: 'loses' }), 'wins');
    assert.equal(msg({}, 'fallback'), 'fallback');
    assert.equal(msg(null, 'fallback'), 'fallback');
    assert.equal(msg({ detail: { nested: true } }, 'fallback'), 'fallback');
    assert.equal(msg({ detail: '' }, 'fallback'), 'fallback');
    console.log('ok   apiErrorMessage reads detail (string or list), then error, then the fallback');
  }
  console.log('fetchJSON: all checks passed');
})().catch((error) => { console.error(error); process.exitCode = 1; });
