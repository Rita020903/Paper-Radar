"""Exercise the live runner with a stub transport. No authorized service needed."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

import evaluate_model as runner
from radar import qa


def answer(number, section, quote):
    return {"answer": str(number), "citations": [{"id": section, "quote": quote}]}


class ModelEvaluationTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"RADAR_MODEL": "private-id", "RADAR_API_KEY": "secret-fixture",
                                     "RADAR_BASE_URL": "https://private.invalid/v1"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_preview_cannot_contact_provider_and_missing_model_fails_closed(self):
        with patch.object(qa, "_complete") as send, redirect_stdout(StringIO()) as output:
            self.assertEqual(runner.main(["--json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["requests"], 0)
            with patch.dict(os.environ, {}, clear=True), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    runner.main(["--live"])
                self.assertEqual(error.exception.code, 2)
            send.assert_not_called()

    def test_controlled_pairs_use_the_real_validator_and_context(self):
        selected = runner.cases()[:6]
        payloads = []

        def send(payload):
            data = json.loads(payload["messages"][-1]["content"])
            payloads.append(data)
            case = selected[len(payloads) - 1]
            quote = next(p["text"] for p in data["passages"] if p["id"] == case.section
                         and case.expected in qa._numbers(p["text"]))
            return answer(case.expected, case.section, quote)

        with patch.object(qa, "_complete", side_effect=send):
            report = runner.evaluate(selected)
        self.assertEqual(report["outcomes"], {"correct_answer": 6})
        self.assertEqual(payloads[2]["title"], payloads[3]["title"])
        self.assertEqual(payloads[2]["question"], payloads[3]["question"])
        self.assertNotEqual(payloads[2]["passages"], payloads[3]["passages"])
        self.assertEqual(payloads[4]["question"], payloads[5]["question"])
        self.assertNotEqual(payloads[4]["history"], payloads[5]["history"])
        for marker in ("private-id", "private.invalid", "secret-fixture", "synthetic", "录制"):
            self.assertNotIn(marker, json.dumps(report, ensure_ascii=False).lower())

    def test_provider_failure_stops_early_and_is_redacted(self):
        with patch.object(qa, "_complete", side_effect=TimeoutError("secret-fixture")) as send, \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(runner.main(["--live", "--json"]), 1)
        self.assertNotIn("secret-fixture", output.getvalue())
        send.assert_called_once()
        report = json.loads(output.getvalue())
        self.assertEqual(report["outcomes"], {"provider_error": 1})
        self.assertEqual(report["attempted"], 1)
        self.assertEqual(report["planned"], 8)
        self.assertEqual(report["groups"]["history"]["attempted"], 0)

    def test_fallback_or_true_but_irrelevant_evidence_cannot_pass(self):
        tests = [
            (0, {"answer": "", "citations": []}, "unwarranted_abstention"),
            (0, answer("3670", "s2", "invented text"), "invalid_evidence"),
            (0, {"irrelevant": "not JSON contract"}, "invalid_format"),
            (0, answer("931", "s2", "931 camera wearers"), "wrong_value"),
            (6, answer("931", "s2", "931 camera wearers"), "blocked_claim"),
            (6, {"answer": "", "citations": []}, "correct_abstention"),
            (7, {"answer": "", "citations": []}, "correct_abstention"),
        ]
        for index, response, outcome in tests:
            with self.subTest(outcome), patch.object(qa, "_complete", return_value=response):
                row = runner.measure(runner.cases()[index])
                self.assertEqual(row["outcome"], outcome)
                self.assertEqual(row["passed"], outcome == "correct_abstention")
        self.assertEqual(runner.grade(runner.cases()[-1], "answer", {"mode": "model"}), "unsupported_claim")
        self.assertEqual(runner.grade(runner.cases()[-1], "abstention",
                                     {"mode": "local", "citations": []}), "unsafe_fallback")

    def test_one_call_writes_only_non_sensitive_fields(self):
        with patch.object(qa, "_complete", return_value=answer("3,670", "s2", "3,670 hours")) as send, \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(runner.main(["--live", "--limit", "1", "--json"]), 0)
        send.assert_called_once()
        self.assertNotIn("3,670", output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["planned"], 1)
