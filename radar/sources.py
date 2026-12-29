"""Public arXiv metadata, optional article text, and offline text imports.

https://info.arxiv.org/help/api/user-manual.html
https://info.arxiv.org/help/api/tou.html
https://info.arxiv.org/about/accessible_HTML.html
"""

import hashlib
import http.client
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import math
import re
import threading
import time
from urllib.parse import urlencode
import xml.etree.ElementTree as ET


class SourceError(ValueError):
    """An import failed and the message can be shown in the reader."""


_ATOM = "{http://www.w3.org/2005/Atom}"
_ID = (
    r"(?:[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}"
    r"|[A-Za-z][A-Za-z-]{0,30}(?:\.[A-Za-z]{2})?/[0-9]{7})"
    r"(?:v[1-9][0-9]{0,5})?"
)
_URL = re.compile(
    rf"(?i:(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|html|pdf)/)"
    rf"({_ID})(?:\.pdf)?/?(?:[?#]\S*)?"
)
_TERMS = {
    "vision": r"cs\.CV|\b(?:vision|images?|video|visual|multimodal)\b|视觉|图像|视频",
    "language": r"cs\.CL|\b(?:language|llms?|nlp|linguistic|translation)\b|语言|翻译",
    "evaluation": r"\b(?:benchmarks?|evaluation|evaluating|metrics?)\b|评测|评估|基准",
    "datasets": r"\b(?:data[ -]?sets?|corpus|corpora)\b|数据集|语料",
    "agents": r"\b(?:agents?|agentic|tool use|tool calling)\b|智能体|工具调用",
    "audio": r"cs\.SD|eess\.AS|\b(?:speech|audio|acoustic|music)\b|语音|音频",
    "robotics": r"cs\.RO|\b(?:robots?|robotics?|embodied)\b|机器人|具身",
}
_UNAVAILABLE = "这篇论文暂时没有可读的 HTML 正文。可继续阅读摘要，或粘贴自己有权使用的原文。"
_LOCK = threading.Lock()
_NEXT = {}


def _cooldown(header):
    value = (header or "").strip()
    if re.fullmatch(r"[0-9]{1,9}", value):
        return max(60, int(value))
    try:
        return max(60, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (TypeError, ValueError, OSError, OverflowError):
        return 60


def _limited(seconds):
    return SourceError(f"arXiv 正在限流，请至少等 {math.ceil(seconds)} 秒后重试。已保存的论文可离线阅读。")


def _clean(value: str) -> str:
    return " ".join(value.split())


def _valid_text(value: str, limit: int) -> bool:
    return (isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())
            and not re.search(r"[\x00\ud800-\udfff]", value))


def _topics(content: str) -> list[str]:
    return [name for name, pattern in _TERMS.items() if re.search(pattern, content, re.I)] or ["other"]


def _section(index: int, heading: str, text: str) -> dict:
    return {"id": f"s{index}", "heading": heading, "text": text}


def _download(*, params: dict | None = None, article: str = "") -> str:
    """Construct both destinations internally. HTTPSConnection never follows redirects."""
    if params is not None:
        host, path = "export.arxiv.org", "/api/query?" + urlencode(params)
        delay, size, accept = 3, 2_000_000, "application/atom+xml"
    elif isinstance(article, str) and re.fullmatch(_ID, article):
        host, path = "arxiv.org", "/html/" + article
        delay, size, accept = 15, 8_000_000, "text/html"
    else:
        raise SourceError("无法识别 arXiv 编号。")

    # One process-wide connection at a time. Respect the API and HTML pacing
    # independently. Don't queue unbounded requests from concurrent tabs.
    if not _LOCK.acquire(timeout=5):
        raise SourceError("正在访问 arXiv，请稍后重试。")
    try:
        wait = _NEXT.get(host, 0) - time.monotonic()
        if wait > delay:
            raise _limited(wait)
        if wait > 0:
            time.sleep(wait)
        start = time.monotonic()
        _NEXT[host] = start + delay
        conn = http.client.HTTPSConnection(host, timeout=10)
        try:
            conn.request("GET", path, headers={"Accept": accept, "User-Agent": "PaperRadar/1.0"})
            with conn.getresponse() as response:
                if response.status == 429:
                    seconds = _cooldown(response.getheader("Retry-After"))
                    _NEXT[host] = time.monotonic() + seconds
                    raise _limited(seconds)
                if response.status != 200:
                    if article and response.status in (301, 302, 303, 307, 308, 404, 410):
                        raise SourceError(_UNAVAILABLE)
                    raise SourceError(f"arXiv 返回 HTTP {response.status}，请稍后重试或粘贴原文。")
                body = bytearray()
                while len(body) <= size:
                    if time.monotonic() - start > 25:
                        raise TimeoutError
                    chunk = response.read1(min(65536, size + 1 - len(body)))
                    if not chunk:
                        if response.length:
                            raise SourceError("arXiv 响应不完整，请稍后重试。")
                        return body.decode("utf-8-sig")
                    body.extend(chunk)
                raise SourceError("arXiv 返回的文档过大，请改为粘贴相关段落。")
        finally:
            conn.close()
    except (http.client.HTTPException, OSError) as exc:
        raise SourceError("暂时无法连接 arXiv。请检查网络，或离线粘贴原文继续阅读。") from exc
    except UnicodeDecodeError as exc:
        raise SourceError("无法读取 arXiv 响应的文本编码，请稍后重试。") from exc
    finally:
        _LOCK.release()


