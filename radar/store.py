"""SQLite-backed local profiles. Callers open a short-lived connection per request."""

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from .ranking import TOPICS, apply_keywords, keywords, label, rank


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Library:
    def __init__(self, directory):
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        self.db_path = root / "radar.sqlite3"
        papers = json.loads(Path(__file__).with_name("papers.json").read_text("utf8"))
        notes = json.loads(Path(__file__).with_name("notes.en.json").read_text("utf8"))
        for p in papers:
            en = notes[p["id"]]
            p.update(summary_en=en["summary"], sections_en=en["sections"])
        self.seeds = {p["id"]: p for p in papers}
        with self.db() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS reader(
                    uid TEXT PRIMARY KEY,
                    topics TEXT NOT NULL DEFAULT '[]',
                    paused INTEGER NOT NULL DEFAULT 0,
                    cursor INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS paper(
                    uid TEXT, pid TEXT, meta TEXT NOT NULL, sections TEXT NOT NULL,
                    PRIMARY KEY(uid,pid)
                );
                CREATE TABLE IF NOT EXISTS daily(
                    uid TEXT PRIMARY KEY, enabled INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS synced(
                    uid TEXT, tag TEXT, day TEXT NOT NULL, PRIMARY KEY(uid,tag)
                );
                CREATE TABLE IF NOT EXISTS marks(
                    uid TEXT, pid TEXT, vote INTEGER NOT NULL DEFAULT 0,
                    saved INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(uid,pid)
                );
                CREATE TABLE IF NOT EXISTS turns(
                    seq INTEGER PRIMARY KEY, uid TEXT, pid TEXT, nonce TEXT,
                    payload TEXT NOT NULL, UNIQUE(uid,pid,nonce)
                );
                CREATE INDEX IF NOT EXISTS conversation ON turns(uid,pid,seq);
            """)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.db_path, timeout=8)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def identify(self, cookie):
        with self.db() as db:
            if cookie and len(cookie) == 48 and db.execute(
                    "SELECT 1 FROM reader WHERE uid=?", (cookie,)).fetchone():
                return cookie
            uid = secrets.token_hex(24)
            db.execute("INSERT INTO reader(uid) VALUES (?)", (uid,))
            return uid

    def settings(self, uid):
        with self.db() as db:
            row = db.execute("SELECT * FROM reader WHERE uid=?", (uid,)).fetchone()
            return json.loads(row["topics"]), bool(row["paused"]), row["cursor"]

    def configure(self, uid, topics, paused, terms=None, daily=False):
        if (not isinstance(topics, list) or len(topics) > len(TOPICS)
                or not all(isinstance(t, str) and t in TOPICS for t in topics)
                or not isinstance(paused, bool) or not isinstance(daily, bool)):
            raise ValueError("请选择有效主题。")
        with self.db() as db:
            tags = list(dict.fromkeys(topics)) + keywords([] if terms is None else terms)
            saved = encode(tags)
            db.execute("""UPDATE reader SET topics=?,paused=?,
                          cursor=CASE WHEN topics=? THEN cursor ELSE 0 END WHERE uid=?""",
                       (saved, int(paused), saved, uid))
            db.execute("INSERT OR REPLACE INTO daily VALUES (?,?)", (uid, daily and bool(tags)))

    def schedule(self, uid, topics):
        with self.db() as db:
            enabled = db.execute("SELECT 1 FROM daily WHERE uid=? AND enabled=1", (uid,)).fetchone()
            if not enabled:
                return False, None
            done = {r[0] for r in db.execute("SELECT tag FROM synced WHERE uid=? AND day=?",
                                            (uid, date.today().isoformat()))}
        return True, next((tag for tag in topics if tag not in done), None)

    def synced(self, uid, tag, manual):
        with self.db() as db:
            db.execute("INSERT OR REPLACE INTO synced VALUES (?,?,?)", (uid, tag, date.today().isoformat()))
            if manual:
                db.execute("UPDATE reader SET cursor=cursor+1 WHERE uid=?", (uid,))

    def add(self, uid, papers, merge_topics=False):
        added = []
        with self.db() as db:
            for p in reversed(papers):
                if p["id"] in self.seeds:
                    continue
                summary = {k: v for k, v in p.items() if k != "sections"}
                change = db.execute("INSERT OR IGNORE INTO paper VALUES (?,?,?,?)",
                                    (uid, p["id"], encode(summary), encode(p["sections"])))
                if change.rowcount:
                    added.append(p["id"])
                elif merge_topics:
                    pair = (uid, p["id"])
                    current = json.loads(db.execute(
                        "SELECT meta FROM paper WHERE uid=? AND pid=?", pair).fetchone()[0])
                    current["topics"] = list(dict.fromkeys(current["topics"] + p["topics"]))
                    db.execute("UPDATE paper SET meta=? WHERE uid=? AND pid=?",
                               (encode(current), *pair))
        return added[::-1]

    def detail(self, uid, pid):
        if pid in self.seeds:
            return self.seeds[pid]
        with self.db() as db:
            row = db.execute("SELECT * FROM paper WHERE uid=? AND pid=?", (uid, pid)).fetchone()
        if row is None:
            raise LookupError("找不到这份材料，请重新选择论文。")
        return dict(json.loads(row["meta"]), sections=json.loads(row["sections"]))

    def feedback(self, uid, pid, vote=None, saved=None):
        self.detail(uid, pid)
        if vote is not None and (type(vote) is not int or vote not in (-1, 0, 1)):
            raise ValueError("请选择有效反馈。")
        if saved is not None and not isinstance(saved, bool):
            raise ValueError("收藏状态有误。")
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO marks(uid,pid) VALUES (?,?)", (uid, pid))
            db.execute("""UPDATE marks SET vote=COALESCE(?,vote),saved=COALESCE(?,saved)
                          WHERE uid=? AND pid=?""", (vote, saved, uid, pid))

    def feed(self, uid):
        topics, paused, cursor = self.settings(uid)
        with self.db() as db:
            custom = db.execute("SELECT meta FROM paper WHERE uid=? ORDER BY rowid DESC", (uid,))
            papers = [json.loads(r[0]) for r in custom]
            marks = {r["pid"]: (r["vote"], bool(r["saved"])) for r in
                     db.execute("SELECT * FROM marks WHERE uid=?", (uid,))}
            turns = {r[0]: (r[1], r[2]) for r in db.execute(
                "SELECT pid,count(*),max(seq) FROM turns WHERE uid=? GROUP BY pid", (uid,))}
        papers.extend({k: v for k, v in p.items() if k not in {"sections", "sections_en"}} for p in self.seeds.values())
        papers = [apply_keywords(p, topics) for p in papers]
        for p in papers:
            p["vote"], p["saved"] = marks.get(p["id"], (0, False))
            p["count"], p["last"] = turns.get(p["id"], (0, 0))
        picks = rank(papers, topics, paused)
        daily, due = self.schedule(uid, topics)
        return dict(papers=papers, topics=topics, paused=paused, recommended=dict(picks),
                    daily=daily, due=due if not paused else None,
                    labels={k: label(k) for k in [*TOPICS, *topics]},
                    next_topic=topics[cursor % len(topics)] if topics and not paused else None)

    def history(self, uid, pid):
        with self.db() as db:
            rows = db.execute("""SELECT payload FROM turns WHERE uid=? AND pid=?
                                 ORDER BY seq DESC LIMIT 60""", (uid, pid))
            return [json.loads(r[0]) for r in rows][::-1]

    def cached(self, uid, pid, nonce):
        with self.db() as db:
            row = db.execute("SELECT payload FROM turns WHERE uid=? AND pid=? AND nonce=?",
                             (uid, pid, nonce)).fetchone()
            return json.loads(row[0]) if row else None

    def record(self, uid, pid, nonce, turn):
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO turns(uid,pid,nonce,payload) VALUES (?,?,?,?)",
                       (uid, pid, nonce, encode(turn)))
        return self.cached(uid, pid, nonce)

    def clear(self, uid, pid, remove=False):
        if remove and pid in self.seeds:
            raise ValueError("内置选读可清空对话，不能删除。")
        with self.db() as db:
            db.execute("DELETE FROM turns WHERE uid=? AND pid=?", (uid, pid))
            if remove:
                db.execute("DELETE FROM paper WHERE uid=? AND pid=?", (uid, pid))
                db.execute("DELETE FROM marks WHERE uid=? AND pid=?", (uid, pid))
