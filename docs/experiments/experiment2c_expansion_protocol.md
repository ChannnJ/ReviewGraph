# 实验 2C 真实论文留出评测扩展与双人盲标仲裁协议（v1.0）

> **当前真实状态声明**：截至 2026-12-30，仓库中已按本协议将实验 2C 真实公开 CS 论文留出集从 3 篇扩充至 **20 篇独立 arXiv CS 论文**（覆盖 NLP/LLM、CV、Systems/MLSys、Graph ML、Security/Privacy、Interpretability 六大子领域及全部 9 类 `required_metrics`，含 13 篇干净标杆论文与 7 篇确认缺口论文、6 篇多跳推理论文；全部 41 个冻结文件已通过 SHA-256 双向完整性校验）。**但需诚实披露：本轮 20 篇扩样仍由单方按原文逐表核查构建，尚未引入第二位独立人工标注者，也未计算双人一致性指标（IAA）**；因此 20 篇结果仍属探索性中等规模单标注基准，不可夸大为多标注者权威评测或全学科泛化证明。双人独立盲标与仲裁模板仍保留在 `examples/cases/holdout/templates/` 供后续交叉验证使用。

---

## 1. 论文纳入与排除规则

### 1.1 纳入条件（须同时满足）
1. **公开可核查原文**：来自 arXiv（须固定具体版本号，如 `arXiv:2106.09685v2`）或公开可下载的顶会论文集（NeurIPS / ICML / ICLR / ACL / CVPR / OSDI / SOSP / CCS 等），附带永久可访问 URL。
2. **包含实证主张与实验表格**：论文正文至少包含 1 项明确的可核验实证主张（如精度、延迟、显存、吞吐、泛化或鲁棒性）及对应的实验章节/表格。
3. **未参与规则与参数设计**：候选论文在纳入前**不得**被用于 ReviewGraph 规则 `R1`–`R8` 的设计、阈值调整（`tau`/`gamma`）或修复候选成本调参。
4. **双版本配对可构建**：能按“仅看摘要（`scope: excerpt`）”与“核查正文实验（`scope: reviewed`，须写明 `reviewed_range`）”配对建模。

### 1.2 排除条件（满足任一条即排除）
- 纯综述、立场短文（position paper）或无实验对比的纯理论证明论文；
- 关键实验表格依赖不可访问附录或私有内部基准、无法独立核查来源的论文；
- 与已纳入论文属于同一系列/同一实验表的重复衍生稿（防止论文级数据泄露）。

---

## 2. 跨 CS 子领域扩样计划（下一轮探索性目标：20–30 篇）

> **目标边界声明**：20–30 篇是下一轮真实扩样的**探索性目标规模**，用于检验跨子领域覆盖度与规则失效模式，**当前尚未完成，且即使完成 20–30 篇仍属小到中等规模基准，不可直接夸大为覆盖全部 CS 学科的普适泛化证明**。

| CS 子领域 | 计划篇数 | 典型关注主张与指标类型 | 抽样平衡要求 |
| :--- | :---: | :--- | :--- |
| **NLP / 大语言模型** | 4–5 篇 | `accuracy`, `latency`, `memory`, `ood_robustness` | 兼顾健康标杆论文与存在真实指标/消融/基线缺口的论文 |
| **计算机视觉（CV）** | 4–5 篇 | `accuracy`, `latency`, `flops`, `memory` | 重点覆盖代理指标（FLOPs/Mult-Adds）vs 硬件延迟（latency） |
| **系统 / MLSys** | 4–5 篇 | `latency`, `memory`, `accuracy` | 重点覆盖多实验条件（`context_id`）隔离与吞吐/尾延迟 |
| **图机器学习 / 通用 ML** | 4–5 篇 | `accuracy`, `cross_domain`, `ood_robustness` | 重点覆盖多跳主张依赖与跨数据集消融一致性 |
| **安全与隐私（Security/Privacy）** | 2–5 篇 | `ood_robustness`, `accuracy`, `latency` | 重点覆盖威胁模型假设（`Assumption`）与强对抗基线（`R6`） |
| **可解释性 / 理论结合实证** | 2–5 篇 | `formal_proof`, `human_eval`, `case_study` | 检验非数值指标（`is_proof`、`human_eval`）与假设验证（`R8`） |
| **合计（探索性目标）** | **20–30 篇** | 覆盖全部 9 类 `required_metrics` | 纳入前统一冻结清单与 SHA-256，严禁事后按模型表现删挑样本 |

