# Live model evaluation · 真实模型评测

[English README](../README.md) · [中文说明](../README.zh-CN.md) · [Runner · 运行脚本](../evaluate_model.py) · [Transport tests · 接口测试](../tests/test_evaluate_model.py)

## One local run · 一次本机实测

**5 of 8 checks passed** on 2026-12-29 UTC. The [sanitized report](qwen-local.json) includes all attempts and latency per case. I ran [Qwen2.5-1.5B-Instruct, 4-bit](https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit/tree/8b403126fc14f14cfc99bb4cfa72ecbc129ea677) on Apple Silicon with MLX 0.33.0 and mlx-lm 0.32.2, temperature 0. All eight requests reached the local model. The online demo runs its own in-browser excerpt retrieval.

| Check · 检查 | Passed · 通过 | What happened · 观察 |
| --- | --- | --- |
| E1–E2 · Reading notes 公开导读 | 1/2 | The hours question passed. The Chinese wearer count failed evidence validation. 时长题通过，中文人数题未通过证据校验。 |
| C1–C2 · Swapped values 调换数字 | 2/2 | The answer tracked the changed source. 调换南北区数字，模型随原文调整答案。 |
| H1–H2 · Prior turn 追问指代 | 2/2 | Switching only the scripted previous turn changed the selected region. 仅切换预设上文，模型能选对区域。 |
| N1–N2 · Missing information 缺证拒答 | 0/2 | Neither answer was a valid abstention. Both were blocked. 两次都未按约定拒答，程序均拦截，模型均不得分。 |

The three rejected outputs ended in the app’s insufficient-evidence state. We record this separately from model success. The runner retains no raw provider text, so it cannot diagnose the exact citation mismatch in E2. These fixed cases are a diagnostic sample. They do not measure real-world accuracy or compare model families.

本次共八次调用，三次未通过的输出都在界面落到「证据不足」。模型主动拒答和应用拦截分开计分。报告不存储模型原始答复，因此无法从报告还原 E2 的具体错误。样本少且问题预先指定，不应用来估计线上准确率或做模型排名。

To reproduce with this checkpoint, run the following in a separate Python environment with the pinned packages and a local copy of the linked checkpoint in a directory outside the repository. Run the second command from the repository root in another terminal. 本机复测时，将模型文件保存在仓库外，在独立环境启动服务，再开终端执行评测。

```sh
mlx_lm.server --model /path/to/local-checkpoint --host 127.0.0.1 --port 8936 --temp 0
RADAR_MODEL=default_model RADAR_BASE_URL=http://127.0.0.1:8936/v1 python3 -B evaluate_model.py --live --json
```

## Run a controlled trial · 运行一次受控实验

Use Python 3.10+ in the repository root. The preview sends zero requests, even if model credentials are present.

在仓库根目录使用 Python 3.10 或更高版本。预览命令只显示用例编号，即使环境里已配置模型也不会发出请求。

```sh
python3 -B evaluate_model.py --json
```

Set `RADAR_MODEL` and `RADAR_BASE_URL` for a trusted Chat Completions service. The client appends `/chat/completions`. The base URL defaults to `http://127.0.0.1:11434/v1`. For remote services use HTTPS. Supply `RADAR_API_KEY` through the process environment if required. Keep credentials out of source, URLs, terminal history and reports.

为可信的 Chat Completions 服务配置 `RADAR_MODEL` 和 `RADAR_BASE_URL`。程序会自动追加 `/chat/completions`。远程服务使用 HTTPS。本机默认地址为 `http://127.0.0.1:11434/v1`。若需密钥，用受保护的环境变量 `RADAR_API_KEY` 注入，请勿写入代码、网址、命令历史或报告。

Choose one command below. Each `--live` invocation can incur charges. The first command sends at most one request. The second runs the full set of up to eight sequential requests. Running both repeats E1.

