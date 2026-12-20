# ReviewGraph：CS 论文与科研 Idea 论证图检核器 — 设计与实验规划蓝图

> **日期**：2026-12-20  
> **状态**：待审批（Draft for Approval）  
> **定位**：《数据结构与算法》课程大作业（方案 B：加权论证图 + 支撑度传播 + 最小修复规划）  
> **项目暂定英文名**：`ReviewGraph`（可按需调整）

---

## 1. 背景与目标（Intent & Why）

### 1.1 解决什么问题？为谁解决？
面向**计算机科学（CS）领域正在构思科研 Idea 或撰写论文的研究者与学生**。

在写论文或评估新 Idea 时，作者常因“身在局中”忽略论证结构漏洞，直到投稿后才被审稿人以高频理由拒稿，例如：
- 提出了多个核心方法模块，却没有对应的消融实验（Missing Ablation）；
- 声称提升了推理效率或降低了显存开销，却只汇报了精度指标（Metric Mismatch）；
- 声称达到 SOTA，却只对比了过时或弱基线（Weak / Missing Baseline）；
- 核心主张悬空，或隐含假设与主张之间构成循环论证（Circular Reasoning）；
- 面对多条修改意见时，不清楚先补哪几个实验性价比最高。

**现有方式的不足**：
- 人工自查容易盲区遗漏，难以系统化追踪复杂多节点依赖；
- 直接把摘要或 Idea 丢给通用大语言模型（LLM）扮演审稿人，容易产生幻觉、输出不稳定、无法量化验证，也难以给出可复现的图结构诊断与最小成本修复排序。

### 1.2 核心目标（Goals）
1. **结构化论证建模**：将 CS 论文/Idea 建模为手写的类型化加权有向图（不黑盒调用图分析库），严格分离核心算法引擎、CLI 展示层与可选 AI 抽取层。
2. **确定性多维度审稿检核**：通过手写的图算法（Tarjan SCC、拓扑排序、DAG 动态规划、CS 审稿规则模式匹配）自动识别 8 类典型逻辑与实验漏洞，并计算可解释的 Claim 支撑度与总体稳健度。
3. **最小成本修复规划**：将“补实验/改论证”建模为加权集合覆盖问题，同时实现**贪心近似算法**与**精确分支定界算法（Branch & Bound）**，输出高性价比修复清单，并用于定量性能与最优性对比实验。
4. **双模式输入与离线可复现**：核心引擎 100% 离线确定性运行（输入 YAML/JSON）；外层提供可选 LLM 自然语言抽取适配器（将 Idea 草稿/Abstract 转为结构化图），并附离线缓存样例与失败案例分析，保证无 API Key 时评阅者仍可一条命令完整复现。
5. **纯 CLI + Markdown/Mermaid 交付**：终端输出结构化诊断摘要，同时导出含问题节点颜色高亮（红/黄/绿）的 Markdown + Mermaid 报告。

### 1.3 非目标与反目标（Non-Goals & Anti-Goals）
- **非目标（本次不做）**：
  - 不做 Web 前端或桌面 GUI（保持纯 CLI，将精力聚焦在算法、规则精度与实验验证）；
  - 不做外部文献库抓取与新颖度查重（即此前讨论的方案 1，可作为后续扩展方向写入 README 的“局限与改进”）；
  - 不做 PDF 全文 OCR/版面解析（LLM 抽取入口面向纯文本 Abstract / Idea 草稿）。
- **反目标（即便技术跑通也算失败的情况）**：
  - **沦为 LLM 套壳**：核心诊断结论依赖大模型自由发挥而非确定性图算法；
  - **不可复现**：评阅环境没有 API Key 就跑不通主流程或测试；
  - **黑盒调库**：直接调用 `networkx` 的 `strongly_connected_components` / `topological_sort` 替代自研图数据结构与算法实现；
  - **评分不可解释**：给出一个无法通过公式人工验算的黑盒分数。

---

## 2. 约束条件与课程评分对齐

对照 `assignmentP.md` 评分标准（满分 100 分）：
- **核心功能与验证（30 分）**：端到端 CLI 主流程可运行；覆盖正常/边界/异常输入的自动化测试套件；对真实/模拟 CS 论文场景进行检出验证。
- **课程知识与理解（30 分）**：手写邻接表与逆邻接表、Tarjan SCC、Kahn 拓扑排序、缩点 DAG 动态规划（支撑度传播）、加权集合覆盖（贪心 vs 分支定界），附完整时间/空间复杂度分析与实测基准曲线。
- **代码质量（20 分）**：清晰模块化架构（`graph/`、`algorithms/`、`rules/`、`planner/`、`extractor/`、`report/`、`cli.py`），类型注解齐全，核心逻辑零 I/O 耦合。
- **文档与工程交付（10 分）**：完整 `README.md`、依赖清单、一键复现脚本/命令、代表性样例、AI 使用声明（含 1–3 个协作判别案例）与无敏感信息仓库。
- **创新与实用价值（10 分）**：直击 CS 论文写作真实痛点，将“审稿人质询”与“高性价比补实验排序”形式化为可计算的图分析与优化问题。

