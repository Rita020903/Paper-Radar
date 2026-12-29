// A single current action, with the whole walkthrough available on demand.
(() => {
  const guide=document.createElement('details');
  guide.id='demo-tour';guide.setAttribute('translate','no');
  const summary=document.createElement('summary');
  const label=document.createElement('span'), hint=document.createElement('span');
  summary.append(label,hint);
  const steps=document.createElement('ol');
  guide.append(summary,steps);
  document.querySelector('main').before(guide);
  const tr=(en,zh)=>window.Lang.en?en:zh;
  function draw(){
    const digest=document.getElementById('mission').classList.contains('digest-mode');
    const web=document.getElementById('routes').querySelector('[data-live][aria-pressed="true"]');
    const items=web?[
      [tr('Search','检索'),tr('Choose a public topic or enter an arXiv ID.','选择公开主题或输入 arXiv 编号。')],
      [tr('Personalize','调整推荐'),tr('Use Show less to move a result down.','点「少看这类」，比较前三篇的变化。')],
      [tr('Follow up','追问'),tr('Ask about findings, then check the original sentence.','追问主要发现，点开摘要核对原句。')]
    ]:digest?[
      [tr('Mark a paper','标记兴趣'),tr('Choose Show less under CheckList.','在 CheckList 下点「少看这类」。')],
      [tr('Open day 2','看第二天'),tr('Compare the team list with your new order.','比较团队列表和个人排序。')],
      [tr('Undo','撤销反馈'),tr('Undo your rating and see what changes.','撤销反馈，观察哪些论文回到原位。')]
    ]:[
      [tr('Give a task','布置任务'),tr('Try Embodied AI or set a publication year.','选择「具身智能」或输入年份限制。')],
      [tr('Check the run','检查任务'),tr('Open Run details to see sources and exclusions.','展开运行记录，核对筛选和引文。')],
      [tr('Read critically','对照证据'),tr('Switch readers and compare study limitations.','切换阅读角色，跨篇核对研究局限。')]
    ];
    label.textContent=tr('Quick tour','操作导览');
    hint.textContent=web?tr('Find a paper, then ask about its abstract','检索论文并追问摘要'):digest?tr('Try the two-day feedback loop','体验两期日报的反馈变化'):tr('Try a topic, then check the evidence','试选一个主题，再核对证据');
    steps.replaceChildren();
    for(const [h,p] of items){
      const row=document.createElement('li');
      const name=document.createElement('strong'), copy=document.createElement('span');
      name.textContent=h;copy.textContent=p;row.append(name,copy);steps.append(row);
    }
  }
  new MutationObserver(draw).observe(document.getElementById('routes'),{childList:true});
  window.addEventListener('langchange',draw);
  draw();
})();
