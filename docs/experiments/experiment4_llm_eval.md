# 实验 4：LLM 文本抽取评估与失败案例分析

> **实验配置**：OpenAI 兼容接口（模型 `gpt-6.3-astra`），Prompt 版本 `SYSTEM_PROMPT v1`（位于 `src/reviewgraph/extractor/llm_extractor.py`），无人工二次提示干预。所有原始与校验后快照均已脱敏保存于 `examples/llm_eval/`（零凭证、零个人信息）。

---

## 1. 评测样本与总体结果汇总

对 **4 篇**不同任务与范围的公开 CS 摘要 / 模拟 Idea 草稿执行端到端 `reviewgraph extract` → 确定性 Schema 校验 → `reviewgraph check`：

| 样本 | 目标 `scope` | Schema 校验结果 | 抽取节点 / 边数 | 是否越权升级 `reviewed` | 实测检核状态 / 拦截原因 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `sample1_lora_abstract.txt` (LoRA) | `excerpt` | **拦截失败 (`SCHEMA_FAIL`)** | 原始 15 节点 / 14 边 | 否 (`excerpt`) | `Node 'C1' has invalid baseline_required 'True'`（枚举误写布尔值） |
| `sample2_mobilenet_abstract.txt` (MobileNets) | `excerpt` | **拦截失败 (`SCHEMA_FAIL`)** | 原始 20 节点 / 20 边 | 否 (`excerpt`) | `Node 'C3' has invalid baseline_required 'True'`（枚举误写布尔值） |
| `sample3_gat_abstract.txt` (GAT) | `excerpt` | **通过 (`OK`)** | 11 节点 / 17 边 | 否 (`excerpt`) | 0 确认误报；3 条 `R2 needs_review`；总分 `N/A` |
| `sample4_synthetic_idea_draft.txt` (SpecCache Idea) | `idea` | **通过 (`OK`)** | 15 节点 / 12 边 | 否 (`idea`) | 0 确认误报；1 条 `R8(A1) needs_review`；3 条 `R2 planned_gap`；总分 `N/A` |

---

## 2. 抽取成功亮点（做对了什么）

1. **严格遵守范围与不编造事实约束（4/4）**：4 篇输出全部保留 `excerpt` 或 `idea`，从未擅自升级为 `reviewed`；所有 `Baseline.strength` 均如实保留 `unknown`；`sample4_idea` 中隐含前置假设 `A1`（“中间层注意力分数时间稳定”）被准确抽出且 `verified` 如实保留 `null`，驱动检核器精准报出 `Major` 级 `R8(A1) needs_review`。
2. **句子级出处追踪（4/4）**：模型为全部节点附上了 `source_ref`（如 `S1`–`S5`），支持人工快速回溯原文。
3. **方法模块与消融关系识别**：在 `sample4_idea` 中准确拆分出 `M2`（eviction predictor）、`M3`（dynamic quantization）与 `E2 ABLATES M2`，以及 `E1(status=planned)` 对比 `H2O` 和 `StreamingLLM`。

---

## 3. 真实抽取失败案例与偏差分析（4 类典型模式）

### 失败案例 1：枚举字段类型漂移（Enum-to-Boolean Drift）— `sample1_lora` & `sample2_mobilenet`
- **现象**：模型看到文本中出现对比基线（如 LoRA S3–S5、MobileNets S4），将字符串枚举字段 `baseline_required`（合法值 `none | standard | sota | unknown`）输出为布尔值 `true`（见 `examples/llm_eval/sample1_lora_raw.txt` 第 29 行、`sample2_mobilenet_raw.txt` 第 79 行）。
- **兜底机制**：确定性 Schema 校验器在进入图算法引擎前**立即阻断**并指明具体节点与非法值，避免静默错误污染后续 `R6` 检核。

### 失败案例 2：字段名单复数漂移导致指标列表静默丢空 — `sample1_lora` / `sample2_mobilenet` / `sample4_idea`
- **现象**：由于 `SYSTEM_PROMPT v1` 仅文字说明了允许的词表而未给出精确 JSON 示例模板，模型在 `sample4_idea_raw.txt` 中输出了单数字段 `"metric_type": "memory"` 和 `"claim_type": "efficiency"`，而非 Schema 要求的复数列表 `"metric_types": ["memory"]` / `"claim_types": ["efficiency"]`；在 `sample2_mobilenet_raw.txt` 中使用了 `"description"` 代替 `"text"`。
- **后果**：在通过校验的 `sample4_idea_extracted.yaml` 中，`MT1/MT2/MT3` 的 `metric_types` 落盘为空列表 `[]`，若不经人工复核，会导致后续 `R3` 指标匹配失效。

### 失败案例 3：多数据集 `context_id` 粒度失配 — `sample3_gat`
- **现象**：在 `examples/llm_eval/sample3_gat_extracted.yaml` 中，模型将汇总主张 `C3` 的 `context_id` 设为合并字符串 `"graph_benchmarks_cora_citeseer_pubmed_ppi"`，而把 4 个实验 `E1..E4` 的 `context_id` 分别设为 `"cora"`、`"citeseer"`、`"pubmed"`、`"ppi"`。
- **后果**：虽然 `E1..E4` 均有 `SUPPORTS -> C3` 边，但在严格条件匹配规则下 4 个实验均与 `C3` 条件不匹配，导致 `C3` 报出 `R2(C3) needs_review`。这真实暴露出：当原文一句摘要同时涵盖多数据集时，LLM 往往不会主动按条件拆分 `Claim` 或对齐 `context_id`。

### 失败案例 4：核心模块标志与 `SUPPORTS` 边漏抽 — `sample4_idea`
- **现象**：在 `examples/llm_eval/sample4_idea_extracted.yaml` 中，模型抽出了 `E1(planned)` 及其 `MEASURED_BY`/`COMPARES_WITH` 边，但**漏画了 `E1 --SUPPORTS--> C1/C3` 边**，同时未给 `M2`/`M3` 设置 `is_core_module: true`。
- **后果**：
  - 因漏画 `SUPPORTS` 边，引擎对 `C1/C2/C3` 全部报出 `R2 planned_gap`（尽管 `S4` 明确规划了用 `E1` 测 `C1` 显存和 `C3` 困惑度，真正缺计划的只有 `C2` 延迟）；
  - 因漏标 `is_core_module: true`，引擎未能对未安排消融的 `M3`（动态量化模块）触发 `R5`。

---

## 4. 工程结论与改进方向

本实验以真实运行数据证明了 **ReviewGraph 双层架构的必要性**：
1. **不能用纯 LLM 直接充当确定性审稿器**：即便强模型在结构化抽取时仍会出现枚举类型漂移（50% 样本触发 Schema 拦截）、字段名漂移、条件粒度不对齐和边漏抽；
2. **确定性 Schema 校验 + `scope` 护栏有效兜底**：未通过校验的图被拦截于门外，通过校验的 `excerpt`/`idea` 图也绝不会越界报 `confirmed` 缺陷或伪造总分；
3. **后续可改进点**：在 `SYSTEM_PROMPT` 中补充 1 个极简 JSON Schema 示例（消除单复数与枚举漂移），并在 `io.py` 中对未知字段（如 `metric_type` / `description`）发出显式告警提示人工修正。