**技术栈与依赖约束**（设计者提议，审批可调）：
- 语言：Python 3.10+
- 必选第三方依赖：仅 `PyYAML`（解析 YAML 输入；若需测试则另加 `pytest` 作为开发依赖）
- 可选依赖：`openai`（或其他 OpenAI-compatible HTTP 客户端，仅在启用 `--from-text` 调用在线 LLM 抽取时使用；默认离线模式无需安装）

---

## 3. 备选方案对比（Approaches）

在头脑风暴阶段比较了三种架构方案：

| 方案 | 核心思路 | 优势 | 取舍 |
| :--- | :--- | :--- | :--- |
| **方案 A：轻量规则型检核器** | 邻接表 + Tarjan + BFS/DFS + 固定规则二值判定 | 实现最快、边界简单 | 缺少量化支撑度分析与修复优先级优化，数算算法深度偏基础 |
| **方案 B：加权论证图 + 支撑度传播 + 最小修复规划（已选定）** | 手写类型化加权图 + Tarjan SCC & 拓扑排序 + DAG DP 支撑度传播 + CS 顶会规则检核 + 加权集合覆盖（贪心 vs 分支定界） | 兼具“精准挑刺”与“补实验性价比规划”的实用价值；覆盖 4 类经典图/DP/优化算法，适合做定量对比实验 | 比方案 A 多实现 2 个核心算法模块与对应基准测试，工作量适中可控 |
| **方案 C：通用声明式图模式查询引擎** | 外部 YAML 定义任意规则 + 子图同构回溯匹配 | 跨学科扩展性最强 | 容易演变为写规则引擎而非打磨 CS 审稿检核，有过度工程化风险 |

**最终选择**：用户选定 **方案 B** + **纯 CLI（Markdown/Mermaid 报告）** + **双模式输入（结构化核心 + 可选 LLM 抽取）**。

---

## 4. 系统架构与核心数据模型

### 4.1 分层架构（核心逻辑与外围严格解耦）

```text
[输入层]
  ├── YAML / JSON 结构化论证图文件（离线默认入口）
  └── (可选) LLM 文本抽取器：Abstract/Idea 文本 -> JSON Schema 校验 -> 结构化图文件
          │
          ▼
[核心确定性引擎层]（纯内存计算，零网络/文件 I/O 副作用）
  ├── 1. Graph Core      : 手写邻接表/逆邻接表 + 推导子图提取 + 完整性校验
  ├── 2. Structure       : Tarjan SCC 循环论证检测 + 缩点 Condensation DAG + Kahn 拓扑排序
  ├── 3. Propagation     : 缩点 DAG 动态规划（Noisy-OR 证据聚合 + 长链衰减 + 假设短板折扣）
  ├── 4. CS Rule Checker : 8 条 CS 顶会审稿漏洞规则检核 + 严重度分级
  └── 5. Repair Planner  : 候选修复动作生成 + 加权集合覆盖（Greedy / Branch & Bound）
          │
          ▼
[展示与输出层]
  ├── 终端彩色/纯文本摘要（CLI）
  └── Markdown 审稿报告（含严重度统计、逐条质疑、优先修复清单、红/黄/绿高亮 Mermaid 源码）
```

### 4.2 论证图数据模型（Schema 设计）

#### 节点类型（7 种）
| 节点类型 | 语义 | 关键属性 |
| :--- | :--- | :--- |
| `Problem` | 研究背景或待解决痛点 | `id`, `text` |
| `Assumption` | 理论或工程前置假设 | `id`, `text`, `verified: bool`（默认 `false`） |
| `Method` | 提出的方法或子模块 | `id`, `text`, `is_core_module: bool`（默认 `false`） |
| `Claim` | 核心主张/贡献点 | `id`, `text`, `claim_types: list[str]`, `importance: float`（默认 `1.0`） |
| `Experiment` | 设计的实验或理论证明 | `id`, `text`, `cost: float`（默认 `1.0`）, `is_proof: bool`（默认 `false`） |
| `Metric` | 评测指标或评估方式 | `id`, `text`, `metric_types: list[str]` |
| `Baseline` | 对比基线方法 | `id`, `text`, `strength: weak \| standard \| sota`（默认 `standard`） |

