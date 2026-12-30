# 实验 4：LLM 文本抽取评估、离线重放与 v2.0 在线实测报告

> **三类结果严格分列声明**：本报告严格区分 **(1) 2026-12-20 历史 `SYSTEM_PROMPT v1` 原始响应的离线严格重放（`0/4`）**、**(2) 本地确定性离线回归测试**、以及 **(3) 2026-12-30 在用户授权下使用 `SYSTEM_PROMPT v2.0` 执行的新一轮在线实测（10 样本：首轮 `8/10`，1 次确定性错误反馈重试后 `9/10`；历史 4 样本同输入对照首轮 `3/4`、重试后 `4/4`）**。历史 `examples/llm_eval/sample*_raw.txt` 原样保留未改写，所有失败样本（含 JSON 包裹符与真实 API 超时）全部保留在分母中，严禁放宽 Schema 或筛除失败样本。

---

## 1. 可重复离线重放方法（历史 v1 快照）

任意读者均可在无网络、无 API Key 环境下使用 CLI 一键复现当前严格 Schema（`strict-v1.1`）对 2026-12-20 历史 4 份原始响应的离线重放：

```bash
python -m reviewgraph.cli benchmark --suite llm-replay --out docs/experiments/experiment4_llm_replay_out.md
```

实现位于 `src/reviewgraph/benchmark/llm_replay.py`（`replay_saved_llm_responses`），直接读取 `examples/llm_eval/sample*_raw.txt` 并调用当前 `parse_llm_response_to_graph(..., expected_scope=...)`，不篡改历史文本、不筛除失败样本、不放宽 Schema。

---

## 2. 历史 v1 原始响应离线重放结果（2026-12-20 快照 × 当前 `strict-v1.1`）

| 输入样本 | 历史 Raw 文件 | 目标 `scope` | v1 宽松解析记录 | 当前严格 Schema 离线重放 | 当前首个拦截原因 | 原始响应中观察到的漂移标签 |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `sample1_lora_abstract.txt` (LoRA) | `sample1_lora_raw.txt` | `excerpt` | 拦截 | **拦截 (FAIL)** | `Node 'C1' has invalid baseline_required 'True'` | `enum_as_bool(baseline_required)`, `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample2_mobilenet_abstract.txt` (MobileNets) | `sample2_mobilenet_raw.txt` | `excerpt` | 拦截 | **拦截 (FAIL)** | `Node 'P1' (Problem) contains unknown field(s): 'context_id', 'description' (use 'text')` | `enum_as_bool(baseline_required)`, `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)`, `alias(description->text)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample3_gat_abstract.txt` (GAT) | `sample3_gat_raw.txt` | `excerpt` | 通过 | **拦截 (FAIL)** | `Node 'C1' (Claim) contains unknown field(s): 'claim_type' (use 'claim_types')` | `alias(claim_type->claim_types)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample4_synthetic_idea_draft.txt` (SpecCache Idea) | `sample4_idea_raw.txt` | `idea` | 通过 | **拦截 (FAIL)** | `Node 'C1' (Claim) contains unknown field(s): 'claim_type' (use 'claim_types')` | `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)` |

**当前严格 Schema 下历史 v1 离线重放通过率为 `0/4`。** 该基线证明了历史 `SYSTEM_PROMPT v1` 缺少显式字段名/枚举值约束与最小 JSON 示例时，输出存在普遍的字段别名漂移与枚举布尔化，旧版宽松解析器静默丢字段导致的 `2/4` 已经彻底废止。

---

## 3. 历史 v1 暴露的 4 类典型失败与偏差模式

1. **枚举字段类型漂移（Enum-to-Boolean Drift）**：`sample1_lora`、`sample2_mobilenet` 将字符串枚举 `baseline_required` 输出为布尔值 `true`。
2. **字段名单复数与别名漂移**：4 份历史响应普遍出现 `claim_type`、`metric_type`、`description`，或在 `Problem`/`Method`/`Metric` 上附加非法 `context_id`。
3. **多数据集 `context_id` 粒度失配（`sample3_gat`）**：汇总主张 `C3` 的 `context_id` 写成合并字符串，而 4 个实验 `E1..E4` 分别写为单数据集名称，导致全部同条件匹配失败。
4. **核心模块标志与 `SUPPORTS` 边漏抽（`sample4_idea`）**：漏画 `E1 --SUPPORTS--> C1/C3` 边且漏设 `is_core_module: true`，引发错误的 `R2 planned_gap` 与 `R5` 漏检。

