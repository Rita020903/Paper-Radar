"""Single-machine web server. Only the static allowlist and JSON endpoints are exposed."""
import json
import re
import secrets
import threading
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import agent, brief, qa, sources, watch
from .ranking import TOPICS, apply_keywords, query_for
from .store import Library, encode

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/brief.js": ("brief.js", "text/javascript"),
    "/brief.css": ("brief.css", "text/css"),
    "/language.js": ("language.js", "text/javascript"),
    "/language.css": ("language.css", "text/css"),
    "/en.js": ("en.js", "text/javascript"),
    "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/logo.svg": ("logo.svg", "image/svg+xml")}
MAX_BODY = 1_200_000


def string(value, limit, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise ValueError(f"输入为空或长度超过 {limit} 个字符。")
    return value.strip()


class RadarServer(ThreadingHTTPServer):
    def __init__(self, port, directory):
        self.library = Library(directory)
        # Serialize requests for the same conversation without holding a DB transaction.
        self.locks = [threading.Lock() for _ in range(64)]
        super().__init__(("127.0.0.1", port), Handler)
        self.cookie = f"paper_radar_{self.server_port}"
        self.scheduler = watch.Scheduler(self.library)
        self.scheduler.start()

    def server_close(self):
        if hasattr(self, "scheduler"):
            self.scheduler.stop.set()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    server_version = "PaperRadar"
    sys_version = ""

    def log_message(self, *args):
        # Avoid logging queries or paper identifiers.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def reply(self, status, obj, mime="application/json"):
        body = obj if isinstance(obj, bytes) else encode(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if getattr(self, "new_cookie", None):
            self.send_header("Set-Cookie", self.new_cookie)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def dispatch(self):
        try:
            host = self.headers.get("Host", "").lower()
            if host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
                return self.reply(403, {"error": "只接受本机访问。"})
            path = urlsplit(self.path)
            if self.command == "GET" and path.path in ASSETS:
                name, mime = ASSETS[path.path]
                return self.reply(200, (STATIC / name).read_bytes(), mime)
            if not path.path.startswith("/api/"):
                return self.reply(404, {"error": "Not found"})
            if self.headers.get("X-Paper-Radar") != "1" or self.headers.get(
                    "Origin", "http://" + host) != "http://" + host:
                return self.reply(403, {"error": "请从本地应用发起请求。"})
            if self.command == "POST":
                if self.headers.get_content_type() != "application/json":
                    return self.reply(415, {"error": "请使用 JSON。"})
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= MAX_BODY:
                    return self.reply(413, {"error": "文件或请求过大。"})
                data = json.loads(self.rfile.read(size).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("无效的 JSON 对象。")
            else:
                data = {k: v[0] for k, v in parse_qs(path.query).items()}
            self.db = self.server.library
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            old = cookies[self.server.cookie].value if self.server.cookie in cookies else ""
            self.uid = self.db.identify(old)
            if self.uid != old:
                self.new_cookie = (f"{self.server.cookie}={self.uid}; HttpOnly; "
                                   "SameSite=Strict; Path=/; Max-Age=31536000")
            result = self.api(path.path[5:], data)
            if result is None:
                return self.reply(404, {"error": "Not found"})
            self.reply(200, result)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except (UnicodeError, json.JSONDecodeError, CookieError, RecursionError):
            self.reply(400, {"error": "请求格式无效。"})
        except (ValueError, LookupError) as exc:
            self.reply(400, {"error": str(exc)[:280]})
        except Exception as exc:
            print("Request error:", type(exc).__name__, flush=True)
            self.reply(500, {"error": "本地服务无法完成操作。请检查数据目录和运行环境。"})

    def feed(self):
        return dict(self.db.feed(self.uid), model=qa.model_enabled())

    def api(self, route, data):
        db, uid = self.db, self.uid
        if self.command == "GET":
            if route == "feed":
                return self.feed()
            if route == "watch":
                return {"watch":watch.read(db,uid)}
            if route == "detail":
                pid = string(data.get("id"), 160)
                paper = apply_keywords(db.detail(uid, pid), db.settings(uid)[0])
                return dict(paper=paper, history=db.history(uid, pid))
            return None
        if route == "agent":
            return agent.run(db,uid,string(data.get("query",""),240,True),data.get("lang","en"),
                             day=data.get("day",0),live=data.get("live",False),plan=data.get("plan",False))
        if route == "watch":
            goal = string(data.get("query"),240,True)
            return {"watch":watch.configure(db,uid,goal,data.get("lang","en"))}
        if route == "brief":
            return brief.scan(db, uid, string(data.get("query", ""), 240, True), data.get("lang", "en"))
        if route == "compare":
            return brief.compare(db, uid, data.get("ids"), string(data.get("question"), 240))
        if route == "settings":
            db.configure(uid, data.get("topics"), data.get("paused", False),
                         data.get("keywords", []), data.get("daily", False))
            return self.feed()
        if route == "search":
            papers = sources.search(string(data.get("query"), 300))
            added = db.add(uid, papers)
            return dict(feed=self.feed(), added=added, matched=[p["id"] for p in papers])
        if route in {"sync", "daily"}:
            # Check consent and the local calendar again after any other tab finishes.
            with self.server.locks[hash((uid, "subscriptions")) % len(self.server.locks)]:
                topics, paused, cursor = db.settings(uid)
                if route == "daily":
                    _, tag = db.schedule(uid, topics)
                    if paused or not tag:
                        return dict(feed=self.feed(), added=[], matched=[])
                elif not topics or paused:
                    raise ValueError("请先选择关注的方向并恢复推荐。")
                else:
                    tag = topics[cursor % len(topics)]
                papers = sources.search(query_for(tag))
                for p in papers:
                    p["topics"] = list(dict.fromkeys([tag, *p["topics"]]))
                added = db.add(uid, papers, merge_topics=True)
                db.synced(uid, tag, manual=route == "sync")
            return dict(feed=self.feed(), added=added, matched=[p["id"] for p in papers])
        if route == "import":
            topics = data.get("topics")
            if not (isinstance(topics, list) and 1 <= len(topics) <= len(TOPICS)
                    and all(isinstance(t, str) and t in TOPICS for t in topics)):
                raise ValueError("请至少选择一个有效主题。")
            paper = sources.from_text(string(data.get("title"), 300), string(data.get("text"), 200000),
                                      list(dict.fromkeys(topics)), string(data.get("source", ""), 500, True))
            year = data.get("year", 0)
            if type(year) is not int or year and not 1900 <= year <= 2099:
                raise ValueError("Year must be between 1900 and 2099.")
            if year:
                paper["year"] = year
                paper["id"] += "-" + str(year)
            added = db.add(uid, [paper])
            return dict(feed=self.feed(), added=added, id=paper["id"])
        if route not in {"feedback", "clear", "delete", "chat", "full"}:
            return None
        pid = string(data.get("id"), 160)
        if route == "feedback":
            db.feedback(uid, pid, data.get("vote"), data.get("saved"))
            return self.feed()
        if route == "full":
            paper = sources.full_text(db.detail(uid, pid))
            year = data.get("year", 0)
            if type(year) is not int or year and not 1900 <= year <= 2099:
                raise ValueError("Year must be between 1900 and 2099.")
            if year:
                paper["year"] = year
                paper["id"] += "-" + str(year)
            added = db.add(uid, [paper])
            return dict(feed=self.feed(), added=added, id=paper["id"])
        lock = self.server.locks[hash((uid, pid)) % len(self.server.locks)]
        with lock:
            paper = db.detail(uid, pid)
            if route in {"clear", "delete"}:
                db.clear(uid, pid, remove=route == "delete")
                return self.feed()
            question = string(data.get("question"), 800)
            nonce = data.get("nonce", secrets.token_hex(12))
            if not isinstance(nonce, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", nonce):
                raise ValueError("问题标识无效。")
            previous = db.cached(uid, pid, nonce)
            if previous is not None:
                if previous["question"] != question:
                    raise ValueError("问题标识已被使用。")
                return previous
            result = qa.answer(paper, question, db.history(uid, pid)[-5:])
            return db.record(uid, pid, nonce, dict(result, question=question))
