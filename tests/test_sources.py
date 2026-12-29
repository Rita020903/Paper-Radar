"""Small synthetic fixtures. No arXiv network access or paper content required."""

from io import BytesIO
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from radar import sources


FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>  Tiny
      Dataset &amp; Benchmark </title>
    <id>http://arxiv.org/abs/2401.00001v2</id>
    <author><name>A. Example</name></author><author><name>B. Example</name></author>
    <category term="cs.CV"/>
    <published>2024-01-02T03:04:05Z</published>
    <summary>We compare two
      approaches.</summary>
  </entry>
</feed>"""
ARTICLE = """<html><nav><p>Go home</p></nav>
<article class="ltx_document">
  <h1>Title</h1><div class="ltx_authors"><p>Address</p></div>
  <div class="ltx_abstract"><h6>Abstract</h6><p>Test summary.</p></div>
  <section><h2><span>1</span> Methods</h2>
    <p>Compare <b>A</b> &amp; B.<script>ignore()</script></p>
    <p>Use <math alttext="x"><mi>x</mi><annotation>x</annotation></math>.</p>
  </section>
  <section class="ltx_bibliography"><h2>References</h2><p>Ref.</p></section>
  <footer><p>End</p></footer>
</article><p>Report issue</p></html>"""


class TestSources(unittest.TestCase):
    def setUp(self):
        network = patch.object(sources.http.client, "HTTPSConnection")
        self.network = network.start()
        self.addCleanup(network.stop)
        self.connection = self.network.return_value
        self.response = MagicMock(status=200, length=None)
        self.connection.getresponse.return_value.__enter__.return_value = self.response
        self.reply(FEED)
        clock = MagicMock()
        clock.monotonic.return_value = 10_000
        for name, value in [("_NEXT", {}), ("time", clock)]:
            p = patch.object(sources, name, value)
            p.start()
            self.addCleanup(p.stop)

    def reply(self, body):
        self.response.read1.side_effect = BytesIO(body.encode()).read1

    def params(self):
        method, path = self.connection.request.call_args.args
        self.assertEqual(method, "GET")
        self.assertEqual(urlsplit(path).path, "/api/query")
        return parse_qs(urlsplit(path).query)

    def test_phrase_and_metadata(self):
        paper, = sources.search("tiny dataset & benchmark", 4)
        self.network.assert_called_once_with("export.arxiv.org", timeout=10)
        self.assertEqual(self.params(), {
            "search_query": ['all:"tiny dataset & benchmark"'], "max_results": ["4"],
            "start": ["0"], "sortBy": ["submittedDate"], "sortOrder": ["descending"],
        })
        self.assertEqual(paper["id"], "arxiv-2401-00001v2")
        self.assertEqual(paper["source"], "https://arxiv.org/abs/2401.00001v2")
        self.assertEqual(paper["scope"], "abstract")
        self.assertEqual(paper["authors"], "A. Example, B. Example")
        self.assertEqual(paper["title"], "Tiny Dataset & Benchmark")
        self.assertEqual(paper["year"], 2024)
        self.assertEqual(paper["topics"], ["vision", "evaluation", "datasets"])
        self.assertEqual(paper["sections"][0]["text"], "We compare two approaches.")

    def test_category_and_no_matches(self):
        self.reply('<feed xmlns="http://www.w3.org/2005/Atom"/>')
        self.assertEqual(sources.search("cat:cs.CV"), [])
        self.assertEqual(self.params()["search_query"], ["cat:cs.CV"])

    def test_id_version_and_pacing(self):
        for query, identifier in [
            ("arXiv: 2401.00001", "2401.00001"),
            ("https://arxiv.org/pdf/2401.00001v2.pdf?x=y#p1", "2401.00001v2"),
            ("http://arxiv.org/html/2401.00001v2#S3", "2401.00001v2"),
            ("hep-th/9901001v2", "hep-th/9901001v2"),
        ]:
            self.reply(FEED.replace("2401.00001v2", "hep-th/9901001v2") if "hep-th" in query else FEED)
            paper, = sources.search(query)
            self.assertRegex(paper["id"], r"^[A-Za-z0-9_-]{1,100}$")
            self.assertEqual(self.params(), {"id_list": [identifier]})
        self.assertEqual(sources.time.sleep.call_count, 3)
        sources.time.sleep.assert_called_with(3)

    def test_reject_mixed_versions_and_malformed_responses(self):
        with self.assertRaises(sources.SourceError):
            sources.search("2401.00001v1")
        for body in ["<feed>", "<html/>", "<!DOCTYPE x>" + FEED,
                     FEED.replace("arxiv.org", "example.org")]:
            self.reply(body)
            with self.assertRaises(sources.SourceError):
                sources.search("hello")

    def test_bad_inputs_never_connect(self):
        for query in ("", "x" * 301, "//host/path", "https://example.org",
                      "https://arxiv.org.evil.example/abs/2401.00001", "arXiv:bad"):
            with self.assertRaises(sources.SourceError):
                sources.search(query)
        for limit in (True, 0, 21):
            with self.assertRaises(sources.SourceError):
                sources.search("abc", limit)
        with self.assertRaises(sources.SourceError):
            sources.full_text({"arxiv_id": "../abc"})
        self.network.assert_not_called()

    def test_no_redirects_or_unbounded_responses(self):
        self.response.status = 302
        with self.assertRaisesRegex(sources.SourceError, "302"):
            sources.search("hello")
        self.assertEqual(self.connection.request.call_count, 1)
        self.response.status = 200
        self.reply("a" * 2_000_001)
        with self.assertRaisesRegex(sources.SourceError, "过大"):
            sources.search("hello")
        self.connection.request.side_effect = TimeoutError
        with self.assertRaisesRegex(sources.SourceError, "离线"):
            sources.search("hello")
        self.assertEqual(self.connection.close.call_count, 3)

    def test_separate_html_snapshot(self):
        abstract, = sources.search("2401.00001")
        self.reply(ARTICLE)
        article = sources.full_text(abstract)
        self.network.assert_called_with("arxiv.org", timeout=10)
        self.assertEqual(self.connection.request.call_args.args, ("GET", "/html/2401.00001v2"))
        self.assertEqual(article["source"], "https://arxiv.org/html/2401.00001v2")
        self.assertEqual(article["scope"], "full")
        self.assertEqual(abstract["scope"], "abstract")
        self.assertNotEqual(article["id"], abstract["id"])
        self.assertEqual(article["sections"], [
            {"id": "s1", "heading": "Abstract", "text": "Test summary."},
            {"id": "s2", "heading": "1 Methods", "text": "Compare A & B.\n\nUse x."},
        ])

    def test_rate_limit_suppresses_network_until_retry(self):
        self.response.status = 429
        self.response.getheader.return_value = "120"
        with self.assertRaisesRegex(sources.SourceError, "120 秒"):
            sources.search("keyword")
        sources.time.monotonic.return_value += 30
        with self.assertRaisesRegex(sources.SourceError, "90 秒"):
            sources.search("another keyword")
        self.assertEqual(self.connection.request.call_count, 1)
        sources.time.monotonic.return_value += 91
        self.response.status = 200
        self.assertTrue(sources.search("keyword"))
        self.assertEqual(sources._cooldown(None), 60)

    def test_absent_html_does_not_create_article(self):
        abstract, = sources.search("2401.00001")
        for body in ("<html><p>Missing</p></html>", "<article><p>Missing</p></article>",
                     "<article><h2>Abstract</h2><p>Summary</p></article>"):
            self.reply(body)
            with self.assertRaisesRegex(sources.SourceError, "粘贴"):
                sources.full_text(abstract)
        sources.time.sleep.assert_called_with(15)
        self.response.status = 404
        with self.assertRaisesRegex(sources.SourceError, "摘要"):
            sources.full_text(abstract)

    def test_text_is_offline_and_stable(self):
        one = sources.from_text("实验", "智能体\r\n\r\n数据集", [])
        two = sources.from_text("实验", "智能体\n\n数据集", ["agents", "agents"])
        self.assertEqual(one["id"], two["id"])
        self.assertEqual(one["topics"], ["datasets", "agents"])
        self.assertEqual(two["topics"], ["agents"])
        self.assertEqual(one["scope"], "text")
        self.assertEqual(one["sections"][1]["text"], "数据集")
        doi = "https://doi.org/10.1234/example"
        self.assertEqual(sources.from_text("a", "b", [], doi)["source"], doi)
        for args in [("a", "", []), ("", "b", []), ("a", "b", ["x"]),
                     ("a", "b", [], "https://localhost"), ("a", "b", [], "javascript:bad"),
                     ("a", "b\x00c", []), ("a", "b" * 200_001, [])]:
            with self.assertRaises(sources.SourceError):
                sources.from_text(*args)
        with self.assertRaises(sources.SourceError):
            sources.full_text(one)
        self.network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