---

## 3. 标注单位、标签定义与证据定位规范

### 3.1 标注单位
- 主评测以四元组 `(case_id, rule, node_id, detail)` 作为原子标注单位，聚焦主评测规则集合 **`R2`, `R3`, `R5`, `R6`**；辅助规则 `R1`, `R4`, `R7`, `R8` 可在附加区记录但不混入主评测 F1。
- **论文级划分原则**：所有评测、误差分析与未来规则迭代均严格以 **`paper_id`（整篇论文）**为单位划分；同一篇论文的 `excerpt`、`reviewed` 或任何衍生变体严禁跨入规则调试集与留出评测集。

### 3.2 标签定义（三态枚举）
| 标签值 | 定义 | 判定前提 |
| :--- | :--- | :--- |
| `confirmed` | 经核查正文与指定 `reviewed_range` 确认存在结构或证据缺口 | 必须指出原文哪一主张/模块提出要求、以及核查范围内全部相关表格均未提供该证据 |
| `no_gap` | 正文与指定 `reviewed_range` 中明确提供了满足规则的同条件实证证据 | 必须给出具体表格编号、章节或图号作为正例依据 |
| `unknown` | 原文在核查范围内未披露足够信息以判断是否存在缺口（例如未披露基线年代/强度） | 严禁强行猜成 `confirmed` 或 `no_gap`；系统输出若越界断言为 `confirmed` 单独记为 `gold_unknown_overclaim` |

### 3.3 证据定位要求
每条金标准记录必须包含：
- `source_ref`：原文精确位置（例如 `"Abstract S4; Table 6–8, p.5"`）；
- `rationale`：一句话可核查理由（说明为何判为 `confirmed` / `no_gap` / `unknown`）。

---

## 4. 双人独立盲标、分歧记录与仲裁流程

1. **阶段 0 — 冻结论文清单与图节点骨架（可选对齐协议）**：
   - 确定纳入论文清单与固定 PDF 版本号，记录至待冻结清单；
   - 若评测重点在**标签一致性**，先统一节点 ID 命名约定（例如主张 `C1..Ck`、核心模块 `M1..Mm`、实验条件 `context_id` 词表），避免因纯 ID 命名差异造成假分歧；同时单独记录两人在图抽取边界上的差异。
2. **阶段 1 — 双人独立盲标**：
   - Annotator A 与 Annotator B **完全隔离**，各自基于原文填写独立标注文件（模板见 `examples/cases/holdout/templates/annotation_record_template.yaml`）；
   - 严禁在盲标完成前查看 ReviewGraph 运行输出或对方标注结果；
   - 两份原始标注文件按 `raw_annotations/annotator_a/` 与 `raw_annotations/annotator_b/` 只读归档，**永久保留不覆盖**。
3. **阶段 2 — 自动对齐与分歧导出**：
   - 按 `(paper_id, case_id, rule, node_id, detail)` 对齐两位标注者结果，自动导出全部分歧条目清单（包含标签分歧及“仅一方标注出该条目”的漏标分歧）。
4. **阶段 3 — 仲裁与冻结金标准**：
   - 两人对照原文逐条复核分歧；若仍无法达成一致，由第三位具备 CS 论文审稿经验的仲裁者最终裁定；
   - 所有分歧与裁决原因记录至仲裁日志（模板见 `examples/cases/holdout/templates/adjudication_log_template.yaml`）；
   - 最终形成的 `adjudicated_gold` 与对应论文 YAML 一并写入 `manifest.yaml`，生成 `FREEZE_CHECKSUMS.txt`（覆盖 `manifest.yaml` 及全部被引用的 `excerpt_file` / `reviewed_file`）后**再首次运行 `reviewgraph benchmark --suite cases`**。