---

## 4. 本地确定性离线回归测试（`SYSTEM_PROMPT v2.0`）

针对上述 4 类失败模式，`src/reviewgraph/extractor/llm_extractor.py` 已将 `SYSTEM_PROMPT` 升级至 `v2.0`（规则 9 补全逐节点精确字段白名单、禁布尔枚举与 `Problem` 禁附加字段声明，并附最小合法 JSON 示例）。`tests/test_extractor.py` 与 `tests/test_llm_replay.py` 离线验证了：
- Prompt `v2.0` 内嵌最小示例直接通过严格 Schema；
- 4 类历史漂移输入仍被严格拒绝；
- `summarize_online_eval_records()` 严格分开统计 `first_pass_rate` 与 `post_repair_rate`，并可复核已归档的 `exp4-20261230-v2` 批次记录。

---

## 5. 2026-12-30 `SYSTEM_PROMPT v2.0` 授权在线实测结果（`exp4-20261230-v2`）

在用户明确授权后，按 [experiment4_online_eval_protocol.md](./experiment4_online_eval_protocol.md) 执行新一轮在线实测（完整记录与脱敏原始输出归档于 `examples/llm_eval/runs/exp4-20261230-v2/`，接口域名已脱敏且零密钥落盘）：

- **运行配置**：模型 `gpt-6.3-astra`、`prompt_version="v2.0"`、`schema_version="strict-v1.1"`、`temperature=0.0`、`max_tokens=2048`、`timeout_sec=120.0`；
- **评测集组成（共 10 样本）**：
  - **组 A（历史 4 样本同输入直接对照）**：`sample1_lora`、`sample2_mobilenet`、`sample3_gat`、`sample4_synthetic_idea_draft`；
  - **组 B（新增 6 篇跨 CS 子领域 arXiv 摘要）**：`FlashAttention`（NLP）、`ConvNeXt`（CV）、`vLLM`（Systems）、`GIN`（Graph ML）、`TRADES`（Security）、`Grad-CAM`（Interpretability）。

### 5.1 汇总指标（严格分开首轮与重试后通过率）

| 分组 | 样本数 | 首轮严格 Schema 通过 (`first_pass_rate`) | 尝试 1 次错误反馈重试数 | 重试后累计通过 (`post_repair_rate`) | 失败类型分布 | Token 消耗 (输入 / 输出) |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| **历史 4 样本对照（`v1` 重放 `0/4` → `v2.0` 实测）** | 4 | **3 / 4 (75.00%)** | 1 | **4 / 4 (100.00%)** | `json_parse_error: 1` | 12,215 / 9,487 |
| **新增 6 篇跨子领域摘要** | 6 | **5 / 6 (83.33%)** | 0 | **5 / 6 (83.33%)** | `api_error: 1` | 6,626 / 15,876 |
| **总计（全 10 样本）** | **10** | **8 / 10 (80.00%)** | **1** | **9 / 10 (90.00%)** | `json_parse_error: 1`, `api_error: 1` | **18,841 / 25,363** |

> **费用说明**：该实测使用用户提供的第三方 OpenAI 兼容中转接口，接口未返回计费单价字段，故记录文件中 `estimated_cost_usd` 保持 `0.0`（未知），如实记录真实 Token 消耗总计 `18,841` input tokens 与 `25,363` output tokens。

### 5.2 逐样本明细与语义抽取质量核查

