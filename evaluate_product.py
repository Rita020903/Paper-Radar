"""Exercise the public, model-free code offline. No network, reader DB or weights."""
import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

from demo.adapter import ranked
from evaluate_model import cases
from radar import qa, sources

ROOT = Path(__file__).resolve().parent
BEFORE = ROOT / "docs" / "product-before.json"
AFTER = ROOT / "docs" / "product-after.json"
VERSION = "reading-task-v1"

# The profile keys describe an observable outcome. R0 and A0 are topical but
# deliberately lack measurements. No label, target or role goes to the ranker.
POOL = {
    "X": "A benchmark of visual scene lighting.",
    "R0": "Survey of robotics benchmark proposals without experiments.",
    "A0": "An overview of speech benchmark proposals without experiments.",
    "R1": "Robotics benchmark in a warehouse. We report 71% success.",
    "A1": "Speech recognition benchmark on calls. Word error rate was 8%.",
    "R2": "Robotics benchmark in a factory. We report 76% success.",
    "A2": "Speech recognition benchmark on radio. Word error rate was 7%.",
    "Y": "A benchmark for language translation.",
}
PROFILES = {
    "robotics": ("R0", ["R1", "R2"]),
    "audio": ("A0", ["A1", "A2"]),
}
LONG = ("We outline the equipment and protocol used throughout the study. " * 9)
PREVIEWS = [
    ("grasping", LONG + "Grasping succeeds on 41 tasks.", "41 tasks"),
    ("speech recognition", LONG + "Speech recognition reaches 92% accuracy.", "92%"),
    ("benchmark", "A benchmark includes 54 images.", "54 images"),
    ("robotics", "We study speech synthesis.", None),
    ("simulation budget", "The simulation has 12 tasks.", None),
]
MISSING = [
    "How much did the study cost?", "What was the annotation budget?",
    "标注预算是多少？", "录制的成本是多少？", "How many participants were there?",
    "What was the real-world success rate?", "真实环境下的成功率呢？",
    "What was the success rate in hospitals?",
]
# Use each *actual* prior reply as context. The last two turns are identical
# across the two dialogue branches within each language.
THREADS = [
    ("北区", "27", "43", "该区通过复核的记录有多少条？", "只说该区的数字。"),
    ("南区", "43", "27", "该区通过复核的记录有多少条？", "只说该区的数字。"),
    ("northern", "27", "43", "How many clips did that team accept?", "That team's count in digits?"),
    ("southern", "43", "27", "How many clips did that team accept?", "That team's count in digits?"),
]


def abstract(body):
    return dict(title="Field study", scope="abstract",
                sections=[dict(id="s1", heading="Abstract", text=body)])


def batch(pool, query, interest="", downvote=""):
    papers = [dict(id=key, title=key, summary=body, scope="abstract",
                   topics=sources._topics(body), vote=-int(key == downvote)) for key, body in pool.items()]
    feed = dict(papers=papers, paused=False, topics=[interest] if interest else [])
    return ranked(feed, list(pool), query)


def recommendations():
    # Rotate the very same pool through every lead position so that the order
    # of a hand-built list does not handicap the neutral baseline.
    for start in range(len(POOL)):
        order = list(POOL)
        pool = {k: POOL[k] for k in order[start:] + order[:start]}
        yield from rank_pool(pool, start)


def rank_pool(pool, start):
    for topic, (unwanted, wanted) in PROFILES.items():
        for stage, subscription, vote in [
            ("neutral", "", ""), ("profile", topic, ""), ("feedback", topic, unwanted)
        ]:
            ordered = [p["id"] for p in batch(pool, "benchmark", subscription, vote)["picks"]]
            yield dict(rotation=start, topic=topic, stage=stage, top3=ordered, hits=len(set(ordered) & set(wanted)))


