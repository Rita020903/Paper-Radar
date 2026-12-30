"""Browser-only paper imports and reversible ranking, without network access."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from demo import adapter, dispatch


def item(n, category="cs.RO"):
    return dict(arxiv_id=f"2512.{n:05}",title=f"Experiment {n}",authors="Example",
                year=2025,summary="We report a success rate of 71% in simulation.",
                categories=category,source="https://example.invalid/",sections=[])


class WebTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app=SimpleNamespace(store=adapter.DemoLibrary(folder.name))
        adapter.configure(self.app)

    def test_public_records_have_pinned_sources_and_real_citations(self):
        rows=[item(i) for i in range(4)]
        result=adapter.web_action("/api/web-add",dict(papers=rows))
        self.assertEqual(len(result["added"]),4)
        self.assertEqual(adapter.web_action("/api/web-add",dict(papers=rows))["added"],[])
        ids=result["matched"]
        ranked=adapter.ranked(result["feed"],ids,"success rate")
        for hit in ranked["picks"]:
            doc=self.app.store.detail(adapter.reader,hit["id"])
            self.assertEqual(doc["source"],"https://arxiv.org/abs/"+doc["arxiv_id"])
            self.assertIn(hit["citation"]["quote"],doc["sections"][0]["text"])
        self.assertEqual(len(ranked["picks"]),3)
        self.assertEqual(adapter.ranked(result["feed"],["rt2"],"robots")["picks"],[])

    def test_ratings_undo_pause_and_topic_scope(self):
        rows=[item(1),item(2),item(3),item(4,"cs.CL")]
        ids=adapter.web_action("/api/web-add",dict(papers=rows))["matched"]
        db,uid=self.app.store,adapter.reader
        def order():
            return [x["id"] for x in adapter.ranked(db.feed(uid),ids,"test")["picks"]]
        self.assertEqual(order(),ids[:3])
        db.feedback(uid,ids[0],-1)
        self.assertEqual(order()[0],ids[3])
        self.assertNotIn(ids[0],order())
        db.feedback(uid,ids[0],0)
        self.assertEqual(order(),ids[:3])
        db.configure(uid,["language"],False)
        self.assertEqual(order()[0],ids[3])
        db.configure(uid,["language"],True)
        self.assertEqual(order(),ids[:3])

    def test_bad_records_rejected_before_writing(self):
        bad=dict(item(1),arxiv_id="https://example.invalid")
        body=json.dumps({"papers":[item(2),bad]}).encode()
        status,_,_=adapter.handle("POST","/api/web-add",{},body)
        self.assertEqual(status,400)
        self.assertEqual(len(self.app.store.feed(adapter.reader)["papers"]),11)

    def test_public_query_does_not_expose_history_or_votes(self):
        self.app.store.configure(adapter.reader,["robotics","agents"],False)
        self.assertEqual(adapter.web_action("/api/web-query",dict(query="robot learning")),
                         {"query":"robot learning"})
        args=adapter.web_action("/api/web-query",dict(sync=True))
        self.assertEqual(args,{"query":"cat:cs.RO","tag":"robotics"})
        data=adapter.web_action("/api/web-add",dict(tag=args["tag"],papers=[item(1)]))
        self.assertEqual(data["feed"]["next_topic"],"agents")
        self.assertIn(data["added"][0],data["feed"]["recommended"])

    def test_live_date_filter_does_not_exclude_ids_or_leak_other_years(self):
        plan=adapter.web_action("/api/web-query",dict(query="robotics after 2025"))
        self.assertEqual(plan,dict(query="robotics",bounds=[2026,9999]))
        result=adapter.web_action("/api/web-add",dict(bounds=plan["bounds"],
                                  papers=[item(1),dict(item(2),year=2026),dict(item(3),year=0)]))
        self.assertEqual(result["matched"],["arxiv-2512-00002"])
        self.assertEqual(adapter.web_action("/api/web-query",dict(query="2005.11401")),{"query":"2005.11401"})

    def test_worker_dispatch_end_to_end(self):
        if not Path("demo/adapter.py").exists():
            self.skipTest("Run inside the repository root")
        with patch.dict("os.environ",{"RADAR_MODEL":"unused"}), patch("radar.qa._complete") as model:
            dispatch.initialize("radar")
            def send(route,data):
                message=base64.b64encode(json.dumps(data).encode()).decode()
                reply=json.loads(dispatch.dispatch("POST","/api/"+route,message))
                self.assertEqual(reply["status"],200)
                return json.loads(base64.b64decode(reply["body"]))
            ids=send("web-add",{"papers":[item(1)]})["matched"]
            for q in ["主要发现是什么？","具体数字呢？"]:
                turn=send("chat",{"id":ids[0],"question":q})
                self.assertIn("71%",turn["citations"][0]["quote"])
            model.assert_not_called()
            dispatch._request=None
            dispatch._adapter=None
