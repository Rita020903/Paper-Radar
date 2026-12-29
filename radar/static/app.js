'use strict';

// All paper, user and model content is inserted as text, never as markup.
const $ = id => document.getElementById(id);
const element = (tag, text = '', cls = '') => {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
};
// Preserve exact source material in both the reader and the discussion.
const original = node => {
  node.setAttribute('translate','no');
  return node;
};
const summary = p => Lang.en && p.summary_en ? p.summary_en : p.summary;
const pressed = (node, on) => node.setAttribute('aria-pressed', String(on));
const paths = {
  plus:'M12 4v16M4 12h16', close:'M5 5l14 14M19 5L5 19',
  bookmark:'M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4z',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6',
  arrow:'M5 19 19 5M6 5h13v13', send:'M12 21V4M5 11l7-7 7 7',
  more:'M5 12h.2M12 12h.2M19 12h.2',
  sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  refresh:'M20 9a8 8 0 0 0-14-3L3 9m0-5v5h5m-4 6a8 8 0 0 0 14 3l3-3m0 5v-5h-5',
  chat:'M21 11a8.5 8.5 0 0 1-12 8l-6 2 2-6a8.5 8.5 0 1 1 16-4ZM8 10h8m-8 4h5',
  up:'M7 10l4-5 1-3c3 0 3 2 2 7h5a2 2 0 0 1 2 3l-2 7c-.3 1-1 2-2 2H7zM3 10h4v11H3z',
  down:'M7 14l4 5 1 3c3 0 3-2 2-7h5a2 2 0 0 0 2-3l-2-7c-.3-1-1-2-2-2H7zM3 14h4V3H3z'
};
function icon(name, root = element('i')) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const line = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const props = {d:paths[name], fill:'none', stroke:'currentColor', 'stroke-width':name === 'more' ? 3.5 : 1.8,
                 'stroke-linecap':'round', 'stroke-linejoin':'round'};
  for (const [key,val] of Object.entries(props)) line.setAttribute(key, val);
  svg.append(line);
  root.append(svg);
  return root;
}
document.querySelectorAll('[data-icon]').forEach(n => icon(n.dataset.icon,n));
for (const close of document.querySelectorAll('.close')) close.onclick = () => close.closest('dialog').close();

