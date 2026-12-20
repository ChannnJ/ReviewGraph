# ReviewGraph 诊断报告：FastSparseAttn: Dynamic Token Routing for Long-Context LLMs

## 1. 核查概览

- **Case ID**：`synthetic-fast-sparse`
- **输入范围 (`scope`)**：`reviewed`
- **检核模式**：`full_graph`
- **来源标识 (`source_id`)**：`synthetic-fast-sparse`
- **核查范围 (`reviewed_range`)**：模拟案例的全部方法、实验与对照记录
- **辅助稳健度评分**：**12.2 / 100** （`BaseHealth = 38.25`，`Penalty = -26`；仅限同一核查范围内参考，不用于跨论文排名）
- **统计**：确认告警 `4`（Critical `1` / Major `1` / Minor `2`），待核实 `0`，计划待补 `0`，已抑制 `1`

## 2. 主张支撑度明细（DAG DP 启发式提示）

| Claim | 状态 | Score | Evidence (`ev`) | Premise (`dep`) | 说明 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `C1` | `computed` | 0.3825 | 0.7650 | 0.5000 | - |

## 3. 诊断条目

### 3.1 确认告警（Confirmed）

| 严重度 | 告警键 | 状态 | 出处 | 原因 |
| :---: | :--- | :---: | :--- | :--- |
| `Critical` | `R3(C1, latency)` | `confirmed` | - | 同条件已完成实验未测量必需指标 'latency' |
| `Minor` | `R5(M1, longbench_test_v1)` | `confirmed` | - | 条件 'longbench_test_v1' 下核心模块 'M1' 缺少已完成的 ABLATES 消融实验 |
| `Major` | `R7(C1)` | `confirmed` | - | 启发式支撑度 score=0.3825 低于阈值 τ=0.55（ev=0.7650, dep=0.5000） |
| `Minor` | `R8(A1)` | `confirmed` | - | 前置假设 'A1' 明确未验证 (verified=false)，影响 1 个主张: ['C1'] |

### 3.2 待核实项（Needs Review）

无。

### 3.3 计划待补项（Planned Gap）

无。

### 3.4 级联抑制记录（Suppressed）

| 严重度 | 告警键 | 状态 | 出处 | 原因 |
| :---: | :--- | :---: | :--- | :--- |
| `Major` | `R6(C1, latency)` | `suppressed` | - | 指标 'latency' 未通过 R3（缺失/待补/待核实），抑制对应 R6 |

## 4. 建议优先修复清单（加权集合覆盖）

| 求解器 | 优化模式 | 总成本 | 覆盖权重 | 探索节点数 | 耗时 (ms) | 备注 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `greedy` (`greedy`) | `min_cost_cover` | 7.00 | 26/26 | 16 | 0.038 | - |
| `exact` (`exact_bnb`) | `min_cost_cover` | 6.12 | 26/26 | 18 | 0.114 | - |

### 方案 `greedy`（greedy，总成本 `7.00`）

1. **`auto_r3_C1_latency`**（成本 `1.00`，来源 `auto_atomic`）：为主张 C1 补测必需指标 'latency' → 覆盖 `R3(C1, latency)`
2. **`auto_r7_C1`**（成本 `2.50`，来源 `auto_atomic`）：为主张 C1 增加独立高权重实验或验证其依赖假设以提升支撑度 → 覆盖 `R7(C1)`
3. **`auto_r8_A1`**（成本 `1.50`，来源 `auto_atomic`）：补充前置假设 A1 的理论或实证验证 (verified=true) → 覆盖 `R8(A1)`
4. **`auto_r5_M1_longbench_test_v1`**（成本 `2.00`，来源 `auto_atomic`）：在条件 'longbench_test_v1' 下为核心模块 M1 补充消融实验 (ABLATES) → 覆盖 `R5(M1, longbench_test_v1)`

### 方案 `exact`（exact_bnb，总成本 `6.12`）

1. **`auto_r8_A1`**（成本 `1.50`，来源 `auto_atomic`）：补充前置假设 A1 的理论或实证验证 (verified=true) → 覆盖 `R8(A1)`
2. **`auto_joint_claim_C1`**（成本 `2.62`，来源 `auto_composite`）：为主张 C1 设计一次综合评测实验同时解决 2 项缺口 → 覆盖 `R3(C1, latency), R7(C1)`
3. **`auto_r5_M1_longbench_test_v1`**（成本 `2.00`，来源 `auto_atomic`）：在条件 'longbench_test_v1' 下为核心模块 M1 补充消融实验 (ABLATES) → 覆盖 `R5(M1, longbench_test_v1)`

## 5. 论证图可视化（Mermaid）

> 图例：红 = Critical，黄 = Major，橙 = Minor，蓝虚线 = 待核实/计划待补，绿 = 未发现缺口。

```mermaid
flowchart TD
    classDef critical fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d;
    classDef major fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f;
    classDef minor fill:#ffedd5,stroke:#ea580c,stroke-width:1.5px,color:#7c2d12;
    classDef needs_review fill:#e0f2fe,stroke:#0284c7,stroke-width:1.5px,stroke-dasharray:4 2,color:#0c4a6e;
    classDef healthy fill:#dcfce7,stroke:#16a34a,stroke-width:1.5px,color:#14532d;
    A1["A1 [Assumption] 长文本注意力矩阵具有局部块稀疏性"]
    B1["B1 [Baseline] FlashAttention-2"]
    C1["C1 [Claim] 端到端推理延迟降低 40% 且精度无损 | score=0.38"]
    E1["E1 [Experiment] LongBench 基准精度对比实验"]
    M1["M1 [Method] 轻量动态路由门控模块"]
    MT1["MT1 [Metric] Exact Match / F1"]
    C1 -.->|DEPENDS_ON| M1
    M1 -.->|DEPENDS_ON| A1
    E1 -->|SUPPORTS (0.90)| C1
    E1 -->|MEASURED_BY| MT1
    E1 -->|COMPARES_WITH| B1
    class A1 minor
    class B1 healthy
    class C1 critical
    class E1 healthy
    class M1 minor
    class MT1 healthy
```
