# Would a reader get the right evidence?

[中文](#中文) · [Try the reader](https://rita020903.github.io/Paper-Radar/?lang=en&mission=live) · [Before](product-before.json) · [After](product-after.json) · [Offline replay](../evaluate_product.py)

I asked for the success rate on real robots. The reader found **92% in simulation**. The number was copied correctly, but it answered a different question. I separated locating text from interpreting it, and added checks for the group or setting named in a question.

These are development checks on the public reader’s Python code, run offline with the same fixed inputs on the [previous revision](https://github.com/Rita020903/Paper-Radar/tree/85ca3626a381b6476e9cfce768909e46a6db6a6d) and the revision accompanying this report. The fixtures informed the changes. They cannot estimate accuracy on unseen papers, ranking satisfaction or live API availability. The [separate Qwen run](model-evaluation.md) remains **5/8**. This replay does not invoke a model.

## Where a source link helps

| Check | Before | After | Passing condition |
| --- | ---: | ---: | --- |
| Abstract link | 1/5 | 5/5 | Locate three relevant excerpts, including two beyond character 480, and avoid linking two nonmatches. |
| Answerable lookup | 4/10 | 10/10 | A source excerpt contains the expected detail. For the two-region examples, no excerpt may include the other region’s value. |
| Entire three-turn conversation | 0/4 | 4/4 | Every turn resolves the intended group and cites its number. Individual turns went from 4/12 to 12/12. |
| Missing evidence | 6/8 | 8/8 | Return the insufficient-evidence state without a citation. |

**Discovery.** The earlier live-results adapter linked the first 480 characters of every abstract and reported the number of picks as the number checked. Now the card labels the abstract as a preview. The reader looks for a matching passage, checks its section and verbatim text against the saved abstract, and reports how many selected papers had a match. The count measures text location only. An ID lookup or a category search can legitimately return a preview with no highlighted passage. Matching uses normalized keywords, sentence boundaries and bounded excerpts, so paraphrases can be missed.

**Follow-ups.** E1, E2, C1, C2, H1 and H2 reuse prompts from the earlier study, with an excerpt-based rubric. Two shorter paraphrases and two positive setting controls round out the ten. “Give only that count in digits” previously hid a valid excerpt. The reader now ignores a narrow set of formatting requests during retrieval. It still returns source sentences. For the four dialogues, the first question names the northern or southern group in Chinese or English. The next two turns are identical within each language and use actual reader replies as history. An ambiguous supported group reference triggers abstention. This rule covers a short vocabulary of named groups and regions in the last three turns. It does not solve general coreference.

**Withholding an answer.** Eight variants query the same simulation abstract about cost, headcount or a different evaluation setting. Two previously returned a simulation figure for a real-world or hospital question. Selected English metrics now require the named setting in the passage. This lexical check cannot infer every scope, causal claim or negation.

## Do preferences improve the first three?

I rotated the same eight synthetic abstracts through all eight starting positions for two profiles. One wants measured robot performance in a field setting. The other wants speech recognition error rates. Each topic has two on-task papers and a survey without measurements. Two papers serve different topics. Only the topic subscription and a later negative vote are visible to the ranker. Each query is “benchmark”.

| Reader state | Relevant positions in top three | Relevant first pick |
| --- | ---: | ---: |
| No preferences | 12/48 | 4/16 |
| Topic selected | 32/48 | 8/16 |
| Show less on the topical survey | 32/48 | 16/16 |

The same figures held before and after the changes. All eight abstracts include the search term. Subscriptions changed the shortlist. The scripted vote moved useful papers to the front without increasing the number of useful positions. With two relevant items per profile, 32 is the maximum possible across the 48 positions. These rotations reuse the same eight records. They are a proxy for task relevance, without human judgments or independent users. A meaningful next check would use a held-out set and blinded readers comparing lists in random order.

## 中文

[体验检索](https://rita020903.github.io/Paper-Radar/?lang=zh&mission=live) · [改动前记录](product-before.json) · [改动后记录](product-after.json) · [独立的 Qwen 实测](model-evaluation.md)

问真实环境的成功率，原先的摘句程序返回了**模拟环境中的 92%**。数字抄对了，场景却错了。我把摘要预览、定位原句和判断证据是否支持结论分开，补上了对追问对象和部分实验场景的约束。

在修改前后，我用同一套固定开发题离线运行公开版的检索和排序代码。题目参与了迭代，结果不能外推到新论文、真实用户或联网检索的稳定性。评测未调用模型，原来的本机 Qwen 成绩仍为 **5/8**。

| 检查 | 修改前 | 修改后 | 通过条件 |
| --- | ---: | ---: | --- |
| 摘要定位 | 1/5 | 5/5 | 3 题定位到指定内容，其中 2 题的目标句位于第 480 字符后。另 2 题无匹配时不附引文。 |
| 可回答问题 | 4/10 | 10/10 | 逐字引用命中目标信息，南北区题还要排除另一区的数字。 |
| 三轮全部正确 | 0/4 | 4/4 | 三轮都锁定正确对象并找到对应数字。按轮次统计为 4/12 到 12/12。 |
| 缺证拒答 | 6/8 | 8/8 | 明确提示证据不足且没有附加引文。 |

**定位原句。** 旧版把每篇摘要开头 480 个字符当作引文，入选数直接计为核验数。现在先展示摘要预览，匹配后再核对已保存的章节和原句，运行记录只统计实际定位到原句的篇数。按编号、分类检索或只有标题匹配时，可以照常阅读摘要。定位成功只说明找到了匹配文本，结论仍需读者核实。关键词匹配可能漏掉同义改写。

**连续追问。** 10 道可回答题包括原模型评测的 6 道数字题、2 道简短改写和 2 道明确给出场景的正例。加上「只回答人数，用阿拉伯数字」曾导致有证据却查不到。现在会先移除部分格式要求，仍然返回原句。四段中英文对话按语言和南北区交叉设计。每种语言仅首轮指定不同对象，后两轮问题保持一致，前一轮的真实摘句带入下一轮。只支持最近三轮内少数明确的组别与区域称呼，指向不明时提示缺证。

**缺证拒答。** 8 个问题围绕同一段模拟摘要，追问未披露的成本、人数和实验场景。旧版两次拿模拟环境的成功率回答真实环境和医院的问题。现在对部分英文指标检查场景限定词，仍不能据此推断因果或判断所有否定表述。

### 个性化究竟改变了什么

同一批 8 篇模拟摘要，分别让每篇排在第一个位置，其余顺序循环移动。两个画像分别关注机器人实地表现、语音识别错误率。每个主题都有 2 篇带目标指标的材料和 1 篇没有指标的综述，另 2 篇属于其他领域。所有材料都含共同检索词 benchmark。排序程序能看到订阅主题和投票，看不到相关性答案。

| 偏好状态 | 前三相关位置 | 首位相关 |
| --- | ---: | ---: |
| 无偏好 | 12/48 | 4/16 |
| 订阅主题 | 32/48 | 8/16 |
| 对本主题综述点「少看这类」 | 32/48 | 16/16 |

改动前后这组排序结果相同。订阅改变入选名单。负反馈让目标材料更靠前，前三中的相关篇数没有继续增加。每个画像只有 2 篇目标材料，48 个位置最多命中 32 个。16 份榜单重复使用同一批材料，相关性由任务预设，未进行真人偏好盲测。下一步应换一批未参与调试的论文，打乱展示顺序，请读者独立选择更有用的一组。

## Reproduce / 复跑

Run from the checkout with Python 3.10 or newer. No Git client, network, credentials or model required. 在仓库根目录运行，无需联网、密钥或模型。默认读取旧记录并重跑当前版。要独立复算旧版，可将同一个脚本复制到上方链接的旧版仓库根目录，用第二条命令运行。

```sh
python3 -B evaluate_product.py
python3 -B evaluate_product.py --json
python3 -B -m unittest tests.test_product tests.test_online
```

[Inputs and scoring](../evaluate_product.py) · [Public ranking adapter](../demo/adapter.py) · [Reader](../radar/qa.py) · [Regression tests](../tests/test_product.py)
