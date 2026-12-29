// Server-only. No client-supplied provider URL, prompts, keys or chat roles.
import {arxivURL, searchArxiv} from './arxiv.mjs';

const ORIGIN = 'https://rita020903.github.io';
const enc = new TextEncoder();
const problem = (status, code, retryAfter) => Object.assign(new Error(code), {status, code, retryAfter});
const invalid = () => problem(400,'invalid_request');
const digest = async text => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',enc.encode(text))),
    byte => byte.toString(16).padStart(2,'0')).join('');
const plain = data => data && typeof data === 'object' && !Array.isArray(data);

async function read(req) {
  if(!/^(?:application\/json|text\/plain)(?:\s*;|$)/i.test(req.headers.get('content-type')||''))throw invalid();
  const size=Number(req.headers.get('content-length'));
  if(!req.body || size>2500)throw problem(413,'request_too_large');
  const reader=req.body.getReader(), decoder=new TextDecoder();
  let bytes=0, body='';
  for(;;){
    const {value,done}=await reader.read();
    if(done)break;
    bytes+=value.length;
    if(bytes>2500){await reader.cancel();throw problem(413,'request_too_large')}
    body+=decoder.decode(value,{stream:true});
  }
  try { const data=JSON.parse(body+decoder.decode());if(plain(data))return data }catch{}
  throw invalid();
}

async function lookup(query,env) {
  const url=arxivURL(query);
  const key=await digest(url);
  const db=env.DB, now=Date.now();
  const hit=await db.prepare('SELECT value FROM radar_cache WHERE key=? AND expires>?').bind(key,now).first();
  if(hit)return {...JSON.parse(hit.value),cached:true};
  // A single lease coordinates all points of presence. Recovery after a crash is bounded.
  const lease=now+30000;
  const locked=await db.prepare(`INSERT INTO radar_gate(name,ready) VALUES('arxiv',?)
    ON CONFLICT(name) DO UPDATE SET ready=excluded.ready WHERE ready<=? RETURNING ready`)
    .bind(lease,now).first();
  if(!locked)throw problem(429,'source_busy',4);
  let cooldown=3200;
  try{
    const papers=await searchArxiv(query);
    const result={papers,asOf:new Date().toISOString(),cached:false};
    const value=JSON.stringify(result);
    await db.prepare('DELETE FROM radar_cache WHERE expires<=?').bind(now).run();
    if(enc.encode(value).length<=180000){
      await db.prepare('INSERT OR REPLACE INTO radar_cache(key,value,expires) VALUES(?,?,?)')
        .bind(key,value,now+600000).run();
    }
    return result;
  }catch(e){
    if(e.status===429)cooldown=Math.max(cooldown,(e.retryAfter||60)*1000);
    throw problem(e.status===429?429:502,'source_unavailable',Math.ceil(cooldown/1000));
  }finally{
    await db.prepare("UPDATE radar_gate SET ready=? WHERE name='arxiv' AND ready=?")
      .bind(Date.now()+cooldown,lease).run();
  }
}

export default {
  async fetch(req,env) {
    const origin=req.headers.get('Origin');
    const allowed=(env.SITE_ORIGIN||ORIGIN)===origin;
    const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',
      'X-Content-Type-Options':'nosniff','Vary':'Origin'};
    const send=(status,data)=>new Response(JSON.stringify(data),{status,headers});
    if(origin&&!allowed)return send(403,{error:'origin'});
    if(allowed)Object.assign(headers,{'Access-Control-Allow-Origin':origin,
      'Access-Control-Allow-Methods':'GET, POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type',
      'Access-Control-Max-Age':'600'});
    if(req.method==='OPTIONS')return new Response(null,{status:204,headers});
    const path=new URL(req.url).pathname;
    if(req.method==='GET' && (path==='/'||path==='/v1/status')){
      return send(200,{name:'Paper Radar',search:Boolean(env.DB),source:'https://arxiv.org',cacheSeconds:600});
    }
    if(req.method!=='POST'||path!=='/v1/search')return send(404,{error:'not_found'});
    try{
      const body=await read(req);
      if(Object.keys(body).length!==1||!Object.hasOwn(body,'query'))throw invalid();
      return send(200,await lookup(body.query,env));
    }catch(e){
      if(e.retryAfter)headers['Retry-After']=String(e.retryAfter);
      return send([400,413,429,502,503,504].includes(e.status)?e.status:503,
                  {error:e.status===400?'invalid_request':['source_busy','source_unavailable','request_too_large'].includes(e.code)?e.code:'service_unavailable'});
    }
  }
};
