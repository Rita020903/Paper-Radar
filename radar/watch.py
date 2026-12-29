"""One opt-in daily watch per local reader. No remote push or credential storage."""
from datetime import datetime, timedelta
from threading import Event, Thread
import json

from . import agent
from .store import encode


def setup(db):
    with db.db() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS watch(
              uid TEXT PRIMARY KEY, goal TEXT NOT NULL, lang TEXT NOT NULL,
              revision INTEGER NOT NULL DEFAULT 1, day TEXT DEFAULT '', retry TEXT DEFAULT '',
              result TEXT DEFAULT '', failed INTEGER DEFAULT 0);
        """)


def read(db, uid):
    with db.db() as con:
        row = con.execute("SELECT * FROM watch WHERE uid=?",(uid,)).fetchone()
    if not row or not row['goal']:
        return None
    return dict(query=row['goal'],lang=row['lang'],day=row['day'],failed=bool(row['failed']),
                term=agent.source_term(agent.split_years(row['goal'])[0]),
                result=json.loads(row["result"]) if row["result"] else None)


def configure(db, uid, goal, lang):
    if lang not in ('zh','en') or len(goal)>240 or (goal and not agent.split_years(goal)[0]):
        raise ValueError("Choose a topic for the daily watch.")
    with db.db() as con:
        con.execute("""INSERT INTO watch(uid,goal,lang) VALUES (?,?,?)
                       ON CONFLICT(uid) DO UPDATE SET goal=excluded.goal, lang=excluded.lang,
                       revision=revision+1, day='', retry='', result='', failed=0""",(uid,goal,lang))
    return read(db,uid)


def tick(db, now):
    today=now.date().isoformat()
    stamp=now.isoformat()
    with db.db() as con:
        jobs=con.execute("SELECT * FROM watch WHERE goal<>'' AND day<>? AND retry<=?",(today,stamp)).fetchall()
    for row in jobs:
        uid,rev=row['uid'],row['revision']
        with db.db() as con:
            if not con.execute("""UPDATE watch SET retry=? WHERE uid=? AND revision=?
                                  AND day<>? AND retry<=?""",
                               ((now+timedelta(minutes=30)).isoformat(),uid,rev,today,stamp)).rowcount:
                continue
        try:
            report=agent.run(db,uid,row['goal'],row['lang'],live=True,fresh_only=True)
            failed=any(s.get("outcome")=="unavailable" for s in report["steps"])
        except Exception:
            # A single source failure must not terminate other readers' watches.
            failed=True
        with db.db() as con:
            if failed:
                con.execute("UPDATE watch SET failed=1 WHERE uid=? AND revision=?",(uid,rev))
            else:
                # Keep IDs and trace only. Deleting a source must also remove its quotes.
                for paper in report['picks']:
                    paper.pop('citation',None)
                con.execute("UPDATE watch SET result=?, day=?, failed=0,retry='' WHERE uid=? AND revision=?",
                            (encode(report),today,uid,rev))


class Scheduler:
    def __init__(self, db):
        setup(db)
        self.stop = Event()

        def poll():
            while not self.stop.is_set():
                tick(db,datetime.now())
                self.stop.wait(60)
        self.worker=Thread(target=poll,daemon=True)

    def start(self):
        self.worker.start()