const scopeName = {notes:'中文导读', abstract:'论文摘要', full:'HTML 正文', text:'导入文本'};
const scopeExplain = {
  notes:'引用指向本站中文笔记，研究细节请核对论文原文。',
  abstract:'材料仅含英文摘要。问题越具体，越可能需要补充正文。',
  full:'仅含可提取的 HTML 段落。图表、公式和附录可能不完整。',
  text:'依据本机导入的文本。引用按导入时的段落编号定位。'
};
const state = {feed:null, tab:'all', id:null, paper:null, history:[], generation:0, hits:null};
const pending = new Map();
const drafts = new Map();
let refreshing=false;
let checkedDay='';
let updateError='';
let timer;
function tell(message){
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => $('toast').hidden = true, 4400);
}
async function api(route, data) {
  const init = {headers:{'X-Paper-Radar':'1'}};
  if (data !== undefined) {
    init.method='POST'; init.headers['Content-Type']='application/json';
    init.body=JSON.stringify(data);
  }
  let res;
  try { res = await fetch('/api/'+route,init); }
  catch { throw Error('无法连接本地服务。请确认 Paper Radar 正在运行。'); }
  const result = await res.json();
  if (!res.ok) throw Error(result.error || '操作失败，请重试。');
  return result;
}
function visiblePapers(){
  const {papers,recommended} = state.feed;
  const q = $('query').value.trim().toLowerCase();
  let items = papers;
  if (state.tab === 'forYou') {
    const byId = new Map(papers.map(p=>[p.id,p]));
    items = Object.keys(recommended).map(id=>byId.get(id)).filter(Boolean);
  } else if (state.tab === 'saved') items = papers.filter(p=>p.saved);
  else if (state.tab === 'recent') items = papers.filter(p=>p.count).sort((a,b)=>b.last-a.last);
  if (state.hits) items=items.filter(p=>state.hits.includes(p.id));
  if (q) items=items.filter(p=>[p.title,p.summary,p.summary_en,p.authors,p.venue,
        ...p.topics.flatMap(t=>[state.feed.labels[t],Lang.t(state.feed.labels[t])])]
        .join(' ').toLowerCase().includes(q));
  return items;
}
const meta = () => state.feed.papers.find(p=>p.id===state.id);
function drawList() {
  const f = state.feed;
  $('total').textContent=f.papers.length;
  $('sync').title=f.next_topic?'检索新论文 · '+f.labels[f.next_topic]:'选择订阅主题';
  for (const b of $('tabs').children) pressed(b,b.dataset.tab===state.tab);
  const items=visiblePapers();
  $('list').replaceChildren();
  $('tip').replaceChildren();
  if (state.hits) {
    const done=element('button','查看全部','link');
    done.onclick=()=>changeTab('all');
    $('tip').append('本次检索 · '+state.hits.length+' 篇　',done);
  } else if (state.tab==='forYou' && f.next_topic) {
    if(updateError&&f.due&&!refreshing){
      const retry=element('button','继续更新','link');
      retry.onclick=updateDaily;
      $('tip').append('「'+f.labels[f.due]+'」未更新。'+updateError+' ',retry);
    }else{
      $('tip').textContent='已关注 '+f.topics.length+' 个方向 · '+(refreshing&&f.due?
        '正在更新「'+f.labels[f.due]+'」':f.daily&&!f.due?'今日已更新':'下次更新「'+f.labels[f.next_topic]+'」');
    }
  }
  $('tip').hidden=!$('tip').textContent;
  if (!items.length) {
    let desc='没有匹配的论文。';
    if (!$('query').value) desc={saved:'点击论文右上角的书签，把它放到这里。',recent:'开始追问后，可以在这里找到最近的讨论。',
      forYou:f.paused?'个性化推荐已暂停。':!f.topics.length?'选择感兴趣的主题，开始个性化阅读。':'还没有匹配的文章。试试更新订阅。', all:desc}[state.tab];
    const box=element('div',desc,'empty');
    if(state.tab==='forYou'){
      const b=element('button','管理兴趣','soft');b.onclick=settings;box.append(b);
    }
    $('list').append(box);
  }
  for (const p of items) {
    const b=element('button','','item');
    b.dataset.id=p.id;
    b.setAttribute('aria-current',String(p.id===state.id));
    const top=element('div','','flex');
    top.append(element('small',[p.venue,p.year,scopeName[p.scope]].filter(Boolean).join('  ·  ')));
    if (p.saved) top.append(icon('bookmark'));
    b.append(top,original(element('b',p.title)),state.tab==='forYou'
      ?element('span',f.recommended[p.id],'desc'):original(element('span',summary(p),'desc')));
    b.onclick=()=>openPaper(p.id,true);
    $('list').append(b);
  }
}
function resetList(){
  state.hits=null;$('query').value='';$('list').scrollTop=0;
}
function changeTab(tab){
  state.tab=tab;resetList();drawList();
  const item=visiblePapers()[0];
  if(item) openPaper(item.id,false);
}
function feed(f){
  state.feed=f;
  window.dispatchEvent(new Event("librarychange"));
  $('mode').textContent=f.model?'模型问答':'本机检索';
  $('modeInfo').textContent=f.model?
    '模型问答已配置。每次提问会向你配置的模型服务发送当前标题、问题、最多 12 段检索内容与最近 3 轮本篇问答。返回的摘句需要在材料中找到，校验不能保证全部推理正确。异常时改用本机检索。':
    '默认模式不调用模型。程序根据问题和当前论文的讨论记录，查找最相关的句子，保留材料原有语言。按 README 配置模型，可以生成基于材料的回答。';
  $('modelWarn').textContent=f.model?'提问时，相关内容会发往你配置的模型端点。':'';
  drawList();
  if (meta() && state.paper) refreshMarks();
}
function refreshMarks(){
  const p=meta();
  if(!p) return;
  $('tags').replaceChildren(...p.topics.map(t=>element('span',state.feed.labels[t],'tag')));
  pressed($('like'),p.vote===1);pressed($('less'),p.vote===-1);pressed($('save'),p.saved);
  $('save').title=p.saved?'取消收藏':'收藏论文';$('save').setAttribute('aria-label',$('save').title);
  $('why').textContent=state.feed.recommended[p.id]||'';
  $('why').hidden=state.tab!=='forYou'||!$('why').textContent;
}
async function mark(values){
  const id=state.id;
  try{
    feed(await api('feedback',{id,...values}));
    if('vote' in values) tell(values.vote?'反馈已保存，仅影响你的推荐顺序。':'已撤销对这篇论文的反馈。');
    else tell(values.saved?'已加入收藏。':'已移出收藏。');
  }catch(e){tell(e.message)}
}
$('like').onclick=()=>mark({vote:meta().vote===1?0:1});
$('less').onclick=()=>mark({vote:meta().vote===-1?0:-1});
$('save').onclick=()=>mark({saved:!meta().saved});
$('tabs').onclick=e=>{if(e.target.dataset.tab)changeTab(e.target.dataset.tab)};
$('query').oninput=()=>{drawList();$('list').scrollTop=0};
$('query').onkeydown=e=>{if(e.key==='Enter' && !e.isComposing && visiblePapers().length)openPaper(visiblePapers()[0].id,true)};
$('back').onclick=()=>document.body.classList.remove('reading');
$('mode').onclick=()=>$('info').showModal();

