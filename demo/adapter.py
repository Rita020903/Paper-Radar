"""Paper Radar online demo. Reading, ranking and Q&A stay inside this tab."""
import json
import os
from threading import Lock

from radar.store import Library


class DemoLibrary(Library):
    def configure(self, uid, topics, paused, terms=None, daily=False):
        super().configure(uid, topics, paused, terms, daily=False)

    def feed(self, uid):
        # The offline library has no scheduled refresh.
        return dict(super().feed(uid), next_topic=None)


def make_store(root):
    os.environ.pop("RADAR_MODEL", None)
    return DemoLibrary(root)


def configure(app):
    app.library = app.store
    app.locks = [Lock()]
    app.request_header = "X-Paper-Radar"
    # Reuse the same reader inside this tab. No browser cookies are needed.
    app.cookie = "reader"
    app.session_cookie = app.cookie + "=" + app.library.identify("")


def handle(method, path, params, body):
    if path == "/api/agent":
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or data.get("plan") or data.get("live"):
            return 403, "application/json", b'{"error":"This demo runs offline."}'
        return None
    if path in {"/api/search", "/api/sync", "/api/daily", "/api/full"}:
        message = "Use the local app for live arXiv access. 请在本机版中使用 arXiv 联网检索。"
        return 403, "application/json", json.dumps({"error": message}).encode()
    # New server actions must be checked before being exposed in the demo.
    if path not in {
        "/api/brief", "/api/compare", "/api/feed", "/api/detail", "/api/settings", "/api/feedback", "/api/chat",
        "/api/clear", "/api/delete", "/api/import",
    }:
        return 404, "application/json", b'{"error":"Unknown demo route"}'
    return None
