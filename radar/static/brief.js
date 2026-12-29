'use strict';
/* Paper-specific editorial prompts, kept separate from retrieved evidence. */
(() => {
  const tr = (en,zh) => Lang.en ? en : zh;
  const tasks = [
    [['Model quality','多语种质检'],['How can I test multilingual model quality?','怎样测试多语种模型的质量？']],
    [['Embodied AI','具身智能'],['How should I collect first-person video for robots?','如何为机器人采集第一视角视频？']],
    [['GUI agents','界面智能体'],['Which tasks are hard for GUI agents?','界面智能体在哪些操作上容易失败？']],
    [['My interests','我的兴趣'],['','']]
  ];
  const roles = [['Data collector','数据采集方'],['Data processor','数据处理方'],['Data buyer','数据需求方']];
  const prompts = {
    checklist: [
      ['Collect pairs that differ only by a name or a negation. Which languages lack these cases?', '采集只改人名或否定词的成对样本。哪些语种还缺这种对照？'],
      ['Attach a behavior label to each pair. Which edits should change the verdict?', '给每对样本标上测试现象。哪些改动应当改变判定？'],
      ['Request separate results for negation and name changes. Would the aggregate score hide a release risk?', '要求单列否定和换名两类结果。总分会掩盖哪些上线风险？']],
    freitag: [
      ['Keep the sentences around each translation. Can reviewers see enough context?', '保留译句上下文。评审员能否看到完整语境？'],
      ['Route disputed translations to a specialist. Which errors change the ranking?', '把有分歧的译句交给专业译者。哪些错误会改变排名？'],
      ['Ask who graded the outputs and what context they saw before comparing ranks.', '比较排名前，先核实评审人员的专业背景与可见语境。']],
    ego4d: [
      ['Record the lead-up to an action. Can a viewer locate the moment from a spoken request?', '保留动作发生前的过程。只听口头描述，能否定位关键时刻？'],
      ['Check start and end timestamps twice. How sensitive is retrieval to the overlap threshold?', '交叉核验起止帧。片段命中率对时间重叠阈值有多敏感？'],
      ['Agree on one returned clip or five before pricing retrieval quality.', '验收前约定看首个片段还是前五个，避免混用命中率。']],
    visualwebarena: [
      ['Include tasks that require reading the image as well as the page text.', '补采需要同时查看图片和网页文字的任务。'],
      ['Tag failures that come from locating the right visual element.', '单独标出因找错视觉元素导致的失败。'],
      ['Check which task subset the human reference covers before comparing success rates.', '对比成功率前，确认人工基线覆盖了哪些任务子集。']],
    osworld: [
      ['Capture different valid routes to the same desktop outcome.', '采集多条能达到同一桌面操作结果的路径。'],
      ['Store the final application state alongside the action log.', '把操作后的应用状态和操作轨迹一起保存。'],
      ['Can the acceptance test recognize a correct result reached by another route?', '验收脚本能否识别通过另一条路径完成的正确结果？']],
    'data-statements': [
      ['Document the speakers, setting and channel behind each sample.', '记录每批样本的说话人、采集场景和渠道。'],
      ['Check whether one event dominates the corpus and record that limitation.', '核查语料是否集中于单一事件，并记录这一局限。'],
      ['Compare the documented speakers and settings with the intended audience.', '将样本说明中的人群与场景对照实际使用对象。']],
    whisper: [
      ['Sample spontaneous and read speech separately.', '把自然对话和朗读语音分开采样。'],
      ['Report word error rates separately for each recording setting.', '按录音场景分别计算词错误率。'],
      ['Does the benchmark include the accents and environments of the intended users?', '评测是否覆盖目标用户的口音与使用环境？']],
    clip: [
      ['Collect ambiguous examples for visually similar classes.', '为容易混淆的视觉类别补采边界样本。'],
      ['Keep class names and prompt variants with each test run.', '每次测试同时留存类别名称和提示词版本。'],
      ['Verify that the candidate classes match the intended task.', '核实给定的候选类别是否符合实际任务。']],
    rag: [
      ['Pair each question with a source passage that contains the answer.', '为每个问题采集一段确实包含答案的材料。'],
      ['Separate retrieval misses from errors made after finding the passage.', '分别标记检索遗漏和找到段落后的回答错误。'],
      ['Ask for evidence quality as well as exact answer matches.', '除了答案匹配率，还要核验所引证据是否支持回答。']],
    react: [
      ['Keep intermediate observations as well as successful actions.', '成功动作与中间观察结果都要保留。'],
      ['Tag when the agent changes course after an observation.', '标记智能体根据观察结果改变策略的时刻。'],
      ['Which task requirements must hold after the last action?', '最后一个动作结束后，还有哪些任务条件需要逐项验收？']],
    rt2: [
      ['Vary one object, background or environment at a time.', '每次只改变物体、背景、环境中的一个条件。'],
      ['Split familiar and unseen conditions before calculating success.', '先区分训练中见过与未见过的条件，再算成功率。'],
      ['Request separate results for new objects and new environments.', '要求分别报告新物体和新环境下的任务成功率。']],
    fallback: [
      ['Which collection conditions does the source describe?', '材料交代了哪些采集条件？'],
      ['Which transformation steps could another team reproduce?', '哪些处理步骤有足够信息供他人复现？'],
      ['What would you still need to verify before using this finding?', '在采用这个结论前，还需要补充哪些验证？']]
  };
  const topic=$('topic'), lens=$('lens'), list=$('shortlist'), run=$('scan');
  let chosen=0, activeQuery='', activeTask=0, last=null, version=0, initialized=false, reloadNeeded=false;
  const home=()=>!$('brief').hidden;
  const rolePrompt=id=>tr(...(prompts[id]||prompts.fallback)[lens.selectedIndex]);
  const label=t=>Lang.t(state.feed.labels[t]||t);
  function button(text,fn,cls=''){
    const b=element('button',text,cls); b.type='button'; b.onclick=fn; return b;
  }
  // Each search works on the exact shortlist on screen. Never mix it into a
  // paper's private discussion or send several texts to a model at once.
  const compare=$('compare'), pane=$('evidencePane'), notes=$('answers'), question=$('across');
  const presets=[
    [['Findings','主要发现'],['What are the main findings?','主要发现是什么？']],
    [['Methods','研究方法'],['What method did the authors use?','用的是什么方法？']],
    [['Limitations','研究局限'],['What are the limitations of these findings?','这些结论有哪些局限？']]
  ];
  let comparison=null, request=0;
  function resetComparison(){
    ++request;
    comparison=null;
    compare.disabled=true;
    compare.setAttribute('aria-expanded','false');
    pane.hidden=true;
    notes.replaceChildren();
    question.value='';
  }
  function compareLabels(){
    compare.textContent=tr('Compare evidence','跨篇提问');
    $('acrossLabel').textContent=tr('Ask the same question of each paper','对本轮入选论文提同一个问题');
    question.placeholder=tr('Ask about these papers…','输入想对照的问题…');
    $('compareSubmit').textContent=tr('Ask all →','逐篇核对 →');
    $('checks').replaceChildren(...presets.map(([label,prompt])=>button(tr(...label),()=>{
      question.value=tr(...prompt);
      collect();
    })));
  }
  compare.onclick=()=>{
    pane.hidden=!pane.hidden;
    compare.setAttribute('aria-expanded',String(!pane.hidden));
    if(!pane.hidden && !comparison) {
      question.value=tr(...presets[0][1]);
      collect();
    }
  };
  $('compareForm').onsubmit=e=>{e.preventDefault();collect()};
  async function collect(){
    const q=question.value.trim();
    if(!last?.picks.length || !q)return;
    const token=++request;
    const ids=last.picks.map(p=>p.id);
    notes.replaceChildren(element('p',tr('Checking each source…','正在逐篇核对…')));
    comparison=null;
    try{
      const result=await api('compare',{question:q,ids});
      if(request!==token)return;
      comparison={question:q,papers:result.papers};
      const cards=result.papers.map(({id,citation},i)=>{
        const paper=state.feed.papers.find(p=>p.id===id);
        const col=element('section','','quote-col');
        col.append(element('h3','0'+(i+1)+'  /  '+paper.title));
        if(citation){
          col.append(element('blockquote',citation.quote),
            button(Lang.t(scopeName[paper.scope])+' · '+citation.heading+' ↗',()=>inspect(id,citation),'link'));
        }else{
          col.append(element('p',tr('No direct evidence found in this material.','这份材料中未找到直接证据。'),'absent'));
        }
        return col;
      });
      notes.replaceChildren(...cards);
    }catch(e){
      if(request===token)notes.replaceChildren(element('p',e.message));
    }
  }
  function setView(show){
    $('brief').hidden=!show;
    $('library').hidden=show;
    document.body.classList.toggle('briefing',show);
    $('libraryLink').textContent=show?tr('My library','我的论文库'):tr('← Research brief','← 研究简报');
    if(show) document.body.classList.remove('reading');
    if(show && reloadNeeded) refresh();
  }
  function choose(index){
    chosen=index;
    topic.value=tr(...tasks[index][1]);
    if(index===3 && (!state.feed.topics.length || state.feed.paused)){
      settings();return;
    }
    submit();
  }
  function translate(){
    const role=lens.selectedIndex;
    $('agentLabel').textContent=tr('Research agent','论文研究助手');
    $('agentTitle').textContent=tr('What should I read?','今天想研究什么？');
    $('agentNote').textContent=$('demo-setup')
      ?tr('Searches reading notes and your imports. Live arXiv sync is available locally.','检索内置导读与本次导入的材料。本机版可订阅 arXiv。')
      :tr('Scans your library. Use Interests to schedule daily arXiv updates.','检索个人论文库。在「兴趣设置」中可开启每日 arXiv 更新。');
    topic.placeholder=tr('Describe a research question or leave blank for your interests…','输入研究问题，或留空按兴趣推荐…');
    topic.setAttribute('aria-label',tr('Research question or topic','研究问题或主题'));
    if(chosen!==null) topic.value=tr(...tasks[chosen][1]);
    if(activeTask!==null) activeQuery=tr(...tasks[activeTask][1]);
    $('roleLabel').textContent=tr('Prepare for','阅读视角');
    lens.replaceChildren(...roles.map((r,i)=>new Option(tr(...r),String(i))));
    lens.selectedIndex=Math.max(0,role);
    run.textContent=tr('Run agent →','生成简报 →');
    $('briefHeading').textContent=tr('Reading brief','研究简报');
    $('digest').textContent=tr('Export Markdown ↓','导出 Markdown ↓');
    $('sampleTasks').replaceChildren(...tasks.map(([name],i)=>button(tr(...name),()=>choose(i))));
    compareLabels();
    setView(home());
  }
  function submit(){
    activeTask=chosen;
    activeQuery=topic.value.trim();
    if(!activeQuery && (!state.feed?.topics.length || state.feed.paused)){
      settings(); return;
    }
    refresh();
  }
  async function refresh(){
    if(!state.feed || !home()){reloadNeeded=true;return}
    const n=++version;
    reloadNeeded=false;
    last=null;
    resetComparison();
    list.replaceChildren();
    run.disabled=$('digest').disabled=true;
    $('runStats').textContent=tr('Searching the library…','正在检索论文库…');
    try{
      const response=await api('brief',{query:activeQuery,lang:Lang.en?'en':'zh'});
      if(n!==version)return;
      last=response;
      render();
    }catch(e){
      if(n===version)$('runStats').textContent=e.message;
    }finally{if(n===version)run.disabled=false}
  }
  async function inspect(id,citation){
    if(citation){
      await openPaper(id,false);
      if(state.paper?.id===id)reading(citation);
      return;
    }
    setView(false);
    state.tab='all';resetList();
    await openPaper(id,true);drawList();
    if(state.paper?.id===id)$('question').focus({preventScroll:true});
  }
  async function vote(p,action,b){
    b.disabled=true;
    try{
      feed(await api('feedback',{id:p.id,...action}));
      if(action.vote===-1){
        tell(tr('Ranking updated.','推荐顺序已更新。'));
        const undo=button(tr('Undo','撤销'),()=>{ $('toast').hidden=true;vote(p,{vote:p.vote},undo) });
        $('toast').append('  ',undo);
      }
    }catch(e){tell(e.message)}
    finally{b.disabled=false}
  }
  function render(){
    if(!last)return;
    const {picks,matched,scanned}=last;
    compare.disabled=$('digest').disabled=!picks.length;
    $('runStats').textContent=tr(scanned+' scanned  ·  '+matched+' related  ·  '+picks.length+' selected',
      '检索 '+scanned+' 篇　匹配 '+matched+' 篇　选出 '+picks.length+' 篇');
    list.replaceChildren();
    if(!picks.length){
      list.append(element('p',tr('No matching papers in this library. Change the topic or add a paper.','当前论文库没有匹配材料。可以换个主题或添加论文。'),'no-hits'));
      return;
    }
    const byId=new Map(state.feed.papers.map(p=>[p.id,p]));
    picks.forEach((item,i)=>{
      const p=byId.get(item.id);
      if(!p)return;
      const row=element('article','','pick');
      const content=element('div','','pick-copy');
      const labels=[...new Set([...item.tags.map(label),...item.keywords])].slice(0,2);
      const reasons=[...new Set([...labels,...item.interests.map(label)])].join(' · ');
      const reason=item.interests.length?tr('Your interests','你的兴趣'):tr('Match','匹配');
      content.append(element('div',[[p.venue,p.year].filter(Boolean).join('  '),reasons?reason+' · '+reasons:'',!state.feed.paused&&p.vote? (p.vote===1?tr('Upvoted','已喜欢'):tr('Lower priority','已降低优先级')):''].filter(Boolean).join('   /   '),'match'));
      const title=element('h3');
      title.append(button(p.title,()=>inspect(p.id)));
      content.append(title,element('p',summary(p),'finding'));
      const tools=element('div','','pick-tools');
      tools.append(button(tr('Ask this paper →','追问这篇 →'),()=>inspect(p.id),'discuss'),
        button(tr('Check evidence','核对证据'),()=>inspect(p.id,item.citation),'check-source'));
      const saved=button(p.saved?tr('Saved','已收藏'):tr('Save','收藏'),()=>vote(p,{saved:!p.saved},saved));
      saved.prepend(icon('bookmark'));pressed(saved,p.saved);tools.append(saved);
      if(!state.feed.paused){
        for(const [v,name] of [[1,tr('Interested','感兴趣')],[-1,tr('Show less','少看这类')]]){
          const b=button(name,()=>vote(p,{vote:p.vote===v?0:v},b));
          pressed(b,p.vote===v); b.prepend(icon(v===1?'up':'down'));tools.append(b);
        }
      }
      content.append(tools);
      const use=element('div','','perspective');
      use.append(element('strong',tr(...roles[lens.selectedIndex])),element('p',rolePrompt(p.id)));
      row.append(element('span','0'+(i+1),'ordinal'),content,use);list.append(row);
    });
  }
  $('digest').onclick=()=>{
    if(!last)return;
    const clean=s=>String(s||'').replace(/[\r\n]+/g,' ').replace(/([\\`*_{}\[\]()<>#!|~])/g,'\\$1');
    const lines=['# Paper Radar','',clean(activeQuery||state.feed.topics.map(label).join(', ')),''];
    for(const item of last.picks){
      const p=state.feed.papers.find(p=>p.id===item.id);
      lines.push('## '+clean(p.title),'',clean(summary(p)),'',clean(tr(...roles[lens.selectedIndex]))+' — '+clean(rolePrompt(p.id)),'',
        clean(Lang.t(scopeName[p.scope]))+' · '+clean(item.citation.heading),'','> '+clean(item.citation.quote),'',clean(p.source),'');
    }
    if(comparison){
      lines.push('## '+clean(comparison.question),'');
      for(const {id,citation} of comparison.papers){
        const p=state.feed.papers.find(p=>p.id===id);
        lines.push('### '+clean(p.title),'',citation ? '> '+clean(citation.quote) : tr('No direct evidence found.','未找到直接证据。'),'',clean(p.source),'');
      }
    }
    const a=element('a');a.download='paper-radar-brief.md';
    a.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/markdown;charset=utf-8'}));
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  };
  $('mission').onsubmit=e=>{e.preventDefault();submit()};
  topic.oninput=()=>{chosen=null};
  topic.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('mission').requestSubmit()}};
  lens.onchange=render;
  $('libraryLink').onclick=()=>{setView(!home());if(!home())drawList();window.scrollTo(0,0)};
  window.addEventListener('showreader',()=>setView(false));
  window.addEventListener('librarychange',()=>{
    if(!initialized){
      initialized=true;
      if(state.feed.topics.length&&!state.feed.paused){chosen=activeTask=3;topic.value=activeQuery=''}
    }
    refresh();
  });
  window.addEventListener('interestschange',()=>{
    if(home()){
      chosen=activeTask=state.feed.topics.length&&!state.feed.paused?3:0;
      topic.value=activeQuery=tr(...tasks[chosen][1]);refresh();
    }
  });
  window.addEventListener('langchange',()=>{translate();refresh()});
  translate();
  if(state.feed)window.dispatchEvent(new Event('librarychange'));
})();
