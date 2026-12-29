import test from 'node:test';
import assert from 'node:assert/strict';
import {arxivURL, searchArxiv} from './arxiv.mjs';

// Synthetic Atom response, adapted from tests/test_sources.py.
const entry = `<entry>
    <title>  Tiny
      Dataset &amp; Benchmark </title>
    <id>http://arxiv.org/abs/2401.00001v2</id>
    <author><name>A. Example</name></author><author><name>B. Example</name></author>
    <category term="cs.CV" scheme="https://arxiv.org/schemas/atom"/>
    <published>2024-01-02T03:04:05Z</published>
    <summary>We compare two
      approaches.</summary>
  </entry>`;
const feed = body => `<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <title>Search result</title><id>https://arxiv.org/api/query</id>
  ${body}
</feed>`;
const fixture = (body, opts) => async () => new Response(body, opts);

test('phrase search encodes a single query, prevents redirects and returns the Python metadata shape', async () => {
  const [paper] = await searchArxiv('tiny dataset & benchmark', {limit: 4, fetchImpl: async (url, opts) => {
    const target = new URL(url);
    assert.equal(target.origin + target.pathname, 'https://export.arxiv.org/api/query');
    assert.equal(opts.redirect, 'manual');
    assert.deepEqual(Object.fromEntries(target.searchParams), {
      search_query: 'all:"tiny dataset & benchmark"', start: '0', max_results: '4',
      sortBy: 'submittedDate', sortOrder: 'descending',
    });
    return new Response(feed(entry));
  }});
  assert.deepEqual(paper, {
    id: 'arxiv-2401-00001v2', arxiv_id: '2401.00001v2', title: 'Tiny Dataset & Benchmark',
    authors: 'A. Example, B. Example', year: 2024, venue: 'arXiv', source: 'https://arxiv.org/abs/2401.00001v2',
    scope: 'abstract', topics: ['vision', 'evaluation', 'datasets'], summary: 'We compare two approaches.',
    sections: [{id: 's1', heading: 'Abstract', text: 'We compare two approaches.'}],
  });
});

test('links, versions, categories and legacy identifiers stay on the fixed API host', async () => {
  for (const [query, id] of [
    ['arXiv: 2401.00001', '2401.00001'],
    ['https://arxiv.org/pdf/2401.00001v2.pdf?x=y#p1', '2401.00001v2'],
    ['http://arxiv.org/html/2401.00001v2#S3', '2401.00001v2'],
    ['hep-th/9901001v2', 'hep-th/9901001v2'],
  ]) {
    const url = new URL(arxivURL(query));
    assert.deepEqual(Object.fromEntries(url.searchParams), {id_list: id});
    const xml = feed(id.startsWith('hep-') ? entry.replace('2401.00001v2', id) : entry);
    const [paper] = await searchArxiv(query, {fetchImpl: fixture(xml)});
    assert.match(paper.id, /^[A-Za-z0-9_-]+$/);
  }
  assert.equal(new URL(arxivURL('cat:cs.RO')).searchParams.get('search_query'), 'cat:cs.RO');
  assert.deepEqual(await searchArxiv('cat:cs.RO', {fetchImpl: fixture(feed(''))}), []);
});

test('bad queries and limits rejected before network', async () => {
  let called = false;
  const fetchImpl = () => { called = true; };
  for (const query of ['', '   ', '\x00', 'x'.repeat(301), 'arXiv:bad', '//host/path', 'https://example.net',
    'https://arxiv.org.evil.example/abs/2401.00001', 'https://arxiv.org/abs/../private', {}]) {
    await assert.rejects(searchArxiv(query, {fetchImpl}), {status: 400});
  }
  for (const limit of [0, 21, true, 2.5]) {
    await assert.rejects(searchArxiv('robots', {limit, fetchImpl}), {status: 400});
  }
  assert.equal(called, false);
});

test('duplicate IDs, namespaces, CDATA, entities and astral unicode', async () => {
  const extra = entry.replace('2401.00001v2', '2512.12345v1')
    .replace('Tiny', '&#x1F916; &#65;').replace('two', '<![CDATA[<two>]]>')
    .replace('cs.CV', 'cs.RO').replace('<entry>', '<entry><arxiv:title>Foreign title</arxiv:title>');
  const results = await searchArxiv('research', {fetchImpl: fixture(feed(entry + entry + extra))});
  assert.equal(results.length, 2);
  assert.equal(results[1].title, '🤖 A Dataset & Benchmark');
  assert.equal(results[1].summary, 'We compare <two> approaches.');
  assert.ok(results[1].topics.includes('robotics'));
  assert.equal((await searchArxiv('research', {limit: 1, fetchImpl: fixture(feed(entry + extra))})).length, 1);
});

test('rejects incomplete, malformed, wrong-version, HTML and oversized responses', async () => {
  for (const body of ['<html/>', '<feed/>', feed(entry).slice(0, -2), '<!DOCTYPE foo>' + feed(entry),
    feed(entry.replace('arxiv.org', 'other.test')), feed(entry.replace('&amp;', '&external;')),
    feed(entry.replace('</title>', '</id>')), feed(entry.replace('2401.00001v2', '2401.00001v1')),
    feed(entry.replaceAll('summary', 'abstract')), 'a'.repeat(2_000_001), new Uint8Array([255])]) {
    await assert.rejects(searchArxiv('2401.00001v2', {fetchImpl: fixture(body)}), {status: 502});
  }
  for (const opts of [{status: 302}, {status: 503}, {headers: {'Content-Type': 'text/html'}},
    {headers: {'Content-Length': '3000000'}}]) {
    await assert.rejects(searchArxiv('robots', {fetchImpl: fixture(feed(entry), opts)}), {status: 502});
  }
});

test('rate limit cooldown and timeout remain distinct from empty results', async () => {
  const throttled = fixture('', {status: 429, headers: {'Retry-After': '120'}});
  await assert.rejects(searchArxiv('robots', {fetchImpl: throttled}), {status: 429, retryAfter: 120});
  const slow = (_, {signal}) => new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)));
  await assert.rejects(searchArxiv('robots', {fetchImpl: slow, timeoutMs: 5}), {status: 504});
});
