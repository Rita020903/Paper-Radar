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
  const params=new URLSearchParams(location.search);
  const startTask=params.get('topic')==='embodied'?1:0;
  let day=params.get('mission')==='digest'?1:0;
  let firstReader=['collector','processor','buyer'].indexOf(params.get('reader'));
  chosen=activeTask=startTask;
  const online=!!$('demo-setup'), language=()=>Lang.en?'en':'zh';
  let watch=null, live=false, plan=false;
  let discover=online && params.get('mission')==='live', webBatch=null, webDraft='robotics';
  const webExamples=['robotics','GUI agents','machine translation','2005.11401'];
  function switchMission(web,digest){
    if(discover)webDraft=topic.value;
    if(web!==discover)topic.value=web?webDraft:activeQuery;
    discover=web;day=digest?1:0;translate();refresh();
  }
  function toolbar(){
    const bar=$('routes');
    const research=button(tr('Research question','研究任务'),()=>switchMission(false,false));
    const replay=button(tr('Two-day digest','两天日报'),()=>switchMission(false,true));
    pressed(research,!day&&!discover);pressed(replay,!!day);
    bar.replaceChildren(research);
    if(online){
      const browse=button(tr('Live arXiv','实时 arXiv'),()=>switchMission(true,false));
      browse.dataset.live="";pressed(browse,discover);bar.append(browse);
    }
    bar.append(replay);
    if(discover){
      $('agentTitle').textContent=tr('Find new papers','发现新论文');
      $('agentNote').textContent=tr('Search the arXiv DOI index via DataCite. New submissions can take time to appear. Matches locate wording. Check the claim in the paper.',
        '通过 DataCite 实时查找 arXiv 论文，最新投稿可能有索引延迟。匹配仅定位原句，结论需对照论文核实。');
      topic.placeholder=tr('English topic, category or arXiv ID','英文主题、分类或 arXiv 编号');
      topic.setAttribute('aria-label',topic.placeholder);
      topic.value=webDraft;
      run.textContent=tr('Search arXiv','检索 arXiv');
      $('briefHeading').textContent=tr('Selected for you','为你选读');
      $('sampleTasks').replaceChildren(...webExamples.map(term=>button(term,()=>{
        topic.value=webDraft=term;submit();
      })));
    }
    $('mission').classList.toggle('digest-mode',!!day);
    $('sampleTasks').hidden=!!day;
    $('sampleGuide').hidden=!day;
    topic.hidden=!!day;
    run.hidden=!!day;
    $('dailyButtons').hidden=!day;
    if(day){
      $('agentTitle').textContent=tr('Your research digest','你的研究日报');
      $('agentNote').textContent=tr('Two simulated arrivals from 11 reading notes. Only your ranking responds to your feedback.',
        '用 11 篇导读模拟两次收件。你的反馈只会改变个人排序。');
      $('sampleGuide').textContent=day===1?tr('Day 1  /  Mark CheckList “Show less”, then open day 2 to see which new paper moves up.',
        '第 1 天　给 CheckList 点「少看这类」，再看明天哪篇新论文排到了前面。'):
        tr('Day 2  /  Eight new arrivals. Compare your top three with the unmodified team list.',
        '第 2 天　收到 8 篇新材料。对比你的前三篇和未受反馈影响的团队列表。');
      const next=button(day===1?tr('Open day 2 →','查看第 2 天 →'):tr('← Back to day 1','← 回到第 1 天'),()=>{
        day=day===1?2:1;translate();refresh();
      },'advance');
      $('dailyButtons').replaceChildren(next);
      $('briefHeading').textContent=day===1?tr('Day 1 · First issue','第一期 · 今日选读'):tr('Day 2 · For you','第二期 · 为你推荐');
    }
    $('network').hidden=online||!!day;
    if(!online){
      $('liveLabel').textContent=tr('Also search arXiv on this run and save matches','本次同时检索 arXiv 并保存匹配结果');
      $('planLabel').textContent=tr('Use configured model if evidence is missing','缺证时由已配置的模型补充规划');
      $('planOpt').hidden=!state.feed?.model;
      $('sharing').textContent=tr('arXiv receives a topic or up to 80 characters of the query. Planning sends your question and tool counts to your configured model.',
        'arXiv 会收到主题或提问的前 80 个字符。启用模型规划后，问题和检索统计会发送给已配置的模型。');
      $('live').checked=live;$('plan').checked=plan;
      $('live').onchange=()=>{live=$('live').checked};
      $('plan').onchange=()=>{plan=$('plan').checked};
      drawWatch();
    }
  }
  function drawWatch(){
    const container=$('watchBox');
    const set=async(goal)=>{
      try{
        watch=(await api('watch',{query:goal,lang:language()})).watch;
        drawWatch();
      }catch(e){tell(e.message)}
    };
    const activate=button(tr('Start daily arXiv watch','开启每日 arXiv 任务'),()=>{
      const goal=topic.value.trim();
      if(!goal){topic.focus();return}
      const ok=button(tr('Confirm daily search','确认每日检索'),()=>set(goal),'watch-button');
      container.replaceChildren(element('span',tr('Daily while the local server runs. arXiv receives a search term from this task. New results stay here. ','本机服务运行时，每日向 arXiv 发送此任务的检索词。新增材料和日报保存在本机。 ')+goal),ok,
        button(tr('Cancel','取消'),drawWatch,'link'));
    },'watch-button');
    container.replaceChildren(activate);
    if(!watch)return;
    const header=element('strong',tr('Daily watch · ','每日追踪 · ')+watch.query+' / arXiv · '+watch.term);
    container.replaceChildren(header,button(tr('Refresh inbox','刷新收件箱'),loadWatch,'link'),
      button(tr('Stop watch','停止追踪'),()=>set(''),'link'));
    if(watch.failed)container.append(element('p',tr('Source unavailable. Retrying after 30 minutes.','来源暂不可用，30 分钟后重试。')));
    if(watch.result){
      container.append(element('p',watch.day+' · '+watch.result.added+tr(' new records.',' 篇新入库。')));
      for(const pick of watch.result.picks){
        const paper=state.feed.papers.find(p=>p.id===pick.id);
        if(paper)container.append(button(paper.title,()=>inspect(paper.id),'watch-title'));
      }
    }else if(!watch.failed)container.append(element('span',tr('First check within one minute.','首次检索将在一分钟内开始。')));
  }
  async function loadWatch(){
    if(online)return;
    try{
      watch=(await api('watch')).watch;
      if(watch?.result)feed(await api('feed'));
      drawWatch();
    }catch(e){tell(e.message)}
  }
  function trace(result,byId){
    const scope=result.steps[0], host=$('runLog');
    const range=[scope.lower||'…',scope.upper===9999?'…':scope.upper].join(' – ');
    const bounded=scope.lower||scope.upper!==9999;
    const rows=[];
    const pretty=id=>({checklist:'CheckList',ego4d:'Ego4D',freitag:'MQM',visualwebarena:'VisualWebArena',
      whisper:'Whisper',osworld:'OSWorld',rt2:'RT-2',rag:'RAG',clip:'CLIP',react:'ReAct','data-statements':'Data Statements'}[id]||byId.get(id)?.title||id);
    for(const s of result.steps){
      const messages={
        scope:tr('Scope','任务约束')+' · '+(bounded?range:tr('Any year','不限年份'))+' · '+(s.fact?tr('Direct evidence required','要求直接证据'):tr('Discover papers','发现论文')),
        library:tr('Search titles and summaries','查标题与摘要')+' · '+s.found+tr(' matches',' 篇匹配')+(s.duplicates?' · '+s.duplicates+tr(' duplicates removed',' 篇重复已剔除'):''),
        inbox:tr('Sample arrivals','模拟收件')+' · '+s.found+tr(' papers',' 篇')+' · '+s.signals+tr(' earlier ratings',' 条历史反馈'),
        expand:tr('Try another query','换词补检')+' · '+s.term+' · '+s.found+tr(' matches',' 篇匹配'),
        passages:tr('Search passages after insufficient evidence','匹配不足，补查正文段落')+' · '+s.found+tr(' matches',' 篇匹配'),
        arxiv:'arXiv · '+s.term+' · '+(s.outcome?tr('Unavailable, kept local results','访问失败，保留本地结果'):s.found+tr(' retrieved, ',' 篇命中，')+s.added+tr(' added',' 篇新增')),
        personal:tr('Personalize within this batch','本批次内排序')+' · '+s.topics+tr(' interests, ',' 个兴趣，')+s.found+tr(' ratings',' 条反馈'),
        planner:tr('Model planner','模型规划')+' · '+s.outcome,
        locate:tr('Located a matching passage in the abstract','摘要内定位到匹配原句')+' · '+s.found+' / '+s.total,
        verify:tr('Check excerpts against their source','逐段核对引文')+' · '+s.found+' / '+s.total
      };
      rows.push(element('li',messages[s.tool]));
    }
    const details=element('details');
    const title=tr('Run details','运行记录')+' · '+rows.length+tr(' steps',' 步');
    const ol=element('ol');ol.append(...rows);
    details.append(element('summary',title),ol);
    const excluded=result.excluded.map(id=>pretty(id)+' ('+(byId.get(id)?.year||tr('undated','无年份'))+')');
    if(excluded.length) details.append(element('p',tr('Outside the date window or missing a year · ','年份不符或未知 · ')+excluded.join(', ')));
    const conclusion=result.status==='empty'?tr('No eligible papers','无符合条件的论文'):result.status==='insufficient'?
      tr('Related papers only. No direct evidence for this question.','只有相关论文，未找到能直接回答问题的证据。'):
      result.fact?tr('Review supporting passages below.','请核对下方证据段落。'):tr('Sources checked · Suggestions are editorial.','引文已核对 · 角色建议为预写内容。');
    host.replaceChildren(element('span',conclusion+(bounded?' · '+range:'')+(excluded.length?' · '+excluded.length+tr(' excluded',' 篇被排除'):'')),details);
    if(result.steps.some(s=>s.outcome==='unavailable'))host.prepend(element('strong',tr('arXiv unavailable. Local results only.','arXiv 暂不可用，仅显示本地结果。')));
    const ranks=$('editions');ranks.replaceChildren();
    if(discover && webBatch){
      const stamp=webBatch.asOf?new Date(webBatch.asOf).toLocaleString(language()==='en'?'en-GB':'zh-CN'):'';
      const info=['arXiv · '+webBatch.via,webBatch.query,stamp,webBatch.cached?tr('Cached','缓存'):''].filter(Boolean).join('  /  ');
      const located=result.steps.find(s=>s.tool==='locate');
      const evidence=located?.total ? '  /  '+tr('Abstract matches','摘要原句命中')+' '+located.found+' / '+located.total : '';
      host.firstChild.textContent=info+(bounded?'  /  '+range:'')+evidence;
      const report=element('a',tr('How we tested this ↗','查看产品实测 ↗'),'link');
      report.href='https://github.com/Rita020903/Paper-Radar/blob/main/docs/product-evaluation.md'+tr('','#中文');
      report.target='_blank';report.rel='noopener noreferrer';details.append(report);
      if(webBatch.ids.length)ranks.append(button(tr('View all results','查看本次全部结果')+' ('+webBatch.ids.length+')',()=>{
        const ids=webBatch.ids.filter(id=>state.feed.papers.some(p=>p.id===id));
        if(!ids.length)return;
        setView(false);resetList();state.tab='all';state.hits=ids;drawList();openPaper(ids[0],true);
      },'link'));
    }
    if(result.day===2){
      const first=['checklist','ego4d','visualwebarena'].map(id=>byId.get(id)).filter(p=>p.vote&&!state.feed.paused);
      const strip=element('div','','positions');
      for(const [ids,name] of [[result.baseline,tr('Team','团队原序')],[result.personal,tr('For you','个人排序')]]){
        const row=element('div');row.append(element('strong',name));
        ids.slice(0,3).forEach((id,i)=>row.append(button((i+1)+'  '+pretty(id),()=>inspect(id),'rank-link')));
        strip.append(row);
      }
      ranks.append(strip);
      for(const p of first){
        const note=element('div','','vote-note');
        note.append(element('span',pretty(p.id)+' · '+(p.vote>0?tr('Interested','感兴趣'):tr('Show less','少看这类'))+' · '+p.topics.map(label).join(' / ')));
        const undo=button(tr('Undo rating','撤销反馈'),()=>vote(p,{vote:0},undo),'link');
        note.append(undo);ranks.append(note);
      }
      ranks.append(element('p',tr('Day 1 ratings affect new papers with shared topics. Your direct rating on a paper counts more.',
        '第 1 天的反馈会影响有共同主题的新论文。你对本篇的直接反馈权重更高。')));
    }
    if(result.day===1 && !state.feed.paused){
      const item=byId.get('checklist');
      if(item.vote)ranks.append(button(tr('Rating recorded · See day 2 →','反馈已记录 · 看看第 2 天 →'),()=>{
        day=2;translate();refresh();$('routes').scrollIntoView({block:'start'});
      },'advance'));
    }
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
    const role=firstReader>=0?firstReader:lens.selectedIndex;
    firstReader=-1;
    $('agentLabel').textContent=tr('Research agent','论文研究助手');
    $('agentTitle').textContent=tr('What should I read?','今天想研究什么？');
    $('agentNote').textContent=$('demo-setup')
      ?tr('Search this tab’s library, or open Live arXiv to discover new papers.','检索本页导读和已导入材料。也可切到「实时 arXiv」查找新论文。')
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
    toolbar();
    compareLabels();
    setView(home());
  }
  function submit(){
    if(discover){
      if(!topic.value.trim()){topic.focus();return}
      webDraft=topic.value.trim();refresh(true);return;
    }
    activeTask=chosen;
    activeQuery=topic.value.trim();
    if(!activeQuery && (!state.feed?.topics.length || state.feed.paused)){
      settings(); return;
    }
    refresh(true);
  }
  async function refresh(explicit=false){
    if(!state.feed || !home()){reloadNeeded=true;return}
    const n=++version;
    reloadNeeded=false;
    last=null;
    resetComparison();
    list.replaceChildren();
    $('runLog').replaceChildren();$('editions').replaceChildren();
    run.disabled=$('digest').disabled=true;
    $('runStats').textContent=tr('Searching the library…','正在检索论文库…');
    try{
      if(discover){
        compare.disabled=true;
        if(explicit){
          $('runStats').textContent=tr('Looking up arXiv abstracts…','正在查找 arXiv 摘要…');
          webBatch=null;
          const result=await api('search',{query:webDraft});
          state.feed=result.feed;drawList();
          if(n!==version)return;
          webBatch={ids:result.matched,query:result.query,added:result.added.length,via:result.via,
            asOf:result.asOf,cached:result.cached,bounds:result.bounds,received:result.received};
        }
        if(!webBatch){
          $('runStats').textContent=tr('Up to 8 abstracts · 3 picks','最多 8 篇摘要 · 精选 3 篇');
          $('runLog').append(element('span',tr('Enter public search terms only. Your interests and ratings shape the order in this tab. No account required.',
            '仅输入公开检索词。根据你的兴趣和反馈在本页排序，无需注册。')));
          list.append(element('p',tr('Try robotics and mark the first paper “Show less”. Then ask the new top pick about its main findings.',
            '试试 robotics，给第一篇点「少看这类」，再追问新排到首位的论文有哪些主要发现。'),'no-hits'));
          return;
        }
        const result=await api('web-rank',{ids:webBatch.ids,query:webBatch.query});
        if(n!==version)return;
        if(webBatch.bounds)[result.steps[0].lower,result.steps[0].upper]=webBatch.bounds;
        result.steps[1].added=webBatch.added;
        result.scanned=webBatch.received;
        last=result;render();return;
      }
      const response=await api('agent',{query:day?'':activeQuery,lang:language(),day,
        live:explicit&&!online&&!day&&live,plan:explicit&&!online&&!day&&plan});
      if(response.added){
        // Merge new library entries without re-running the agent or repeating the remote call.
        state.feed=await api('feed');drawList();
      }
      if(n!==version)return;
      last=response;
      render();
    }catch(e){
      if(n===version){
        $('runStats').textContent=e.message;
        if(discover){
          list.append(button(tr('Retry search','重试检索'),submit,'link'));
          if(/v[1-9]\d*$/.test(webDraft))list.append(button(tr('Try without a version','改查不带版本号的记录'),()=>{
            topic.value=webDraft=webDraft.replace(/v[1-9]\d*$/,'');submit();
          },'link'));
          list.append(button(tr('Read the library','阅读已有材料'),()=>switchMission(false,false),'link'));
        }
      }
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
    const byId=new Map(state.feed.papers.map(p=>[p.id,p]));
    trace(last,byId);
    if(!picks.length){
      if(last.excluded.length)list.append(button(tr('Review excluded titles ↑','查看排除原因 ↑'),()=>{
        const d=$('runLog').querySelector('details');d.open=true;d.scrollIntoView({block:'center'});
      },'link'));
      list.append(element('p',discover?tr('No abstracts found. Try a shorter English phrase or an arXiv ID.','没有找到摘要。可以试试更短的英文关键词或 arXiv 编号。'):tr('No matching papers in this library. Change the topic or add a paper.','当前论文库没有匹配材料。可以换个主题或添加论文。'),'no-hits'));
      return;
    }
    picks.forEach((item,i)=>{
      const p=byId.get(item.id);
      if(!p)return;
      const row=element('article','','pick');
      const content=element('div','','pick-copy');
      const labels=[...new Set([...item.tags.map(label),...item.keywords])].slice(0,discover?3:2);
      const reasons=(discover&&item.interests.length ? item.interests.map(label) : [...new Set([...labels,...item.interests.map(label)])]).join(' · ');
      const reason=item.interests.length?tr('Your interests','你的兴趣'):tr('Match','匹配');
      content.append(element('div',[[p.venue,p.year].filter(Boolean).join('  '),reasons?reason+' · '+reasons:'',!state.feed.paused&&p.vote? (p.vote===1?tr('Upvoted','已喜欢'):tr('Lower priority','已降低优先级')):''].filter(Boolean).join('   /   '),'match'));
      const title=element('h3');
      title.append(button(p.title,()=>inspect(p.id)));
      content.append(title);
      if(discover){
        content.append(element('small',tr('Abstract preview','摘要预览'),'match'),original(element('p',summary(p),'finding')));
        const paragraph=content.lastChild;
        const full=paragraph.textContent;
        if(full.length>340){
          const short=full.slice(0,337)+'…';
          paragraph.textContent=short;
          const expand=button(tr('Read abstract','展开摘要'),()=>{
            const more=paragraph.textContent===short;
            paragraph.textContent=more?full:short;
            expand.textContent=more?tr('Collapse','收起摘要'):tr('Read abstract','展开摘要');
          },'link');
          content.append(expand);
        }
        if(!item.citation)content.append(element('p',tr('Preview only. No matching sentence located for this search.',
          '仅展示摘要。本次检索未定位到匹配原句。'),'finding'));
      }else{
        content.append(element('p',!item.citation?tr('No supporting excerpt in this source. Try a different question or add material.',
          '这份材料未提供直接证据。请换个问题或补充原文。'):last.fact||item.tags.length===0?item.citation.quote:summary(p),'finding'));
      }
      const tools=element('div','','pick-tools');
      tools.append(button(tr('Ask this paper →','追问这篇 →'),()=>inspect(p.id),'discuss'));
      if(item.citation)tools.append(button(discover?tr('Locate matching text','定位匹配原句'):tr('Check evidence','核对证据'),
        ()=>inspect(p.id,item.citation),'check-source'));
      if(discover){
        const link=element('a',tr('Original paper ↗','论文原文 ↗'),'link');
        link.href=p.source;link.rel='noopener noreferrer';link.target='_blank';tools.append(link);
      }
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
      if(discover || item.citation)use.append(element('strong',tr(...roles[lens.selectedIndex])),element('p',rolePrompt(p.id)));
      row.append(element('span','0'+(i+1),'ordinal'),content,use);list.append(row);
    });
  }
  $('digest').onclick=()=>{
    if(!last)return;
    const clean=s=>String(s||'').replace(/[\r\n]+/g,' ').replace(/([\\`*_{}\[\]()<>#!|~])/g,'\\$1');
    const lines=['# Paper Radar','',clean(discover?webBatch.query:day?$('briefHeading').textContent:activeQuery||state.feed.topics.map(label).join(', ')),clean($('runLog').firstChild.textContent),''];
    for(const item of last.picks){
      const p=state.feed.papers.find(p=>p.id===item.id);
      if(discover){
        lines.push('## '+clean(p.title),'',tr('Abstract preview','摘要预览'),'',clean(summary(p)),'',
          item.citation ? tr('Located text','匹配原句')+' · '+clean(item.citation.quote) :
          tr('No matching sentence located.','未定位到匹配原句。'),'',
          clean(tr(...roles[lens.selectedIndex]))+' — '+clean(rolePrompt(p.id)),'',clean(p.source),'');
        continue;
      }
      if(!item.citation){
        lines.push('## '+clean(p.title),'',tr('Related only. No direct evidence.','仅主题相关，未找到直接证据。'),'',clean(p.source),'');continue;
      }
      lines.push('## '+clean(p.title),'',clean(last.fact?item.citation.quote:summary(p)),'',clean(tr(...roles[lens.selectedIndex]))+' — '+clean(rolePrompt(p.id)),'',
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
  topic.oninput=()=>{if(discover)webDraft=topic.value;else chosen=null};
  topic.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('mission').requestSubmit()}};
  lens.onchange=render;
  $('libraryLink').onclick=()=>{setView(!home());if(!home())drawList();window.scrollTo(0,0)};
  window.addEventListener('showreader',()=>setView(false));
  window.addEventListener('librarychange',()=>{
    if(!initialized){
      initialized=true;
      if(!startTask&&state.feed.topics.length&&!state.feed.paused){chosen=activeTask=3;topic.value=activeQuery=''}
      toolbar();loadWatch();
    }
    refresh();
  });
  window.addEventListener('interestschange',()=>{
    if(home()){
      if(discover){refresh();return}
      day=0;translate();
      chosen=activeTask=state.feed.topics.length&&!state.feed.paused?3:0;
      topic.value=activeQuery=tr(...tasks[chosen][1]);refresh();
    }
  });
  window.addEventListener('langchange',()=>{translate();refresh()});
  translate();
  if(state.feed)window.dispatchEvent(new Event('librarychange'));
})();
