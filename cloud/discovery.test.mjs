// Run the Pages adapter against a deterministic public API fixture, without network access.
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const source=readFileSync(new URL('../demo/adapter.js',import.meta.url),'utf8');
const fixture={id:'10.48550/arxiv.2005.11401',attributes:{
  titles:[{title:'Research note'}],descriptions:[{descriptionType:'Abstract',description:'Four samples.'}],
  publicationYear:2020,creators:[{name:'Joe'}],subjects:[{subject:'cs.CL'}]
}};
function setup(fetch){
  const window={Lang:{en:true}};
  const location=new URL('https://rita020903.github.io/Paper-Radar/');
  const document={readyState:'loading',addEventListener(){}};
  runInNewContext(source,{window,document,location,URL,URLSearchParams,fetch,Response,AbortController,setTimeout,clearTimeout});
  return async(query)=>{
    async function local(url,opts){
      const payload=JSON.parse(opts.body);
      return Response.json(url.pathname==='/api/web-query'?{query:payload.query}:payload);
    }
    return window.demoHook(new URL('/api/search',location),{method:'POST',body:JSON.stringify({
      query,history:['unrelated discussion'],votes:[1],text:'private text'
    })},local);
  };
}
test('a search sends only the term and filters non-arXiv data',async()=>{
  const run=setup(async (addr,opts)=>{
    const url=new URL(addr);
    assert.equal(url.origin,'https://api.datacite.org');
    assert.equal(url.searchParams.get('prefix'),'10.48550');
    assert.equal(url.searchParams.get('query'),'"robot learning"');
    assert.equal(opts.credentials,'omit');
    assert.equal(opts.body,undefined);
    assert.doesNotMatch(addr,/private|discussion|history/);
    return Response.json({data:[fixture,{...fixture,id:'10.1234/invalid'},fixture]});
  });
  const result=await (await run('robot learning')).json();
  assert.equal(result.papers.length,1);
  assert.equal(result.papers[0].arxiv_id,'2005.11401');
  assert.equal(result.via,'DataCite');
});
test('unversioned identifiers use exact DOI lookup',async()=>{
  const run=setup(async url=>{
    assert.equal(url,'https://api.datacite.org/dois/10.48550/arxiv.2005.11401');
    return Response.json({data:fixture});
  });
  const result=await (await run('2005.11401')).json();
  assert.equal(result.papers[0].summary,'Four samples.');
});
test('a versioned lookup keeps the requested revision',async()=>{
  const run=setup(async (url,opts)=>{
    assert.equal(new URL(url).pathname,'/v1/search');
    assert.deepEqual(JSON.parse(opts.body),{query:'2005.11401v1'});
    return Response.json({papers:[],cached:true});
  });
  assert.equal((await (await run('2005.11401v1')).json()).via,'arXiv API');
});
test('an explicit rate limit does not trigger another provider',async()=>{
  let calls=0;
  const run=setup(async()=>{calls++;return new Response(null,{status:429})});
  const response=await run('robots');
  assert.equal(response.status,503);
  assert.equal(calls,1);
});

test('one transient connection failure recovers from the same index',async()=>{
  let calls=0;
  const run=setup(async url=>{
    assert.equal(new URL(url).hostname,'api.datacite.org');
    if(!calls++)throw TypeError('temporary failure');
    return Response.json({data:[fixture]});
  });
  const response=await run('robots');
  assert.equal(response.status,200);
  assert.equal(calls,2);
});
