# 实验 4：LLM 文本抽取评估与失败案例分析

> **历史实验配置**：2026-12-20 使用 OpenAI 兼容接口（模型 `gpt-6.3-astra`）与当时 `SYSTEM_PROMPT v1` 对 4 篇样本做过一次在线抽取，无人工二次提示干预。脱敏原始响应保存在 `examples/llm_eval/`。2026-12-27 使用当前严格 Schema 对这 4 份历史 raw 响应做了**纯本地离线重放**，**未发起任何新的在线模型调用**，也未修改历史响应或放宽 Schema。

---

## 1. 可重复离线重放方法

任意读者均可在无网络、无 API Key 环境下使用 CLI 一键复现当前严格 Schema 对历史 4 份原始响应的离线重放：

```bash
python -m reviewgraph.cli benchmark --suite llm-replay --out docs/experiments/experiment4_llm_replay_out.md
```

实现位于 `src/reviewgraph/benchmark/llm_replay.py`（`replay_saved_llm_responses`），直接读取 `examples/llm_eval/sample*_raw.txt` 并调用当前 `parse_llm_response_to_graph(..., expected_scope=...)`，不篡改历史文本、不筛除失败样本、不放宽 Schema。

---

## 2. 评测样本与离线重放结果汇总

| 输入样本 | 历史 Raw 文件 | 目标 `scope` | v1 宽松解析记录 | 当前严格 Schema 离线重放 | 当前首个拦截原因 | 原始响应中观察到的漂移标签 |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `sample1_lora_abstract.txt` (LoRA) | `sample1_lora_raw.txt` | `excerpt` | 拦截 | **拦截 (FAIL)** | `Node 'C1' has invalid baseline_required 'True'` | `enum_as_bool(baseline_required)`, `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample2_mobilenet_abstract.txt` (MobileNets) | `sample2_mobilenet_raw.txt` | `excerpt` | 拦截 | **拦截 (FAIL)** | `Node 'P1' (Problem) contains unknown field(s): 'context_id', 'description' (use 'text')` | `enum_as_bool(baseline_required)`, `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)`, `alias(description->text)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample3_gat_abstract.txt` (GAT) | `sample3_gat_raw.txt` | `excerpt` | 通过 | **拦截 (FAIL)** | `Node 'C1' (Claim) contains unknown field(s): 'claim_type' (use 'claim_types')` | `alias(claim_type->claim_types)`, `disallowed_field(context_id_on_non_claim_exp)` |
| `sample4_synthetic_idea_draft.txt` (SpecCache Idea) | `sample4_idea_raw.txt` | `idea` | 通过 | **拦截 (FAIL)** | `Node 'C1' (Claim) contains unknown field(s): 'claim_type' (use 'claim_types')` | `alias(claim_type->claim_types)`, `alias(metric_type->metric_types)` |

**当前严格 Schema 离线重放通过率为 `0/4`。** 这是对旧响应快照在当前严格解析器下的兼容性复核，不能当作新一轮模型生成质量评估。旧版 v1 曾静默忽略部分未知字段，因此原记录的 `2/4` 通过已失效，不能作为当前 Schema 下的通过率。

---

## 3. 旧版宽松校验下记录的抽取观察（历史参考）

1. **遵守范围与不编造事实约束（4/4）**：4 份历史输出全部保留 `excerpt` 或 `idea`，从未擅自升级为 `reviewed`；所有 `Baseline.strength` 均如实保留 `unknown`；`sample4_idea` 中隐含前置假设 `A1`（“中间层注意力分数时间稳定”）被抽出且 `verified` 保留 `null`，在历史核查中触发 `Major` 级 `R8(A1) needs_review`。
2. **句子级出处追踪（4/4）**：模型为全部节点附上了 `source_ref`（如 `S1`–`S5`），支持人工回溯原文。
3. **方法模块与消融关系识别**：在 `sample4_idea` 中拆分出 `M2`（eviction predictor）、`M3`（dynamic quantization）与 `E2 ABLATES M2`，以及 `E1(status=planned)` 对比 `H2O` 和 `StreamingLLM`。

---

## 4. 真实抽取失败案例与偏差分析（4 类典型模式）