async function openPaper(id, mobile){
  if (mobile) {
    window.dispatchEvent(new Event("showreader"));
    document.body.classList.add('reading');
  }
  if (id===state.id && state.paper) {refreshMarks();return}
  if(state.id)drafts.set(state.id,$('question').value);
  const n=++state.generation;
  state.id=id;state.paper=null;state.history=[];
  $('article').hidden=true;$('empty').hidden=false;$('empty').textContent='正在读取…';
  $('question').value=drafts.get(id)||'';
  drawList();
  try {
    const result=await api('detail?id='+encodeURIComponent(id));
    if(n!==state.generation)return;
    state.paper=result.paper;state.history=result.history;
    const p=result.paper;
    $('venue').textContent=[p.venue,p.year].filter(Boolean).join('  ·  ')||'个人资料库';
    $('scope').textContent=scopeName[p.scope];
    $('source').hidden=!p.source;$('source').href=p.source||'';
    original($('title')).textContent=p.title;
    const long=p.authors.length>105;
    $('authorsMore').hidden=!p.authors;
    $('authorsMore').classList.toggle('expand',long);
    $('authorsMore').open=false;
    $('authors').textContent=long?p.authors.slice(0,98)+'…  展开作者':p.authors;
    $('authorList').textContent=long?p.authors:'';
    $('introTitle').textContent=p.scope==='notes'?'一句话读懂':p.scope==='text'?'内容预览':'Abstract';
    original($('takeaway')).textContent=summary(p);
    $('material').textContent='查看'+scopeName[p.scope]+' · '+p.sections.length+' 段 ↗';
    $('full').hidden=!!$('demo-setup') || p.scope!=='abstract';
    $('article').hidden=false;$('empty').hidden=true;
    $('scopeHint').textContent=(state.feed.model?'提问将发送节选至模型服务 · ':'本机摘录 · ')+scopeExplain[p.scope];
    localStorage.setItem('lastPaper',p.id);
    refreshMarks();drawThread();
  }catch(e){if(n===state.generation)$('empty').textContent=e.message}
}
function reading(citation){
  const p=state.paper;
  $('materialName').textContent=scopeName[p.scope];
  $('materialNote').replaceChildren(original(element('span',p.title)),' · '+scopeExplain[p.scope]);
  const sections=$('sections');sections.replaceChildren();
  let target;
  // A saved citation opens the exact note edition it originally quoted.
  const english = p.sections_en && (citation
    ? p.sections_en.some(s=>s.id===citation.id && s.heading===citation.heading && s.text.includes(citation.quote))
    : Lang.en);
  for (const s of english ? p.sections_en : p.sections){
    const block=original(element('p'));
    const pos=citation && s.id===citation.id ? s.text.indexOf(citation.quote):-1;
    if(pos>=0){
      target=element('mark',citation.quote);
      block.append(s.text.slice(0,pos),target,s.text.slice(pos+citation.quote.length));
    }else block.textContent=s.text;
    const heading=element('h3',s.heading);
    sections.append(p.scope==='notes'?original(heading):heading,block);
  }
  $('textModal').showModal();$('textModal').scrollTop=0;
  if(target)target.scrollIntoView({block:'center'});
}
$('material').onclick=()=>reading(null);
function drawThread(){
  const thread=$('thread'), p=state.paper;
  const busy=pending.has(p.id);
  thread.replaceChildren();
  $('count').textContent=state.history.length?'最近 '+state.history.length+' 轮':'仅讨论当前材料';
  if(!state.history.length && !busy)thread.append(element('p','可以先问方法和发现，再追问证据或局限。点击回答中的段落，就能回到材料核对。','thread-note'));
  for(const t of state.history){
    const entry=element('div','','turn');
    entry.append(original(element('p',t.question,'question')),element('div',{model:'模型回答 · 已核对摘句',local:'本机检索 · '+scopeName[p.scope],insufficient:'证据不足'}[t.mode],'kind'));
    if(t.mode!=='local'){
      const answer=element('p',t.answer,'answer');
      entry.append(t.mode==='model'?original(answer):answer);
    }
    for(const c of t.citations){
      const b=element('button','','ref');
      const heading=element('b',c.heading+' ↗');
      b.append(p.scope==='notes'?original(heading):heading,original(element('span',c.quote)));
      b.onclick=()=>reading(c);entry.append(b);
    }
    if(t.notice)entry.append(element('p',t.notice,'muted'));
    thread.append(entry);
  }
  $('pending').hidden=!busy;
  original($('pending').querySelector('p')).textContent=pending.get(p.id)||'';
  $('send').disabled=busy;
  const suggested=state.history.length?
    [['研究方法','用的是什么方法？'],['还有哪些证据？','还有哪些证据？'],['结论边界','这些结论有哪些局限？']]:
    [['研究问题','这篇论文解决什么问题？'],['研究方法','用的是什么方法？'],['主要发现','主要发现是什么？'],['有哪些局限？','这些结论有哪些局限？']];
  $('prompts').replaceChildren(...suggested.map(([label,q])=>{
    const b=element('button',label);b.disabled=busy;
    b.onclick=()=>ask(Lang.t(q),false);return b;
  }));
  requestAnimationFrame(()=>{if(p===state.paper)$('scroll').scrollTop=state.history.length||busy?$('scroll').scrollHeight:0});
}
async function ask(question,typed){
  question=question.trim();
  if(!question||!state.paper||pending.has(state.id))return;
  const id=state.id;
  if(typed){$('question').value='';drafts.delete(id)}
  pending.set(id,question);drawThread();
  try{
    const nonce=crypto.randomUUID();
    await api('chat',{id,question,nonce});
    const [latest, f]=await Promise.all([api('detail?id='+encodeURIComponent(id)),api('feed')]);
    if(state.id===id)state.history=latest.history;
    feed(f);
  }catch(e){
    if(typed && state.id===id && !$('question').value)$('question').value=question;
    else if(typed && !drafts.get(id))drafts.set(id,question);
    tell(e.message);
  }finally{
    pending.delete(id);
    if(state.id===id&&state.paper)drawThread();
  }
}
$('ask').onsubmit=e=>{e.preventDefault();ask($('question').value,true)};
$('question').onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();$('ask').requestSubmit()}
};