> **能力标签词表（设计者提议，内置可扩展）**：
> - `Claim.claim_types`：`accuracy`, `efficiency`, `generalization`, `robustness`, `interpretability`, `sota`, `theory`
> - `Metric.metric_types`：`accuracy`, `latency`, `memory`, `flops`, `cross_domain`, `ood_robustness`, `human_eval`, `case_study`, `formal_proof`
> - 合法映射表（示例）：
>   - `efficiency` → `{latency, memory, flops}`
>   - `accuracy` / `sota` → `{accuracy}`
>   - `generalization` → `{cross_domain}`
>   - `robustness` → `{ood_robustness}`
>   - `interpretability` → `{human_eval, case_study}`
>   - `theory` → `{formal_proof}`

#### 边类型（6 种）与“推导子图”方向约定
为避免边方向歧义，明确区分**推导边**（决定逻辑依赖和环路）与**关联边**（用于属性与实验覆盖检核）：

| 边类型 | 写法 `u -> v` | 语义 | 在推导子图中的方向 |
| :--- | :--- | :--- | :--- |
| `SUPPORTS` | `u -> v`（含权重 `weight in (0,1]`，默认 `1.0`） | `u` 为 `v` 提供正向支撑（如 `Experiment -> Claim`、`Method -> Claim`、`Claim_sub -> Claim_main`） | `u -> v`（证据流向结论） |
| `DEPENDS_ON` | `u -> v` | `u` 逻辑上依赖前置条件 `v`（如 `Claim -> Assumption`、`Claim -> Method`、`Method -> Assumption`） | `v -> u`（前提流向结论） |
| `MEASURED_BY` | `Experiment -> Metric` | 该实验汇报了指标 `Metric` | 不入推导子图（属性关联边） |
| `ABLATES` | `Experiment -> Method` | 该实验对核心模块 `Method` 进行了消融验证 | 不入推导子图（属性关联边） |
| `COMPARES_WITH` | `Experiment -> Baseline` | 该实验对比了基线 `Baseline` | 不入推导子图（属性关联边） |
| `CONTRADICTS` | `u -> v` | `u` 与 `v` 存在显式冲突 | 不入推导子图（冲突检核边） |

> **为什么这么约定**：将 `SUPPORTS(u->v)` 映射为 `u -> v`，将 `DEPENDS_ON(u->v)` 反向映射为 `v -> u` 后，推导子图中每一条有向边都统一表示**“前提/证据 → 结论/主张”**。因此，若同时存在 `C1 DEPENDS_ON A1`（推导边 `A1 -> C1`）和 `C1 SUPPORTS A1`（推导边 `C1 -> A1`），Tarjan 算法会立即检出 `A1 <-> C1` 的循环论证；且无环时的拓扑序天然支持自底向上的支撑度传播。

#### 结构化输入 YAML 示例（最小片段）
```yaml
title: "FastSparseAttn: Dynamic Token Routing for Long-Context LLMs"
nodes:
  - id: A1
    type: Assumption
    text: "长文本注意力矩阵具有局部块稀疏性"
    verified: false
  - id: M1
    type: Method
    text: "轻量动态路由门控模块"
    is_core_module: true
  - id: C1
    type: Claim
    text: "端到端推理延迟降低 40% 且精度无损"
    claim_types: [efficiency, accuracy]
    importance: 1.0
  - id: E1
    type: Experiment
    text: "LongBench 基准精度对比实验"
    cost: 2.0
  - id: MT1
    type: Metric
    text: "Exact Match / F1"
    metric_types: [accuracy]
  - id: B1
    type: Baseline
    text: "FlashAttention-2"
    strength: sota
edges:
  - source: C1
    target: M1
    type: DEPENDS_ON
  - source: M1
    target: A1
    type: DEPENDS_ON
  - source: E1
    target: C1
    type: SUPPORTS
    weight: 0.9
  - source: E1
    target: MT1
    type: MEASURED_BY
  - source: E1
    target: B1
    type: COMPARES_WITH
```

---

## 5. 四大核心数据结构与算法设计

### 5.1 算法一：循环论证检测与缩点拓扑排序
- **数据结构**：手写 `AdjacencyList`（前向邻接表 + 逆邻接表 + 节点哈希索引）。
- **算法**：
  1. 在推导子图上运行 **Tarjan 强连通分量（SCC）算法**，识别所有大小 $\ge 2$ 的 SCC 及自环节点，标记 `in_cycle = True`；
  2. 将每个 SCC 缩点构造 **Condensation DAG**（去重跨分量边）；
  3. 在缩点 DAG 上运行 **Kahn 算法（入度数组 + 队列）** 得到全局拓扑序。
