# Paper Radar

**[Try the live demo](https://rita020903.github.io/Paper-Radar/)** · [中文](README.zh-CN.md) · [Download source](https://github.com/Rita020903/Paper-Radar/archive/refs/heads/main.zip)

Choose a research interest and rate a paper to change the order of your recommendations. Open **CheckList**, ask about its main findings and follow up for numbers. Each quote links to its source passage.

> The demo runs Python and SQLite in your browser using Pyodide. Reloading resets the sample workspace. Run locally for live arXiv search, subscription updates, optional model calls and a persistent library.

Paper Radar explains recommendations and links follow-up answers to exact passages. The local version can check arXiv daily. The interface starts in English. Use **EN / 中文** to switch languages. The browser remembers your choice. All 11 starter notes support English and Chinese questions. Imported text and saved citations stay in their original language.

[Implementation notes](docs/design.md) · [MIT license](LICENSE)

![Illustration of a reading session with a personalized list and a follow-up about CheckList](docs/reading-example.svg)

## Run locally

Use Python 3.10+ with SQLite and a modern browser. Start in the directory containing `run.py`. No packages, API keys or accounts are required.

```sh
python3 run.py
```

On Windows use `py -3 run.py`. Visit [http://127.0.0.1:8731](http://127.0.0.1:8731). Stop with Ctrl+C. Use `--port 8732` to change the port or `--data PATH` to move the private data directory.

## Try it

1. Choose **Interests**. Pick broad topics or enter up to three comma-separated English phrases such as `agent evaluation, data quality`. Save with **Save settings**. **For you** shows your ranked list and the reason for each match.
2. **Interested** and **Show less** raise or lower priority. Click again to undo. **All** always shows the library in its original order.
3. Open CheckList. Ask “What are the main findings?” and then “What numbers support this?” Click an excerpt to see its context. Built-in citations point to the reading notes in the language of your question. Use **Original paper** to check the publication itself.
4. In the local app, use **Add paper** to add an arXiv ID, URL or search phrase. Try `2005.11401`. **Get full HTML** saves a separate prose snapshot when available. Tables, figures and formulas may be incomplete. **Local text** accepts pasted text or a UTF-8 TXT or Markdown file up to 200,000 characters. Separate paragraphs with blank lines. No PDF parsing.
5. In the local app, **Refresh** cycles through one interest per click, fetching up to eight recent submissions. Optional daily updates run on activation and once per local day while the page is visible. Closing the page stops the scheduler. The pause checkbox keeps your selections. **Discussed** returns to previous conversations. Export up to 60 recent turns per document from its **⋯** menu.

## What leaves the computer when running locally?

The default offline mode returns excerpts in the original language using lexical matching and prior turns. It can miss paraphrases. A search, a subscription refresh or an HTML request sends the relevant query or ID to arXiv. See the [API manual](https://info.arxiv.org/help/api/user-manual.html) and [terms](https://info.arxiv.org/help/api/tou.html).

For generated answers, start a Chat Completions compatible model service separately and set the following environment variables before starting the reader. Replace the example model ID with one your service provides.

```sh
export RADAR_BASE_URL="http://127.0.0.1:11434/v1"
export RADAR_MODEL="your-model-id"
python3 run.py
```

The app appends `/chat/completions`. Remote services require HTTPS. Set `RADAR_API_KEY` in the environment if needed. Keep credentials out of Git. The application does not read dotenv files. Unset `RADAR_MODEL` and restart for offline mode.

When enabled, each question sends the title, question, up to 12 passages and up to three truncated turns from that document to the configured endpoint. Only process material you are authorized to share. The model must follow the [JSON contract](docs/design.md#model-response). Invalid evidence or service errors trigger local fallback. Exact quotes and numerical checks do not guarantee that the interpretation is correct.

The server binds to loopback. Reader data is stored unencrypted in `.radar/radar.sqlite3`. The browser stores a reader cookie and the last document ID. Stick to the same browser, host, port and data directory. Clearing the cookie can strand your history. Export important discussions first. This is a local application without public account authentication. Keep it off the public internet and do not share your database.

## Test

```sh
python3 -m unittest discover -v
```

Tests use local fixtures, temporary databases and a loopback model stub. No external account is needed. See [Contributing](CONTRIBUTING.md) for the code map. Linked papers and imported documents remain subject to their own terms.

## Earlier examples

- [Early role-based reading prototype](examples/prototype/)

[Build and deploy the browser demo](demo/README.md)
