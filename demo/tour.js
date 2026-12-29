/* The guide only moves focus. Each change to the sample workspace is a user action. */
(() => {
  "use strict";
  const copy = {
    en: {
      title: "How would three teams use the same finding?",
      steps: [
        ["Give the agent a task", "Choose Embodied AI or type a question. Run the agent to shortlist relevant papers in the library."],
        ["Change the reader", "Switch from Data collector to Data buyer. Compare the suggested decision for the same paper."],
        ["Verify the brief", "Open Compare evidence and select Limitations. Check the cited notes, then use Ask this paper for follow-ups."]
      ],
      locate: "Find the task"
    },
    zh: {
      title: "同一篇研究，三类读者各自要核实什么？",
      steps: [
        ["布置任务", "选择「具身智能」或输入问题。点「生成简报」，从论文库筛选相关研究。"],
        ["切换视角", "将「数据采集方」切换到「数据需求方」，看看同一篇论文给两个角色的建议。"],
        ["回到材料", "在「跨篇提问」选「研究局限」，逐篇核对摘句。点「追问这篇」继续深挖。"]
      ],
      locate: "定位任务"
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
    const target = document.querySelector(document.body.classList.contains("briefing") ? "#topic" : "#libraryLink");
    if (!target) return;
    target.classList.add("demo-spotlight");
    target.addEventListener("blur", () => target.classList.remove("demo-spotlight"), { once: true });
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "center", inline: "nearest" });
  });
})();