- **复杂度**：时间 $O(V + E)$，空间 $O(V + E)$。

### 5.2 算法二：证据支撑度传播（缩点 DAG 上的动态规划）
- **双通道状态定义**（解决 `Method/Problem` 在 `DEPENDS_ON` 链路上不误伤健康论文、但在 `SUPPORTS` 上又不夸大无实验主张的数学一致性）：
  - 对推导子图中每个节点 $v$ 同时维护两个有界量 $\in [0, 1]$：
    1. **证据支撑度 $\text{score}(v)$**：节点通过实证/正向推导获得的证据强度（沿 `SUPPORTS` 边传播）；
    2. **前提可信度 $\text{trust}(v)$**：节点作为前置条件向下游传递的短板上限（沿 `DEPENDS_ON` 边传播）。
- **源头基础值**：
  - `Experiment`：若关联至少 1 个 `Metric` 或 `is_proof=True`，$\text{base\_ev} = 1.0$；否则为 `0.4`（无指标支撑的粗糙实验）；$\text{base\_trust} = 1.0$。
  - `Assumption`：`verified=True` 时 $\text{base\_trust} = 1.0$，`verified=False` 时 $\text{base\_trust} = 0.5$；$\text{base\_ev} = 0.0$（假设本身不提供实证增益）。
  - `Method` / `Problem`：作为纯方法/问题陈述，$\text{base\_ev} = 0.2$（直接画 `Method SUPPORTS Claim` 而无实验时，无法高分支撑主张）；$\text{base\_trust} = 1.0$（本身不构成短板，仅透传其上游未验证假设的折扣）。
  - `Claim`：$\text{base\_ev} = 0.0$（主张不能自我证明）；其作为前提被其他主张依赖时，$\text{trust}(v) = \text{score}(v)$。
- **转移方程**（按缩点 DAG 拓扑序遍历；所有 `in_cycle=True` 的节点强制 $\text{score}(v) = 0.0,\ \text{trust}(v) = 0.0$，防止循环自举）：
  - 记 $S(v)$ 为指向 $v$ 的 `SUPPORTS` 推导入边集合，$D(v)$ 为指向 $v$ 的 `DEPENDS_ON` 推导入边集合，单跳衰减因子 $\gamma = 0.85$（可配置）：
    1. **多源正向证据聚合（Noisy-OR）**：
       $$\text{ev}(v) = 1 - \prod_{(u \to v) \in S(v)} \bigl(1 - \gamma \cdot w_{uv} \cdot \text{score}(u)\bigr)$$
       （当 $S(v) = \emptyset$ 时，$\text{ev}(v) = 0$）
    2. **前提短板折扣**：
       $$\text{dep}(v) = \min\Bigl(1.0,\ \min_{(u \to v) \in D(v)} \text{trust}(u)\Bigr)$$
       （当 $D(v) = \emptyset$ 时，$\text{dep}(v) = 1.0$）
    3. **节点最终状态**：
       - 若 $v$ 为 `Claim`：$\text{score}(v) = \text{ev}(v) \cdot \text{dep}(v)$，$\text{trust}(v) = \text{score}(v)$；
       - 若 $v$ 为 `Assumption` / `Method` / `Problem` / `Experiment`：$\text{score}(v) = \max(\text{base\_ev}(v), \text{ev}(v)) \cdot \text{dep}(v)$，$\text{trust}(v) = \text{base\_trust}(v) \cdot \text{dep}(v)$。
- **手算验算直觉**：
  - 健康论文（`A1.verified=True`，`C1 DEPENDS_ON M1 DEPENDS_ON A1`，`E1 SUPPORTS(0.95) C1`）：$\text{trust}(M1)=1.0 \Rightarrow \text{dep}(C1)=1.0 \Rightarrow \text{score}(C1) = 0.85 \times 0.95 = 0.8075$（双实验互补可达 `0.95+`）；
  - 依赖未验证假设（如 4.2 节示例 `A1.verified=False`）：$\text{trust}(M1)=0.5 \Rightarrow \text{dep}(C1)=0.5 \Rightarrow \text{score}(C1) = 0.85 \times 0.9 \times 0.5 = 0.3825 < 0.55$，精准标记为脆弱主张；
  - 仅靠方法声明（`M1 SUPPORTS C1`，无实验）：$\text{score}(C1) \le 0.85 \times 0.2 = 0.17$，且被 `R2` 判为无实验支撑。
