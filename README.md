# ReviewGraph

面向计算机科学（CS）论文与科研 Idea 的**审稿人视角“主张—证据”论证图检核器与最小成本修复规划工具**（纯 Python CLI，手写核心数据结构与图/优化算法，核心引擎零外部黑盒依赖）。

> **版本说明**：`pyproject.toml` 中的 Python 包版本为 `0.1.0`（开发包语义版本）；Git 发行标签为 `v1.1.0`（包含 2026-12-27 整项目复核修订、105 项自动化测试、实验 2C 正式/探索模式 SHA-256 校验、实验 4 离线重放及重绘图表；历史标签 `v1.0.0` 与 `v1.0.1` 保留未改写）。

---

## 1. 项目背景与目标

### 面向谁、解决什么问题？
面向正在构思科研 Idea 或撰写 CS 论文的研究者与学生。在论文自查与投稿前准备阶段，作者经常忽略多节点之间的结构性逻辑缺口，例如：
- 声称推理延迟降低，却只测了精度或 FLOPs 代理指标（指标错配 / 缺失）；
- 提出多个核心模块，却缺少同条件下的消融实验（Missing Ablation）；
- 声称达到 SOTA 或显著提升，却只对比了弱基线或跨实验借用基线；
- 主张悬空、依赖未验证前提假设，甚至构成隐含循环论证；
- 面对多条审稿人质疑，不清楚优先补做哪几个实验能以最低成本覆盖最多关键漏洞。

### 已完成的核心功能
1. **双模式输入与严格 Schema 守卫**：默认离线读取结构化 YAML/JSON 论证图，支持 `scope: excerpt | idea | reviewed` 三态范围边界（`reviewed` 强制要求非空字符串 `reviewed_range`）；严格拒绝顶层/节点/边/动作中的未知字段并对常见拼写错误（如 `metric_type`、`claim_type`、`required_metric`、`description`）给出纠错提示；外层提供可选 OpenAI 兼容 LLM 文本抽取命令 `reviewgraph extract`（禁止自动升级为 `reviewed`）。
2. **确定性多维结构与证据检核**：手写邻接表/逆邻接表 + 8 条 CS 审稿规则（`R1`–`R8`），支持 `full_graph`（多跳推导）与 `direct_only`（直接检查基线）双模式对照、上下文 `context_id` 严格隔离、级联抑制与逐项出处定位；并校验 `tau`（`[0, 1]`）与 `gamma`（`(0, 1]`）参数合法性。
3. **双通道 DAG 证据支撑度传播**：按拓扑序计算启发式支撑度 `score` 与前提可信度 `trust`（Noisy-OR 证据聚合 + 长链衰减 + 未验证假设短板折扣）。
4. **最小成本 / 预算约束审稿修复规划**：将补实验决策建模为加权集合覆盖问题，统一拒绝负预算、`NaN` 与 `±inf`（正确处理 `0` 预算）；同时实现**加权贪心近似**与**精确分支定界（Branch & Bound）**，支持无预算最小成本全覆盖和有预算最大权重覆盖，内置搜索节点上限保护与显式非最优回退标注。
5. **Markdown + Mermaid 诊断报告与一键基准测试**：终端输出摘要，可导出含红/黄/绿高亮 Mermaid 论证图的完整报告；内置 `reviewgraph benchmark` 一键复现实验 2（含 2C 冻结文件 SHA-256 自动校验）、实验 3（扩展性与求解器对比）以及实验 4 历史 raw 响应离线重放（`--suite llm-replay`）。

---

## 2. 课程知识与核心设计

所有核心图数据结构与算法均手写实现（无 `networkx`、无外部整数规划求解器），核心引擎（`graph/`、`algorithms/`、`rules/`、`planner/`）与 I/O、CLI 和 LLM 适配器完全解耦：

