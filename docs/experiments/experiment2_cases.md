# 实验 2：证据缺口检核与对照评测报告

## 2A 规则回归与跨范围测试

- 合成回归与对照改动数：`16`，跨范围回归数：`8`
- 总体状态：**全部通过 (PASS)**

## 2B 受控缺陷注入与负对照（`direct_only` vs `full_graph`，评测 R2/R3/R5/R6）

- 母图数量：`3`，总变体/案例数：`13`
- 负对照不变性检查：**全部通过 (PASS)**
- 统一排除环内主张数：`1`

| 方法 | TP | FP | FN | Precision | Recall | F1 | 干净图误报率 | 已知适用项待核实率 | 人工未知项越界 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| direct_only (直接检查基线) | 8 | 3 | 1 | 0.7273 | 0.8889 | 0.8000 | 2/6 (0.3333) | 0/29 (0.0000) | 0/0 |
| full_graph (完整图方法) | 9 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0/6 (0.0000) | 0/29 (0.0000) | 0/0 |

### 2B 分组对照（直接证据组 vs 多跳证据组）

| 分组 | 方法 | TP | FP | FN | P | R | F1 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `direct` | `direct_only` | 8 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `direct` | `full_graph` | 8 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `multihop` | `direct_only` | 0 | 3 | 1 | 0.0000 | 0.0000 | 0.0000 |
| `multihop` | `full_graph` | 1 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |

### 2B 完整图相对直接基线的逐项差异
- 完整图纠正的错误（`fixed_by_full`）：`4` 项 — `[('m2_multihop', 'R2', 'C_main', ''), ('m2_v1_del_indirect_ablation', 'R2', 'C_main', ''), ('m2_v1_del_indirect_ablation', 'R5', 'M2', 'ctx_m2'), ('neg_04_m1_diamond', 'R2', 'C1', '')]`
- 完整图引入的错误（`introduced_by_full`）：`0` 项 — `[]`
- 两者都错（`both_wrong`）：`0` 项 — `[]`

### 2B 菱形重复证据路径单列分析
- 案例 `neg_04_m1_diamond` 主张 `C1`：原单路径 score=`0.7650` → 双路径菱形 score=`0.8280`，主规则告警不变=`True`。Noisy-OR 沿双路径聚合会抬高重复来源的启发式 score，R2/R3/R5/R6 证据覆盖告警集合保持不变。

## 2C 真实论文留出评测

- 状态：已执行，独立论文数 `20` （满足 >= 3 篇独立留出案例数；小样本单人标注仅用于案例分析，不宣称泛化能力）
- 冻结完整性校验：**PASS**（`41/41` 项 SHA-256 匹配（其中 6 个文件经 CRLF→LF 归一化匹配））

| 方法 | TP | FP | FN | Precision | Recall | F1 | 干净图误报率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `direct_only` | 7 | 11 | 0 | 0.3889 | 1.0000 | 0.5600 | 8/13 (0.6154) |
| `full_graph` | 7 | 5 | 0 | 0.5833 | 1.0000 | 0.7368 | 3/13 (0.2308) |

### 2C 摘要 (`excerpt`) 与全文 (`reviewed`) 配对分析
- 配对论文数：`20`
- 摘要模式下标记为待核实（`needs_review`）的主规则条目数：`81`
- 摘要模式下越界断言为确认缺陷（`confirmed`）的次数：`0`

### 2C 逐篇差异对照（`direct_only` vs `full_graph`）

| 论文 | 完整图纠正 (`fixed_by_full`) | 完整图引入 (`introduced_by_full`) | 两者都错 (`both_wrong`) | 摘要待核实 / 越界 |
| :--- | :--- | :--- | :--- | :---: |
| `p1_lora` | `[]` | `[]` | `[]` | 4 / 0 |
| `p2_mobilenet` | `[]` | `[]` | `[]` | 4 / 0 |
| `p3_gat` | `[('holdout_gat_reviewed', 'R2', 'C_general', '')]` | `[]` | `[]` | 5 / 0 |
| `p4_flashattention` | `[('holdout_flashattention_reviewed', 'R2', 'C_long', '')]` | `[]` | `[]` | 4 / 0 |
| `p5_qlora` | `[]` | `[]` | `[]` | 4 / 0 |
| `p6_specdec` | `[]` | `[]` | `[('holdout_specdec_reviewed', 'R5', 'M_spec', 'spec_theory')]` | 4 / 0 |
| `p7_streamingllm` | `[('holdout_streamingllm_reviewed', 'R2', 'C_deploy', '')]` | `[]` | `[]` | 4 / 0 |
| `p8_shufflenet` | `[]` | `[]` | `[]` | 6 / 0 |
| `p9_convnext` | `[('holdout_convnext_reviewed', 'R2', 'C_pure_cnn', '')]` | `[]` | `[]` | 4 / 0 |
| `p10_vit` | `[]` | `[]` | `[]` | 2 / 0 |
| `p11_tome` | `[]` | `[]` | `[]` | 4 / 0 |
| `p12_vllm` | `[('holdout_vllm_reviewed', 'R2', 'C_sys', '')]` | `[]` | `[]` | 4 / 0 |
| `p13_smoothquant` | `[]` | `[]` | `[]` | 2 / 0 |
| `p14_h2o` | `[]` | `[]` | `[('holdout_h2o_reviewed', 'R5', 'M_h2o', 'h2o_theory')]` | 4 / 0 |
| `p15_graphsage` | `[('holdout_graphsage_reviewed', 'R2', 'C_unseen', '')]` | `[]` | `[]` | 4 / 0 |
| `p16_gin` | `[]` | `[]` | `[('holdout_gin_reviewed', 'R5', 'M_gin_sum', 'wl_theory')]` | 4 / 0 |
| `p17_trades` | `[]` | `[]` | `[('holdout_trades_reviewed', 'R5', 'M_trades', 'trades_theory')]` | 4 / 0 |
| `p18_dpsgd` | `[]` | `[]` | `[('holdout_dpsgd_reviewed', 'R5', 'M_moments', 'dp_theory')]` | 5 / 0 |
| `p19_smoothllm` | `[]` | `[]` | `[]` | 3 / 0 |
| `p20_gradcam` | `[]` | `[]` | `[]` | 6 / 0 |
