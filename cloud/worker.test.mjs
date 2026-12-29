// Run with Node 24 or later. All fetch calls are stubbed locally.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import worker from './worker.mjs';

const schema = readFileSync(new URL('./schema.sql', import.meta.url), 'utf8');
const origin = 'https://rita020903.github.io';
const xml = `<feed xmlns="http://www.w3.org/2005/Atom">
  <entry><id>http://arxiv.org/abs/2401.00001v2</id><title>Robot dataset</title>
    <summary>Four samples.</summary><published>2024-01-02T03:04:05Z</published>
  </entry>
</feed>`;

function setup(t, config = {}) {
  const db = new DatabaseSync(':memory:');
  db.exec(schema);
  t.after(() => db.close());
  // D1's prepared statement methods use real SQLite (including conditional RETURNING).
  const DB = {prepare(sql) {
    const statement = db.prepare(sql);
    return {bind: (...args) => ({
      first: async () => statement.get(...args) ?? null,
      run: async () => statement.run(...args),
    })};
  }};
  const env = {DB, ...config};
  const fetch = t.mock.method(globalThis, 'fetch', async () => {throw Error('Unexpected network call')});
  let now = Date.UTC(2026, 3, 5, 10);
  t.mock.method(Date, 'now', () => now);
  async function request(path, body, options = {}) {
    const req = new Request('https://gateway.example/v1/' + path, {
      method:options.method || (body === undefined ? 'GET' : 'POST'),
      headers:{Origin:origin, 'Content-Type':'application/json', 'CF-Connecting-IP':'192.0.2.12', ...options.headers},
      body:typeof body === 'string' ? body : JSON.stringify(body),
    });
    const res = await worker.fetch(req, env);
    return {status:res.status, headers:res.headers, data:res.status === 204 ? null : await res.json()};
  }
  return {db, env, request, fetch, advance:ms => now += ms};
}

test('only the configured origin receives CORS, including preflight and errors', async t => {
  const {request, fetch} = setup(t);
  const pre = await request('search', undefined, {method:'OPTIONS'});
  assert.equal(pre.status, 204);
  assert.equal(pre.headers.get('Access-Control-Allow-Origin'), origin);
  assert.match(pre.headers.get('Access-Control-Allow-Methods'), /POST/);
  const denied = await request('search', {topic:'robots'}, {headers:{Origin:origin+'.example'}});
  assert.equal(denied.status, 403);
  assert.equal(denied.headers.get('Access-Control-Allow-Origin'), null);
  assert.equal(fetch.mock.callCount(), 0);
  const status = await request('status');
  assert.equal(status.data.search, true);
  assert.equal(status.data.cacheSeconds, 600);
  assert.equal(status.headers.get('Cache-Control'), 'no-store');
  assert.equal(status.headers.get('Vary'), 'Origin');
  assert.equal((await request('unknown', {})).status, 404);
});

test('arXiv cache reuses normalized queries and lease spaces source calls across visitors', async t => {
  const {request, advance, fetch} = setup(t);
  fetch.mock.mockImplementation(async () => new Response(xml));
  const lookup = query => request('search', {query});
  const first = await lookup('robot research');
  assert.equal(first.data.cached, false);
  assert.equal(first.data.papers[0].arxiv_id, '2401.00001v2');
  assert.deepEqual((await lookup('robot  research')).data, {...first.data, cached:true});
  advance(2999);
  const busy = await request('search', {query:'other'}, {headers:{'CF-Connecting-IP':'192.0.2.5'}});
  assert.equal(busy.status, 429);
  assert.equal(busy.data.error, 'source_busy');
  assert.equal(fetch.mock.callCount(), 1);
  advance(1000);
  assert.equal((await lookup('other')).status, 200);
  advance(600000);
  assert.equal((await lookup('robot research')).data.cached, false);
  assert.equal(fetch.mock.callCount(), 3);
});

test('upstream Retry-After extends the shared lease without exposing response text', async t => {
  const {request, advance, fetch} = setup(t);
  fetch.mock.mockImplementationOnce(async () => new Response('private provider log', {
    status:429, headers:{'Retry-After':'120'},
  }));
  const lookup = () => request('search', {query:'agents'});
  const failed = await lookup();
  assert.equal(failed.status, 429);
  assert.equal(failed.headers.get('Retry-After'), '120');
  assert.deepEqual(failed.data, {error:'source_unavailable'});
  advance(119000);
  assert.equal((await lookup()).data.error,'source_busy');
  assert.equal(fetch.mock.callCount(), 1);
  advance(2000);
  fetch.mock.mockImplementationOnce(async () => new Response(xml));
  assert.equal((await lookup()).status, 200);
});


test('the relay accepts only a public search and exposes no chat endpoint', async t => {
  const {request, fetch} = setup(t);
  for(const body of [{query:'https://example.com'}, {query:'qa', history:['text']}, {query:123}, '[]', '{']){
    assert.equal((await request('search',body)).status,400);
  }
  assert.equal((await request('search',{query:'x'.repeat(3000)})).status,413);
  assert.equal((await request('chat/completions',{question:'q'})).status,404);
  assert.equal(fetch.mock.callCount(),0);
});
