# 推荐和追问如何工作

[返回首页](../README.zh-CN.md)

## 一次研究任务如何决定下一步

[控制器](../radar/agent.py)先解析[年份](../radar/constraints.py)，再按授权选择本机或本机加 arXiv。日期限制对补查同样生效。带日期条件时，未知年份单独排除。特定论文的事实问题只检查该论文及标题明确提及它的导入材料。首轮缺证后可以尝试一次换词和一次段落搜索。段落搜索最多扫描 60 篇，最终按材料、章节标识、标题和连续原文核对引文。

开启模型规划后，控制器最多询问模型两次。模型收到的是研究问题、已执行步骤和可用操作。规划只允许返回 `expand`、`passages` 或 `stop`，其中换词限 80 字符，不能调用任意 URL。反馈、筛选、引文核对和联网授权仍由程序管理。任务记录显示实际工具及其结果。执行中遇到来源不可用时会标明失败并保留本机结果。

**两天日报**用 3 篇和 8 篇不重叠的导读模拟两次收件。团队榜保持固定顺序。个人得分为首日每次投票乘以共同标签数，累加后再加上当天这篇论文的投票乘以 5。同分保持团队顺序。暂停时忽略反馈。这个对照实验单独计算，便于只改变一个用户的反馈。

**每日追踪**由[本地后台任务](../radar/watch.py)每分钟检查。用户确认后才会检索 arXiv。每个读者保留一个任务，按本机日期排重，失败后 30 分钟再试。系统仅从本次新入库的材料生成本期名单，保存最近一次成功的记录、论文标识和工具统计。关闭网页不会停止本机进程，停止进程后任务暂停。兴趣设置中的更新仍由网页单独触发。

[21 个固定评测样例](../evaluate_agent.py)和[自动化测试](../tests/test_agent.py)覆盖两种语言、未标年份的导入材料、来源故障、无证据问题、投票隔离、撤销和可选模型的工具约束。手工检查时还需判断引文和建议在语义上是否适用于当前任务。

## 同一个库，两种顺序

「全部」显示最近导入的材料和内置选读。「为我推荐」先按照读者明确选择的主题或英文短语筛选。未选兴趣、暂停订阅或没有匹配项时会给出空列表。收藏和提问次数不参与排序。

每篇材料只记最后一次反馈。感兴趣记 +1，少看这类记 −1，撤销记 0。对每个主题，偏好为该主题下的反馈总和除以有效反馈数加 2。分母平滑可以限制首次反馈的影响。得分规则在 [ranking.py](../radar/ranking.py) 中实现。

```text
偏好(t) = 同主题反馈之和 / (同主题非零反馈数 + 2)
得分 = 1 + 0.35 × (匹配主题数 − 1) + 匹配主题偏好的均值 + 1.2 × 本篇反馈
```

例如仅关注视觉和语音，三篇材料各自只属于一个方向。给某篇视觉论文好评后，本文得分约 2.53，另一篇视觉论文约 1.33，语音论文为 1。撤销后全部回到 1。同分保持原有顺序。如果前三篇的首个匹配方向相同，会尝试将分差不超过 0.45 的另一方向提前至第三位。这是一套可复现的启发式规则，权重未经线上实验估计。

## 发现新论文

- [sources.py](../radar/sources.py) 把编号、英文短语或分类映射为 arXiv API 请求。订阅使用 [TOPICS](../radar/ranking.py) 中的预设检索词或用户定义的英文短语。每个结果根据分类、标题、摘要得到标签，同时记录命中的订阅方向。标题和简介也会匹配自定义短语。
- [store.py](../radar/store.py) 以读者和材料 ID 保存快照。同一 arXiv 编号的不同版本、摘要与正文、内置导读分别记录。更新命中同一快照时补充主题，保留问答和反馈。
- 兴趣设置的前端仅在启用每日更新且页面可见时触发自动请求，服务端按读者、方向和本机日期核对进度。手动更新也记入当日进度。失败的请求不记为完成。默认不会启动外部任务或发送推送。
- arXiv 请求串行执行，元数据请求间隔至少 3 秒，HTML 请求间隔至少 15 秒。正文按文章标题层级和段落提取。请先核对[使用条款](https://info.arxiv.org/help/api/tou.html)再改动抓取逻辑。

## 每篇材料保留自己的上下文

[qa.py](../radar/qa.py) 先提取中英文意图和关键词，再给候选段落打分。“具体数字呢？”这样的追问可继承近期问题的线索，数量问题要求候选句含数字。默认返回至多两段能在材料中定位的摘句，材料不足时明确提示。内置导读会按提问语言检索中文或英文笔记。对英文摘要提问时，使用原文中的术语通常更有效。

## Model response

The optional model receives a system instruction and a user message containing JSON. The user message contains the document title, question, up to three recent turns and at most 12 passages of up to 480 characters each. Return plain JSON text inside `choices[0].message.content`. For a fictional source passage with ID `s2`, a valid response could be

```json
{
  "answer": "The study used a paired comparison.",
  "citations": [{"id": "s2", "quote": "We used a paired comparison."}]
}
```

Supply one to three citations. The service checks each passage ID, its verbatim quote and recognized numeric quantities. Responses with unverified evidence, empty answers or malformed JSON fall back to local retrieval. Matching quotes can still be irrelevant or misinterpreted. Always check the original document for consequential claims.

## 运行与测试范围

服务端使用 Python 标准库和 SQLite，前端使用原生 HTML、CSS、JavaScript。浏览器切换材料时隔离草稿和回答，服务端按读者、材料和请求标识处理重复提交。测试覆盖独立读者、暂停恢复、跨日刷新、检索解析、连续问答、引文与数值校验。测试套件不依赖实时 arXiv 或在线模型，无法保证外部服务始终可用。
