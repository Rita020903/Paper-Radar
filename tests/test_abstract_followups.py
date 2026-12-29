"""The bilingual prompts shown in the reader, over synthetic arXiv-style abstracts."""
import os
from unittest import TestCase
from unittest.mock import patch

from radar import qa


def abstract(*sentences):
    return {"title": "A navigation policy", "scope": "abstract",
            "sections": [{"id": "s1", "heading": "Abstract", "text": " ".join(sentences)}]}


SENTENCES = [
    "Robust navigation in cluttered homes remains a challenge.",
    "We present a vision-guided robot policy with temporal memory.",
    "Our policy improves success from 62% to 81% in unfamiliar rooms.",
    "An ablation study on 340 trials confirms the role of memory.",
    "Our evaluation was limited to simulated apartments.",
]
PAPER = abstract(*SENTENCES)


@patch.dict(os.environ, {"RADAR_MODEL": ""})
class AbstractFollowups(TestCase):
    def test_bilingual_reader_prompts_select_original_sentences_in_order(self):
        prompts = [
            ("这篇论文解决什么问题？", "用的是什么方法？", "主要发现是什么？",
             "还有哪些证据？", "这些结论有哪些局限？"),
            ("What problem does this paper address?", "What method did the authors use?",
             "What are the main findings?", "What other evidence is there?",
             "What are the limitations of these findings?"),
        ]
        for questions in prompts:
            history = []
            for question, expected in zip(questions, SENTENCES):
                with self.subTest(question):
                    result = qa.answer(PAPER, question, history)
                    self.assertEqual(result["mode"], "local")
                    self.assertEqual(result["citations"], [
                        {"id": "s1", "heading": "Abstract", "quote": expected}])
                    history.append(dict(question=question, answer=result["answer"]))

    def test_numeric_followup_tracks_the_preceding_finding(self):
        for first, second in [("主要发现是什么？", "具体数字呢？"),
                              ("What are the main findings?", "How much?")]:
            initial = qa.answer(PAPER, first, [])
            history = [dict(question=first, answer=initial["answer"])]
            result = qa.answer(PAPER, second, history)
            self.assertIn("62% to 81%", result["answer"])
            self.assertNotIn("340", result["answer"])

    def test_extra_evidence_is_not_a_repeat(self):
        doc = abstract(SENTENCES[2])
        q = "主要发现是什么？"
        history = [dict(question=q, answer=qa.answer(doc, q, [])["answer"])]
        for follow in ("还有哪些证据？", "What other evidence is there?"):
            self.assertEqual(qa.answer(doc, follow, history)["mode"], "insufficient")

    def test_prior_work_or_plans_are_not_current_limits_or_findings(self):
        doc = abstract("Previous methods were limited to English.",
                       "However, we introduce a multilingual baseline.",
                       "We aim to improve accuracy by 15%.",
                       "Future work will evaluate the system on 8 benchmarks.")
        for question in ("这些结论有哪些局限？", "What are the main findings?", "还有哪些证据？"):
            result = qa.answer(doc, question, [])
            self.assertEqual(result["mode"], "insufficient")
            self.assertEqual(result["citations"], [])

    def test_specific_metric_and_missing_cost(self):
        doc = abstract("We trained a policy on 2,500 trajectories.",
                       "We evaluated the policy on 4 datasets.",
                       "We report 86% accuracy on the annotation task.")
        for question in ("用了多少个数据集？", "How many datasets were used?"):
            self.assertIn("4 datasets", qa.answer(doc, question, [])["answer"])
        for question in ("多少条轨迹？", "How many trajectories?"):
            self.assertIn("2,500 trajectories", qa.answer(doc, question, [])["answer"])
        for question in ("What was the annotation budget?", "标注预算是多少？",
                         "有多少位参与者？", "How many benchmarks were evaluated?"):
            self.assertEqual(qa.answer(doc, question, [])["mode"], "insufficient")
