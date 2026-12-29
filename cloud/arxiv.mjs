// Public arXiv metadata only. The caller coordinates caching and upstream pacing.
// Keep the response fields, category hints and query syntax aligned with radar/sources.py.
const ATOM = 'http://www.w3.org/2005/Atom';
const ID = /^(?:\d{2}(?:0[1-9]|1[0-2])\.\d{4,5}|[A-Za-z][A-Za-z-]{0,30}(?:\.[A-Za-z]{2})?\/\d{7})(?:v[1-9]\d{0,5})?$/;
const LINK = /^(?:https?:\/\/)?(?:www\.)?arxiv\.org\/(?:abs|html|pdf)\/([^?#\s]+?)(?:\.pdf)?\/?(?:[?#]\S*)?$/i;
const MAX_BYTES = 2_000_000;
const TERMS = {
  vision: /cs\.CV|\b(?:vision|images?|video|visual|multimodal)\b|视觉|图像|视频/i,
  language: /cs\.CL|\b(?:language|llms?|nlp|linguistic|translation)\b|语言|翻译/i,
  evaluation: /\b(?:benchmarks?|evaluation|evaluating|metrics?)\b|评测|评估|基准/i,
  datasets: /\b(?:data[ -]?sets?|corpus|corpora)\b|数据集|语料/i,
  agents: /\b(?:agents?|agentic|tool use|tool calling)\b|智能体|工具调用/i,
  audio: /cs\.SD|eess\.AS|\b(?:speech|audio|acoustic|music)\b|语音|音频/i,
  robotics: /cs\.RO|\b(?:robots?|robotics?|embodied)\b|机器人|具身/i,
};
const clean = text => text.replace(/\s+/gu, ' ').trim();
const failure = (status, message) => Object.assign(new Error(message), {status});
const malformed = () => failure(502, 'Invalid arXiv Atom response.');
const badQuery = () => failure(400, 'Enter an arXiv ID, link, category or search phrase.');

export function arxivURL(query, limit = 8) {
  if (typeof query !== 'string' || query.length > 300 || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]/u.test(query)
      || !Number.isInteger(limit) || limit < 1 || limit > 20) throw badQuery();
  const value = clean(query);
  const id = LINK.exec(value)?.[1] ?? value.replace(/^arxiv:\s*/i, '');
  const url = new URL('https://export.arxiv.org/api/query');
  if (ID.test(id)) {
    url.searchParams.set('id_list', id);
  } else {
    const phrase = clean(value.replaceAll('"', ' '));
    if (!phrase || id !== value || /:\/\/|^\/\/|arxiv\.org|\\/i.test(value)) throw badQuery();
    const field = /^cat:[A-Za-z-]+(?:\.[A-Za-z]{2})?$/.test(phrase);
    url.search = new URLSearchParams({
      search_query: field ? phrase : 'all:"' + phrase + '"',
      start: 0, max_results: limit, sortBy: 'submittedDate', sortOrder: 'descending',
    }).toString();
  }
  return url.href;
}

function decode(text) {
  const entities = {amp: '&', quot: '"', apos: "'", lt: '<', gt: '>'};
  return text.replace(/&(?:(amp|quot|apos|lt|gt)|#(\d{1,7}|x[0-9a-fA-F]{1,6}));|&/g, (_, name, number) => {
    if (name) return entities[name];
    if (!number) throw malformed();
    const cp = number.startsWith('x') ? parseInt(number.slice(1), 16) : Number(number);
    if ((cp < 32 && ![9, 10, 13].includes(cp)) || (cp >= 0xd800 && cp <= 0xdfff)
        || cp === 0xfffe || cp === 0xffff || cp > 0x10ffff) throw malformed();
    return String.fromCodePoint(cp);
  });
}

// Small, bounded Atom subset for Worker runtimes with no DOMParser. Reject DTDs,
// mismatched elements and unknown entities. A feed-level id/title is never an entry.
function parseFeed(xml) {
  if (/[\x00-\x08\x0b\x0c\x0e-\x1f]|<!DOCTYPE|<!ENTITY/i.test(xml)) throw malformed();
  const token = /<\?xml\s[^?]*\?>|<!--[\s\S]*?-->|<!\[CDATA\[[\s\S]*?\]\]>|<\/?[\w.:-]{1,120}(?=[\s/>])(?:[^<>"']|"[^"<]*"|'[^'<]*')*>|[^<]+/y;
  const attr = /\s+([\w.:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/y;
  const root = {children: [], ns: Object.create(null)};
  const stack = [root];
  let count = 0;
  while (token.lastIndex < xml.length) {
    const at = token.lastIndex;
    const part = token.exec(xml)?.[0];
    if (!part || ++count > 60000) throw malformed();
    const parent = stack.at(-1);
    if (part.startsWith('<!--')) continue;
    if (part.startsWith('<?xml')) {
      if (at) throw malformed();
      continue;
    }
    if (!part.startsWith('<') || part.startsWith('<![CDATA[')) {
      const text = part[0] === '<' ? part.slice(9, -3) : decode(part);
      if (parent === root && text.trim()) throw malformed();
      if (parent !== root) parent.text += text;
    } else if (part.startsWith('</')) {
      if (parent === root || parent.name !== part.slice(2, -1).trimEnd()) throw malformed();
      stack.pop();
    } else {
      const short = part.endsWith('/>');
      const head = part.slice(1, short ? -2 : -1).trimEnd();
      const name = /^[\w.:-]+/.exec(head)[0];
      if (stack.length > 24 || name.length > 120) throw malformed();
      const ns = Object.create(parent.ns);
      const attrs = Object.create(null);
      attr.lastIndex = name.length;
      while (attr.lastIndex < head.length) {
        const m = attr.exec(head);
        if (!m || Object.hasOwn(attrs, m[1])) throw malformed();
        attrs[m[1]] = decode(m[2] ?? m[3]);
        if (m[1] === 'xmlns') ns[''] = attrs[m[1]];
        else if (m[1].startsWith('xmlns:')) ns[m[1].slice(6)] = attrs[m[1]];
      }
      const colon = name.indexOf(':');
      const prefix = colon < 0 ? '' : name.slice(0, colon);
      const atom = ns[prefix] === ATOM ? name.slice(colon + 1) : '';
      const node = {name, atom, ns, attrs, children: [], text: ''};
      parent.children.push(node);
      if (!short) stack.push(node);
    }
  }
  if (stack.length !== 1 || root.children.length !== 1 || root.children[0].atom !== 'feed') throw malformed();
  if (root.children[0].text.trim()) throw malformed();
  return root.children[0];
}

function metadata(xml, requested, limit) {
  const children = (node, tag) => node.children.filter(n => n.atom === tag);
  const text = (node, tag) => clean(children(node, tag)[0]?.text || '');
  const papers = new Map();
  for (const entry of children(parseFeed(xml), 'entry')) {
    const id = LINK.exec(text(entry, 'id'))?.[1];
    const title = text(entry, 'title');
    const summary = text(entry, 'summary');
    if (!id || !ID.test(id) || !title || !summary || (requested && requested !== id
        && requested !== id.replace(/v\d+$/, ''))) throw malformed();
    const authors = children(entry, 'author').map(a => text(a, 'name')).filter(Boolean).join(', ');
    const categories = children(entry, 'category').map(c => c.attrs.term).join(' ');
    const content = [categories, title, summary].join(' ');
    const topics = Object.keys(TERMS).filter(tag => TERMS[tag].test(content));
    const year = Number(/^\d{4}/.exec(text(entry, 'published'))?.[0] || 0);
    papers.set(id, {
      id: 'arxiv-' + id.replace(/[./]/g, '-'), arxiv_id: id, title, authors, year,
      venue: 'arXiv', source: 'https://arxiv.org/abs/' + id, scope: 'abstract',
      topics: topics.length ? topics : ['other'], summary,
      sections: [{id: 's1', heading: 'Abstract', text: summary}],
    });
    if (requested || papers.size === limit) break;
  }
  return [...papers.values()];
}

async function readFeed(response) {
  if (response.status === 429) {
    const value = (response.headers.get('retry-after') || '').trim();
    const seconds = /^\d{1,9}$/.test(value) ? Number(value) : Math.ceil((Date.parse(value) - Date.now()) / 1000);
    throw Object.assign(failure(429, 'arXiv rate limit reached.'), {retryAfter: Math.max(60, seconds || 0)});
  }
  if (response.status !== 200 || !response.body || /text\/html/i.test(response.headers.get('content-type'))
      || Number(response.headers.get('content-length')) > MAX_BYTES) throw malformed();
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8', {fatal: true});
  let xml = '', bytes = 0;
  try {
    for (;;) {
      const {value, done} = await reader.read();
      if (done) return xml + decoder.decode();
      bytes += value.byteLength;
      if (bytes > MAX_BYTES) throw malformed();
      xml += decoder.decode(value, {stream: true});
    }
  } finally {
    reader.releaseLock();
  }
}

export async function searchArxiv(query, {limit = 8, fetchImpl = globalThis.fetch, timeoutMs = 12000} = {}) {
  const url = arxivURL(query, limit);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(url, {
      headers: {Accept: 'application/atom+xml', 'User-Agent': 'PaperRadar/1.0'},
      redirect: 'manual', signal: controller.signal,
    });
    const xml = await readFeed(response);
    return metadata(xml, new URL(url).searchParams.get('id_list'), limit);
  } catch (err) {
    if (controller.signal.aborted) throw failure(504, 'arXiv request timed out.');
    controller.abort();
    if (err?.status === 429 || err?.status === 502) throw err;
    throw failure(502, 'Could not read arXiv.');
  } finally {
    clearTimeout(timer);
  }
}
