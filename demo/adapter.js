// The online library operates on curated notes and text imported into this tab.
(() => {
  function setup() {
    const byId = id => document.getElementById(id);
    byId('sync').hidden = true;
    byId('daily').closest('label').hidden = true;
    byId('onlineTab').closest('nav').hidden = true;
    byId('add').addEventListener('click', () => {
      // Let the app reset its form first, then select local text.
      queueMicrotask(() => byId('pasteTab').click());
    });

    const settings = byId('settingsModal').querySelector('p.muted');
    const [, notes, storage, features] = byId('info').querySelectorAll('p');
    const action = byId('paste').querySelector('button[type=submit], button.primary');
    const text = [
      [settings, 'Recommendations use the sample library and your imported text. Live arXiv updates are available in the local app.', '本页根据内置论文和你导入的文本推荐。联网更新 arXiv 请使用本机版。'],
      [notes, 'A citation links to the reading guide or imported text it came from. Select it to check the passage.', '引文来自内置导读或导入的文本。点击引文可以查看原段落。'],
      [storage, 'Your library, preferences and discussions stay in this tab. Export any conversations you want to keep before reloading.', '资料库、阅读偏好和对话只保存在当前页面。刷新前请导出要保留的对话。'],
      [features, 'Run Paper Radar locally to save a library, search arXiv, schedule updates or connect a model.', '如需长期保存资料、检索 arXiv、自动更新或配置模型，请运行本机版。'],
      [action, 'Add to this session', '加入本次阅读'],
    ];
    function translate() {
      for (const [element, en, zh] of text) {
        element.setAttribute('translate', 'no');
        element.textContent = window.Lang.en ? en : zh;
      }
    }
    translate();
    window.addEventListener('langchange', translate);
  }
  if (document.readyState === 'loading' || !window.Lang) {
    document.addEventListener('DOMContentLoaded', setup, { once: true });
  } else {
    setup();
  }
})();
