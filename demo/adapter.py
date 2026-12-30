"""Online demo. Only an explicit public search crosses the tab boundary."""
import json
import os
import re
from threading import Lock

from radar import agent, qa, sources
from radar.constraints import eligible, split_years
from radar.ranking import TOPICS, query_for
from radar.store import Library


class DemoLibrary(Library):
    def configure(self, uid, topics, paused, terms=None, daily=False):
        super().configure(uid, topics, paused, terms, daily=False)


def make_store(root):
    os.environ.pop("RADAR_MODEL", None)
    return DemoLibrary(root)


def configure(app):
    global db, reader
    app.library = db = app.store
    app.locks = [Lock()]
    app.request_header = "X-Paper-Radar"
    app.cookie = "reader"
    reader = db.identify("")
    app.session_cookie = app.cookie + "=" + reader


def accept(item):
    """Rebuild only the expected arXiv fields. No remote links or markup trusted."""
    pid = item["arxiv_id"]
    if not re.fullmatch(sources._ID, pid):
        raise ValueError()
    title, authors, summary = item["title"], item["authors"], item["summary"]
    if not (sources._valid_text(title, 2000) and sources._valid_text(summary, 30000)
            and isinstance(authors, str) and len(authors) <= 50000):
        raise ValueError()
    year = item["year"]
    if type(year) is not int or year != 0 and not 1900 <= year <= 2099:
        raise ValueError()
    tags = sources._topics(title+" "+summary+" "+str(item.get("categories", ""))[:2000])
    tags = list(dict.fromkeys(t for t in item.get("topics", []) + tags if t in TOPICS))
    if len(tags)>1 and "other" in tags:
        tags.remove("other")
    return dict(id=sources._slug(pid), arxiv_id=pid, title=title, authors=authors, year=year,
                scope="abstract", source="https://arxiv.org/abs/"+pid, venue="arXiv", summary=summary,
                topics=tags or ["other"], sections=[dict(id="s1", heading="Abstract", text=summary)])


def abstract_match(paper, phrase):
    """Locate a topic in the body. Title hits, category searches and ID lookups
    can still be useful reading suggestions without any matching sentence."""
    if not phrase or phrase.lower().startswith("cat:") or re.fullmatch(sources._ID, phrase):
        return None
    sections = paper["sections"]
    # Do not let a title match lower the required term coverage of the body.
    match = qa.best_citation(dict(scope="abstract", sections=sections), phrase)
    if match and any(s["id"] == match["id"] and s["heading"] == match["heading"]
                     and match["quote"] and match["quote"] in s["text"] for s in sections):
        return match
    return None


def ranked(feed, ids, phrase, read=None):
    """Stable, reversible personalization inside the actual arXiv result set."""
    lookup = {p["id"]:p for p in feed["papers"] if p["scope"] == "abstract"}
    batch = [lookup[i] for i in dict.fromkeys(ids) if i in lookup]
    interests = set() if feed["paused"] else set(feed["topics"])
    votes = [] if feed["paused"] else [p for p in feed["papers"] if p["vote"]]

    # Fetch the saved source when running the public adapter. Tests and
    # product replays can pass an in-memory batch of abstract records.
    def snapshot(p):
        return read(p["id"]) if read else {"sections": [dict(id="s1", heading="Abstract", text=p["summary"])]}
    matches = {p["id"]: abstract_match(snapshot(p), phrase) for p in batch}

    def score(p):
        signals = [v["vote"] for v in votes if set(v["topics"]) & set(p["topics"])]
        preference = (0 if feed["paused"] else 3*p["vote"]) + min(2, len(interests.intersection(p["topics"])))
        # Inside one result set, favor direct matches over weaker metadata
        # matches, but respect deliberate ratings. Pausing restores source order.
        return 0 if feed["paused"] else (int(bool(matches[p["id"]])) + preference + sum(signals)/(len(signals)+2))

    picks = []
    for p in sorted(batch,key=score,reverse=True)[:3]:
        picks.append(dict(id=p["id"],tags=p["topics"],keywords=[],
                          interests=[tag for tag in p["topics"] if tag in interests],
                          citation=matches[p["id"]]))
    steps = [dict(tool="scope",lower=0,upper=9999,fact=False),
             dict(tool="arxiv",term=phrase,found=len(batch),added=0),
             dict(tool="personal",found=len(votes),topics=len(interests)),
             dict(tool="locate",found=sum(bool(p["citation"]) for p in picks),total=len(picks))]
    return dict(picks=picks,steps=steps,matched=len(batch),scanned=len(batch),excluded=[],
                status="ready" if picks else "empty",added=0,day=0,fact=False)


def web_action(route, data):
    if route == "/api/web-query":
        if data.get("sync"):
            tag = db.feed(reader)["next_topic"]
            if not tag:
                raise ValueError()
            return dict(query=query_for(tag),tag=tag)
        phrase = data["query"].strip()
        if not sources._valid_text(phrase,300):
            raise ValueError()
        identifier = sources._identifier(phrase)
        if identifier:
            return dict(query=identifier)
        phrase, lower, upper = split_years(phrase)
        if not phrase:
            raise ValueError()
        # Preserve free-form English search phrases, legacy identifiers and links.
        if re.search(r"[\u4e00-\u9fff]",phrase):
            phrase = agent.source_term(phrase)
        if (lower,upper)!=(0,9999):
            return dict(query=phrase,bounds=[lower,upper])
        return dict(query=phrase)
    if route == "/api/web-rank":
        if not isinstance(data["ids"],list) or len(data["ids"])>8:
            raise ValueError()
        phrase = data["query"]
        if not sources._valid_text(phrase, 300):
            raise ValueError()
        return ranked(db.feed(reader), data["ids"], phrase.strip(), lambda pid: db.detail(reader, pid))
    items = data["papers"]
    if not isinstance(items,list) or len(items)>8:
        raise ValueError()
    papers = [accept(p) for p in items]
    bounds = data.get("bounds")
    if bounds:
        if not isinstance(bounds,list) or len(bounds)!=2 or any(type(v) is not int for v in bounds):
            raise ValueError()
        papers = [paper for paper in papers if eligible(paper,*bounds)]
    tag = data.get("tag")
    if tag:
        if db.feed(reader)["next_topic"] != tag:
            raise ValueError()
        for p in papers:
            p["topics"] = list(dict.fromkeys([tag,*p["topics"]]))
    added = db.add(reader,papers,merge_topics=True)
    if tag:
        db.synced(reader,tag,manual=True)
    return dict(added=added,matched=[p["id"] for p in papers],feed=dict(db.feed(reader),model=False))


def handle(method, path, params, body):
    if path in {"/api/web-add","/api/web-rank","/api/web-query","/api/agent"}:
        try:
            if method!="POST" or len(body)>1200000:
                raise ValueError()
            data = json.loads(body)
            if not isinstance(data,dict):
                raise ValueError()
            if path=="/api/agent":
                if data.get("plan") or data.get("live"):
                    return 403, "application/json", b'{"error":"Use the arXiv tab for live search."}'
                return None
            reply = web_action(path,data)
            return 200, "application/json", json.dumps(reply,ensure_ascii=False).encode()
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
            return 400, "application/json", b'{"error":"Invalid search data."}'
    if path not in {
        "/api/brief", "/api/compare", "/api/feed", "/api/detail", "/api/settings", "/api/feedback", "/api/chat",
        "/api/clear", "/api/delete", "/api/import",
    }:
        return 404, "application/json", b'{"error":"Unknown demo route"}'
    return None
