"""Check the starter library and a four-turn reading session for each paper."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from radar import qa
from radar.ranking import TOPICS


PAPERS = json.loads(Path(qa.__file__).with_name("papers.json").read_text("utf-8"))
PROMPTS = {
    "研究问题": "这篇论文解决什么问题？",
    "方法": "用的是什么方法？",
    "主要发现": "主要发现是什么？",
    "证据边界": "这些结论有哪些局限？",
}


class StarterTests(unittest.TestCase):
    def test_catalog(self):
        self.assertTrue(PAPERS)
        self.assertEqual(len({p["id"] for p in PAPERS}), len(PAPERS))
        for p in PAPERS:
            with self.subTest(paper=p["id"]):
                for key in ("id", "title", "authors", "venue", "summary"):
                    self.assertTrue(p[key].strip(), key)
                self.assertEqual(p["scope"], "notes")
                self.assertGreater(p["year"], 0)
                self.assertTrue(p["topics"])
                self.assertFalse(set(p["topics"]) - TOPICS.keys())
                url = urlsplit(p["source"])
                self.assertEqual(url.scheme, "https")
                self.assertTrue(url.hostname and url.path.strip("/"))
                self.assertIsNone(url.username)
                self.assertNotRegex(p["source"], r"\s")
                self.assertCountEqual([s["heading"] for s in p["sections"]], PROMPTS)
                self.assertEqual(len({s["id"] for s in p["sections"]}), len(PROMPTS))

    @patch.dict(os.environ, {"RADAR_MODEL": ""})
    def test_followups_resolve_to_the_expected_note(self):
        for paper in PAPERS:
            sections = {s["id"]: s for s in paper["sections"]}
            history = []
            for heading, question in PROMPTS.items():
                with self.subTest(paper=paper["id"], question=question):
                    result = qa.answer(paper, question, history)
                    history.append(dict(result, question=question))
                    self.assertEqual(result["mode"], "local")
                    self.assertTrue(result["citations"])
                    self.assertEqual(result["citations"][0]["heading"], heading)
                    for ref in result["citations"]:
                        source = sections[ref["id"]]
                        self.assertEqual(ref["heading"], source["heading"])
                        self.assertTrue(ref["quote"].strip())
                        self.assertIn(ref["quote"], source["text"])
                        self.assertIn(ref["quote"], result["answer"])