---

## 5. 标注者间一致性（IAA）统计规范

由于真实论文中 `no_gap` 占比往往显著高于 `confirmed`（存在明显类别不平衡），**禁止只机械报告单一 Cohen's kappa 数值**。每次双人盲标完成后必须同时报告以下四类指标：

1. **原始一致率（Raw Agreement）**：
   - 总体一致率与按规则（`R2`, `R3`, `R5`, `R6`）拆分的一致率：`一致条目数 / 对齐总条目数`。
2. **分规则混淆矩阵与分歧明细**：
   - 对每条规则分别列出 `(confirmed, no_gap, unknown)` 的 3×3 交叉表，明确暴露两人在哪些规则、哪些子领域最易分歧。
3. **仲裁结果分布**：
   - 统计分歧总数中“采纳 A / 采纳 B / 双方修订为新标签 / 移入 `unknown`”的比例。
4. **机会校正一致性指标（带适用前提说明）**：
   - 仅在已对齐的固定标注单元集合上计算 **Cohen's kappa**（或存在缺失单元/多人仲裁时改用 **Krippendorff's alpha**）；
   - 若某类别占比超过 85%（高流行率偏斜），须显式标注 **Prevalence Paradox（流行率悖论）风险**，并同时补充 **AC1（Gwet's AC1）** 或 **正例 F1 / 特定类别一致率（Positive Specific Agreement）** 作为对照解读，避免误判标注质量。

---

## 6. 2026-12-30 20 篇单方扩样首次盲测记录与仍待外部资源

### 6.1 20 篇扩样清单与 arXiv 原文核查来源
本轮新增的 17 篇公开 CS 论文元数据与摘要均通过官方 arXiv API 检索固定版本号并结合论文实验章节逐表核对构建（遵循 arXiv API Terms of Use：`https://info.arxiv.org/help/api/index.html`），与原有 3 篇合并组成 20 篇冻结留出集（`examples/cases/holdout/manifest.yaml`）：

