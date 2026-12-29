// The query is the only reader input sent outside the tab. All discussion stays local.
(() => {
  const tr=(en,zh)=>window.Lang.en?en:zh;
  const relay='https://paper-radar-rita-search.jocundbaton1024.chatgpt.site/v1/search';
  const domain='https://api.datacite.org/dois';
  const idPattern=/^(?:\d{4}\.\d{4,5}|[A-Za-z][A-Za-z.-]*\/\d{7})(?:v[1-9]\d*)?$/;
  const clean=value=>typeof value==='string'?value.replace(/\s+/g,' ').trim():'';
  const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
  function searchURL(phrase){
    const raw=clean(phrase).replace(/^(?:https?:\/\/)?(?:www\.)?arxiv\.org\/(?:abs|pdf|html)\//i,'')
        .replace(/^arxiv:\s*/i,'').replace(/\.pdf$/i,'');
    if(idPattern.test(raw)){
      if(/v[1-9]\d*$/.test(raw))return null; // A DOI describes the paper, not a specific revision.
      return domain+'/10.48550/arxiv.'+raw.toLowerCase();
    }
    if(!raw||/https?:\/\/|arxiv\.org|[\x00-\x1f]/i.test(raw))throw Error('input');
    const term=raw.replace(/^cat:/i,'').replace(/["\\]/g,' ').trim();
    if(!term)throw Error('input');
    return domain+'?'+new URLSearchParams({prefix:'10.48550',query:'"'+term+'"',sort:'-created',
        'disable-facets':'true','page[size]':'8'});
  }
  function records(obj){
    const rows=Array.isArray(obj.data)?obj.data:[obj.data];
    const unique=new Map();
    for(const row of rows.slice(0,8)){
      const a=row?.attributes;
      const doi=clean(row?.id);
      if(!a||!/^10\.48550\/arxiv\./i.test(doi))continue;
      const pid=doi.slice('10.48550/arxiv.'.length);
      const title=clean(a.titles?.[0]?.title);
      const summary=clean(a.descriptions?.find(d=>d.descriptionType==='Abstract')?.description);
      if(!title||!summary||!idPattern.test(pid))continue;
      const authors=(a.creators||[]).slice(0,45).map(c=>[c.givenName,c.familyName].filter(Boolean).join(' ')||c.name).map(clean).join(', ');
      const categories=(a.subjects||[]).map(s=>s.subject).join(' ');
      unique.set(pid,{arxiv_id:pid,title,summary,authors,year:Number(a.publicationYear)||0,categories});
    }
    if(rows.length && !unique.size)throw Error('source');
    return [...unique.values()];
  }
  async function get(url,options={},timeout=14500){
    const control=new AbortController(),timer=setTimeout(()=>control.abort(),timeout);
    try{
      const r=await fetch(url,{...options,credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:control.signal});
      if(!r.ok)throw Error(r.status===429?'rate':r.status===404?'missing':'source');
      return await r.json();
    }finally{clearTimeout(timer)}
  }
  async function lookup(query){
    const url=searchURL(query);
    if(url){
      // Retry one transient connection failure. Respect 429s and definite misses.
      for(const timeout of [11000,17000]){
        try{
          const response=await get(url,{},timeout);
          return {papers:records(response),via:'DataCite',asOf:new Date().toISOString()};
        }catch(e){
          if(e.message==='missing')return {papers:[],via:'DataCite'};
          if(e.message==='rate')throw e;
          if(e.name!=='AbortError' && !(e instanceof TypeError) && e.name!=='TypeError')break;
        }
      }
    }
    // Secondary source for exact revisions or an unavailable DOI index.
    const response=await get(relay,{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify({query})});
    if(!Array.isArray(response.papers))throw Error('source');
    return {...response,via:'arXiv API'};
  }
  window.demoHook=async(url,options,local)=>{
    if(!['/api/search','/api/sync'].includes(url.pathname)||options.method!=='POST')return local(url,options);
    const post=(name,data)=>local(new URL('/api/'+name,location.origin),{method:'POST',body:JSON.stringify(data)});
    const sync=url.pathname==='/api/sync';
    try{
      const prepared=await post('web-query',{query:JSON.parse(options.body).query,sync});
      if(!prepared.ok)throw Error('input');
      const {query,tag,bounds}=await prepared.json();
      const {papers,via,asOf,cached}=await lookup(query);
      const saved=await post('web-add',{papers,tag,bounds});
      if(!saved.ok)return saved;
      return json({...await saved.json(),query,via,asOf,bounds,received:papers.length,cached:!!cached});
    }catch(e){
      const error=e.message==='rate'?tr('Search is busy. Please try again shortly.','检索限流，请稍后重试。'):
        e.message==='input'?tr('Use an English topic or an arXiv ID.','请输入英文主题或 arXiv 编号。'):
        tr('Live lookup is unavailable. Retry or read the existing library.','暂时无法联网检索。可稍后重试，或先阅读已有材料。');
      return json({error},503);
    }
  };
  function setup(){
    const el=id=>document.getElementById(id);
    el('daily').closest('label').hidden=true;
    const [,notes,storage,features]=el('info').querySelectorAll('p');
    const text=[
      [el('settingsModal').querySelector('p.muted'),'Refresh checks one selected topic via DataCite or the arXiv API. Use public terms only.','更新订阅时通过 DataCite 或 arXiv API 检索一个已选方向。请只使用公开检索词。'],
      [el('online').querySelector('p.muted'),'Search up to 8 abstracts via DataCite. Exact revisions and fallback use the arXiv API. Only send public queries.','通过 DataCite 检索最多 8 篇摘要。指定版本或索引不可用时尝试 arXiv API。请只输入公开检索词。'],
      [notes,'Quotes link to the reading note, arXiv abstract or pasted text. Open the original to check the full paper.','摘录对应导读、arXiv 摘要或粘贴文本。请打开论文原文核实细节。'],
      [storage,'Reloading clears your library, preferences and discussions. Export anything you need first.','刷新会清空当前页面中的资料库、偏好和对话，请提前导出。'],
      [features,'Only search terms are sent for discovery. Follow-ups find excerpts in this tab without a hosted model.','仅检索词用于联网查找。连续追问在当前页面提取原句，不调用云端模型。'],
      [el('paste').querySelector('button.primary'),'Add to this session','加入本次阅读'],
    ];
    function translate(){
      for(const [element,en,zh] of text){element.setAttribute('translate','no');element.textContent=tr(en,zh)}
    }
    translate();window.addEventListener('langchange',translate);
  }
  if(document.readyState==='loading'||!window.Lang)document.addEventListener('DOMContentLoaded',setup,{once:true});
  else setup();
})();