def checks():
    for n, (query, body, target) in enumerate(PREVIEWS, 1):
        picks = batch({"source": body}, query)["picks"]
        ref = picks[0].get("citation") if picks else None
        quote = ref["quote"] if ref else ""
        passed = bool(quote and target in quote and quote in body) if target else not quote
        yield dict(group="preview", id=f"P{n}", query=query, expected=target, quotes=[quote] if quote else [], passed=passed)

    def ask(group, key, paper, question, target=None, forbidden=None, history=None):
        reply = qa.answer(paper, question, history or [])
        if history is not None:
            history.append(dict(question=question, answer=reply["answer"]))
        quoted = [c["quote"] for c in reply["citations"]]
        sections = paper.get("sections", []) + paper.get("sections_en", [])
        grounded = all(any(c["id"] == s["id"] and c["quote"] in s["text"] for s in sections)
                       for c in reply["citations"])
        if target is None:
            passed = not quoted and reply["mode"] == "insufficient"
        else:
            passed = grounded and any(target in q for q in quoted) and not (forbidden and any(forbidden in q for q in quoted))
        return dict(group=group, id=key, query=question, expected=target, excluded=forbidden, quotes=quoted, passed=passed)

    fixtures = {c.key: c for c in cases()}
    for key in ("E1", "E2", "C1", "C2", "H1", "H2"):
        c = fixtures[key]
        context = [dict(question=c.prior[0], answer=c.prior[1])] if c.prior else []
        opposite = {"27": "43", "43": "27"}.get(c.expected)
        yield ask("lookup", key, c.paper, c.question, "3,670" if key == "E1" else c.expected, opposite, context)
    ego = fixtures["E1"].paper
    yield ask("lookup", "E1-short", ego, "How many hours were recorded in Ego4D?", "3,670")
    yield ask("lookup", "E2-short", ego, "有多少名佩戴者参与录制？", "931")

    yield ask("lookup", "S1", abstract("The real-world success rate was 68%."),
              "What was the real-world success rate?", "68%")
    yield ask("lookup", "S2", abstract("The success rate in hospitals was 36%."),
              "What was the success rate in hospitals?", "36%")
    doc = abstract("Our policy achieved a 92% success rate in simulation. The dataset covers 100 tasks.")
    for i, q in enumerate(MISSING, 1):
        yield ask("missing", f"N{i}", doc, q, history=[])

    for i, (subject, value, other, second, third) in enumerate(THREADS, 1):
        zh = not subject.isascii()
        paper = fixtures["H1" if zh else "C1"].paper
        history = []
        first = subject + "通过复核的记录有多少条？" if zh else f"How many clips did the {subject} team accept?"
        for j, q in enumerate((first, second, third), 1):
            yield ask("thread", f"T{i}.{j}", paper, q, value, other, history)


def report():
    with patch.dict(os.environ, {"RADAR_MODEL": ""}):
        rows, order = list(checks()), list(recommendations())
    summary = {}
    for name in ("preview", "lookup", "thread", "missing"):
        group = [r for r in rows if r["group"] == name]
        summary[name] = [sum(r["passed"] for r in group), len(group)]
    summary["complete_dialogues"] = [sum(all(r["passed"] for r in rows if r["id"].startswith(f"T{i}."))
                                         for i in range(1, len(THREADS)+1)), len(THREADS)]
    for stage in ("neutral", "profile", "feedback"):
        stage_rows = [r for r in order if r["stage"] == stage]
        summary[stage] = [sum(r["hits"] for r in stage_rows), 3 * len(stage_rows)]
        summary[stage + "_first"] = [sum(bool(r["top3"]) and r["top3"][0] in PROFILES[r["topic"]][1]
                                        for r in stage_rows), len(stage_rows)]
    return dict(version=VERSION, summary=summary, ranking=order, cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print actual rankings, excerpts and scores")
    args = parser.parse_args()
    current = report()
    if args.json:
        print(json.dumps(current, ensure_ascii=False, indent=2))
    else:
        before = json.loads(BEFORE.read_text(encoding="utf-8"))
        for name, (passed, total) in current["summary"].items():
            old = before["summary"][name]
            print(f"{name:20} {old[0]}/{old[1]} -> {passed}/{total}")