- **复杂度**：时间 $O(V + E)$，空间 $O(V)$。

### 5.3 算法三：CS 顶会审稿漏洞检核引擎（8 条规则）
基于图遍历、逆邻接表可达性与哈希标签映射，检查以下 8 类漏洞：

| 规则编号 | 漏洞名称 | 严重度 | 计数粒度 | 判定条件 |
| :--- | :--- | :---: | :---: | :--- |
| `R1` | 循环论证（Circular Reasoning） | `Critical` | 每个非平凡 SCC / 自环 | 推导子图存在 `|SCC| >= 2` 或自环 |
| `R2` | 悬空主张（Unsupported Claim） | `Critical` | 每个 `Claim` | `Claim`（未触发 `R1`）沿 `SUPPORTS` 逆向不可达任何 `Experiment` |
| `R3` | 主张与指标错配（Metric Mismatch） | `Critical` | 每条 `(Claim, 缺失 claim_type)` | 未触发 `R1/R2` 的 `Claim`，其某项 `claim_type` 在所有可达支撑 `Experiment` 的指标集合中无匹配 `metric_type`（注：`Experiment.is_proof=True` 隐式提供 `formal_proof` 类型） |
| `R4` | 显式逻辑冲突（Explicit Contradiction） | `Critical` | 每条冲突边 | 存在 `CONTRADICTS` 边连接两个**活跃节点**（活跃节点定义为：节点本身为 `Claim`，或在推导子图上可到达至少一个 `Claim`） |
| `R5` | 核心模块消融缺失（Missing Ablation） | `Major` | 每个未消融核心 `Method` | `Method(is_core_module=True)` 被至少一个 `Claim` 依赖，但无任何 `Experiment` 通过 `ABLATES` 指向它（全图仅 1 个核心模块时降级为 `Minor`） |
| `R6` | 缺少强基线对比（Missing Strong Baseline） | `Major` | 每个 `Claim` | 未触发 `R1/R2` 且含 `sota` / `accuracy` / `efficiency` 标签的 `Claim`，其支撑实验未通过 `COMPARES_WITH` 关联 `standard`/`sota` 级别 `Baseline`（含 `sota` 标签时要求至少 1 个 `sota` 基线） |
| `R7` | 脆弱证据链（Fragile Claim） | `Major` | 每个 `Claim` | 未触发 `R1/R2` 的 `Claim`，其 $\text{score}(v) < \tau$（默认阈值 $\tau = 0.55$） |
| `R8` | 高杠杆未验证假设（Risky Bottleneck Assumption） | `Minor`（影响 $\ge 2$ 个 Claim 时升为 `Major`） | 每个未验证 `Assumption` | `Assumption(verified=False)` 在推导子图上可到达至少 1 个 `Claim` |

> **级联抑制约定（避免同根因重复扣分）**：
> - 处于循环论证环路内的 `Claim`（已触发 `R1`）抑制 `R2 / R3 / R6 / R7`；
> - 悬空无实验的 `Claim`（已触发 `R2`）抑制 `R3 / R6 / R7`（尚未设计实验时，不重复报“实验缺指标/缺基线”）。

**总体稳健度评分（0–100，完全透明可手算）**：
- 若图中无 `Claim`，直接报错提示输入缺少核心主张；
- 否则：
  $$\text{BaseHealth} = 100 \times \frac{\sum_{c \in \text{Claims}} \text{importance}(c) \cdot \text{score}(c)}{\sum_{c \in \text{Claims}} \text{importance}(c)}$$
  $$\text{Penalty} = 15 \cdot N_{\text{Critical}} + 7 \cdot N_{\text{Major}} + 2 \cdot N_{\text{Minor}}$$
  $$\text{FinalScore} = \max\bigl(0,\ \text{round}(\text{BaseHealth} - \text{Penalty}, 1)\bigr)$$
  （同时保留 `BaseHealth` 与 `Penalty` 明细输出到报告中，确保每分都有据可查。）

### 5.4 算法四：最小成本审稿修复规划（Weighted Set Cover）
- **为什么不是简单排序**：同一个补做实验（例如“在公开多域数据集上与 SOTA 基线联合评测精度+延迟”）往往能**同时修复多个漏洞**（如同时消除 `C1` 的指标错配、`C2` 的缺强基线和 `C3` 的泛化缺失）。
- **权重与覆盖目标定义**：
  - 漏洞严重度权重 $w(f)$ 与总分扣分严格一致：`Critical = 15`, `Major = 7`, `Minor = 2`。
  - 默认覆盖目标集 $U$ 为**全部存在至少一个候选修复动作的漏洞**（支持 CLI 参数 `--target critical` 仅覆盖 `Critical`，或默认 `--target all`）；若个别结构性漏洞无自动候选动作覆盖，则单列在报告的“需人工结构重构项”中，不阻塞集合覆盖求解。