| 模块 | 手写数据结构与算法 | 时间复杂度 | 空间复杂度 | 设计取舍 |
| :--- | :--- | :---: | :---: | :--- |
| `graph.py` | 前向/逆向邻接表 + 推导子图视图（`SUPPORTS: u->v`，`DEPENDS_ON: v->u`） | 构建 $O(V + E)$ | $O(V + E)$ | 统一前提→结论流向，消除环路与传播方向歧义 |
| `algorithms/structure.py` | 迭代版 Tarjan SCC + BFS 环见证路径 + Condensation DAG + Kahn 拓扑排序 | 排序/堆确定性输出 $O((V+E)\log V)$，图遍历内核 $O(V+E)$ | $O(V + E)$ | 采用显式栈迭代实现，5,000+ 节点不触发 Python 递归栈溢出 |
| `algorithms/propagation.py` | 按 `context_id` 筛选的缩点 DAG 双通道动态规划（`score` + `trust`） | 单上下文 $O(V + E)$ | $O(V)$ | 区分正向实证与前提短板通道，避免 `Method` 误杀健康论文 |
| `rules/checker.py` | 逆向 BFS/DFS 可达性 + 哈希集合匹配 + 级联抑制 | $O(\vert C\vert\cdot(V+E))$ | $O(V + E)$ | 抑制同根因重复扣分，保留未知项为 `needs_review` 绝不越界断言 |
| `planner/solver.py` | 加权集合覆盖（Bitmask 状态 + 贪心近似 + 分支定界支配/必选/松弛界剪枝） | 贪心 $O(k\vert U\vert\min(k,\vert U\vert))$；B&B 最坏指数级 $O(2^k)$，实测剪枝率 93.9%–99.7% | $O(k + \vert U\vert)$ | 候选数超过 25 或探索节点超过 `--max-solver-nodes`（默认 `100,000`）时，显式回退贪心并标注结果不保证全局最优 |

---

## 3. 安装与运行

### 运行环境与依赖
- **Python**: 3.10+（已实测 Python 3.13.9）
- **必选运行依赖**: 仅 `PyYAML>=6.0`（见 `requirements.txt`）
- **开发测试依赖**: `pytest>=7.0`
- **在线抽取（可选）**: 直接使用 Python 标准库 `urllib.request` 对接 OpenAI 兼容接口，无需额外安装 SDK；默认离线运行无需任何 API Key。

### 安装步骤
```bash
pip install -r requirements.txt
pip install -e .
# 若用于运行测试：pip install pytest
```
（也可免安装直接通过 `PYTHONPATH=src python -m reviewgraph.cli ...` 运行。）

### 快速使用示例
```bash
# 1. 对内置 CS 示例运行离线检核，对比贪心与精确修复规划，并导出 Markdown + Mermaid 报告
python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver compare --report docs/demo_report.md

# 2. 在预算约束下求最大严重度覆盖（Budgeted Max-Weight Coverage）
python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver exact --budget 4.0

# 2a. 调整精确求解器的搜索节点上限（超限时显式回退贪心并标注非全局最优）
python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver exact --max-solver-nodes 100000

# 3. 一键运行实验 2（含 2C 冻结 SHA-256 校验）与实验 3（扩展性与求解器对比）
python -m reviewgraph.cli benchmark --suite all --out docs/benchmark_report.md

# 4. 离线重放实验 4 历史 LLM raw 响应在当前严格 Schema 下的校验结果（零网络调用）
python -m reviewgraph.cli benchmark --suite llm-replay --out docs/llm_replay_report.md

# 5. 可选：配置临时环境变量后从纯文本摘要抽取论证图（切勿将密钥写入仓库）
# PowerShell:
#   $env:REVIEWGRAPH_API_KEY="your-key"
#   $env:REVIEWGRAPH_BASE_URL="https://api.openai.com/v1"
#   $env:REVIEWGRAPH_MODEL="gpt-4o-mini"
python -m reviewgraph.cli extract path/to/abstract.txt --out extracted.yaml --scope excerpt
```

---

## 4. 功能展示（`examples/fast_sparse_attn.yaml` 实际输出节选）

