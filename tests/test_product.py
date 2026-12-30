"""Public reader regressions. No remote models, arXiv calls or writes to user data."""
import json
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from demo import adapter
import evaluate_product as product
from radar import qa


class PublicReaderTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"RADAR_MODEL": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_product_run_does_not_call_model_and_matches_record(self):
        with patch.dict(os.environ, {"RADAR_MODEL": "should-stay-off"}), \
                patch.object(qa, "_complete", side_effect=AssertionError("unexpected call")):
            report = product.report()
        self.assertEqual(report, json.loads(product.AFTER.read_text(encoding="utf-8")))
        self.assertTrue(all(r["passed"] for r in report["cases"]))
        baseline = json.loads(product.BEFORE.read_text(encoding="utf-8"))
        def prompts(run):
            return [(r["id"], r["query"], r["expected"]) for r in run["cases"]]
        self.assertEqual(prompts(baseline), prompts(report))
        self.assertEqual(report["summary"]["complete_dialogues"], [4, 4])

    def test_scoped_followup_needs_one_group(self):
        doc = product.abstract("The eastern team accepted 39 clips. The western team accepted 88 clips.")
        question = "How many clips did that team accept?"
        self.assertEqual(qa.answer(doc, question, [])["mode"], "insufficient")
        both = [dict(question="Compare the eastern team and western team.", answer="")]
        self.assertEqual(qa.answer(doc, question, both)["mode"], "insufficient")
        prior = [dict(question="How many clips did the western team accept?", answer="88 clips.")]
        prior.append(dict(question="Now tell me about the eastern team.", answer="39 clips."))
        response = qa.answer(doc, question, prior)
        self.assertIn("39", response["answer"])
        self.assertNotIn("88", response["answer"])

    def test_format_request_does_not_require_prose_about_digits(self):
        doc = product.abstract("The model trained on 302 trajectories.")
        answer = qa.answer(doc, "How many trajectories? Give only the count in digits.", [])
        self.assertIn("302", answer["answer"])
        self.assertEqual(qa.answer(doc, "How many participants? Give only the count in digits.", [])["mode"],
                         "insufficient")

    def test_location_must_match_the_experiment(self):
        doc = product.abstract("Success rate in labs was 72%. Success rate in farms was 21%.")
        self.assertNotIn("72%", qa.answer(doc, "What was the success rate in farms?", [])["answer"])
        self.assertIn("21%", qa.answer(doc, "What was the success rate in farms?", [])["answer"])
        self.assertIsNone(qa.best_citation(doc, "What was the success rate in warehouses?"))

    def test_web_rank_uses_the_stored_source_and_reports_partial_coverage(self):
        with TemporaryDirectory() as folder, patch.object(adapter, "db", create=True), \
                patch.object(adapter, "reader", create=True):
            adapter.configure(SimpleNamespace(store=adapter.DemoLibrary(folder)))
            records = [
                dict(arxiv_id=f"2512.{i:05}", title="Grasping at sea", authors="Demo", year=2025,
                     categories="cs.RO", summary=body)
                for i, body in enumerate(["Only navigation was tested.", product.LONG + "Grasping reached 84%."])
            ]
            ids = adapter.web_action("/api/web-add", dict(papers=records))["matched"]
            def run(query):
                return adapter.web_action("/api/web-rank", dict(ids=ids, query=query))
            result = run("grasping")
            self.assertEqual(result["steps"][-1], dict(tool="locate", found=1, total=2))
            first, other = result["picks"]
            self.assertEqual(first["id"], ids[1])
            self.assertEqual(first["citation"]["quote"], "Grasping reached 84%.")
            self.assertIsNone(other["citation"])
            for lookup in ("cat:cs.RO", records[0]["arxiv_id"]):
                self.assertEqual(run(lookup)["steps"][-1]["found"], 0)
            with patch.object(qa, "best_citation", return_value=dict(id="s1", heading="Abstract", quote="Missing.")):
                self.assertEqual(run("grasping")["steps"][-1]["found"], 0)

    def test_profile_effect_is_distinct_from_feedback(self):
        results = product.report()["summary"]
        self.assertGreater(results["profile"][0], results["neutral"][0])
        self.assertEqual(results["profile"], results["feedback"])
        self.assertGreater(results["feedback_first"][0], results["profile_first"][0])