| 样本 | 分组 | 目标 `scope` | 首轮通过 | 失败类型 | 1 次重试后 | 提取图规模 (节点/边/主张) | 引擎运行摘要（确认 / 待核实 / 计划待补 / 越界警告） |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: |
| `sample1_lora_abstract.txt` | 历史 4 | `excerpt` | **PASS** | `none` | — | 16 / 15 / 4 | `0 / 8 / 0 / 0` |
| `sample2_mobilenet_abstract.txt` | 历史 4 | `excerpt` | **FAIL** | `json_parse_error` | **PASS** | 15 / 17 / 4 | `0 / 9 / 0 / 0` |
| `sample3_gat_abstract.txt` | 历史 4 | `excerpt` | **PASS** | `none` | — | 19 / 22 / 8 | `0 / 18 / 0 / 0` |
| `sample4_synthetic_idea_draft.txt` | 历史 4 | `idea` | **PASS** | `none` | — | 13 / 15 / 3 | `0 / 1 / 2 / 0` |
| `sample5_flashattention_abstract.txt` | 新增 6 | `excerpt` | **PASS** | `none` | — | 38 / 43 / 11 | `0 / 24 / 0 / 0` |
| `sample6_convnext_abstract.txt` | 新增 6 | `excerpt` | **FAIL** | `api_error` | — | — | `Read timed out`（网络超时未重试） |
| `sample7_vllm_abstract.txt` | 新增 6 | `excerpt` | **PASS** | `none` | — | 18 / 17 / 4 | `0 / 6 / 0 / 0` |
| `sample8_gin_abstract.txt` | 新增 6 | `excerpt` | **PASS** | `none` | — | 18 / 20 / 5 | `0 / 9 / 0 / 0` |
| `sample9_trades_abstract.txt` | 新增 6 | `excerpt` | **PASS** | `none` | — | 21 / 24 / 7 | `0 / 13 / 0 / 0` |
| `sample10_gradcam_abstract.txt` | 新增 6 | `excerpt` | **PASS** | `none` | — | 33 / 35 / 11 | `0 / 22 / 0 / 0` |

### 5.3 实证对比发现（Prompt `v2.0` 改进与残余边界）

1. **历史 4 类 Schema 漂移在实测中大幅收敛**：同模型、同 4 篇历史输入下，严格 Schema 首轮通过率从历史 `v1` 重放的 **`0/4 (0%)`** 提升至 **`3/4 (75%)`**；全部 9 份成功返回 JSON 的样本中均**未再出现** `baseline_required: true` 枚举布尔化、`claim_type`/`metric_type`/`description` 别名漂移或 `Problem` 节点误加 `context_id`。
2. **历史语义缺陷在 `v2.0` 中得到显著改善**：
   - `sample3_gat`：模型不再把 4 个数据集揉进单一合并 `context_id`，而是自动拆分为 `C5..C8`（分别对应 `cora`/`citeseer`/`pubmed`/`ppi`）并与 `E1..E4` 一一对齐，彻底解决了历史失败案例 3；
   - `sample4_idea`：模型准确抽出 `A1(verified=null)`、`M1/M2(is_core_module=true)`、`E1/E2(status=planned)`、`E1 SUPPORTS C1/C3` 与 `E2 ABLATES M1`，使检核引擎精准报出 `2` 条真实 `planned_gap`（缺失延迟实验与 `M2` 消融）和 `1` 条 `R8(A1) needs_review`，解决了历史失败案例 4；
   - **零范围越界（9/9）**：9 份通过严格 Schema 的抽取结果全部保持 `excerpt` 或 `idea`，在摘要模式下产生 **`0` 条越界 `confirmed` 误报**与 **`0` 条 `scope_warnings`**。
3. **真实暴露的 2 类残余线上失败边界（透明保留）**：
   - **外层非标准包装符（`sample2_mobilenet` 首轮失败）**：观察 `raw/sample2_mobilenet_abstract_pass1_raw.txt` 可见，模型在完整合法 JSON 外层包裹了上游特有标签 `<escape>{...}</escape>`，触发 `json_parse_error`；将确定性解析报错反馈给模型做 1 次重试后立即剥离标签并一次通过严格 Schema（说明未来可在解析预处理或错误反馈重试中专门处理非标准标签，但首轮统计仍必须如实记为 FAIL）；
   - **远端 API 读超时（`sample6_convnext`）**：单次 120s 读超时触发 `api_error`，未隐藏、未剔除出分母，体现了线上 LLM 服务的真实可用性波动，也进一步印证了 ReviewGraph **以离线结构化 YAML + 确定性图算法引擎为核心、LLM 仅作可选辅助抽取层**的架构合理性。
