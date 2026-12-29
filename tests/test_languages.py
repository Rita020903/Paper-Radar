import tempfile
import unittest
from unittest.mock import patch

from radar import qa
from radar.store import Library


@patch.dict("os.environ", {"RADAR_MODEL": ""})
class LanguageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.papers = Library(folder.name).seeds

    def test_starters_retrieve_the_right_english_section(self):
        questions = ("What problem does this paper address?", "What method did the authors use?",
                     "What are the main findings?", "What are the limitations of these findings?")
        for key, paper in self.papers.items():
            self.assertEqual(len(paper["sections_en"]), len(questions))
            for question, section in zip(questions, paper["sections_en"]):
                with self.subTest(paper=key, question=question):
                    result = qa.answer(paper, question, [])
                    self.assertEqual(result["mode"], "local")
                    citation = result["citations"][0]
                    self.assertEqual(citation["id"], section["id"])
                    self.assertIn(citation["quote"], section["text"])
                    self.assertNotRegex(result["answer"], r"[\u3400-\u9fff]")

    def test_follow_up_and_language_change(self):
        paper = self.papers["checklist"]
        question = "What are the main findings?"
        turn = dict(qa.answer(paper, question, []), question=question)
        answer = qa.answer(paper, "What numbers support this?", [turn])["answer"]
        for figure in ("13.5", "5.8"):
            self.assertIn(figure, answer)
        zh = qa.answer(paper, "用的是什么方法？", [turn])
        self.assertIn(zh["citations"][0]["quote"], paper["sections"][1]["text"])