```text
=== ReviewGraph 诊断摘要: FastSparseAttn: Dynamic Token Routing for Long-Context LLMs ===
Scope: reviewed | Mode: full_graph | 辅助评分: 12.2 / 100 (BaseHealth=38.2, Penalty=-26)
确认告警: 4 (Critical=1, Major=1, Minor=2) | 待核实: 0 | 计划待补: 0 | 已抑制: 1

[确认告警]
  - [Critical] R3(C1, latency): 同条件已完成实验未测量必需指标 'latency'
  - [Minor] R5(M1, longbench_test_v1): 条件 'longbench_test_v1' 下核心模块 'M1' 缺少已完成的 ABLATES 消融实验
  - [Major] R7(C1): 启发式支撑度 score=0.3825 低于阈值 τ=0.55（ev=0.7650, dep=0.5000）
  - [Minor] R8(A1): 前置假设 'A1' 明确未验证 (verified=false)，影响 1 个主张: ['C1']

[修复规划]
  * greedy (greedy, min_cost_cover): 总成本=7.00, 覆盖权重=26/26, 探索节点=16, 耗时=0.045ms
  * exact (exact_bnb, min_cost_cover): 总成本=6.12, 覆盖权重=26/26, 探索节点=18, 耗时=0.160ms
```

导出的 Markdown 报告会自动包含按严重度着色（红/黄/橙/蓝虚线/绿）的 Mermaid 论证图源码。在 `FastSparseAttn` 示例中，精确 B&B 总成本为 `6.125`（两位小数显示 `6.12`），相对贪心 `7.00` 节省 **12.5%** 实验成本。

![ReviewGraph CLI 真实运行与测试截图](docs/figures/fig1_cli_check_and_tests.png)

![ReviewGraph 论证图诊断可视化](docs/figures/fig2_argument_graph_mermaid.png)

![实验 3 线性扩展性与分支定界求解器对比](docs/figures/fig3_experiment3_benchmarks.png)

---

## 5. 测试与实验结果

运行全部自动化测试：
```bash
python -m pytest -v
```

### 实验 1：单元、解析解、边界异常与随机对照测试
- 当前本地工作区全量测试：**105 项通过**（Python 3.13.9，`pytest 8.4.2`；日志见 `docs/experiments/experiment1_unit_tests.txt`）。
- 覆盖空图、单节点、无 Claim 报错、自环与多点 SCC 内自环去重、嵌套多环、5 组手算 DAG DP 解析解（误差 $< 10^{-6}$）、8 条 CS 规则正反例、级联抑制、`tau`/`gamma` 参数范围校验、`scope: reviewed` 强制非空字符串 `reviewed_range`、未知字段拦截与拼写提示、非法预算（负值/`NaN`/`±inf`）统一拦截、精确求解器节点上限回退、固定种子（`seed=20261227`）**50 个随机小规模实例 × 2 种模式（Min-Cost 与 Budgeted，共 100 次模式比较，含 `budget=0.0` 边界）**与独立暴力枚举对照验证（0 偏差）、2C 正式冻结/探索模式 SHA-256 校验（含缺失清单、空清单、文件缺失、篡改与 CRLF/LF 兼容）、以及实验 4 历史 raw 响应离线重放测试。

### 实验 2：证据缺口检核与对照评测（`reviewgraph benchmark --suite cases`，完整报告见 `docs/experiments/experiment2_cases.md`）
- **2A 规则回归与跨范围测试**：16 项合成回归与对照改动 + 8 项跨范围回归（`reviewed` / `excerpt` / `idea` / `planned` 复检）全部通过（PASS）。
- **2B 受控缺陷注入与负对照**（3 张干净母图 + 10 项注入/负对照，共同评测 `R2/R3/R5/R6`）：
  - 直接检查基线 `direct_only`：TP=8, FP=3, FN=1, P=0.7273, R=0.8889, F1=0.8000（干净图误报率 2/6 = 33.3%）；
  - 完整图方法 `full_graph`：TP=9, FP=0, FN=0, P=1.0000, R=1.0000, F1=1.0000（干净图误报率 0/6 = 0%）；多跳组纠正 4 项错误、引入 0 项错误；
  - 负对照（顺序打乱、无关实验、异条件强基线、菱形双路径）主规则告警 100% 保持不变；菱形双路径启发式得分变化（`0.7650 -> 0.8280`）单列披露。