function choices(id,selected){
  $(id).replaceChildren(...Object.entries(state.feed.labels).filter(([key])=>!key.startsWith('term:')).map(([key,label])=>{
    const b=element('button',label);b.type='button';b.dataset.key=key;
    pressed(b,selected.includes(key));b.onclick=()=>pressed(b,b.getAttribute('aria-pressed')!=='true');
    return b;
  }));
}
const selected=id=>[...$(id).querySelectorAll('[aria-pressed=true]')].map(b=>b.dataset.key);
function settings(){
  choices('topicChoices',state.feed.topics);$('pause').checked=state.feed.paused;
  $('daily').checked=state.feed.daily;
  $('terms').value=state.feed.topics.filter(t=>t.startsWith('term:')).map(t=>state.feed.labels[t]).join(', ');
  $('settingsError').textContent='';
  $('settingsModal').showModal();
}
$('preferences').onclick=settings;
$('clearTopics').onclick=()=>{choices('topicChoices',[]);$('terms').value='';$('daily').checked=false};
$('apply').onclick=async()=>{
  try {
    const paused=$('pause').checked;
    const keywords=$('terms').value.split(/[,，]/).map(s=>s.trim()).filter(Boolean);
    const f=await api('settings',{topics:selected('topicChoices'),paused,keywords,daily:$('daily').checked});
    updateError='';
    $('settingsModal').close();feed(f);
    window.dispatchEvent(new Event("interestschange"));
    changeTab(!paused&&f.topics.length?'forYou':'all');
    document.body.classList.remove('reading');
    tell(paused?'已暂停推荐，兴趣已保留。':f.topics.length?'已按兴趣更新推荐。':'已清空兴趣。');
    updateDaily();
  }catch(e){$('settingsError').textContent=e.message}
};

