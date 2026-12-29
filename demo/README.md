# Browser demo

The root page loads the application UI. A dedicated worker downloads Pyodide 0.27.7 and its SQLite package from jsDelivr. The worker runs the same Python request handlers against a fresh in-memory filesystem. Reloading discards changes. Export results first.

## Publish

For GitHub Pages, select the `main` branch and `/ (root)`. Keep `.nojekyll` so Python package files are served. Run `python3 demo/build.py` in the repository root to regenerate `index.html` after changing the application HTML, adapters or Python file list.

For another static host or for local testing, build a standalone directory.

```sh
python3 demo/build.py --out dist
python3 -m http.server 8080 --bind 127.0.0.1 --directory dist
```

Open [the demo](http://127.0.0.1:8080/). Use `?lang=zh` for Chinese. The first visit needs internet access for the runtime. Host the static files over HTTPS in production. Only put public, fictional examples in the bundle.

## 中文说明

在仓库根目录运行 `python3 demo/build.py` 更新入口。GitHub Pages 选择 `main` 分支根目录。也可以运行上方命令，将 `dist` 发布到静态网站。首次访问会联网加载 Python 和 SQLite。示例在浏览器内运行，刷新后重置，请提前导出需要保留的内容。

## Live discovery · 联网检索

[Open the live search](https://rita020903.github.io/Paper-Radar/?lang=en&mission=live). A visitor must initiate a search or refresh. The static page queries the [DataCite public REST API](https://support.datacite.org/docs/rest-api) for the arXiv DOI prefix `10.48550`. Records are ordered by index creation time. A paper's initial submission may precede its registration. Up to eight abstracts enter the current library. Publication windows apply to that batch. No model or account is required.

For version-specific IDs or an unavailable index, the demo tries the [bounded arXiv API relay](../cloud/worker.mjs). The relay's cache can serve identical searches for ten minutes. It uses one shared lease to space upstream connections in line with [arXiv's API terms](https://info.arxiv.org/help/api/tou.html). Only a public search phrase or ID is sent. Use the ordinary unversioned identifier or run the local app if your network blocks the relay.

The [browser adapter](adapter.py) accepts public metadata, reconstructs the original arXiv link and ranks only the returned IDs. An explicit vote contributes ±3, matching interests add up to 2 and related ratings add their sum divided by their count plus 2. Ties preserve source order. Pausing personalization restores source order. The two-day sample still uses fixed arrivals, separately from live records.

「实时 arXiv」按需查询 DataCite 收录的 arXiv 论文，按索引创建时间排序。一次最多查 8 篇，年份条件只筛选本批结果。指定版本或索引不可用时，演示会尝试通过备用服务请求 arXiv API，相同检索结果最多缓存 10 分钟。部分网络无法访问备用服务，可使用不带版本号的论文编号或本机版。

个人排序只对本次返回的论文生效。每次投票计 ±3 分，匹配兴趣最多加 2 分，相关投票总分再除以相关票数加 2，作为额外权重。同分按来源顺序，暂停个性化后恢复原顺序。原文追问在浏览器内完成，刷新后重置。两天日报仍是独立的模拟收件场景。

For a separate deployment, set the relay's SITE_ORIGIN to the exact HTTPS origin of your frontend and update the relay URL in [adapter.js](adapter.js). The Worker needs a D1 binding named DB with [schema.sql](../cloud/schema.sql). The DataCite path works without that relay. Test both with Node 24 or later.

```sh
node --test cloud/*.test.mjs
```
