"""Exercise the HTTP handler, ranking, and real SQLite storage without opening sockets."""

from concurrent.futures import ThreadPoolExecutor
from email.parser import BytesHeaderParser
from io import BytesIO
import json
import os
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from radar import server, sources
from radar.store import Library


class MemoryHandler(server.Handler):
    """Use the standard request parser with in-memory input and output streams."""

    def setup(self):
        self.rfile = BytesIO(self.request)
        self.wfile = BytesIO()

    def finish(self):
        self.response = self.wfile.getvalue()
        super().finish()


class AppTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name
        offline = patch.dict(os.environ, {"RADAR_MODEL": ""})
        offline.start()
        self.addCleanup(offline.stop)
        self.cookies = {}
        self.restart()

    def restart(self):
        library = Library(self.directory)
        library.seeds = {}  # Keep the ranking assertions independent of the starter collection.
        self.server = SimpleNamespace(
            library=library, server_port=8765, cookie="paper_radar_8765", locks=[Lock() for _ in range(64)]
        )

    def request(self, route, data=None, *, reader="a", status=200):
        method = "GET" if data is None else "POST"
        body = b"" if data is None else json.dumps(data, ensure_ascii=False).encode()
        request = (
            f"{method} /api/{route} HTTP/1.0\r\nHost: localhost:8765\r\n"
            "Origin: http://localhost:8765\r\nX-Paper-Radar: 1\r\n"
            f"Cookie: {self.cookies.get(reader, '')}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
        ).encode() + body
        handler = MemoryHandler(request, ("127.0.0.1", 10001), self.server)
        header, payload = handler.response.split(b"\r\n\r\n", 1)
        line, fields = header.split(b"\r\n", 1)
        response = json.loads(payload)
        self.assertEqual(int(line.split()[1]), status, response)
        headers = BytesHeaderParser().parsebytes(fields)
        if "Set-Cookie" in headers:
            self.cookies[reader] = headers["Set-Cookie"].split(";", 1)[0]
        if status != 200:
            self.assertTrue(response["error"])
        return response

    def add(self, title, topic="vision", reader="a"):
        data = {"title": title, "text": "我们采用双盲测试。结果表明准确率为 81%。", "topics": [topic]}
        return self.request("import", data, reader=reader)["id"]

    def ask(self, pid, question="采用了什么方法？", nonce="test_turn_1", **kwargs):
        return self.request("chat", {"id": pid, "question": question, "nonce": nonce}, **kwargs)

    def history(self, pid, reader="a"):
        return self.request(f"detail?id={pid}", reader=reader)["history"]

    def papers(self, reader="a"):
        return {p["id"]: p for p in self.request("feed", reader=reader)["papers"]}

    def test_settings_pause_clear_and_reader_isolation(self):
        pid = self.add("视觉实验")
        self.assertFalse(self.request("feed")["recommended"])
        settings = {"topics": ["vision", "vision", "audio"]}
        feed = self.request("settings", settings)
        self.assertEqual(feed["topics"], ["vision", "audio"])
        self.assertIn(pid, feed["recommended"])
        self.request("settings", {"topics": ["audio"]}, reader="b")
        self.assertNotEqual(self.cookies["a"], self.cookies["b"])
        self.assertNotIn(pid, self.papers("b"))
        self.request(f"detail?id={pid}", reader="b", status=400)
        self.request("feedback", {"id": pid, "saved": True}, reader="b", status=400)
        self.assertFalse(self.papers()[pid]["saved"])
        self.request("settings", {**settings, "paused": True})
        self.restart()
        paused = self.request("feed")
        self.assertTrue(paused["paused"])
        self.assertFalse(paused["recommended"])
        self.assertIsNone(paused["next_topic"])
        self.assertIn(pid, self.request("settings", settings)["recommended"])
        cleared = self.request("settings", {"topics": []})
        self.assertFalse(cleared["recommended"])
        self.assertIsNone(cleared["next_topic"])
        self.assertEqual(self.request("feed", reader="b")["topics"], ["audio"])

    def test_weighted_feedback_reorders_unvoted_papers_and_can_be_reset(self):
        voted = self.add("视觉实验甲")
        related = self.add("视觉实验乙")
        other = self.add("听觉实验", "audio")
        feed = self.request("settings", {"topics": ["vision", "audio"]})
        self.assertEqual(list(feed["recommended"]), [other, related, voted])
        self.request("feedback", {"id": voted, "saved": True})
        liked = self.request("feedback", {"id": voted, "vote": 1})
        self.assertEqual(list(liked["recommended"]), [voted, related, other])
        self.assertTrue(self.papers()[voted]["saved"])
        disliked = self.request("feedback", {"id": voted, "vote": -1})
        self.assertEqual(list(disliked["recommended"]), [other, related, voted])
        self.request("feedback", {"id": voted, "saved": False})
        self.assertEqual(self.papers()[voted]["vote"], -1)
        reset = self.request("feedback", {"id": voted, "vote": 0})
        self.assertEqual(reset["recommended"], feed["recommended"])

    def test_recent_turns_saved_votes_and_idempotent_retry_after_restart(self):
        first, second = self.add("甲"), self.add("乙")
        self.request("settings", {"topics": ["vision"]})
        self.request("feedback", {"id": first, "vote": 1, "saved": True})
        one = self.ask(first)
        self.assertEqual(one["mode"], "local")
        self.ask(second)  # Same nonce on a different paper.
        two = self.ask(first, "主要发现是什么？", "test_turn_2")
        self.restart()
        with patch.object(server.qa, "answer", side_effect=AssertionError("retry ran QA")):
            self.assertEqual(self.ask(first), one)
            self.ask(first, "这是另一个问题", status=400)
        self.assertEqual(self.history(first), [one, two])
        papers = self.papers()
        self.assertGreater(papers[first]["last"], papers[second]["last"])
        self.assertEqual(papers[first]["count"], 2)
        self.assertEqual(papers[first]["vote"], 1)
        self.assertTrue(papers[first]["saved"])
        self.assertEqual(self.request("feed")["topics"], ["vision"])

    def test_clear_and_delete_affect_only_one_conversation(self):
        first, second = self.add("甲"), self.add("乙")
        self.assertEqual(first, self.add("甲", reader="b"))
        self.request("feedback", {"id": first, "saved": True, "vote": -1})
        self.ask(first)
        other_paper = self.ask(second)
        other_reader = self.ask(first, "主要发现是什么？", reader="b")
        self.assertFalse(self.papers("b")[first]["saved"])
        self.assertEqual(self.papers("b")[first]["vote"], 0)
        self.request("clear", {"id": first})
        self.assertFalse(self.history(first))
        self.assertTrue(self.papers()[first]["saved"])
        self.assertEqual(self.papers()[first]["last"], 0)
        self.ask(first, "同一标识可在清空后重用吗？")
        self.request("delete", {"id": first})
        self.assertNotIn(first, self.papers())
        self.request(f"detail?id={first}", status=400)
        self.assertEqual(first, self.add("甲"))
        self.assertFalse(self.history(first))
        self.assertFalse(self.papers()[first]["saved"])
        self.assertEqual(self.papers()[first]["vote"], 0)
        self.assertEqual(self.history(second), [other_paper])
        self.assertEqual(self.history(first, reader="b"), [other_reader])

    def test_simultaneous_retries_only_generate_one_answer(self):
        pid = self.add("并发请求")
        ready = Barrier(2, timeout=5)

        def submit():
            ready.wait()
            return self.ask(pid)

        with patch.object(server.qa, "answer", wraps=server.qa.answer) as answer:
            with ThreadPoolExecutor(max_workers=2) as pool:
                one, two = [pool.submit(submit) for _ in range(2)]
                self.assertEqual(one.result(), two.result())
            answer.assert_called_once()
        self.assertEqual(self.history(pid), [one.result()])

    def test_starter_notes_can_be_cleared_but_not_deleted(self):
        paper = sources.from_text("入门阅读", "研究采用对照实验。", ["evaluation"])
        pid = paper["id"]
        self.server.library.seeds[pid] = paper
        turn = self.ask(pid)
        self.request("delete", {"id": pid}, status=400)
        self.assertEqual(self.history(pid), [turn])
        self.request("clear", {"id": pid})
        self.assertFalse(self.history(pid))
        self.assertIn(pid, self.papers("b"))

    def test_import_validation_and_duplicate_preserves_history(self):
        valid = {"title": "研究记录", "text": "第一段。\n\n第二段。", "topics": ["vision"]}
        for change in ({"title": " "}, {"text": ""}, {"text": "x" * 200001},
                       {"topics": []}, {"topics": ["x"]}, {"topics": "vision"},
                       {"source": "https://example.org/paper"}):
            with self.subTest(field=next(iter(change))):
                self.request("import", {**valid, **change}, status=400)
        self.assertFalse(self.papers())
        result = self.request("import", valid)
        pid = result["id"]
        self.assertEqual(result["added"], [pid])
        turn = self.ask(pid)
        duplicate = self.request("import", valid)
        self.assertEqual(duplicate["added"], [])
        self.assertEqual(list(self.papers()), [pid])
        self.assertNotIn("sections", self.papers()[pid])
        self.assertEqual(self.history(pid), [turn])

    @patch.object(server.sources, "search")
    def test_refresh_rotates_categories_and_does_not_fetch_when_paused(self, search):
        search.return_value = [sources.from_text("图像实验", "方法说明。", ["other"])]
        self.request("sync", {}, status=400)
        settings = {"topics": ["vision", "audio"]}
        self.request("settings", {**settings, "paused": True})
        self.request("sync", {}, status=400)
        search.assert_not_called()
        self.request("settings", settings)
        synced = self.request("sync", {})
        search.assert_called_once_with("cat:cs.CV")
        self.assertIn(synced["added"][0], synced["feed"]["recommended"])
        self.restart()
        self.assertEqual(self.request("feed")["next_topic"], "audio")
        search.return_value = []
        self.assertEqual(self.request("sync", {})["feed"]["next_topic"], "vision")
        search.assert_called_with("cat:cs.SD")


    def test_sync_enriches_existing_and_pause_preserves_cursor(self):
        self.request("settings", {"topics": ["vision", "audio"]})
        paper = sources.from_text("New paper", "A study.", ["other"])
        with patch.object(sources, "search", return_value=[paper]):
            self.request("search", {"query": "study"})
            self.request("feedback", {"id": paper["id"], "saved": True})
            self.assertFalse(self.request("feed")["recommended"])
            synced = self.request("sync", {})
            self.assertEqual(synced["added"], [])
            self.assertIn(paper["id"], synced["feed"]["recommended"])
            self.assertTrue(self.papers()[paper["id"]]["saved"])
        self.request("settings", {"topics": ["vision", "audio"], "paused": True})
        resumed = self.request("settings", {"topics": ["vision", "audio"]})
        self.assertEqual(resumed["next_topic"], "audio")

    def test_keyword_subscriptions_match_the_library_and_can_be_removed(self):
        good = self.add("New work on Agent Evaluation")
        self.add("Agent Evaluations")
        feed = self.request("settings", {"topics": [], "keywords": ["Agent   evaluation"]})
        self.assertEqual(list(feed["recommended"]), [good])
        self.assertIn("agent evaluation", feed["recommended"][good])
        with patch.object(server.sources, "search", return_value=[]) as search:
            self.request("sync", {})
            search.assert_called_once_with("agent evaluation")
        self.assertFalse(self.request("settings", {"topics": []})["recommended"])
        for terms in (["a", "b", "c", "d"], ["https://example.org"], ["cat:cs.CV"], "new", [1]):
            self.request("settings", {"topics": [], "keywords": terms}, status=400)

    @patch.object(server.sources, "search", return_value=[])
    def test_daily_requires_consent_and_remembers_progress_across_restarts(self, search):
        settings = {"topics": ["audio", "agents"], "keywords": ["data quality"]}
        self.request("settings", settings)
        self.request("daily", {})
        search.assert_not_called()
        settings["daily"] = True
        self.assertEqual(self.request("settings", settings)["due"], "audio")
        self.request("sync", {})
        self.restart()
        self.assertEqual(self.request("feed")["due"], "agents")
        self.request("settings", {**settings, "paused": True})
        self.request("daily", {})
        self.assertEqual(search.call_count, 1)
        self.request("settings", settings)
        self.request("daily", {})
        self.request("daily", {})
        self.assertIsNone(self.request("daily", {})["feed"]["due"])
        self.request("daily", {}, reader="b")
        self.assertEqual([call.args[0] for call in search.call_args_list],
                         ["cat:cs.SD", "language agent", "data quality"])
        with patch("radar.store.date") as date:
            date.today.return_value.isoformat.return_value = "2099-01-01"
            self.assertEqual(self.request("feed")["due"], "audio")

    def test_daily_failed_search_is_retriable(self):
        self.request("settings", {"topics": ["vision"], "daily": True})
        with patch.object(server.sources, "search", side_effect=sources.SourceError("offline")):
            self.request("daily", {}, status=400)
        self.assertEqual(self.request("feed")["due"], "vision")


if __name__ == "__main__":
    unittest.main()