// The browser drives opt-in updates. The server checks consent and records
// completed searches per reader and day, even when several tabs are open.
async function updateDaily(){
  if(refreshing||document.hidden||!state.feed?.daily||state.feed.paused)return;
  checkedDay=new Date().toDateString();
  updateError='';
  refreshing=true;
  let added=0;
  try{
    for(let i=0;i<11 && !document.hidden;i++){
      if(!state.feed.daily || state.feed.paused)break;
      drawList();
      const r=await api('daily',{});
      added+=r.added.length;
      feed(r.feed);
      if(!r.feed.due)break;
    }
    if(document.hidden&&state.feed.due)checkedDay='';
    if(added)tell('本次订阅新增 '+added+' 篇。');
  }catch(e){updateError=e.message;tell('本次自动更新中断，新增 '+added+' 篇。'+e.message)}
  finally{refreshing=false;drawList()}
}
function checkDay(){
  if(checkedDay!==new Date().toDateString())updateDaily();
}
document.addEventListener('visibilitychange',checkDay);
setInterval(checkDay,60000);

function importTab(online){
  pressed($('onlineTab'),online);pressed($('pasteTab'),!online);
  $('online').hidden=!online;$('paste').hidden=online;$('importError').textContent='';
}
$('add').onclick=()=>{choices('importTopics',[]);importTab(true);$('importModal').showModal()};
$('onlineTab').onclick=()=>importTab(true);
$('pasteTab').onclick=()=>importTab(false);
$('example').onclick=()=>{$('keywords').value='2005.11401'};
$('file').onchange=async()=>{
  const f=$('file').files[0];if(!f)return;
  if(f.size>820000){$('importError').textContent='请选择更小的纯文本文件。';return}
  const text=await f.text();
  if(text.length>200000||text.includes('\u0000')){$('importError').textContent='只支持 20 万字符内的纯文本文件。';return}
  $('localText').value=text;
  if(!$('localTitle').value)$('localTitle').value=f.name.replace(/\.(txt|md)$/i,'');
  $('importError').textContent='';
};
async function withBusy(btn,fn){
  if(btn.disabled)return;
  const original=[...btn.childNodes];btn.disabled=true;btn.textContent='处理中…';
  try{await fn()}catch(e){
    if($('importModal').open)$('importError').textContent=e.message;else tell(e.message);
  }finally{btn.disabled=false;btn.replaceChildren(...original)}
}
$('online').onsubmit=e=>{
  e.preventDefault();$('importError').textContent='';
  withBusy(e.submitter||$('online').querySelector('.primary'),async()=>{
    const r=await api('search',{query:$('keywords').value});
    if(!r.matched.length)throw Error('未检索到论文，请换一个关键词。');
    $('importModal').close();resetList();state.hits=r.matched;state.tab='all';feed(r.feed);
    openPaper(r.matched[0],true);tell('找到 '+r.matched.length+' 篇，新增 '+r.added.length+' 篇。');
  });
};
$('paste').onsubmit=e=>{
  e.preventDefault();$('importError').textContent='';
  withBusy(e.submitter||$('paste').querySelector('.primary'),async()=>{
    const r=await api('import',{title:$('localTitle').value,text:$('localText').value,
      year:Number($('localYear').value),topics:selected('importTopics'),source:$('localSource').value});
    $('importModal').close();$('paste').reset();state.tab='all';resetList();feed(r.feed);
    openPaper(r.id,true);tell(r.added.length?'已导入本机。':'材料已存在，保留原主题和对话。');
  });
};
$('sync').onclick=()=>{
  const tag=state.feed.next_topic;
  if(!tag){settings();return}
  withBusy($('sync'),async()=>{
    const r=await api('sync',{});
    updateError='';
    feed(r.feed);changeTab('forYou');
    tell(state.feed.labels[tag]+' · 找到 '+r.matched.length+' 篇，新增 '+r.added.length+' 篇。');
  });
};
$('full').onclick=()=>{
  const id=state.id;
  withBusy($('full'),async()=>{
    const r=await api('full',{id});
    feed(r.feed);
    if(state.id===id){state.tab='all';resetList();openPaper(r.id,true)}
    tell('HTML 正文已单独保存，摘要对话仍保留。');
  });
};
$('actions').onclick=()=>{
  original($('manageTitle')).textContent=state.paper.title;
  $('remove').hidden=state.paper.scope==='notes';
  $('manageHint').textContent='只影响当前浏览器的这份材料。导出包含最近 60 轮问题、回答和引用。';
  $('clear').disabled=$('remove').disabled=pending.has(state.id);
  $('export').disabled=$('clear').disabled||!state.history.length;
  $('manage').showModal();
};
$('export').onclick=()=>{
  const p=state.paper;
  // Quote all user-supplied and external strings as plain Markdown text.
  const safe=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])).replace(/([\\`*_{}\[\]()#!|~])/g,'\\$1');
  const lines=['# '+safe(p.title),'',Lang.t(scopeName[p.scope]),p.source,''];
  for(const t of state.history){
    lines.push('## '+safe(t.question),'',safe(t.answer),'');
    for(const c of t.citations)lines.push('> '+safe(c.heading)+' · '+safe(c.quote),'');
  }
  const a=element('a');
  a.download='paper-radar-'+p.id+'.md';
  a.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/markdown;charset=utf-8'}));
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  $('manage').close();
};
async function clearPaper(remove){
  const pid=state.id;
  if(!confirm(Lang.t(remove?'删除这份材料、收藏、反馈及全部对话？无法撤销。':'清空此论文的全部对话？无法撤销。')))return;
  $('manage').close();
  try{
    const f=await api(remove?'delete':'clear',{id:pid});
    if(state.id===pid){
      state.id=null;state.paper=null;drafts.delete(pid);
      if(remove){state.tab='all';resetList()}
      feed(f);openPaper(remove?f.papers[0].id:pid,false);
    }else feed(f);
  }catch(e){tell(e.message)}
}
$('remove').onclick=()=>clearPaper(true);
$('clear').onclick=()=>clearPaper(false);
window.addEventListener('langchange',()=>{
  if(state.feed)drawList();
  if(state.paper)$('takeaway').textContent=summary(state.paper);
});
async function start(){
  try {
    feed(await api('feed'));
    const last=localStorage.getItem('lastPaper');
    if(state.feed.topics.length&&!state.feed.paused&&Object.keys(state.feed.recommended).length)state.tab='forYou';
    const papers=visiblePapers();
    await openPaper(papers.find(p=>p.id===last)?.id||papers[0].id,false);
    updateDaily();
  }catch(e){$('empty').textContent=e.message;tell(e.message)}
}
start();
