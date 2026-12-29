"""Run the fixed, bilingual Paper Radar evaluation against a fresh local library."""
import argparse
import json
import tempfile
from collections import defaultdict
from unittest.mock import patch

from radar import agent, sources
from radar.store import Library


def evaluate(db, uid):
    cases = []

    def record(group, name, passed, **details):
        cases.append(dict(group=group, case=name, passed=bool(passed), **details))

    def run(query="", **opts):
        return agent.run(db, uid, query, "en" if query.isascii() else "zh", **opts)

    def ids(result):
        return [p["id"] for p in result["picks"]]

    def trace(result):
        return [s["tool"] for s in result["steps"]]

    # The target is one hand-labelled relevant paper per question. Other hits
    # may be useful, so this measures hit@3, not the precision of the list.
    for query, target in [
        ("Robotics since 2023", "rt2"), ("第一视角视频", "ego4d"),
        ("GUI agents in 2024", "osworld"), ("多语种翻译评测", "freitag"),
        ("speech recognition", "whisper"), ("检索增强生成", "rag"),
    ]:
        result = run(query)
        found = ids(result)
        record("hit@3", query, target in found[:3], expected=target, actual=found,
               rank=found.index(target)+1 if target in found else None)

    for query, paper, phrase in [
        ("How many hours were recorded in Ego4D?", "ego4d", "3,670"),
        ("Whisper 的局限？", "whisper", "英语转写"),
    ]:
        result = run(query)
        row = next((p for p in result["picks"] if p["id"] == paper), {})
        cite = row.get("citation") or {}
        doc = db.detail(uid, paper)
        valid = any(s["id"] == cite.get("id") and s["heading"] == cite.get("heading")
                    and phrase in cite.get("quote", "") and cite["quote"] in s["text"]
                    for s in doc["sections"] + doc["sections_en"])
        record("evidence", query, valid, paper=paper, expected=phrase, quote=cite.get("quote"))

    for query, target in [
        ("How much did RT-2 cost?", "rt2"), ("Ego4D 标注花费多少？", "ego4d"),
        ("What is the annotation budget for Ego4D?", "ego4d"), ("Whisper 的采购价？", "whisper"),
    ]:
        result = run(query)
        valid = (result["status"] == "insufficient" and ids(result) == [target]
                 and not result["picks"][0]["citation"] and "passages" in trace(result))
        record("abstention", query, valid, status=result["status"], tools=trace(result))

    unknown = sources.from_text("Robot pilot", "A robotics study.", ["robotics"])
    decoy = dict(sources.from_text("A survey", "Published only as a note.", ["other"]), year=2026)
    db.add(uid, [unknown, decoy])
    db.feedback(uid, "rt2", 1)
    for query, expected in [
        ("Only robotics papers published after 2025", []), ("2023 年之后的机器人论文", []),
        ("robotics 2022–2023", ["rt2"]), ("2023 年及以后的机器人论文", ["rt2"]),
    ]:
        result = run(query)
        record("dates", query, ids(result) == expected, expected=expected, actual=ids(result))
    db.feedback(uid, "rt2", 0)

    pilot = sources.from_text("Field diary", "First paragraph.\n\nAurorapilot collected 4 clips.", ["other"])
    db.add(uid, [pilot])
    result = run("Aurorapilot")
    record("recovery", "Search beyond metadata",
           ids(result) == [pilot["id"]] and "passages" in trace(result)
           and "4 clips" in (result["picks"][0]["citation"] or {}).get("quote", ""),
           tools=trace(result))
    with patch("radar.sources.search", side_effect=sources.SourceError("offline")):
        result = run("robotics", live=True)
        record("recovery", "Source outage", "rt2" in ids(result)
               and any(s.get("outcome") == "unavailable" for s in result["steps"]),
               tools=trace(result))

    base = run(day=2)
    db.feedback(uid, "checklist", -1)
    reranked = run(day=2)
    other = agent.run(db, db.identify(""), "", "en", day=2)
    db.feedback(uid, "checklist", 0)
    restored = run(day=2)
    record("feedback", "Change a future top three", set(ids(base)) != set(ids(reranked))
           and not set(ids(run(day=1))).intersection(ids(reranked)),
           before=ids(base), after=ids(reranked))
    record("feedback", "Isolate the team and another reader",
           base["baseline"] == reranked["baseline"] and ids(base) == ids(other))
    record("feedback", "Undo the vote", base["personal"] == restored["personal"])

    groups = defaultdict(lambda: {"passed": 0, "total": 0})
    for case in cases:
        group = groups[case["group"]]
        group["passed"] += int(case["passed"])
        group["total"] += 1
    return {"groups": dict(groups), "cases": cases}


def report():
    with tempfile.TemporaryDirectory() as folder:
        db = Library(folder)
        return evaluate(db, db.identify(""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print full case results as JSON")
    args = parser.parse_args()
    results = report()
    failures = [c for c in results["cases"] if not c["passed"]]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for label, stats in results["groups"].items():
            print(f"{label:16} {stats['passed']}/{stats['total']}")
        for failure in failures:
            print("FAIL", failure)
    raise SystemExit(int(bool(failures)))