def _identifier(query: str) -> str:
    match = _URL.fullmatch(query)
    if match:
        return match[1]
    cleaned = re.sub(r"(?i)^arxiv:\s*", "", query)
    if re.fullmatch(_ID, cleaned):
        return cleaned
    if cleaned != query or "://" in query or query.startswith("//") or "arxiv.org" in query.lower():
        raise SourceError("请输入 arXiv 论文链接、编号或关键词。其他网站的论文可粘贴原文。")
    return ""


def _slug(identifier: str) -> str:
    return "arxiv-" + re.sub(r"[./]", "-", identifier)


def _metadata(xml: str, requested: str, limit: int) -> list[dict]:
    if re.search(r"<!DOCTYPE|<!ENTITY", xml, re.I):
        raise SourceError("arXiv 返回了不受支持的 XML 声明。")
    try:
        feed = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise SourceError("无法解析 arXiv 数据，请稍后重试。") from exc
    if feed.tag != _ATOM + "feed":
        raise SourceError("arXiv 未返回论文列表，请稍后重试。")

    papers = {}
    for entry in feed.findall(_ATOM + "entry"):
        match = _URL.fullmatch(entry.findtext(_ATOM + "id", "").strip())
        title = _clean(entry.findtext(_ATOM + "title", ""))
        abstract = _clean(entry.findtext(_ATOM + "summary", ""))
        if not match or not title or not abstract:
            raise SourceError("arXiv 返回的论文信息不完整，请检查编号或关键词。")
        identifier = match[1]
        if requested and requested not in (identifier, re.sub(r"v\d+$", "", identifier)):
            raise SourceError("arXiv 返回的论文与请求的编号或版本不符。")
        authors = [_clean(a.text) for a in entry.findall(f"{_ATOM}author/{_ATOM}name") if a.text]
        categories = " ".join(c.get("term", "") for c in entry.findall(_ATOM + "category"))
        year = entry.findtext(_ATOM + "published", "")[:4]
        papers[identifier] = {
            "id": _slug(identifier), "arxiv_id": identifier, "title": title,
            "authors": ", ".join(authors), "year": int(year) if re.fullmatch("[0-9]{4}", year) else 0,
            "venue": "arXiv", "source": "https://arxiv.org/abs/" + identifier,
            "scope": "abstract", "topics": _topics(f"{categories} {title} {abstract}"),
            "sections": [_section(1, "Abstract", abstract)], "summary": abstract,
        }
        if len(papers) >= limit:
            break
    return list(papers.values())


def search(query: str, limit: int = 8) -> list[dict]:
    """Find one version or the newest papers mentioning an exact phrase or category."""
    if not _valid_text(query, 300):
        raise SourceError("请输入 1 至 300 个字符的关键词、arXiv 编号或链接。")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise SourceError("每次可查询 1 至 20 篇论文。")
    query = _clean(query)
    identifier = _identifier(query)
    if identifier:
        params = {"id_list": identifier}
    else:
        phrase = _clean(query.replace('"', " "))
        if not phrase:
            raise SourceError("请输入有意义的关键词。")
        field = re.fullmatch(r"cat:[A-Za-z-]+(?:\.[A-Za-z]{2})?", phrase)
        params = {
            "search_query": phrase if field else f'all:"{phrase}"',
            "start": 0, "max_results": limit, "sortBy": "submittedDate", "sortOrder": "descending",
        }
    return _metadata(_download(params=params), identifier, 1 if identifier else limit)