- **候选动作生成与自定义契约**：
  - 自动生成器为每条可修复漏洞生成标准原子动作（若涉及对已有 `Experiment` 的增量补测，参考 `0.5 * Experiment.cost`；新增实验按内置成本表定价），并按共享实验/指标/基线维度自动合并生成复合实验动作（采用边际递减定价，如两项各 `2.0` 合并为 `3.0`）。
  - 输入 YAML 支持可选顶级字段 `candidate_repairs`（列表，每项含 `id`, `description`, `cost`, `fixes: [{rule, node_id, detail?}]`），按 `(rule, node_id, detail)` 匹配运行时漏洞；同 `id` 覆写默认动作，新 `id` 追加进候选池。
- **双优化模式 × 双求解器实现**：
  - **无预算模式（默认，不传 `--budget`）→ 最小成本全覆盖（Min-Cost Set Cover）**：
    - **贪心近似**：每轮选 $\frac{c_j}{\sum_{f \in S_j \cap U_{\text{rem}}} w(f)}$ 最小的动作直至覆盖全部 $U$，时间复杂度 $O(k \cdot |U| \cdot \min(k, |U|))$，保证 $O(\ln |U|)$ 近似比。
    - **精确分支定界（B&B）**：先做支配剪枝（若 $S_a \subseteq S_b$ 且 $c_a \ge c_b$ 则剔除 $a$）并锁定唯一覆盖必选动作；搜索时用“当前成本 + 剩余未覆盖权重 × 剩余动作最小单位成本”作为松弛下界剪枝，保证全局最小成本最优解。
  - **有预算模式（传入 `--budget B`）→ 预算约束最大权重覆盖（Budgeted Max-Weight Coverage）**：
    - **贪心近似**：在剩余预算内每轮选 $\frac{\sum_{f \in S_j \cap U_{\text{rem}}} w(f)}{c_j}$ 最大的动作（并与单选最大权重动作取优，保证标准 $(1 - 1/\sqrt{e})$ 近似）。
    - **精确分支定界（B&B）**：在 $\sum c_j \le B$ 约束下最大化 $\sum_{f \in \cup S_j} w(f)$，使用“当前已覆盖权重 + 剩余预算 × 剩余最大单位性价比（截断至剩余总权重）”作为乐观上界剪枝。
  - **安全上限**：默认在候选数 $k \le 25$ 时启用精确求解，超过阈值自动回退至贪心并在报告中注明。

---

## 6. 可选 LLM 文本抽取模块与离线复现策略

- **CLI 双命令入口**：
  - `reviewgraph check <input.yaml|json> [--report out.md] [--solver greedy|exact|compare] [--budget B]`：核心离线检核（无须任何 API Key）。
  - `reviewgraph extract <idea.txt> --out idea.yaml [--provider openai-compatible]`：调用外部 LLM，配合严格的 System Prompt 与 JSON/YAML Schema 校验器，将自由文本抽取为规范结构化图；若存在格式错误或悬空边 ID，自动执行一次确定性校验并报告错误。
  - `reviewgraph benchmark [--out bench.md]`：一键运行算法性能与贪心/精确求解对比实验并输出表格数据。
- **离线复现与敏感信息保护**：
  - 仓库 `examples/` 目录内置完整的公开样例（包含原始文本、LLM 抽取后的脱敏缓存 YAML、以及人工修正版 YAML），无 API Key 时直接运行 `check` 和 `benchmark` 即可 100% 复现所有结果。
  - API 凭证与端点仅从环境变量读取（`REVIEWGRAPH_API_KEY`、`REVIEWGRAPH_BASE_URL`、`REVIEWGRAPH_MODEL`），严禁写入代码或提交至仓库；仓库根目录提供 `.env.example` 与 `.gitignore`（显式忽略 `.env`）。

---

## 7. 实验规划与验证蓝图（Experiment & Evaluation Plan）

本蓝图直接支撑大作业的“核心功能与验证（30 分）”和“课程知识与理解（30 分）”，规划 **4 组循序渐进、结果可量化的实验**：