- **2C 真实论文留出评测**（3 篇独立公开 CS 论文，见 `examples/cases/holdout/`）：
  - **冻结完整性自动校验**：正式冻结留出集（`manifest.yaml` 中 `status: frozen` 或默认未指定）强制读取 `FREEZE_CHECKSUMS.txt` 并执行跨平台 CRLF→LF 归一化 SHA-256 核对，当前结果 **PASS（7/7 匹配）**；若缺少清单、清单无有效记录、列出文件缺失或哈希不符，评测将直接中止并报错。仅当 `manifest.yaml` 显式标记 `status: exploratory`（探索模式）时允许不提供清单，且报告会明确标明校验未执行（`not_provided`），不可视为正式冻结校验通过；
  - 论文清单：`LoRA (arXiv:2106.09685v2)`、`MobileNets (arXiv:1704.04861v1)`、`Graph Attention Networks (arXiv:1710.10903v3)`；
  - **主评测对照（R2/R3/R5/R6）**：`direct_only`（TP=2, FP=1, FN=0, P=0.6667, R=1.0000, F1=0.8000）vs `full_graph`（TP=2, FP=0, FN=0, P=1.0000, R=1.0000, F1=1.0000，干净标杆论文 LoRA 误报率 0/1）；
  - **关键发现**：在 MobileNets 上检出 `R3(C1, latency)`（Table 6–8 仅报 Mult-Adds 代理指标而未报毫秒延迟）；在 GAT 上检出 `R5(M_attn, citation_transductive)`（Table 3 有 Const-GAT 消融而 Table 2 未单列），且 `full_graph` 纠正了 `direct_only` 在多跳总主张 `C_general` 上的 1 次误报；
  - **摘要配对（`excerpt` vs `reviewed`）**：3 篇配对论文在仅看摘要时共给出 `13` 项主规则 `needs_review` 提示（LoRA 4、MobileNets 4、GAT 5）、**`0` 次越界误报**；
  - *统计边界披露*：2C 仅包含 **3 篇论文、2 个确认正例**且由单人两轮核对标注，样本内 `F1=1.0000` 仅用于小样本案例验证，**不能据此宣称模型具备可靠的跨领域泛化能力**。

### 实验 3：核心算法扩展性与求解器对比（`reviewgraph benchmark --suite performance`，完整报告见 `docs/experiments/experiment3_performance.md`）
- **3A 扩展性趋势**：在 2026-12-27 本机单次复测中，5,000 节点规模下 `E=2V`（10,000 边）总耗时 `326.5ms`、峰值内存约 `4.0MB`；`E=8V`（40,000 边）总耗时 `234.0ms`、峰值内存约 `2.3MB`，同密度下随规模增长呈近似线性趋势。单次计时受硬件负载与 `tracemalloc` 开销影响，不构成跨设备固定时延保证。
- **3B 贪心近似 vs 精确分支定界 vs 暴力回溯**：
  - 在 `greedy_trap_b2`（`9.40` vs `8.00`）与 `greedy_trap_b3`（`14.10` vs `12.00`）上，贪心成本比精确最优高出 **17.5%**（近似比 `1.1750`），精确 B&B **相对贪心节省 14.89%（约 14.9%）** 实验成本；
  - 在 `rand_U14_K16` 上，暴力回溯探索 `131,071` 个节点，精确 B&B 仅探索 `362` 个节点（**剪枝缩减率 99.72%**），本机单次复测耗时 `2.582ms`；
  - 在 `rand_U18_K24` 上，精确 B&B 本机单次复测耗时 `20.525ms`（探索 `2,515` 个节点）求得全局最优解。

