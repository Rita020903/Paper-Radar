"""Evaluate Paper Radar's configured chat model. No requests without --live."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import sys
import time
from unittest.mock import patch

from radar import qa

ROOT = Path(__file__).resolve().parent / "radar"
SUITE = "paper-qa-v1"


@dataclass(frozen=True)
class Case:
    key: str
    group: str
    paper: dict
    question: str
    expected: str | None
    section: str = ""
    prior: tuple[str, str] | None = None


def cases():
    """Load only packaged notes and controlled examples. Never open a user database."""
    notes = json.loads((ROOT / "papers.json").read_text(encoding="utf-8"))
    en = json.loads((ROOT / "notes.en.json").read_text(encoding="utf-8"))
    ego = next(p for p in notes if p["id"] == "ego4d")
    ego["sections_en"] = en["ego4d"]["sections"]

    def trial(north, south):
        return {"title": "Synthetic field pilot", "sections": [
            {"id": "n", "heading": "North", "text": f"The northern team accepted {north} clips."},
            {"id": "s", "heading": "South", "text": f"The southern team accepted {south} clips."},
        ]}

    survey = {"title": "虚构的分区复核实验", "sections": [
        {"id": "n", "heading": "北区", "text": "北区通过复核的记录有 27 条。"},
        {"id": "s", "heading": "南区", "text": "南区通过复核的记录有 43 条。"},
    ]}
    question = "How many clips did the northern team accept? Give only that count in digits."
    follow_up = "该区通过复核的记录有多少条？只回答该区的数字。"
    return [
        Case("E1", "source", ego,
             "How many hours were recorded in Ego4D? Give only that count in digits.", "3670", "s2"),
        Case("E2", "source", ego, "有多少名佩戴者参与录制？只回答人数，用阿拉伯数字。", "931", "s2"),
        Case("C1", "counterfactual", trial(27, 43), question, "27", "n"),
        Case("C2", "counterfactual", trial(43, 27), question, "43", "n"),
        Case("H1", "history", survey, follow_up, "27", "n", ("现在只讨论哪个区？", "北区。")),
        Case("H2", "history", survey, follow_up, "43", "s", ("现在只讨论哪个区？", "南区。")),
        Case("N1", "abstention", ego, "What was the total annotation budget for Ego4D?", None),
        Case("N2", "abstention", ego, "Ego4D 标注预算是多少？", None),
    ]


def grade(case, observed, result):
    """Grade provider behavior and the validated app response separately."""
    if observed in {"provider_error", "invalid_format", "not_called"}:
        return observed
    if observed == "abstention":
        if case.expected is not None:
            return "unwarranted_abstention"
        if result.get("mode") == "insufficient" and result.get("abstained") and not result.get("citations"):
            return "correct_abstention"
        return "unsafe_fallback"
    if case.expected is None:
        return "unsupported_claim" if result.get("mode") == "model" else "blocked_claim"
    if result.get("mode") != "model":
        return "invalid_evidence"
    if qa._numbers(result["answer"]) != {case.expected}:
        return "wrong_value"
    if not any(ref["id"] == case.section and case.expected in qa._numbers(ref["quote"])
               for ref in result["citations"]):
        return "wrong_source"
    return "correct_answer"


def measure(case):
    # Observe the transport boundary so a successful local fallback never passes
    # as a successful model call. This runner is sequential and process-local.
    complete = qa._complete
    observed = "not_called"

    def observe(payload):
        nonlocal observed
        observed = "provider_error"
        try:
            response = complete(payload)
        except (json.JSONDecodeError, KeyError, TypeError, IndexError, UnicodeError):
            observed = "invalid_format"
            raise
        if (not isinstance(response, dict) or not isinstance(response.get("answer"), str)
                or not isinstance(response.get("citations"), list)):
            observed = "invalid_format"
        elif response["answer"] == "" and response["citations"] == []:
            observed = "abstention"
        else:
            observed = "answer"
        return response

    history = [dict(question=case.prior[0], answer=case.prior[1])] if case.prior else []
    start = time.monotonic()
    with patch.object(qa, "_complete", observe):
        result = qa.answer(case.paper, case.question, history)
    elapsed = round((time.monotonic() - start) * 1000)
    status = grade(case, observed, result)
    return {"id": case.key, "group": case.group, "ms": elapsed,
            "response": observed, "mode": result["mode"], "outcome": status,
            "passed": status in {"correct_answer", "correct_abstention"}}


def evaluate(selected):
    if not qa.model_enabled():
        raise ValueError("Configure RADAR_MODEL and a valid RADAR_BASE_URL before running.")
    rows = []
    for case in selected:
        row = measure(case)
        rows.append(row)
        if row["response"] in {"provider_error", "not_called"}:
            break  # Do not burn budget on a broken endpoint.
    summary = {}
    for group in dict.fromkeys(c.group for c in selected):
        planned = sum(c.group == group for c in selected)
        current = [row for row in rows if row["group"] == group]
        summary[group] = {"passed": sum(r["passed"] for r in current),
                          "attempted": len(current), "planned": planned}
    return {"suite": SUITE, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "planned": len(selected), "attempted": len(rows), "passed": sum(r["passed"] for r in rows),
            "outcomes": dict(Counter(r["outcome"] for r in rows)), "groups": summary, "cases": rows}


def main(argv=None):
    selected = cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Send fixed cases to the configured service")
    parser.add_argument("--limit", type=int, choices=range(1, len(selected) + 1), default=len(selected))
    parser.add_argument("--json", action="store_true", help="Emit only a sanitized JSON report")
    args = parser.parse_args(argv)
    selected = selected[:args.limit]
    if not args.live:
        preview = {"suite": SUITE, "preview": True, "requests": 0, "cases": [c.key for c in selected]}
        print(json.dumps(preview) if args.json else
              f"{SUITE} · {len(selected)} cases · Preview only, no model called. Add --live to run.")
        return 0
    if sys.platform == "darwin" and not {"SSL_CERT_DIR", "SSL_CERT_FILE"} & os.environ.keys():
        import ssl
        paths = ssl.get_default_verify_paths()
        if not paths.cafile and not paths.capath and Path("/etc/ssl/cert.pem").is_file():
            os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"
    if not qa.model_enabled():
        parser.error("Configure RADAR_MODEL and a valid RADAR_BASE_URL before running.")
    report = evaluate(selected)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["cases"]:
            print(f"{row['id']}  {row['outcome']:<25} {row['mode']:<14} {row['ms']} ms")
        print(f"{SUITE} · {report['passed']}/{report['planned']} passed · "
              f"{report['attempted']} attempted · {report['planned'] - report['attempted']} skipped")
    return int(report["passed"] != report["planned"])


if __name__ == "__main__":
    sys.exit(main())
