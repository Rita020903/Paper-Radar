/* The guide only moves focus. Each change to the sample workspace is a user action. */
(() => {
  "use strict";
  const copy = {
    "en": {
      "title": "Can you trace a recommendation back to the evidence?",
      "steps": [
        [
          "Personalize the list",
          "Choose Interests and save a topic. Check For you to see why each paper appeared."
        ],
        [
          "Ask about CheckList",
          "Under All, search for CheckList. Open it and choose Main findings."
        ],
        [
          "Verify the numbers",
          "Ask “What numbers support this?” Open a quote. What do 13.5 and 5.8 measure in the reading notes?"
        ]
      ],
      "locate": "Locate Interests"
    },
    "zh": {
      "title": "从一条个性化推荐出发，能找到结论的依据吗？",
      "steps": [
        [
          "调整推荐",
          "在「兴趣设置」中保存一个主题。切到「为我推荐」，查看每篇入选的理由。"
        ],
        [
          "选一篇提问",
          "在「全部」里搜索并打开 CheckList，点「主要发现」。"
        ],
        [
          "回到证据",
          "追问“具体数字呢？”。点开摘句，核对导读中的 13.5 和 5.8 分别代表什么。"
        ]
      ],
      "locate": "定位兴趣设置"
    }
  };
  const tour = document.createElement("details");
  tour.id = "demo-tour";
  tour.setAttribute("translate", "no");
  tour.open = new URLSearchParams(location.search).get("tour") === "1";

  const summary = document.createElement("summary");
  const label = document.createElement("span");
  const title = document.createElement("span");
  summary.append(label, title);
  const steps = document.createElement("ol");
  for (let i = 0; i < copy.en.steps.length; i++) {
    const item = document.createElement("li");
    item.append(document.createElement("strong"), document.createElement("span"));
    steps.append(item);
  }
  const locate = document.createElement("button");
  locate.type = "button";
  steps.firstElementChild.append(locate);
  tour.append(summary, steps);
  document.querySelector("main").before(tour);

  function translate() {
    const english = window.Lang?.en !== false;
    const content = english ? copy.en : copy.zh;
    label.textContent = english ? "60-second tour" : "60 秒上手";
    title.textContent = content.title;
    Array.from(steps.children).forEach((item, i) => {
      const [heading, instruction] = content.steps[i];
      item.children[0].textContent = heading;
      item.children[1].textContent = instruction;
    });
    locate.textContent = content.locate + " ↓";
  }
  window.addEventListener("langchange", translate);
  translate();

  locate.addEventListener("click", () => {
    const target = document.querySelector("#preferences");
    if (!target) return;
    target.classList.add("demo-spotlight");
    target.addEventListener("blur", () => target.classList.remove("demo-spotlight"), { once: true });
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "center", inline: "nearest" });
  });
})();