### 实验 4：LLM 文本抽取评估与离线重放分析（完整报告见 `docs/experiments/experiment4_llm_eval.md`）
- 2026-12-20 对 4 篇样本做过一次在线抽取并将脱敏原始响应保存在 `examples/llm_eval/`。旧版宽松解析器因静默丢弃未知字段曾记录 `2/4` 通过；通过 `python -m reviewgraph.cli benchmark --suite llm-replay` 将同一批历史 raw 响应离线重放到当前严格 Schema 后，通过率为 **`0/4`**（零网络调用，不放宽 Schema，不改写原始响应）。
- **护栏与失败边界**：4 份历史输出均未请求 `scope=reviewed`；当前严格校验器立即拦截 `baseline_required` 布尔漂移、未知字段（`context_id`、`description`）及单复数别名（`claim_type`、`metric_type`），避免静默丢空字段后产生误报。
- **未验证说明**：当前 `SYSTEM_PROMPT` 已显式列出精确字段名，但尚未发起新一轮在线模型调用验证，因此不能宣称当前 Prompt 已提高抽取通过率。

---

## 6. 局限与改进

- 当前仅检查结构覆盖（是否测量所需指标、是否含同条件合格基线与消融），不校验数值幅度（如“降低 40%”）和统计显著性；
- 菱形多路径来自同一底层实验时，Noisy-OR 独立性假设会略微抬高启发式支撑度（已在 2B 负对照中显式披露）；
- 尚未包含外部文献库新颖度查重（可作为后续扩展模块接入）；
- 精确分支定界最坏仍为指数级复杂度 $O(2^k)$，默认 `100,000` 节点上限超限时显式回退贪心近似并标注不保证全局最优；节点上限不等同于跨设备固定墙钟时延保证；
- 实验 2C 样本量仅 3 篇（2 个确认正例）且为单人标注，后续应引入第二人交叉仲裁并扩充多子方向论文；实验 4 需在获得授权后使用新 Prompt 实跑并记录完整元信息再评估通过率。

---

## 7. 来源与 AI 使用声明

```text
使用工具：Antigravity Agent（基于大语言模型协作开发）
参与环节：选题讨论、设计蓝图撰写与迭代、TDD 测试与核心代码实现、分支代码评审、2026-12-27 整项目复核与缺陷修订、文档及图表整理
本人完成的设计、修改与判断：
  1. 从自身 CS 论文写作与科研 Idea 验证痛点出发，确定面向论证图检核与修复规划的选题方向（方案 B），拒绝纯 LLM 套壳路线；
  2. 审阅并修订设计蓝图 v0.2，确认三态 scope 护栏、指标逐项核对、context_id 隔离及实验 2A/2B/2C 分层评测方案；
  3. 提供实验 4 历史在线评测所需接口配置与验收要求，发起整项目深度复核，并对最终交付范围与合规边界负责。
验证方法及结果：
  - 全部结论均通过本地可重复运行的自动化命令独立验证：105 项 pytest 单元测试全部通过（含 5 组手算 DAG DP 解析解误差 < 1e-6，以及固定种子 seed=20261227 下 50 个随机小规模实例 × 2 种模式共 100 次求解器-暴力枚举一致性核验）、实验 2A/2B/2C（含 7/7 SHA-256 冻结校验）、实验 3A/3B 基准、实验 4 历史 raw 响应离线重放（0/4 通过并完整归类失败模式），以及干净虚拟环境安装与 CLI 示例复验。
代表性协作案例或记录位置：
  - docs/superpowers/specs/2026-12-20-reviewgraph-design.md（蓝图 v0.1 到 v0.2 的范围边界与评测设计迭代）
  - docs/superpowers/plans/2026-12-20-reviewgraph-implementation.md（实现计划与边界检查清单）
  - docs/reviews/2026-12-27-assignmentP-project-audit.md 与 docs/reviews/2026-12-27-assignmentP-modification-report.md（整项目复核问题追踪与修订验证记录）
引用与复用的外部资源：
  - 运行与测试依赖：Python 标准库、PyYAML（MIT License）、pytest（MIT License）；
  - 实验 2C/4 公开参考论文：LoRA (arXiv:2106.09685v2)、MobileNets (arXiv:1704.04861v1)、Graph Attention Networks (arXiv:1710.10903v3)；
  - 所有核心图数据结构、Tarjan SCC、拓扑排序、DAG DP、规则引擎与分支定界求解器均为本项目代码实现。
```