1. `p1_lora` — LoRA (`arXiv:2106.09685v2`, https://arxiv.org/abs/2106.09685) [NLP, clean]
2. `p2_mobilenet` — MobileNets (`arXiv:1704.04861v1`, https://arxiv.org/abs/1704.04861) [CV, R3 gap]
3. `p3_gat` — Graph Attention Networks (`arXiv:1710.10903v3`, https://arxiv.org/abs/1710.10903) [Graph ML, R5 gap, multihop]
4. `p4_flashattention` — FlashAttention (`arXiv:2205.14135v2`, https://arxiv.org/abs/2205.14135) [NLP, clean, multihop]
5. `p5_qlora` — QLoRA (`arXiv:2305.14314v1`, https://arxiv.org/abs/2305.14314) [NLP, R5 gap]
6. `p6_specdec` — Speculative Decoding (`arXiv:2211.17192v2`, https://arxiv.org/abs/2211.17192) [NLP, R6 gap]
7. `p7_streamingllm` — StreamingLLM (`arXiv:2309.17453v4`, https://arxiv.org/abs/2309.17453) [NLP, clean, multihop]
8. `p8_shufflenet` — ShuffleNet (`arXiv:1707.01083v2`, https://arxiv.org/abs/1707.01083) [CV, clean]
9. `p9_convnext` — ConvNeXt (`arXiv:2201.03545v2`, https://arxiv.org/abs/2201.03545) [CV, clean, multihop]
10. `p10_vit` — Vision Transformer (`arXiv:2010.11929v2`, https://arxiv.org/abs/2010.11929) [CV, clean]
11. `p11_tome` — Token Merging (`arXiv:2210.09461v3`, https://arxiv.org/abs/2210.09461) [CV, R5 gap]
12. `p12_vllm` — vLLM / PagedAttention (`arXiv:2309.06180v1`, https://arxiv.org/abs/2309.06180) [Systems, clean, multihop]
13. `p13_smoothquant` — SmoothQuant (`arXiv:2211.10438v7`, https://arxiv.org/abs/2211.10438) [Systems, clean]
14. `p14_h2o` — H2O (`arXiv:2306.14048v3`, https://arxiv.org/abs/2306.14048) [Systems, clean]
15. `p15_graphsage` — GraphSAGE (`arXiv:1706.02216v4`, https://arxiv.org/abs/1706.02216) [Graph ML, clean, multihop]
16. `p16_gin` — GIN (`arXiv:1810.00826v3`, https://arxiv.org/abs/1810.00826) [Graph ML, clean]
17. `p17_trades` — TRADES (`arXiv:1901.08573v3`, https://arxiv.org/abs/1901.08573) [Security, clean]
18. `p18_dpsgd` — DP-SGD (`arXiv:1607.00133v2`, https://arxiv.org/abs/1607.00133) [Security/Privacy, R3 gap]
19. `p19_smoothllm` — SmoothLLM (`arXiv:2310.03684v4`, https://arxiv.org/abs/2310.03684) [Security, clean]
20. `p20_gradcam` — Grad-CAM (`arXiv:1610.02391v4`, https://arxiv.org/abs/1610.02391) [Interpretability, R5 gap]

### 6.2 严格先冻结后首次盲测结果与系统性误差发现
在锁定全部 41 个文件（`manifest.yaml` + 40 份配对 YAML）SHA-256 后首次运行 `reviewgraph benchmark --suite cases`，**不事后修改金标准或针对留出集过拟合调规则**，真实结果如下：
- **冻结校验**：**PASS（41/41 匹配，CRLF→LF 归一化兼容）**；
- **`direct_only` 基线**：TP=7, FP=11, FN=0, Precision=`0.3889`, Recall=`1.0000`, F1=`0.5600`，干净图误报率 `8/13 (61.54%)`；
- **`full_graph` 完整图方法**：TP=7, FP=5, FN=0, Precision=`0.5833`, Recall=`1.0000`, F1=`0.7368`（相比 `direct_only` 提升 **`+0.1768`**），干净图误报率降至 `3/13 (23.08%)`；
- **多跳传播收益**：`fixed_by_full = 6`（全部 6 篇多跳推理论文 `p3_gat`/`p4_flashattention`/`p7_streamingllm`/`p9_convnext`/`p12_vllm`/`p15_graphsage` 的 R2 假阳性均被消除）、`introduced_by_full = 0`；
- **摘要配对护栏**：20 篇摘要（`excerpt`）共给出 `81` 项 `needs_review` 提示、**`0` 次越界断言为 `confirmed`**；
- **盲测暴露的真实规则边界缺陷（全部 5 个 FP 同根因）**：`full_graph` 仅有的 5 个假阳性（`p6_specdec`, `p14_h2o`, `p16_gin`, `p17_trades`, `p18_dpsgd`）**全部属于同一模式**——规则 `R5` 在检查核心模块消融时按 `(M, context_id)` 全量遍历，**未对 `claim_types=["theory"]` / `is_proof=true` 的纯数学定理证明上下文豁免消融要求**，导致在定理证明上下文里错误报出 `R5`；而在全部实证实验上下文中，`full_graph` 实现 **0 FP / 0 FN**。这证明了扩样至 20 篇并严格盲测的重要价值：此前 3 篇小样本上 `F1=1.0` 掩盖了这一边界缺陷，20 篇盲测为其提供了明确可验证的后续规则迭代方向（须在下一独立验证集上检验，不回改本次冻结集）。

### 6.3 仍待外部资源清单
1. **第二位独立 CS 领域标注者**（及必要时的第三位分歧仲裁者），用于对现有 20 篇留出集执行独立盲标、计算第 5 节规定的原始一致率/分规则混淆矩阵/AC1/kappa 并产出正式仲裁日志；
2. 若后续引入“R5 豁免纯理论证明上下文”的规则迭代，须在**全新未见论文留出集**上独立复验，严禁回改本冻结集刷分。