### 实验 1：功能正确性与边界/异常测试（Automated Unit & Edge Tests）
- **目的**：验证所有核心数据结构、图算法与解析器的正确性与鲁棒性。
- **测试用例矩阵（pytest 全自动运行）**：
  1. **图结构边界**：空图、单节点图、无 `Claim` 图、孤立节点、重边处理、自环、嵌套多环（多个独立 SCC + SCC 之间存在依赖边）；
  2. **DAG 传播手工验算**：构造 4 个小规模解析解样例（单跳实验、长链 3 跳衰减、双独立实验 Noisy-OR 聚合、未验证假设短板截断、环内节点归零），断言代码输出与手算公式误差 $< 10^{-6}$；
  3. **8 条 CS 规则逐一触发测试**：每条规则配备正例（必触发）与反例（必不误报）；
  4. **异常输入容错**：损坏 YAML 语法、边引用不存在的节点 ID、未知节点/边类型、权重越界（$\le 0$ 或 $> 1$）、负数成本，验证程序优雅报错而非崩溃。
- **验收标准**：全部单元测试 100% 通过，核心算法模块分支覆盖率 $\ge 90\%$。

### 实验 2：CS 论文/Idea 场景检核准确率评测（Case Study & Defect Injection）
- **目的**：证明检核器在真实科研语境下“抓得准、不乱报”，体现实际价值。
- **数据集构建（仓库 `examples/cases/` 内置，完全离线可复现）**：
  - 构建 **6 篇代表性 CS 论文/Idea 案例**（涵盖 ML 系统优化、NLP 推理加速、图神经网络、理论算法分析等子方向）：
    1. `01_healthy_paper.yaml`：结构完整的标杆论文（预期：0 Critical，高稳健度）；
    2. `02_metric_mismatch_idea.yaml`：声称省显存/加速但只测精度（预期：精准命中 `R3`）；
    3. `03_missing_ablation_system.yaml`：提出 3 个核心模块但只有端到端主实验（预期：精准命中 `R5`）；
    4. `04_circular_and_weak_baseline.yaml`：隐含循环论证且只对比弱基线（预期：命中 `R1` + `R6`）；
    5. `05_fragile_assumption_chain.yaml`：多个核心 Claim 共同依赖同一未验证假设且推理链过长（预期：命中 `R7` + `R8`）；
    6. `06_contradictory_claims.yaml`：含冲突实验结论与悬空主张（预期：命中 `R2` + `R4`）。
  - **缺陷注入测试（Mutation Testing）**：以健康论文 `01_healthy_paper.yaml` 为基底，程序化依次删除消融边、删改指标类型、删去强基线、注入环路，统计检出率（Precision / Recall / F1）。
- **产出物**：案例诊断报告样例 + 缺陷注入 Precision/Recall 汇总表（直接放进 README 与 PDF）。

### 实验 3：核心算法复杂度与优化对比基准测试（Performance & Optimality Benchmark）
- **目的**：用真实实验数据验证理论时间复杂度，并展示近似算法与精确算法的工程权衡。
- **子实验 3A — 图分析引擎线性扩展性验证（Tarjan + 拓扑 + DAG DP）**：
  - 生成不同规模随机有向论证图：$V \in \{50, 200, 500, 1000, 2500, 5000\}$，分别测试稀疏图（$E \approx 2V$）与较密图（$E \approx 8V$）；
  - 记录每个算法阶段耗时（ms）与峰值内存，验证耗时随 $V+E$ 呈线性增长（对比理论 $O(V+E)$）。
- **子实验 3B — 修复规划器对比：贪心近似 vs 精确分支定界（核心亮点实验）**：
  - 构造多组加权集合覆盖实例：漏洞数 $|U| \in \{6, 10, 14, 18\}$，候选修复动作数 $k \in \{8, 12, 16, 20, 24\}$（包含特意构造的“贪心非最优陷阱”实例，例如大覆盖低性价比动作 vs 组合最优动作）；
  - 对比指标：
    1. **总成本与近似比**（$\text{Cost}_{\text{Greedy}} / \text{Cost}_{\text{Exact}}$，展示在哪些场景下精确解能比贪心省下真实实验成本）；
    2. **运行时间对比**（ms）；
    3. **剪枝效果对比**（无剪枝暴力回溯 vs 分支定界下界剪枝的搜索节点数缩减比例，量化展示剪枝威力）。
- **产出物**：一键生成的 Markdown 对比表格（及可选脚本绘出的耗时/剪枝对比图放入 `docs/`）。

