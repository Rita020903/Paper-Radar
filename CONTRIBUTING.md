# Contributing

Start with [the quick start](README.md) or [中文说明](README.zh-CN.md). Changes to ranking, subscription behavior or evidence selection should include a small repeatable example.

| Change | Source | Tests |
| --- | --- | --- |
| Reader UI | `radar/static/` | Check a narrow viewport, keyboard navigation and citation highlighting |
| Topics, ranking and data | `radar/ranking.py`, `radar/store.py`, `radar/server.py` | `tests/test_app.py` |
| arXiv and local text | `radar/sources.py` | `tests/test_sources.py` |
| Questions and evidence | `radar/qa.py` | `tests/test_qa.py`, `tests/test_model_http.py` |
| Starter notes | `radar/papers.json`, `radar/notes.en.json` | `tests/test_starters.py` |

1. Use Python 3.10 or later. Run `python3 -m unittest discover -v`. If Node.js is available, run `node --check radar/static/app.js` too.
2. Test manually with `python3 run.py --port 8732 --data .radar/test`. Use a separate browser profile for clean state.
3. Use synthetic fixtures for imports and model responses. Keep CI offline. For new starter notes, link to a public source, write a short original explanation, and separate findings from limitations.
4. Before opening a pull request, review the diff for keys, personal files, local databases and exported conversations. Include expected behavior and verification steps. Use public examples for screenshots.
