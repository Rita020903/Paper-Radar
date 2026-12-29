"""Offline retrieval against a real, seeded library and the HTTP request parser."""

import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from radar import brief, qa, sources
from radar.store import Library
from tests.test_app import MemoryHandler


class BriefTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = Library(root.name)
        self.reader = self.db.identify("")
        self.other = self.db.identify("")

    def post(self, payload, *, reader=None, route="brief", status=200):
        server = SimpleNamespace(library=self.db, server_port=8765, cookie="paper_radar_8765")
        body = json.dumps(payload, ensure_ascii=False).encode()
        request = (
            f"POST /api/{route} HTTP/1.0\r\nHost: localhost:8765\r\n"
            "Origin: http://localhost:8765\r\nX-Paper-Radar: 1\r\n"
            f"Cookie: {server.cookie}={reader or self.reader}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
        ).encode() + body
        handler = MemoryHandler(request, ("127.0.0.1", 10001), server)
        headers, raw = handler.response.split(b"\r\n\r\n", 1)
        result = json.loads(raw)
        self.assertEqual(int(headers.split()[1]), status, result)
        return result

    def assert_grounded(self, result, lang):
        self.assertLessEqual(result["matched"], result["scanned"])
        self.assertEqual(len(result["picks"]), min(3, result["matched"]))
        self.assertEqual(len({p["id"] for p in result["picks"]}), len(result["picks"]))
        for pick in result["picks"]:
            paper = self.db.detail(self.reader, pick["id"])
            sections = paper["sections_en"] if lang == "en" and paper["scope"] == "notes" else paper["sections"]
            citation = pick["citation"]
            section = {s["id"]: s for s in sections}[citation["id"]]
            self.assertEqual(citation["heading"], section["heading"])
            self.assertTrue(citation["quote"].strip())
            self.assertIn(citation["quote"], section["text"])
            if paper["scope"] == "notes":
                self.assertEqual(citation["heading"], "Main findings" if lang == "en" else "主要发现")

    def test_bilingual_questions_retrieve_evidence_in_requested_language(self):
        for question, expected, topic in [
            ("How should I collect first-person video for robots?", "ego4d", "datasets"),
            ("如何为机器人采集第一视角视频？", "ego4d", "datasets"),
            ("Translation evaluation", "freitag", "evaluation"),
            ("桌面智能体", "osworld", "agents"),
        ]:
            for lang in ("en", "zh"):
                with self.subTest(question=question, lang=lang):
                    result = brief.scan(self.db, self.reader, question, lang)
                    self.assertEqual(result["scanned"], len(self.db.seeds))
                    self.assertEqual(result["picks"][0]["id"], expected)
                    self.assertIn(topic, result["picks"][0]["tags"])
                    self.assert_grounded(result, lang)

    def test_acronym_does_not_match_inside_an_unrelated_word(self):
        # The RT-2 notes contain "averaged", which includes the letters "rag".
        picks = self.post({"query": "  RAG  "})["picks"]
        self.assertEqual(picks[0]["id"], "rag")
        self.assertNotIn("rt2", [p["id"] for p in picks])

    def test_unknown_topic_has_no_fallback_even_with_active_interests(self):
        self.db.configure(self.reader, ["evaluation"], False, daily=True)
        self.db.feedback(self.reader, "checklist", vote=1)
        with patch.object(sources, "search") as search, patch.object(qa, "answer") as answer:
            result = self.post({"query": "深海藻类的休眠周期", "lang": "zh"})
        self.assertEqual(result["scanned"], len(self.db.seeds))
        self.assertEqual(result["matched"], 0)
        self.assertEqual(result["picks"], [])
        search.assert_not_called()
        answer.assert_not_called()

    def test_import_cites_matching_paragraph_and_is_private_to_reader_cookie(self):
        passage = "Asterfold recordings were checked independently by two listeners."
        imported = self.post({"title": "Asterfold", "topics": ["audio"],
                              "text": "A small pilot study.\n\n" + passage}, route="import")
        payload = {"query": "Asterfold", "uid": self.reader}
        result = self.post(payload)
        self.assertEqual(result["scanned"], len(self.db.seeds) + 1)
        self.assertEqual(result["matched"], 1)
        pick, = result["picks"]
        self.assertEqual(pick["id"], imported["id"])
        self.assertIn("asterfold", pick["keywords"])
        self.assertEqual(pick["citation"]["quote"], passage)
        self.assert_grounded(result, "en")
        other = self.post(payload, reader=self.other)
        self.assertEqual(other["scanned"], len(self.db.seeds))
        self.assertEqual(other["picks"], [])

    def test_interest_only_brief_tracks_feedback_and_respects_pause(self):
        self.db.configure(self.reader, ["evaluation"], False)
        before = self.post({})
        self.assertGreater(before["matched"], 3)
        self.assert_grounded(before, "en")
        self.assertTrue(all(p["interests"] == ["evaluation"] for p in before["picks"]))
        target = before["picks"][-1]["id"]
        self.db.feedback(self.reader, target, vote=1)
        self.assertEqual(self.post({})["picks"][0]["id"], target)
        self.db.feedback(self.reader, target, vote=-1)
        self.assertNotIn(target, [p["id"] for p in self.post({})["picks"]])
        self.db.configure(self.reader, ["evaluation"], True)
        self.assertEqual(self.post({"query": "  "})["picks"], [])
        # A deliberate search still works, without ranking by the paused profile.
        query = {"query": "evaluation"}
        self.assertEqual(self.post(query), self.post(query, reader=self.other))

    def test_explicit_search_can_reach_beyond_subscriptions(self):
        self.db.configure(self.reader, ["audio"], False, terms=["OSWorld"])
        self.assertIn("osworld", [p["id"] for p in self.post({})["picks"]])
        desktop = self.post({"query": "桌面智能体", "lang": "zh"})["picks"][0]
        self.assertEqual(desktop["interests"], ["term:osworld"])
        robot = self.post({"query": "机器人", "lang": "zh"})["picks"][0]
        self.assertEqual(robot["id"], "rt2")
        self.assertEqual(robot["interests"], [])

    def test_votes_break_a_query_tie_for_only_the_current_reader(self):
        papers = [sources.from_text(f"Asterfold {name}", "Pilot recordings.", ["audio"])
                  for name in ("North", "South")]
        for reader in (self.reader, self.other):
            self.db.add(reader, papers)
        query = {"query": "asterfold"}

        def order(reader):
            return [p["id"] for p in self.post(query, reader=reader)["picks"]]

        first, second = order(self.reader)
        self.db.feedback(self.reader, second, vote=1)
        self.assertEqual(order(self.reader), [second, first])
        self.assertEqual(order(self.other), [first, second])
        self.db.feedback(self.reader, second, vote=0)
        self.assertEqual(order(self.reader), [first, second])

    def test_http_validation(self):
        for payload in ({"query": None}, {"query": "x" * 241}, {"lang": "fr"}):
            with self.subTest(payload=payload):
                self.assertTrue(self.post(payload, status=400)["error"])

    def test_comparison_returns_one_grounded_excerpt_per_paper_in_request_order(self):
        ids = list(reversed(self.db.seeds))
        for question, source, index in [
            ("What are the main findings?", "sections_en", 2),
            ("What method did the authors use?", "sections_en", 1),
            ("What are the limitations of these findings?", "sections_en", 3),
            ("主要发现是什么？", "sections", 2),
            ("用的是什么方法？", "sections", 1),
            ("这些结论有哪些局限？", "sections", 3),
        ]:
            for offset in range(0, len(ids), 3):
                group = ids[offset:offset + 3]
                with self.subTest(question=question, papers=group):
                    result = self.post({"ids": group, "question": question}, route="compare")
                    self.assertEqual(set(result), {"papers"})
                    self.assertEqual([p["id"] for p in result["papers"]], group)
                    for row in result["papers"]:
                        section = self.db.detail(self.reader, row["id"])[source][index]
                        citation = row["citation"]
                        self.assertEqual(citation["id"], section["id"])
                        self.assertEqual(citation["heading"], section["heading"])
                        self.assertTrue(citation["quote"].strip())
                        self.assertIn(citation["quote"], section["text"])

    def test_comparison_does_not_borrow_evidence_or_access_other_readers_imports(self):
        passage = "However, the evaluation was limited to English."
        private = sources.from_text("Pilot", "We study reading.\n\n" + passage, ["language"])
        missing = sources.from_text("Second pilot", "We study reading.", ["language"])
        self.db.add(self.reader, [private, missing])
        payload = {"ids": [missing["id"], private["id"], "rag"], "question": "这些结论有哪些局限？"}
        absent, found, starter = self.post(payload, route="compare")["papers"]
        self.assertEqual(absent, {"id": missing["id"], "citation": None})
        self.assertEqual(found["citation"]["quote"], passage)
        self.assertEqual(found["citation"]["id"], private["sections"][1]["id"])
        self.assertEqual(starter["citation"]["heading"], "证据边界")
        response = self.post({**payload, "uid": self.reader}, reader=self.other, route="compare", status=400)
        self.assertEqual(set(response), {"error"})

    @patch.dict("os.environ", {"RADAR_MODEL": "even-if-configured"})
    def test_comparison_is_local_and_independent_of_conversation_history(self):
        turn = {"question": "What are the main findings?", "answer": "Previous answer."}
        self.db.record(self.reader, "checklist", "earlier_1", turn)
        with patch.object(qa, "_complete") as complete, patch.object(sources, "search") as search, \
                patch.object(self.db, "history", side_effect=AssertionError("unexpected history read")):
            payload = {"ids": ["checklist"], "question": "What are the main findings?"}
            row, = self.post(payload, route="compare")["papers"]
            self.assertEqual(row["citation"]["heading"], "Main findings")
            # This note mentions participant counts, but none were flamingos.
            payload["question"] = "How many flamingos participated?"
            row, = self.post(payload, route="compare")["papers"]
            self.assertIsNone(row["citation"])
        complete.assert_not_called()
        search.assert_not_called()
        self.assertEqual(self.db.history(self.reader, "checklist"), [turn])

    def test_metric_in_adjacent_sentences_of_one_bilingual_note(self):
        for q in ("Whisper 在 Common Voice 上的词错误率是多少？",
                  "What was the word error rate on Common Voice for Whisper?",
                  "What was the WER on Common Voice?"):
            payload = {"ids": ["checklist", "freitag", "whisper"], "question": q}
            first, second, last = self.post(payload, route="compare")["papers"]
            self.assertIsNone(first["citation"])
            self.assertIsNone(second["citation"])
            self.assertIn("9.0%", last["citation"]["quote"])
            self.assertIn("Common Voice", last["citation"]["quote"])

    def test_comparison_input_validation(self):
        payload = {"ids": ["whisper"], "question": "What method did the authors use?"}
        for ids in (None, [], "whisper", ["  "], [42], [{}], ["x" * 161], ["unknown"],
                    ["rag", " rag "], ["clip", "rag", "whisper", "rt2"]):
            with self.subTest(ids=ids):
                self.assertTrue(self.post({**payload, "ids": ids}, route="compare", status=400)["error"])
        for question in (None, 123, [], "", "  ", "问" * 241):
            with self.subTest(question=question):
                self.assertTrue(self.post({**payload, "question": question}, route="compare", status=400)["error"])
        self.post({**payload, "question": "问" * 240}, route="compare")