### 实验 4：LLM 文本抽取评估与失败案例分析（AI Application Evaluation）
- **目的**：满足大作业对 AI 辅助应用的专项要求——不只展示成功样例，还要诚实记录真实抽取的失败案例与局限。
- **两阶段执行策略**：
  1. **离线开发与验证**：先完成 `extract` 适配器（支持任意 OpenAI 兼容接口）、System Prompt 模板、JSON/YAML Schema 严格校验器及离线 mock 单元测试，确保核心解析与错误恢复逻辑稳健；
  2. **在线实跑与快照固化**：待用户通过临时环境变量提供真实 API Key 后，对 **3–5 篇公开 CS 论文 Abstract / 模拟 Idea 草稿** 实跑 `reviewgraph extract`，与人工标注的标准论证图（Gold Graph）逐项对比：
     - 统计节点/边抽取完整度与检核结论一致性；
     - 真实记录 **2–3 个典型抽取失败案例**（如隐含 `Assumption` 漏抽、`DEPENDS_ON` 方向反转、指标幻觉补全等），并展示确定性 Schema 校验与人工复核 YAML 如何兜底。
- **离线复现保障**：将脱敏后的真实输入文本、模型原始结构化输出与校验后 YAML 快照保存至 `examples/llm_eval/`（不含任何 Key、账号或隐私信息），确保评阅者离线即可核验全部结论。

---

## 8. 建议推进路线图（Milestones）

按 `assignmentP.md` 推荐的“需求与验收 → MVP → 测试与改进 → 文档与交付”分四阶段推进：

1. **阶段 1：最小可用版本（MVP）**
   - 搭建仓库骨架、手写 `Graph` 邻接表与 YAML 解析器；
   - 实现 Tarjan SCC、拓扑排序与基础 4 条规则（R1/R2/R3/R5）；
   - 跑通 `reviewgraph check` 生成首个带 Mermaid 图的 Markdown 报告。
2. **阶段 2：完整算法引擎**
   - 实现 DAG 证据支撑度传播（Noisy-OR + 短板折扣）与全部 8 条 CS 规则；
   - 实现修复规划器（Greedy + Branch & Bound + 支配剪枝）及总分透明计算；
   - 补全可选 `extract` LLM 抽取适配器与 Schema 校验。
3. **阶段 3：四大实验与质量打磨**
   - 编写完整 `pytest` 单元与边界测试套件；
   - 运行 6 篇 CS 案例评测、缺陷注入测试、规模扩展基准与贪心/分支定界对比实验；
   - 收集 1–3 个真实的 AI 协作判别记录（用于 README AI 使用声明）。
4. **阶段 4：文档与提交前验收**
   - 撰写完整 `README.md`（覆盖 7 项必选内容 + AI 声明 + 实验表格与截图）；
   - 在全新的干净目录中按 README 步骤从头安装、跑测试、跑演示命令验证复现性；
   - 导出 Canvas 提交所需 PDF 主文档与原始 Markdown 附件，核对 Git commit/tag。

---

## 9. 决策归属说明（供审批核对）

- **已由你确认的决策**：
  - 聚焦方案 3（审稿人视角的论证图检核器，暂不合并文献查重）；
  - 采用方案 B（加权论证图 + 支撑度传播 + 最小修复规划）；
  - 双模式输入（结构化文件核心 + 可选 LLM 文本抽取），且**实验 4 将接入你届时提供的真实 API Key 实跑**并固化脱敏快照；
  - 领域偏向 CS 论文；
  - 形态为纯 CLI（终端摘要 + Markdown/Mermaid 报告）。
- **设计者暂定（可在审批时修改）**：
  - 项目英文名暂定 `ReviewGraph`，实现语言为 Python 3.10+（核心仅依赖 `PyYAML`）；
  - 7 类节点、6 类边及“推导子图方向统一为前提→结论”的建模约定；
  - DAG DP 采用“正向证据 `score` + 前提可信度 `trust`”双通道传递，避免 `Method/Problem` 误杀健康论文；
  - 规则级联抑制（`R1` 抑制 `R2/R3/R6/R7`，`R2` 抑制 `R3/R6/R7`）与精确计数粒度（`R3` 按 `(Claim, 缺失类型)` 拆分）；
  - 修复规划器双模式：无预算为最小成本全覆盖、带 `--budget` 为预算约束最大权重覆盖，漏洞权重统一与扣分一致（`15 / 7 / 2`）；
  - 衰减因子 $\gamma=0.85$、脆弱阈值 $\tau=0.55$、未验证假设基础分 `0.5` 及分支定界上限 $k \le 25$（均做成可配置参数）。
- **留给实现计划阶段细化的部分**：
  - 具体目录文件名、函数签名、CLI 参数细节与 Mermaid 样式配色细节；
  - `pytest` 测试文件拆分方式及基准测试脚本的参数细节。