### 失败案例 1：枚举字段类型漂移（Enum-to-Boolean Drift）— `sample1_lora` & `sample2_mobilenet`
- **现象**：模型看到文本中出现对比基线（如 LoRA S3–S5、MobileNets S4），将字符串枚举字段 `baseline_required`（合法值 `none | standard | sota | unknown`）输出为布尔值 `true`（见 `examples/llm_eval/sample1_lora_raw.txt`、`sample2_mobilenet_raw.txt`）。
- **兜底机制**：确定性 Schema 校验器在进入图算法引擎前**立即阻断**并指明具体节点与非法值，避免静默错误污染后续 `R6` 检核。

### 失败案例 2：字段名单复数与别名漂移 — `sample1_lora` / `sample2_mobilenet` / `sample3_gat` / `sample4_idea`
- **现象**：历史 `SYSTEM_PROMPT v1` 仅文字说明词表而未给出精确字段清单，导致 4 份样本普遍出现 `"claim_type"`（应为 `"claim_types"`）、`"metric_type"`（应为 `"metric_types"`）、`"description"`（应为 `"text"`）以及在 `Problem`/`Method`/`Metric` 上误加 `"context_id"`。
- **后果与修复**：旧版宽松解析器静默丢弃这些未知键，导致 `sample4_idea_extracted.yaml` 中 `MT1/MT2/MT3` 的 `metric_types` 落盘为空列表 `[]`，进而在后续 `R3` 中引发误报。当前严格解析器（`src/reviewgraph/io.py`）改为**一律显式拒绝未知字段并给出拼写纠错提示**，杜绝静默丢字段导致的错误诊断。

### 失败案例 3：多数据集 `context_id` 粒度失配 — `sample3_gat`
- **现象**：在历史产物 `examples/llm_eval/sample3_gat_extracted.yaml` 中，模型将汇总主张 `C3` 的 `context_id` 设为合并字符串 `"graph_benchmarks_cora_citeseer_pubmed_ppi"`，而把 4 个实验 `E1..E4` 的 `context_id` 分别设为 `"cora"`、`"citeseer"`、`"pubmed"`、`"ppi"`。
- **后果**：虽然 `E1..E4` 均有 `SUPPORTS -> C3` 边，但在严格条件匹配规则下 4 个实验均与 `C3` 条件不匹配，导致 `C3` 报出 `R2(C3) needs_review`。这说明原文一句话涵盖多数据集时，LLM 往往不会主动按条件拆分 `Claim` 或对齐 `context_id`。

### 失败案例 4：核心模块标志与 `SUPPORTS` 边漏抽 — `sample4_idea`
- **现象**：在历史产物 `examples/llm_eval/sample4_idea_extracted.yaml` 中，模型抽出了 `E1(planned)` 及其 `MEASURED_BY`/`COMPARES_WITH` 边，但**漏画了 `E1 --SUPPORTS--> C1/C3` 边**，同时未给 `M2`/`M3` 设置 `is_core_module: true`。
- **后果**：
  - 因漏画 `SUPPORTS` 边，引擎对 `C1/C2/C3` 全部报出 `R2 planned_gap`（尽管 `S4` 明确规划了用 `E1` 测 `C1` 显存和 `C3` 困惑度，真正缺计划的只有 `C2` 延迟）；
  - 因漏标 `is_core_module: true`，引擎未能对未安排消融的 `M3`（动态量化模块）触发 `R5`。

---

## 5. 工程结论与统计边界

本实验以可复核的原始响应与离线重放结果说明了 **ReviewGraph 双层架构的必要性**：
1. **不能用纯 LLM 直接充当确定性审稿器**：4 份历史响应全部存在枚举类型漂移、未知字段别名、条件粒度不对齐或边漏抽；
2. **严格 Schema 优先防止错误诊断**：拒绝未知字段使历史快照重放通过率从旧版宽松解析的 `2/4` 降为 `0/4`，但彻底消除了“静默丢空 `metric_types` 后产生错误结论”的隐患；
3. **尚未验证修订后 Prompt 的线上效果**：当前 `SYSTEM_PROMPT` 已写明精确字段名，但本轮未发起新的在线模型调用，因此**不能宣称当前 Prompt 已提高抽取通过率**。后续如在获得授权后重新评测，应同步记录模型标识、日期、原始响应与解析器版本。