class _Article(HTMLParser):
    """Read article headings and prose. Exclude site chrome, MathML duplicates and references."""

    _void = set("area base br col embed hr img input link meta param source track wbr".split())
    _skip = set("nav header footer script style noscript svg form button aside template".split())
    _skip_classes = {"ltx_bibliography", "ltx_authors", "ltx_TOC", "ltx_page_header", "ltx_page_footer"}
    _headings = {"h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.inside = False
        self.skip = []
        self.tag = ""
        self.buffer = []
        self.heading = "正文"
        self.paragraphs = []
        self.sections = []

    def _flush(self):
        if self.paragraphs:
            self.sections.append(_section(len(self.sections) + 1, self.heading, "\n\n".join(self.paragraphs)))
            self.paragraphs.clear()

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            self.inside = True
        if not self.inside:
            return
        if tag in self._void:
            if tag == "br" and self.tag and not self.skip:
                self.buffer.append(" ")
            return
        fields = dict(attrs)
        classes = set((fields.get("class") or "").split())
        if self.skip or tag in self._skip or classes & self._skip_classes or "hidden" in fields:
            self.skip.append(tag)
        elif tag == "math":
            if self.tag:
                self.buffer.append(fields.get("alttext") or " [公式] ")
            self.skip.append(tag)
        elif tag == "p" or tag in self._headings:
            self.tag = tag
            self.buffer = []

    def handle_data(self, data):
        if self.tag and not self.skip:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
        elif tag == "article":
            self._flush()
            self.inside = False
        elif tag == self.tag:
            value = _clean("".join(self.buffer))
            self.tag = ""
            if value and tag == "p":
                self.paragraphs.append(value)
            elif value:
                self._flush()
                self.heading = value


def full_text(paper: dict) -> dict:
    """Import an arXiv HTML prose snapshot with its own ID. Never dereference paper['source']."""
    identifier = paper.get("arxiv_id") if isinstance(paper, dict) else None
    if (not isinstance(identifier, str) or not re.fullmatch(_ID, identifier)
            or paper.get("scope") != "abstract" or paper.get("id") != _slug(identifier)
            or paper.get("source") != "https://arxiv.org/abs/" + identifier):
        raise SourceError("仅支持从 arXiv 检索到的摘要导入 HTML 正文。")
    parser = _Article()
    try:
        parser.feed(_download(article=identifier))
        parser.close()
    except (AssertionError, RecursionError) as exc:
        raise SourceError(_UNAVAILABLE) from exc
    # A status page or abstract by itself is not a body-text snapshot.
    if parser.inside or not any(
        s["heading"].lower().rstrip(":：") not in ("正文", "abstract", "摘要")
        for s in parser.sections
    ):
        raise SourceError(_UNAVAILABLE)
    return {**paper, "id": paper["id"] + "-full", "scope": "full",
            "source": "https://arxiv.org/html/" + identifier, "sections": parser.sections}


def from_text(title: str, text: str, topics: list[str], source: str = "") -> dict:
    """Import plain text locally. A citation is optional and is never fetched."""
    if not _valid_text(title, 300):
        raise SourceError("请输入 1 至 300 个字符的标题。")
    if not _valid_text(text, 200_000):
        raise SourceError("请粘贴 1 至 200,000 个字符的原文。")
    if not isinstance(topics, list) or any(not isinstance(t, str) or t not in (*_TERMS, "other") for t in topics):
        raise SourceError("请选择有效的论文主题。")
    if not isinstance(source, str) or len(source) > 1024:
        raise SourceError("来源链接格式有误。")
    source = source.strip()
    if source:
        match = _URL.fullmatch(source)
        if match:
            source = "https://arxiv.org/abs/" + match[1]
        elif not re.fullmatch(r"https://doi\.org/10\.[0-9]{4,9}/[A-Za-z0-9._;()/:+-]+", source):
            raise SourceError("来源可留空，或填写 arXiv 论文链接、https://doi.org/ 开头的 DOI 链接。")
    title = _clean(title)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    digest = hashlib.sha256(f"{title}\0{source}\0{text}".encode()).hexdigest()[:24]
    paragraphs = [p.strip() for p in re.split(r"\n(?:[ \t]*\n)+", text) if p.strip()]
    sections = [_section(i, f"段落 {i}", p) for i, p in enumerate(paragraphs, 1)]
    return {
        "id": "text-" + digest, "title": title, "authors": "", "year": 0, "venue": "",
        "scope": "text", "source": source, "sections": sections,
        "topics": list(dict.fromkeys(topics)) or _topics(f"{title} {text}"),
        "summary": _clean(paragraphs[0])[:320],
    }
