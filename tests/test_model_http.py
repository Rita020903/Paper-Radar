"""Exercise the model adapter over real HTTP without any external service."""
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from radar import qa


class ModelHTTPTests(unittest.TestCase):
    def test_cited_response_and_rejected_follow_up(self):
        received = []

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                context = json.loads(payload["messages"][-1]["content"])
                received.append((self.path, self.headers.get("Authorization"), payload["model"], context))
                passage = context["passages"][0]
                quote = passage["text"] if not context["history"] else "不存在的引文"
                result = {"answer": "采用双盲测试。", "citations": [{"id": passage["id"], "quote": quote}]}
                body = json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        try:
            server = HTTPServer(("127.0.0.1", 0), Endpoint)
        except PermissionError:
            self.skipTest("Loopback sockets are disabled")
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        env = {"RADAR_BASE_URL": f"http://127.0.0.1:{server.server_port}/local/v1/",
               "RADAR_MODEL": "stub", "RADAR_API_KEY": "dummy"}
        paper = {"title": "阅读研究", "sections": [{"id": "s1", "heading": "方法", "text": "采用双盲测试。"}]}
        with patch.dict(os.environ, env, clear=True):
            question = "用了什么方法？"
            first = qa.answer(paper, question, [])
            self.assertEqual("model", first["mode"])
            self.assertEqual("采用双盲测试。", first["citations"][0]["quote"])
            history = [{"question": question, "answer": first["answer"]}]
            second = qa.answer(paper, "具体的研究方法是什么？", history)
        self.assertEqual(2, len(received))
        self.assertEqual(("/local/v1/chat/completions", "Bearer dummy", "stub"), received[0][:3])
        self.assertEqual(history, received[1][3]["history"])
        self.assertEqual("local", second["mode"])
        self.assertIn("notice", second)
        self.assertNotIn("不存在的引文", str(second))
