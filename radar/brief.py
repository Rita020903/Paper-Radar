"""Local research brief. Retrieval never calls arXiv or the configured chat model."""
import re

from . import qa
from .constraints import split_years, eligible

# Match research questions in either language to concepts in the starter notes.
# Imported papers benefit from the same expansion through their title and summary.
CONCEPTS = {
    "evaluation": "evaluation|evaluating|evaluate|testing|test|tests|qa|quality|评测|质量|质检|测试|评估",
    "language": "multilingual|translation|translations|languages|language|nlp|语言|语种|翻译",
    "agents": "agents|agent|gui|desktop|browser|智能体|电脑操作|网页操作",
    "datasets": "data|collection|dataset|datasets|collect|annotation|annotations|采集|数采|数据|标注",
    "robotics": "robotics|robot|robots|robotic|embodied|机器人|具身",
    "vision": "vision|video|visual|images|multimodal|视觉|图像|视频|多模态",
    "audio": "speech|voice|audio|asr|听力|语音|音频",
}
ALIASES = {
    "checklist": "robustness|negation|checklist|behavioral|否定|鲁棒|行为测试",
    "freitag": "mqm|translator|translation|翻译|译文|译者",
    "ego4d": "egocentric|first-person|ego4d|wearable|第一视角|第一人称",
    "osworld": "desktop|computer|osworld|电脑|桌面",
    "rag": "retrieval|rag|检索", "rt2": "rt-2|embodied|具身",
    "whisper": "whisper|speech|语音", "visualwebarena": "browser|web|网页",
}
IGNORE = set("what how the and for can you who use does are about with why papers paper studies research "
             "find show read which best study recent help should need our from results into using more "
             "only published publication during between within after before year recommend newer since "
             "latest articles article relevant give please just about restrict limited than were".split())


def contains(text, expression):
    return any(word in text if not word.isascii() else re.search(
        r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text)
        for word in expression.split("|"))


def compare(db, uid, ids, question):
    """Check each selected paper independently, preserving the reader's order."""
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 3
            or not all(isinstance(pid, str) and pid.strip() and len(pid) <= 160 for pid in ids)):
        raise ValueError("请选择一至三篇论文。")
    ids = [pid.strip() for pid in ids]
    if len(set(ids)) != len(ids):
        raise ValueError("请选择不同的论文。")
    return {"papers": [{"id": pid, "citation": qa.best_citation(db.detail(uid, pid), question)}
                       for pid in ids]}


def scan(db, uid, query, lang, *, snapshot=None, bounds=None, limit=3):
    """Return up to three grounded picks. An explicit task can search beyond subscriptions."""
    if lang not in ("en", "zh"):
        raise ValueError("Unsupported language")
    feed = snapshot if snapshot is not None else db.feed(uid)
    query, start, end = split_years(query)
    lower, upper = bounds or (start, end)
    dated = (lower, upper) != (0, 9999)
    excluded = []
    paused = feed["paused"]
    goal = query.strip().lower()
    terms = [t for t in CONCEPTS if contains(goal, CONCEPTS[t])]
    literals = set(re.findall(r'[a-z0-9][a-z0-9-]{2,}|[\u4e00-\u9fff]{2,}', goal)) - IGNORE
    subscribed = set() if paused else set(feed["topics"])
    order = list(feed["recommended"])
    priority = {pid: 1 / (1 + pos) for pos, pid in enumerate(order)}
    hits = []
    for p in feed["papers"]:
        pid = p["id"]
        text = " ".join([p["title"], p["summary"], p.get("summary_en", "")]).lower()
        tags = [t for t in terms if t in p["topics"] or contains(text, CONCEPTS[t])]
        keywords = sorted(t for t in literals if contains(text, t))
        phrase = bool(goal and (goal in text if not goal.isascii() else re.search(
            r"(?<![a-z0-9])" + re.escape(goal) + r"(?![a-z0-9])", text)))
        special = pid in ALIASES and contains(goal, ALIASES[pid])
        # A generic dataset or image match alone does not support a robotics brief.
        if "robotics" in terms and "robotics" not in tags and not (special or keywords or phrase):
            continue
        if goal and not (tags or keywords or phrase or special):
            continue
        if not goal and not dated and (paused or (subscribed and pid not in priority)):
            continue
        if not eligible(p, lower, upper):
            excluded.append(pid)
            continue
        personal = [t for t in p["topics"] if t in subscribed]
        score = 3*len(tags) + min(3, len(keywords)) + 6*special + 10*phrase
        if not paused:
            score += 1.5 * priority.get(pid, 0) + 4 * p["vote"]
        if not goal and not dated and subscribed:
            score = priority[pid]
        hits.append((score, dict(id=pid, tags=tags, keywords=keywords[:3], interests=personal)))
    hits.sort(key=lambda pair: -pair[0])
    results = []
    for _, item in hits[:limit]:
        p = db.detail(uid, item["id"])
        sections = (p.get("sections_en") if lang == "en" else None) or p["sections"]
        if p["scope"] == "notes":
            section = sections[2]  # The bilingual starter's findings, not an original-paper quote.
        else:
            section = max(sections, key=lambda s: sum(
                term in s["text"].lower() for term in item["keywords"]))
        text = section["text"]
        first = min((i for term in item["keywords"] if (i := text.lower().find(term)) >= 0), default=0)
        start = max(0, first - 100)
        item["citation"] = dict(id=section["id"], heading=section["heading"],
                                quote=text[start:start+500])
        results.append(item)
    return dict(scanned=len(feed["papers"]), matched=len(hits), picks=results, excluded=excluded)