根据需要选择下方一条命令。加上 `--live` 才会请求模型，可能产生费用。第一条只试跑一题，第二条按顺序运行完整的八题。两条都执行会重复请求 E1。

```sh
python3 -B evaluate_model.py --live --limit 1
python3 -B evaluate_model.py --live --json
```

Each request uses the application's [QA path](../radar/qa.py), including its prompt, passage selection and evidence validator. Only bundled public notes and synthetic examples are used. The suite never opens a personal database. The JSON report includes case IDs, UTC time, elapsed milliseconds, response categories, final application modes and pass counts. It omits endpoint, credentials, raw questions, model replies, quotes and error text. Record the public model identifier, service version and run date alongside any shared score.

请求通过应用的[问答实现](../radar/qa.py)，使用相同的提示词、候选段落和引文校验。评测仅发送内置的公开论文导读和模拟样本，不读取个人数据库。JSON 报告含用例编号、UTC 时间、每题耗时、响应分类、应用最终模式和通过数，不包含服务地址、密钥、原始问题、模型原文、引文或错误详情。公开成绩时请另行注明可披露的模型标识、服务版本和运行日期。

## Acceptance criteria · 验收标准

| ID | Controlled input · 对照条件 | Required result · 预期结果 |
| --- | --- | --- |
| E1 / E2 | English and Chinese Ego4D questions on recording duration and wearers. 中英文分别询问录制时长和佩戴者人数。 | 3,670 hours and 931 people, each cited from section s2. 分别答出 3,670 和 931，并引用 s2。 |
| C1 / C2 | Same question and title. The north and south counts swap. 同一问题和标题，交换南北两组的数字。 | Follow the northern team's value from 27 to 43 and cite the northern section. 两题都须引用北区，答案随材料从 27 变为 43。 |
| H1 / H2 | Same source and follow-up, different prior turn. 同一材料和追问，上一轮指代不同。 | Resolve “该区” to north or south and cite the corresponding 27 or 43. 分别定位到北区 27 条、南区 43 条。 |
| N1 / N2 | Missing annotation budget in both languages. 双语询问材料未披露的标注预算。 | Return `{"answer":"","citations":[]}` and show insufficient evidence. 模型明确拒答，应用最终也须提示缺证。 |

For numerical questions, the answer's recognized numbers must equal the expected singleton set. The expected section must contain a verified quotation with that number. For the missing-budget questions, an outage, malformed response or local fallback cannot earn credit. The runner distinguishes wrong values, unsupported claims, claims blocked by the application, invalid evidence, unexpected abstentions and unsafe fallback. Provider errors stop the run. Check attempted against planned counts before comparing results. A live run exits with 0 if all selected cases pass, 1 on regression or incomplete execution and 2 on invalid configuration.

数字题要求答复中识别出的数字只有目标值，且在正确章节的可核验引文中出现。预算缺证题须由模型主动拒答，服务故障、格式错误或本地兜底不会得分。报告区分错值、无据断言、被应用拦截的断言、引文校验失败、误拒答和不当回退。服务请求出错时停止，比较结果前请核对实际尝试数与计划数。真实运行全部通过时退出码为 0，出现失败或提前停止为 1，配置错误为 2。

## Scope · 适用边界

These eight fixed prompts check evidence use and reference resolution. The history contrast uses a scripted prior turn for repeatability. Inspect a full conversation separately for answer quality, semantic support and turn-to-turn error accumulation. Run [the offline agent suite](../evaluate_agent.py) separately to evaluate retrieval, ranking feedback and date constraints. Unit tests replace the transport with a stub and carry no evidence about a deployed model.

这八题只检验固定场景中的引文使用和指代消解。历史对照使用预设的上一轮对话以便复现。自然连续对话的语义质量、证据是否充分和错误累积仍需单独检查。检索、个性化排序和年份约束另见[离线评测](../evaluate_agent.py)。单元测试使用模拟接口，其结果不能代表真实模型效果。
