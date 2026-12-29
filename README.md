# Paper Radar

**[Live demo](https://rita020903.github.io/Paper-Radar/?lang=en)** · [60-second tour](https://rita020903.github.io/Paper-Radar/?lang=en&tour=1) · [中文](README.zh-CN.md) · [Portfolio](https://rita020903.github.io/Rita020903/) · [Download source](https://github.com/Rita020903/Paper-Radar/archive/refs/heads/main.zip)

**Give a research agent a question and a reader.** Paper Radar searches your library, selects up to three papers and prepares a brief you can export. Change the reader to see what a data collector, processor or buyer might do with the same finding.

[![Paper Radar research agent with a multilingual evaluation question, a ranked reading brief and a suggested action for the data collector.](docs/screenshots/demo-en.jpg)](https://rita020903.github.io/Paper-Radar/?lang=en)

**Try Embodied AI.** Switch **Data collector** to **Data buyer** and compare the suggested action for Ego4D. Open **Compare evidence** and choose **Limitations**. Check the highlighted passage in each note and export the brief with the comparison. Choose **Ask this paper** to continue the discussion with citations.

Cross-paper questions search each text separately, flag missing evidence and leave the individual conversations untouched. The [search rules](radar/brief.py) use topic matches, keywords, subscriptions and feedback. The role suggestions are [handwritten prompts](radar/static/brief.js), separate from the evidence. Imported papers get general review questions. The sample citations point to bilingual reading notes. Check the linked originals before citing a result.

> The demo runs Python and SQLite in your browser using Pyodide. Reloading resets the sample workspace. Run locally for live arXiv search, subscription updates, optional model calls and a persistent library.

## From daily digest to personal research agent

**One paper, three decisions.** I built a daily research digest that searched conference and journal papers on human data collection. I wrote the analysis around the people who would use it. A collector might ask which scenes to record next, a processor which labels to check and a customer whether the data covers their use case. The [role-based prototype](examples/prototype/) lets you switch those perspectives while the research summary stays fixed.

**From a shared digest to individual reading.** In a later AI quality project, I worked on topic subscriptions, personal feedback and follow-up questions about a selected paper. I wanted readers to be able to skip one article without losing the topic or rearranging the team's list.

**The public rebuild.** I made those decisions easy to test in a personal library. In **For you**, explicit interests determine eligibility, a reversible vote adjusts [ranking](radar/ranking.py) immediately and **All** keeps its original order. Each paper has its own discussion. The reader points back to the text behind each answer. The demo uses public reading notes and sends no team messages.

## Test personalization and follow-ups

1. Open **My library**. Under **Interests**, choose **Model evaluation** and **Agents**, then **Save settings**. In the fresh sample library, use **Show less** on **VisualWebArena**. **OSWorld** should move to the top of **For you** while **All** stays in order. Click **Show less** on VisualWebArena again to undo.
2. Open **CheckList** and ask “What are the main findings?” followed by “What numbers support this?” Click the quote. In the [English note](radar/notes.en.json), **13.5** and **5.8** are average numbers of tests designed by the assisted and unaided groups. The bug counts appear alongside them. Check [Table 4 in the paper](https://aclanthology.org/2020.acl-main.442/) before reusing either figure.
3. Ask about a different paper and return through **Discussed**. The CheckList conversation should still be there with its own citations. See the [follow-up test](tests/test_languages.py).

The local version can check arXiv daily. The interface starts in English. Use **EN / 中文** to switch languages. The browser remembers your choice. All 11 starter notes support English and Chinese questions. Imported text and saved citations stay in their original language.

[Implementation notes](docs/design.md) · [MIT license](LICENSE)

## Run locally

Use Python 3.10+ with SQLite and a modern browser. Start in the directory containing `run.py`. No packages, API keys or accounts are required.

```sh
python3 run.py
```

On Windows use `py -3 run.py`. Visit [http://127.0.0.1:8731](http://127.0.0.1:8731). Stop with Ctrl+C. Use `--port 8732` to change the port or `--data PATH` to move the private data directory.

## Build your own library

1. Choose **Interests**. Pick broad topics or enter up to three comma-separated English phrases such as `agent evaluation, data quality`. Select **Save settings**. **For you** shows the reason for each recommendation. Click **Interested** or **Show less** to adjust priority. Click again to undo.
2. Use **Add paper** to add an arXiv ID, URL or search phrase. Try `2005.11401`. **Get full HTML** saves a separate prose snapshot when available. Tables, figures and formulas may be incomplete. **Local text** accepts pasted text or a UTF-8 TXT or Markdown file up to 200,000 characters. Separate paragraphs with blank lines. No PDF parsing.
3. **Refresh** cycles through one interest per click, fetching up to eight recent submissions. Optional daily updates run on activation and once per local day while the page is visible. Closing the page stops the scheduler. The pause checkbox keeps your selections.
4. Built-in citations point to the reading notes in the language of your question. Use **Original paper** to check the publication itself. Export up to 60 recent turns per document from its **⋯** menu.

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
