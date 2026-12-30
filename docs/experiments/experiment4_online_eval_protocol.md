# 实验 4 修订 Prompt 在线评测协议与记录规范（v1.0）

> **当前真实状态声明**：截至 2026-12-30，`SYSTEM_PROMPT` 已升级至 `v2.0`（加入针对 4 类历史漂移的显式类型约束与最小合法 JSON 示例），并在用户明确授权后按本协议完成了首轮 10 样本在线实测（批次 `exp4-20261230-v2`，模型 `gpt-6.3-astra`，归档于 `examples/llm_eval/runs/exp4-20261230-v2/`，完整分析见 [experiment4_llm_eval.md](./experiment4_llm_eval.md)）：历史 4 样本同输入对照首轮通过率 **`3/4 (75.0%)`**、1 次确定性错误反馈重试后 **`4/4 (100.0%)`**；新增 6 篇跨子领域摘要首轮 **`5/6 (83.33%)`**（含 1 例真实 API 超时未剔除）；总体 10 样本首轮 **`8/10 (80.0%)`**、重试后 **`9/10 (90.0%)`**。历史 2026-12-20 的 4 份 `v1` 原始响应仍原样保留且离线严格重放为 **`0/4`**，严禁混报。

---

## 1. 三类结果的严格分列报告原则

任何实验 4 报告均必须严格分开列示以下三类互不替代的结果：

1. **历史原始响应离线重放（Immutable Historical Replay）**：
   - 输入：`examples/llm_eval/sample*_raw.txt`（2026-12-20 使用 `SYSTEM_PROMPT v1` 生成的 4 份历史快照，永不改写、永不删减）；
   - 当前严格 Schema（`strict-v1.1`）下实测结果：**`0/4` 通过**（通过 `python -m reviewgraph.cli benchmark --suite llm-replay` 一键复现）。
2. **本地离线回归测试（Offline Deterministic Regression）**：
   - 仅验证当前 `SYSTEM_PROMPT v2.0` 文本契约完整性、严格 Schema 对 4 类历史漂移的拦截能力、合法 v2 JSON 的确定性解析能力以及统计汇总函数正确性；**不代表真实 LLM 的线上生成概率**。
3. **未来新在线调用评测（Future Online Evaluation — 当前：尚未验证）**：
   - 必须使用新记录格式落盘，按“**首轮严格解析通过率（`first_pass_rate`）**”与“**自动重试或修复后成功率（`post_repair_rate`）**”分开统计，绝不将重试后结果混报为首轮通过率。

---

## 2. 新在线评测记录标准格式（`online-eval-v1`）

空白模板见 `examples/llm_eval/online_eval_record_template.json`，汇总函数见 `src/reviewgraph/benchmark/llm_replay.py::summarize_online_eval_records`。每条样本评测记录必须完整包含以下字段：

| 字段 | 类型 | 说明 |
| :--- | :---: | :--- |
| `run_id` | `string` | 本次评测批次唯一编号（如 `exp4-2026-12-xx-run1`） |
| `eval_date_utc` | `string` | ISO-8601 UTC 调用时间 |
| `model_id` | `string` | 实际调用的模型精确标识（含快照版本号） |
| `provider_endpoint_redacted` | `string` | 脱敏后的接口域名（不含任何 API Key 或账户信息） |
| `prompt_version` | `string` | 对应 `llm_extractor.PROMPT_VERSION`（当前 `v2.0`） |
| `schema_version` | `string` | 对应 `llm_extractor.SCHEMA_VERSION`（当前 `strict-v1.1`） |
| `parameters` | `object` | 固定采样参数：`temperature`, `top_p`, `max_tokens`, `seed`, `timeout_sec` |
| `sample_id` | `string` | 评测样本文件名（含历史 4 份样本及新增扩展样本） |
| `target_scope` | `string` | `"excerpt"` 或 `"idea"`（永不设为 `"reviewed"`） |
| `raw_response_file` | `string` | 对应脱敏原始模型输出文件路径（原样保存，不可编辑） |
| `first_pass_valid` | `boolean` | **首轮**原始输出未经任何修复直接通过严格 Schema 校验的结果 |
| `first_pass_error` | `string` | 首轮失败时的确定性校验报错原文（通过时为空字符串） |
| `failure_category` | `string` | 失败分类标签（如 `none`, `enum_as_bool`, `unknown_field_alias`, `dangling_edge`, `json_parse_error`, `api_error`） |
| `retry_or_repair_attempted` | `boolean` | 是否执行了自动重试或二次修复调用 |
| `post_repair_valid` | `boolean \| null` | 若执行了重试/修复，记录最终是否通过严格 Schema；未执行记 `null` |
| `usage` | `object` | `input_tokens`, `output_tokens`, `estimated_cost_usd`（按调用当日公开费率估算） |

---

## 3. 执行线上重测所需的外部前提条件

在满足以下全部外部条件前，不得开展在线评测或宣称 Prompt v2 已提升线上通过率：
1. **明确的在线调用授权**：由用户或项目负责人明确批准发起外部模型 API 调用；
2. **合规安全的 API 凭证**：通过临时环境变量（`REVIEWGRAPH_API_KEY`、`REVIEWGRAPH_BASE_URL`、`REVIEWGRAPH_MODEL`）注入，绝不写入仓库或日志；
3. **固定评测集与预算上限**：至少包含现有 4 份历史样本 + 新增跨子领域摘要/Idea 草稿，提前锁定采样参数与单批次费用上限；
4. **原始响应完整归档**：每次调用均按新目录（如 `examples/llm_eval/runs/<run_id>/`）保存原始响应与 `eval_records.json`，不覆盖 2026-12-20 的历史 `sample*_raw.txt`。
