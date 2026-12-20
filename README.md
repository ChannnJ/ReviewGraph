# ReviewGraph

面向计算机科学（CS）论文与科研 Idea 的**审稿人视角“主张—证据”论证图检核器与最小成本修复规划工具**（纯 Python CLI，手写核心数据结构与图/优化算法，核心引擎零外部黑盒依赖）。

---

## 1. 项目背景与目标

### 面向谁、解决什么问题？
面向正在构思科研 Idea 或撰写 CS 论文的研究者与学生。论文自查与投稿前准备阶段，作者经常忽略多节点之间的结构性逻辑缺口，例如：
- 声称推理延迟降低，却只测了精度或显存（指标错配 / 缺失）；
- 提出多个核心模块，却缺少同条件下的消融实验（Missing Ablation）；
- 声称达到 SOTA 或显著提升，却只对比了弱基线或跨实验借用基线；
- 主张悬空、依赖未验证前提假设，甚至构成隐含循环论证；
- 面对多条审稿人质疑，不清楚优先补做哪几个实验能以最低成本覆盖最多关键漏洞。

### 已完成的核心功能
1. **双模式输入**：默认离线读取结构化 YAML/JSON 论证图（支持 `scope: excerpt | idea | reviewed` 三态范围边界），外层提供可选 OpenAI 兼容 LLM 文本抽取命令 `reviewgraph extract`（强制防止自动升级为 `reviewed`，配严格 Schema 校验）。
2. **确定性多维结构与证据检核**：手写邻接表/逆邻接表 + 8 条 CS 审稿规则（`R1`–`R8`），支持 `full_graph`（多跳推导）与 `direct_only`（直接检查基线）双模式对照、上下文 `context_id` 严格隔离、级联抑制与逐项出处定位。
3. **双通道 DAG 证据支撑度传播**：按拓扑序计算启发式支撑度 `score` 与前提可信度 `trust`（Noisy-OR 证据聚合 + 长链衰减 + 未验证假设短板折扣）。
4. **最小成本 / 预算约束审稿修复规划**：将补实验决策建模为加权集合覆盖问题，同时实现**加权贪心近似**与**精确分支定界（Branch & Bound）**，支持无预算最小成本全覆盖和有预算最大权重覆盖。
5. **Markdown + Mermaid 诊断报告与一键基准测试**：终端输出摘要，可导出含红/黄/绿高亮 Mermaid 论证图的完整报告；内置 `reviewgraph benchmark` 一键复现实验 2（2A/2B/2C）与实验 3（3A/3B）。

---

## 2. 课程知识与核心设计

所有核心图数据结构与算法均手写实现（无 `networkx`、无外部整数规划求解器），核心引擎（`graph/`、`algorithms/`、`rules/`、`planner/`）与 I/O、CLI 和 LLM 适配器完全解耦：

| 模块 | 手写数据结构与算法 | 时间复杂度 | 空间复杂度 | 设计取舍 |
| :--- | :--- | :---: | :---: | :--- |
| `graph.py` | 前向/逆向邻接表 + 推导子图视图（`SUPPORTS: u->v`，`DEPENDS_ON: v->u`） | 构建 $O(V + E)$ | $O(V + E)$ | 统一前提→结论流向，消除环路与传播方向歧义 |
| `algorithms/structure.py` | 迭代版 Tarjan SCC + BFS 环见证路径 + Condensation DAG + Kahn 拓扑排序 | 排序/堆确定性输出 $O((V+E)\log V)$，图遍历内核 $O(V+E)$ | $O(V + E)$ | 采用显式栈迭代实现，5,000+ 节点不触发 Python 递归栈溢出 |
| `algorithms/propagation.py` | 按 `context_id` 筛选的缩点 DAG 双通道动态规划（`score` + `trust`） | 单上下文 $O(V + E)$ | $O(V)$ | 区分正向实证与前提短板通道，避免 `Method` 误杀健康论文 |
| `rules/checker.py` | 逆向 BFS/DFS 可达性 + 哈希集合匹配 + 级联抑制 | $O(|C|\cdot(V+E))$ | $O(V + E)$ | 抑制同根因重复扣分，保留未知项为 `needs_review` 绝不越界断言 |
| `planner/solver.py` | 加权集合覆盖（Bitmask 状态 + 贪心近似 + 分支定界支配/必选/松弛界剪枝） | 贪心 $O(k|U|\min(k,|U|))$；B&B 最坏指数级，实测剪枝率 >93%–99.7% | $O(k + |U|)$ | $k \le 25$ 用精确 B&B 拿全局最优，$k > 25$ 自动回退贪心保响应速度 |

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
pip install -e . --no-build-isolation
# 若用于运行测试：pip install pytest
```
（也可免安装直接通过 `PYTHONPATH=src python -m reviewgraph.cli ...` 运行。）

### 快速使用示例
```bash
# 1. 对内置 CS 示例运行离线检核，对比贪心与精确修复规划，并导出 Markdown + Mermaid 报告
python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver compare --report docs/demo_report.md

