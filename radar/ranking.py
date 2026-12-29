"""Transparent ranking for one reader. Never inspects another reader's events."""

from collections import defaultdict
import re

TOPICS = {
    "evaluation": ("模型评测", "benchmark"),
    "datasets": ("数据集", "dataset"),
    "language": ("自然语言", "cat:cs.CL"),
    "vision": ("计算机视觉", "cat:cs.CV"),
    "agents": ("智能体", "language agent"),
    "audio": ("语音与音频", "cat:cs.SD"),
    "robotics": ("机器人", "cat:cs.RO"),
    "other": ("其他", "machine learning"),
}


def keywords(values):
    if not isinstance(values, list) or len(values) > 3:
        raise ValueError("最多可以添加 3 个英文短语。")
    tags = []
    for raw in values:
        term = " ".join(raw.lower().split()) if isinstance(raw, str) else ""
        if not re.fullmatch(r"[a-z0-9][a-z0-9 +.\-]{1,59}", term):
            raise ValueError("英文短语需为 2–60 个字符，可包含数字、空格、点、加号和连字符。")
        tags.append("term:" + term)
    return list(dict.fromkeys(tags))


def label(tag):
    return tag[5:] if tag.startswith("term:") else TOPICS[tag][0]


def query_for(tag):
    return tag[5:] if tag.startswith("term:") else TOPICS[tag][1]


def apply_keywords(paper, topics):
    """Match existing library entries as well as explicit subscription hits."""
    text = (paper["title"] + " " + paper["summary"] + " " + paper.get("summary_en", "")).lower()
    tags = [t for t in paper["topics"] if t in TOPICS]
    for t in topics:
        if t.startswith("term:") and (t in paper["topics"] or re.search(
                r"(?<![a-z0-9])" + re.escape(label(t)) + r"(?![a-z0-9])", text)):
            tags.append(t)
    return dict(paper, topics=tags)


def rank(papers, topics, paused=False):
    """Return (paper id, reason) pairs. Input order breaks ties."""
    if paused or not topics:
        return []
    selected = set(topics)
    # One current vote per document. Two neutral observations temper small samples.
    signals = defaultdict(list)
    for paper in papers:
        if paper["vote"]:
            for tag in set(paper["topics"]):
                signals[tag].append(paper["vote"])
    prefs = {k: sum(v) / (len(v) + 2) for k, v in signals.items()}
    candidates = []
    for paper in papers:
        tags = paper["topics"]
        matched = list(dict.fromkeys(tag for tag in tags if tag in selected))
        if not matched:
            continue
        affinity = sum(prefs.get(t, 0) for t in matched) / len(matched)
        score = 1 + 0.35 * (len(matched) - 1) + affinity + 1.2 * paper["vote"]
        reasons = ["关注了" + "、".join(label(t) for t in matched)]
        if paper["vote"]:
            reasons.append("你喜欢本文" if paper["vote"] > 0 else "已调低本文优先级")
        elif abs(affinity) > 0.01:
            reasons.append("同主题好评加权" if affinity > 0 else "受同主题负反馈影响")
        candidates.append((score, matched[0], paper["id"], " · ".join(reasons)))
    # Soft diversity: penalize a third consecutive pick with the same lead interest.
    result, recent = [], []
    candidates.sort(key=lambda row: -row[0])
    while candidates:
        i = 0
        if len(recent) == 2 and recent[0] == recent[1] == candidates[0][1]:
            for j, (score, tag, _, _) in enumerate(candidates):
                if score < candidates[0][0] - 0.45:
                    break
                if tag != recent[0]:
                    i = j
                    break
        _, tag, paper_id, reason = candidates.pop(i)
        recent = (recent + [tag])[-2:]
        result.append((paper_id, reason))
    return result