# 2. 在预算约束下求最大严重度覆盖（Budgeted Max-Weight Coverage）
python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver exact --budget 4.0

# 3. 一键运行实验 2（病例回归与注入对照）与实验 3（复杂度扩展与求解器对比）
python -m reviewgraph.cli benchmark --suite all --out docs/benchmark_report.md

# 4. 可选：配置临时环境变量后从纯文本摘要抽取论证图（切勿将密钥写入仓库）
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
  * greedy (greedy, min_cost_cover): 总成本=7.00, 覆盖权重=26/26, 探索节点=16, 耗时=0.042ms
  * exact (exact_bnb, min_cost_cover): 总成本=6.12, 覆盖权重=26/26, 探索节点=18, 耗时=0.121ms
```

导出的 Markdown 报告会自动包含按严重度着色（红/黄/橙/蓝虚线/绿）的 Mermaid 论证图源码。

![ReviewGraph CLI 真实运行与测试截图](docs/figures/fig1_cli_check_and_tests.png)

![ReviewGraph 论证图诊断可视化](docs/figures/fig2_argument_graph_mermaid.png)

![实验 3 线性扩展性与分支定界求解器对比](docs/figures/fig3_experiment3_benchmarks.png)

---

## 5. 测试与实验结果

运行全部自动化测试：
```bash
python -m pytest -v
```

### 实验 1：单元、解析解与边界异常测试
- 覆盖空图、单节点、无 Claim 报错、自环与多点 SCC 内自环去重、嵌套多环、5 组手算 DAG DP 解析解（误差 $< 10^{-6}$）、8 条 CS 规则正反例、级联抑制、非法 YAML / 非有限浮点数（`inf`/`nan`）/ 关联边类型错配校验、以及 LLM 抽取器离线 mock 测试。

### 实验 2：证据缺口检核与对照评测（`reviewgraph benchmark --suite cases`，完整报告见 `docs/experiments/experiment2_cases.md`）
- **2A 规则回归与跨范围测试**：16 项合成回归与对照改动 + 8 项跨范围回归（`reviewed` / `excerpt` / `idea` / `planned` 复检）全部通过（PASS）。
- **2B 受控缺陷注入与负对照**（3 张干净母图 + 10 项注入/负对照，共同评测 `R2/R3/R5/R6`）：
  - 直接检查基线 `direct_only`：TP=8, FP=3, FN=1, P=0.7273, R=0.8889, F1=0.8000（干净图误报率 2/6 = 33.3%）；
  - 完整图方法 `full_graph`：TP=9, FP=0, FN=0, P=1.0000, R=1.0000, F1=1.0000（干净图误报率 0/6 = 0%）；多跳组纠正 4 项错误、引入 0 项错误；
  - 负对照（顺序打乱、无关实验、异条件强基线、菱形双路径）主规则告警 100% 保持不变；菱形双路径启发式得分变化（`0.7650 -> 0.8280`）单列披露。
- **2C 真实论文留出评测**（3 篇独立公开 CS 论文，先冻结 SHA-256 再首次运行，见 `examples/cases/holdout/`）：
  - 论文清单：`LoRA (arXiv:2106.09685v2)`、`MobileNets (arXiv:1704.04861v1)`、`Graph Attention Networks (arXiv:1710.10903v3)`；
  - **主评测对照（R2/R3/R5/R6）**：`direct_only`（TP=2, FP=1, FN=0, P=0.6667, R=1.0000, F1=0.8000）vs `full_graph`（TP=2, FP=0, FN=0, P=1.0000, R=1.0000, F1=1.0000，干净标杆论文 LoRA 误报率 0/1）；
  - **关键发现**：在 MobileNets 上检出 `R3(C1, latency)`（Table 6–8 仅报 Mult-Adds 代理指标而未报毫秒延迟）；在 GAT 上检出 `R5(M_attn, citation_transductive)`（Table 3 有 Const-GAT 消融而 Table 2 未单列），且 `full_graph` 纠正了 `direct_only` 在多跳总主张 `C_general` 上的 1 次误报；
  - **摘要配对（`excerpt` vs `reviewed`）**：3 篇配对论文在仅看摘要时共给出 `13` 项主规则 `needs_review` 提示（LoRA 4、MobileNets 4、GAT 5）、**`0` 次越界误报**；
  - *局限披露*：本轮 2C 标注由单方两轮核对完成，尚未引入第二名独立人工评审仲裁。

### 实验 3：核心算法扩展性与求解器对比（`reviewgraph benchmark --suite performance`，完整报告见 `docs/experiments/experiment3_performance.md`）
- **3A 线性扩展性**：在 5,000 节点、40,000 边规模下，Tarjan + 缩点拓扑 + DAG DP 总耗时约 `169.9ms`，峰值内存约 `2.3MB`，单 `(V+E)` 均摊耗时保持稳定。
- **3B 贪心近似 vs 精确分支定界 vs 暴力回溯**：
  - 在 `greedy_trap_b2` / `b3` 上，精确 B&B 比贪心节省 **17.5%** 实验成本（`8.0 vs 9.4`，`12.0 vs 14.1`）；
  - 在 `rand_U14_K16` 上，暴力回溯探索 `131,071` 个节点，精确 B&B 仅探索 `362` 个节点（**剪枝缩减率 99.72%**），耗时 `1.94ms`；
  - 在 `rand_U18_K24` 上，精确 B&B 耗时仅 `14.49ms` 求得全局最优解。

### 实验 4：LLM 文本抽取评估与失败案例分析（完整报告见 `docs/experiments/experiment4_llm_eval.md`）
- 使用 OpenAI 兼容接口（模型 `gpt-6.3-astra`）对 4 篇样本（LoRA / MobileNets / GAT 摘要 + SpecCache Idea 草稿）完成真实在线抽取，脱敏快照存放在 `examples/llm_eval/`：
  - **通过率与护栏验证**：2/4 通过严格 Schema 校验（`sample3_gat`、`sample4_idea`），2/4 因模型将枚举字段 `baseline_required` 误输出为布尔值 `true` 被确定性校验器精准拦截；4/4 均未越权升级 `scope=reviewed` 且未伪造未知字段；
  - **真实捕获 4 类失败模式**：① 枚举转布尔漂移；② 字段名单复数漂移（`metric_type` 导致 `metric_types` 置空）；③ 多数据集 `context_id` 粒度失配（`sample3_gat`）；④ `is_core_module` 与 `E1 -> Claim` 的 `SUPPORTS` 边漏抽（`sample4_idea`）——实证说明“LLM 辅助初稿抽取 + 确定性 Schema 校验 + 人工复核 YAML + 确定性图引擎”的必要性。

---

## 6. 局限与改进

- 当前仅检查结构覆盖（是否测量所需指标、是否含同条件合格基线与消融），不校验数值幅度（如“降低 40%”）和统计显著性；
- 菱形多路径来自同一底层实验时，Noisy-OR 独立性假设会略微抬高启发式支撑度（已在 2B 负对照中显式披露）；
- 尚未包含外部文献库新颖度查重（可作为后续扩展模块接入）；
- 实验 2C 当前由单方两轮核对标注 3 篇论文，后续可引入第二人交叉复核并扩充更多子方向样本；实验 4 的 `SYSTEM_PROMPT` 后续可增加 JSON Schema 示例以减少模型字段名单复数与枚举漂移。

---

## 7. 来源与 AI 使用声明

```text
使用工具：Antigravity Agent（基于大语言模型协作开发）
参与环节：需求梳理、设计文档与实验蓝图评审、TDD 测试与代码实现、独立分支代码评审与缺陷修复
本人完成的设计、修改与判断：
  1. 确定面向 CS 论文论证图的选题边界，聚焦方案 B 并拒绝做成纯 LLM 套壳工具；
  2. 独立重写并严密化设计蓝图 v0.2（引入 scope 三态、required_metrics 逐项核对、context_id 严格隔离、实验 2A/2B/2C 评测与防泄露规范）；
  3. 审定技术方案与评审修复项，对全部测试与基准结果进行独立验收。
验证方法及结果：
  - 全量 pytest 单元测试、5 组手算 DAG DP 解析解验证、100 组随机求解器与暴力基线一致性 fuzz 校验、实验 2A/2B/3A/3B 端到端实测通过；
  - 经独立代码评审发现并修复 7 项边界与校验缺陷（如 reviewed 下 planned 实验误判、极小正成本除零、非有限浮点输入等），每项均以 RED->GREEN 回归测试验证。
代表性协作案例或记录位置：
  - docs/superpowers/specs/2026-12-20-reviewgraph-design.md（蓝图从 v0.1 到 v0.2 的严格化迭代）
  - docs/superpowers/plans/2026-12-20-reviewgraph-implementation.md（实现计划与 Review Focus 边界清单）
引用与复用的外部资源：
  - 仅依赖 Python 标准库与 PyYAML（MIT License）及 pytest（MIT License）；核心数据结构与算法均为原创手写。
```
