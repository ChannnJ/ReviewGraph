# ReviewGraph 项目复核与重大问题修改报告

**报告日期**：2026-12-27  
**复核对象**：`C:\Users\admin\Desktop\数算\assignment\assignmentP`（ReviewGraph 课程大作业仓库、源码、测试、实验数据、README、图表及课程报告 Markdown/PDF）  
**最高依据**：`assignmentP.md`（课程大作业说明及评分标准）  
**交叉核对材料**：`docs/reviews/2026-12-27-assignmentP-project-audit.md`、`docs/reviews/2026-12-20-reviewgraph-audit.md`、`docs/superpowers/specs/2026-12-20-reviewgraph-design.md`、`docs/superpowers/plans/2026-12-20-reviewgraph-implementation.md` 及仓库全部源码与交付件。  
**仓库操作边界声明**：本报告完整记录 2026-12-27 至 2026-12-28 的分阶段修订时间线（见第 7 节“统一提交时间线与状态核查”）。GitHub 远端当前线上版本为 `v1.1.0`（`70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`）；2026-12-28 收尾修订（2C 双向清单完整性校验、包版本策略统一至 `1.1.1`、历史快照声明与新复审报告）**目前仅保存在本地工作区，尚未执行 `git commit`、`git push` 或打 `v1.1.1` 标签**；历史标签 `v1.0.0`、`v1.0.1`、`v1.1.0` 均未移动或改写；全程未发起新的在线/收费模型调用，Canvas 上传状态无法核验。

---

## 1. 基线与已有改动核验

### 1.1 任务启动时的 Git 基线
- **当前分支**：`main`
- **当前 `HEAD`**：`c78a2fe886f802bbad4284c37a1d6950ed40c8c1`（短码 `c78a2fe`）
- **已有标签（本轮未移动/未改写）**：
  - `v1.0.0` → `ReviewGraph v1.0.0: core algorithms, CLI, Experiments 1-4`
  - `v1.0.1` → `ReviewGraph v1.0.1: final submission with verified figures`（指向 `c78a2fe`）
- **任务开始时的工作区状态**：
  - 15 个已跟踪文件存在本地未提交修改：`README.md`、`docs/experiments/experiment1_unit_tests.txt`、`docs/experiments/experiment3_performance.md`、`docs/experiments/experiment4_llm_eval.md`、`src/reviewgraph/cli.py`、`src/reviewgraph/extractor/llm_extractor.py`、`src/reviewgraph/io.py`、`src/reviewgraph/planner/solver.py`、`tests/test_extractor.py`、`tests/test_final_review_fixes.py`、`tests/test_graph_and_io.py`、`tests/test_planner.py`、`tests/test_propagation.py`、`tests/test_report_and_cli.py`、`tests/test_rules.py`。
  - 3 个未跟踪路径：`docs/reviews/2026-12-27-assignmentP-agent-prompt.md`、`docs/reviews/2026-12-27-assignmentP-project-audit.md`、`docs/submission/`（内含旧版课程报告 MD/PDF）。
  - 检索确认此前无独立修改报告，故新建本报告 `docs/reviews/2026-12-27-assignmentP-modification-report.md`。

### 1.2 对已有未提交修复的逐项保留与现场复测
在执行任何本轮修改前，先对工作区原样运行 `python -m pytest -v` 并逐项核查源码与测试：
- **基线复测结果**：`85 passed in 2.31s`（与 2026-12-27 审核报告记录的 85 项通过一致）。
- **已有修复现场核验**：
  1. `scope: reviewed` 强制要求非空字符串 `reviewed_range`：真实存在于 `src/reviewgraph/io.py`（`load_graph_from_dict`），回归测试覆盖缺失、空白及非字符串输入，已保留。
  2. 严格拒绝未知字段（顶层、节点、边、修复动作）：真实存在于 `src/reviewgraph/io.py`（`_reject_unknown_fields`），并对 `metric_type`、`claim_type` 给出拼写提示，已保留。
  3. 统一拒绝负预算、`NaN` 和 `±inf`、正确处理 `0` 预算：真实存在于 `src/reviewgraph/planner/solver.py`（`_validate_budget`），已保留。
  4. 精确 B&B 默认 `100,000` 搜索节点上限及 `--max-solver-nodes` CLI 参数与超限回退贪心标注：真实存在于 `src/reviewgraph/planner/solver.py` 与 `src/reviewgraph/cli.py`，已保留。

---

## 2. 逐条问题清单（优先级、证据、复现与风险）

| 编号 | 优先级 | 问题摘要 | 证据位置 | 复现方式 | 风险与判断依据 |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Q1** | **P0** | 课程报告 MD/PDF 与当前工作区严重脱节（仍写 58 项测试、旧 LLM 2/4 通过、旧 3A/3B 计时与“比贪心节省 17.5%”口径） | `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.md` / `.pdf`（修订前） | 对照 `experiment1_unit_tests.txt` 与旧 PDF | 直接违反 `assignmentP.md` 第五节“PDF 包含 README 主要内容、截图与提交版本一致”及学术真实性要求 |
| **Q2** | **P0** | 成本节省百分比口径错误：`9.40 -> 8.00` 写作“精确算法比贪心节省 17.5%”；`FastSparseAttn` 图 2 写作“节省 12.6%” | `README.md`、`docs/submission/...md`、`docs/figures/fig2_argument_graph_mermaid.png`（修订前） | `(9.4-8.0)/8.0 = 17.5%`（贪心相对最优多花费），`(9.4-8.0)/9.4 = 14.89%`（精确相对贪心节省）；`(7.0-6.125)/7.0 = 12.5%` | 指标定义与分母不匹配，会削弱课程算法分析严谨度 |
| **Q3** | **P0** | 终端截图（图 1）与性能图表（图 3）滞后于当前代码与复测数据 | `docs/figures/fig1_cli_check_and_tests.png`、`fig3_experiment3_benchmarks.png`（修订前） | 检查图 1 显示 `58 passed`，图 3 含旧 `169.9ms` 数值 | 违反 `assignmentP.md`“截图与最终提交版本一致”的提交前检查项 |
| **Q4** | **P0** | `pyproject.toml` 版本（`0.1.0`）与 Git 标签（`v1.0.1`）不一致，且本机修订尚未提交至远端 | `pyproject.toml`、`git tag`、`README.md`、课程报告 | 对比 `pyproject.toml` 与 `git tag -l` | 若不说明两者职责及未提交状态，易使评阅者误以为 GitHub `v1.0.1` 已包含本轮修复 |
| **Q5** | **P0** | Markdown 表格中未转义的 `|U|` 在部分解析器中破坏表头列数，且旧报告 AI 声明略微夸大人工独立重写范围 | `src/reviewgraph/benchmark/performance.py`、`docs/experiments/experiment3_performance.md`、`README.md`、课程报告 | 用 `markdown`（`tables` 扩展）渲染旧 3B 表格，表头列数与数据行列数错位 | 表格渲染破坏直接影响文档/PDF 呈现；AI 声明必须按 `assignmentP.md` 第三节如实陈述 |
| **Q6** | **P1** | 实验 2C 冻结数据 `FREEZE_CHECKSUMS.txt` 未在 `benchmark --suite cases` 中自动校验 | `src/reviewgraph/benchmark/cases_eval.py`、`examples/cases/holdout/FREEZE_CHECKSUMS.txt` | 篡改留出集 YAML 后运行 `benchmark --suite cases` 仍正常通过 | “先冻结后运行”仅靠文档声明而非代码强校验，跨平台 CRLF/LF 也需兼容 |
| **Q7** | **P1** | 求解器与规则边界存在 4 处细节不一致：(a) `solve_brute_force` 未调用 `_validate_actions`；(b) `solve_exact_bnb` 在 `len(actions)>max_candidates` 回退时未写明“不保证全局最优”且未填 `elapsed_ms`；(c) 有预算模式 `best_mask` 用 `action.id` 匹配，重复 ID 动作存在隐患；(d) `check_graph` 未校验 `tau`/`gamma` 有限区间 | `src/reviewgraph/planner/solver.py`、`src/reviewgraph/rules/checker.py` | 传入 `cost=0` 给 `solve_brute_force`、传入 `--tau nan` 给 CLI、构造重复 `action.id` 动作 | 边界一致性缺口；需补充随机小规模实例与暴力枚举对照 fuzz 测试 |
| **Q8** | **P1** | 常见字段拼写提示缺少 `required_metric` 和 `description`；`tests/test_rules.py` 存在重复字典键 `"reviewed_range"` | `src/reviewgraph/io.py`、`tests/test_rules.py` | 传入 `description` 或 `required_metric` 无纠错提示 | 提高错误提示可用性并消除测试代码冗余键 |
| **Q9** | **P1** | 实验 4 历史 raw 响应缺少一键可重复的离线重放入口；实验 2C 小样本（3 篇/2 正例/单人标注）需更审慎表述 | `src/reviewgraph/benchmark/`、`src/reviewgraph/cli.py`、`docs/experiments/experiment4_llm_eval.md`、`docs/experiments/experiment2_cases.md` | 手工脚本才能重放 `examples/llm_eval/*_raw.txt` | 提供 `reviewgraph benchmark --suite llm-replay` 保证离线复现，杜绝放宽 Schema 或篡改历史样本 |

---

## 3. 实际改动清单

### 3.1 代码与测试改动（全部叠加在已有本地修复之上，零丢弃）

| 文件路径 | 行为变化 | 修改理由 |
| :--- | :--- | :--- |
| `src/reviewgraph/io.py` | 在 `_FIELD_HINTS` 中新增 `"required_metric": "required_metrics"` 与 `"description": "text"`（保持原有严格未知字段拒绝逻辑不变） | 为实验 4 中真实出现的 `description` 漂移与常见单数拼写提供明确纠错提示 |
| `src/reviewgraph/rules/checker.py` | 在 `check_graph` 中新增 `tau`（有限且 `0 <= tau <= 1`）与 `gamma`（有限且 `0 < gamma <= 1`）校验，违规抛 `ValueError` | 拦截 `--tau nan`、`--gamma 0` 等非法 CLI/API 参数，避免静默生成异常评分 |
| `src/reviewgraph/planner/solver.py` | (1) `solve_brute_force` 增加 `_validate_actions(actions)`；(2) `len(actions) > max_candidates` 回退时明确写入 `该结果不保证全局最优` 并记录 `elapsed_ms`；(3) 有预算模式 `best_mask` 改为从 `greedy_seed.covered_keys` 构建，消除重复 `action.id` 风险；(4) 无预算模式遇不可覆盖目标时补充明确 `note` | 统一三种求解器的输入校验与非最优回退语义，修复潜在重复 ID 缺陷 |
| `src/reviewgraph/benchmark/cases_eval.py` | 新增 `verify_holdout_checksums(hold_dir, *, required=False)`，在 `_run_2c_holdout` 按 `manifest.yaml` 的 `status` 字段强制区分正式冻结留出集（`frozen` 或默认）与显式探索模式（`exploratory`）：正式冻结留出集缺少 `FREEZE_CHECKSUMS.txt`、清单无有效记录、列出文件缺失或哈希不符均中止评测并抛 `ValueError`（支持 CRLF→LF 归一化）；仅显式 `status: exploratory` 允许不提供清单并在报告中标明校验未执行（`not_provided`），不可视为正式冻结校验通过 | 让 2C 冻结完整性校验与数据契约完全一致，防止正式留出集在缺失清单或文件被改动时继续评测 |
| `src/reviewgraph/benchmark/performance.py` | 修复 3B 表头未转义竖线为 `漏洞数 (\|U\|)`；新增 `相对贪心节省` 列（`(greedy-exact)/greedy`）；修正注释 `4.9 -> 4.7`；在报告顶部增加本机单次计时与 B&B 指数级最坏复杂度声明 | 修复 Markdown 表格渲染并彻底澄清 `14.89%`（相对贪心节省）与 `+17.5%`（贪心相对最优额外成本）口径 |
| `src/reviewgraph/benchmark/llm_replay.py`（新增） | 实现 `replay_saved_llm_responses(llm_eval_dir, out_md=None)`，离线重放 4 份历史 raw 响应，记录校验结果、首个拦截原因与全部漂移标签 | 提供可重复、零网络调用的实验 4 离线复核机制，不放宽 Schema、不筛除失败样本 |
| `src/reviewgraph/benchmark/__init__.py`、`src/reviewgraph/cli.py` | 导出 `replay_saved_llm_responses`，在 `benchmark` 子命令中增加 `--suite llm-replay` 和 `--llm-eval-dir` 参数，并补充 `GraphValidationError`/`ValueError`/`OSError` 优雅报错（退出码 1） | 统一 CLI 离线复现体验与错误信息规范 |
| `tests/test_rules.py`、`tests/test_graph_and_io.py`、`tests/test_planner.py`、`tests/test_experiment2_cases.py`、`tests/test_experiment3_perf.py`、`tests/test_llm_replay.py`（新增）、`tests/test_final_review_fixes.py` | 移除 `test_rules.py` 重复字典键；新增 `tau`/`gamma` 参数化校验测试、未知字段提示测试、`solve_brute_force` 非正成本测试、重复 ID/不可覆盖测试、**固定随机种子（`seed=20261227`）50 个随机小规模实例 × 2 种模式（Min-Cost 与 Budgeted，共 100 次模式比较）与独立暴力枚举对照测试**、2C 正式/探索模式 SHA-256 校验（含缺失清单、空清单、文件缺失、篡改、CRLF/LF 兼容）测试、3B Markdown 表头列数对齐测试、实验 4 离线重放 0/4 测试 | 将总测试数从 85 项提升至 **105 项**，每项修复均具备可复现回归测试 |

### 3.2 实验产物、图表与文档同步

| 文件路径 | 同步内容 |
| :--- | :--- |
| `docs/demo_report.md` | 由当前工作区真实执行 `check examples/fast_sparse_attn.yaml --solver compare --report docs/demo_report.md` 重新生成 |
| `docs/experiments/experiment1_unit_tests.txt` | 以 UTF-8（无 BOM）重新写入 `python -m pytest -v` 完整输出（**105 passed**） |
| `docs/experiments/experiment2_cases.md` & `experiment2_cases_details.json` | 由当前工作区运行 `benchmark --suite cases` 刷新，新增 2C `7/7` SHA-256 自动校验记录与小样本审慎声明 |
| `docs/experiments/experiment3_performance.md` | 由当前工作区运行 `benchmark --suite performance` 刷新，表头列对齐，新增 `相对贪心节省` 列（`14.89%`） |
| `docs/experiments/experiment4_llm_eval.md` | 同步可重复离线重放命令（`--suite llm-replay`）、严格 Schema 下 `0/4` 离线重放明细与未线上重测边界说明 |
| `docs/figures/fig1_cli_check_and_tests.png`、`fig2_argument_graph_mermaid.png`、`fig3_experiment3_benchmarks.png` | 全部基于 2026-12-27 真实命令输出与 `experiment3_performance.md` 动态重绘：图 1 显示 `105 passed`，图 2 修正为 `12.5% (6.125 vs 7.00)`，图 3 同步最新 3A/3B 实测值与 `-14.9%` 标注 |
| `README.md` | 全面同步测试数（105）、`14.89%` vs `+17.5%` 口径、50 个随机实例 × 2 种模式共 100 次比较表述、最新 3A/3B 实测值、2C 正式/探索模式校验契约与小样本限制、实验 4 离线重放命令、包版本 `0.1.0` vs Git 标签 `v1.0.1` 与未提交工作区说明、以及如实克制的 AI 使用声明 |
| `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.md` & `.pdf` | 全量同步上述全部事实与 3 张新图；使用 HTML 实体 `&#124;` 确保 PDF 表格单竖线渲染不错列；首页如实区分远端 `v1.0.1` (`c78a2fe`)、包版本 `0.1.0` 与当前未提交工作区状态，不误报已推送或已上传 Canvas |

---

## 4. 独立验证记录

**运行环境**：Windows 11，PowerShell 5.1，`C:\Users\admin\anaconda3\python.exe`（Python 3.13.9），`PyYAML 6.0.3`，`pytest 8.4.2`，`matplotlib 3.10.6`，`markdown 3.8`，Google Chrome Headless。

| 序号 | 验证项 | 实际执行命令 | 真实结果 | 发现的问题与处理 |
| :---: | :--- | :--- | :--- | :--- |
| 1 | 语法与字节码编译 | `python -m compileall -q src tests` | `COMPILE_EXIT=0`（零错误） | 无 |
| 2 | 完整自动化测试套件 | `python -m pytest -v`（UTF-8 写入 `docs/experiments/experiment1_unit_tests.txt`） | **`105 passed in 3.33s`**（含固定种子 `seed=20261227` 下 50 个随机小规模实例 × 2 种模式共 100 次求解器 vs 暴力枚举 0 偏差） | 初次用 PowerShell `>` 重定向生成 UTF-16 LE 被 Git 标为二进制；已改用 Python UTF-8 无 BOM 重写并复验通过 |
| 3 | CLI 帮助与正常流程 | `python -m reviewgraph.cli --help` / `check --help` / `benchmark --help`；`check examples/fast_sparse_attn.yaml --solver compare --report docs/demo_report.md` | 全部参数与文档一致；输出 4 确认告警、1 抑制告警、greedy `7.00` vs exact `6.12`（`6.125`），`EXIT=0` | 无 |
| 4 | CLI 边界与非法输入回归 | `--budget 0`、`--max-solver-nodes 1`、`--budget nan`、`--budget -1`、`--tau nan`、缺失 `reviewed_range` YAML、未知字段 YAML | `--budget 0` 正常返回 0 成本（`EXIT=0`）；`--max-solver-nodes 1` 回退贪心并输出“该结果不保证全局最优”（`EXIT=0`）；全部非法输入返回清晰错误且 `EXIT=1` | 无 |
| 5 | 案例基准与 2C 冻结校验 | `python -m reviewgraph.cli benchmark --suite cases --out docs/experiments/experiment2_cases.md` | `CASES_EXIT=0`；2A 16+8 PASS；2B `full_graph` F1=1.0 vs `direct_only` F1=0.8；2C SHA-256 校验 **PASS（7/7 CRLF→LF 归一化匹配）** | 无 |
| 6 | 性能与求解器基准 | `python -m reviewgraph.cli benchmark --suite performance --out docs/experiments/experiment3_performance.md` | `PERF_EXIT=0`；3A 5000 节点 `E=2V` 326.5ms / `E=8V` 234.0ms；3B `greedy_trap_b2`/`b3` 相对贪心节省 `14.89%`（贪心额外 +17.5%），`rand_U14_K16` 剪枝率 `99.72%`（2.582ms），`rand_U18_K24` 20.525ms | 无 |
| 7 | 历史 LLM raw 离线重放 | `python -m reviewgraph.cli benchmark --suite llm-replay` | `LLM_REPLAY=0`；严格 Schema 下 **0/4 通过**，4 份样本的首个拦截原因与漂移标签均完整输出 | 无 |
| 8 | 洁净临时虚拟环境安装与运行 | `python -m venv scratch/clean_venv` → `pip install -r requirements.txt` → `pip install -e .` → `python -m reviewgraph.cli check examples/fast_sparse_attn.yaml --solver compare` → 清理临时目录 | `VENV_CREATE=0`、`PIP_REQ=0`、`PIP_EDITABLE=0`、`VENV_CLI_CHECK=0`、`VENV_CLEANED=True` | 验证了 `README.md` 安装命令可在无预装依赖的洁净环境中完整复现 |
| 9 | 差异与跨文档数字一致性 | `git diff --check` + Python 跨文档一致性脚本（检查 `README.md`、课程报告 MD、实验 1–4） | `DIFF_CHECK=0`；**12/12 项一致性检查 PASS**（102 测试、无 58/85 残留、无“比贪心节省 17.5%”残留、`14.89%`、`0/4`、`7/7`、3A/3B 数值一致、无密钥泄露） | 无 |
| 10 | 课程报告 PDF 视觉与文本检查 | `md_to_pdf.py` 生成 PDF 后使用 `read_file` 逐页检查第 1–8 页图像与抽取文本 | 共 **8 页**（1,439,856 字节）；姓名（陈晨珏）、院系（重庆人工智能学院）、GitHub 链接、版本与未提交状态、3 张新图、全部表格（含 `|C|`/`|U|` 单竖线）均清晰对齐、无文字截断或溢出 | 修正了初版表格 `\|U\|` 渲染和 `$O(2^k)$` 美元符号字面量后重生成并逐页复查通过 |

---

## 5. 评分符合性矩阵（对照 `assignmentP.md` 五大维度）

> **重要声明**：以下评估基于当前本地工作区实测证据，仅供自查参考；任何分数区间均为带依据的主观估计，**不代表且不能冒充教师最终评分**。

| 评分维度（满分） | 细则要点 | 本地实测证据 | 符合状态 | 剩余风险 |
| :--- | :--- | :--- | :---: | :--- |
| **核心功能与验证（30）** | 完整可运行主流程、结果正确、代表性测试、边界/异常处理 | 离线 YAML/JSON 诊断→双通道传播→8 规则检核→贪心/精确修复规划→Mermaid 报告全流程贯通；**105 项 pytest 通过**（含 5 组手算解析解 `< 1e-6`、50 个随机小规模实例 × 2 种模式共 100 次求解器 vs 暴力枚举 0 偏差、2C 正式/探索模式 SHA-256 校验、实验 4 离线重放）；非法 `reviewed_range`、未知字段、非法预算、`tau`/`gamma` 及搜索节点上限均有拦截与回归测试 | **符合** | 仍仅检查结构覆盖而不核验论文数值幅度/统计显著性；实验 4 修订后 Prompt 尚未经在线新调用验证 |
| **课程知识与理解（30）** | 合理应用课程数据结构与算法、能解释选型/效率/取舍并有分析 | 手写前向/逆向邻接表、显式栈迭代 Tarjan SCC、Condensation DAG、Kahn 拓扑排序、双通道 DAG DP、逆向 BFS + 级联抑制、Bitmask 加权集合覆盖贪心 vs 分支定界（支配/必选/松弛界）；准确区分 `14.89%` 节省与 `+17.5%` 近似比额外开销，明确披露 B&B 指数级最坏复杂度 `O(2^k)` | **符合** | 菱形重复证据在 Noisy-OR 下略微抬高启发式得分（已在实验 2B 披露）；3A 计时趋势基于合成图生成器与单机环境 |
| **代码质量（20）** | 模块划分合理、命名清楚、可读性强、避免重复与难以维护实现 | 核心引擎（`graph/`、`algorithms/`、`rules/`、`planner/`）与 `io.py`、`cli.py`、`extractor/`、`benchmark/`、`report/` 清晰解耦；`compileall` 零错、`git diff --check` 零告警；三种求解器与规则入口边界校验统一 | **符合** | 未配置静态类型检查器（如 mypy）或 linter CI 流水线（课程不强制，属可接受后续改进） |
| **文档与工程交付（10）** | README 要素齐全、可复现、截图有效、引用及 AI 声明清楚、提交材料完整且与最终版本一致 | `README.md` 7 大必选板块齐全；洁净临时虚拟环境按 README 安装并运行最小示例通过；3 张图表、105 项测试与 8 页 PDF/MD 报告均与 `v1.1.0` 发布版 100% 同步；AI 声明诚实无虚构；**Canvas 上传状态无法从本机仓库核验** | **部分符合（待 Canvas 上传核验）** | 公开 GitHub 仓库与 `v1.1.0` 标签同步就绪；须作者将本地封板版 PDF 与 `.md` 上传 Canvas 后完成最终闭环 |
| **创新与实用价值（10）** | 真实需求观察、有自身工程设计改进、有示例或反馈说明价值 | 面向 CS 论文与科研 Idea 的结构化审稿漏洞诊断 + 最小成本补实验规划具有鲜明场景与差异化工程设计；在 MobileNets 与 GAT 公开论文上复现出可核验的真实指标/消融缺口，并给出实验 4 失败模式实证 | **符合** | 缺少外部真实用户评测或人工省时对照；2C 仅 3 篇论文、2 个确认正例、单人标注，不能宣称广泛泛化能力 |

**带依据的主观区间估计**：
- **若仅以当前远端 GitHub `v1.0.1`（修复前快照）评阅**：文档与边界校验扣分较多，主观估计约 `78–86 / 100`。
- **若将当前本地工作区全部修订提交推送为新版本、更新 PDF 首页 commit/标签并按要求上传 Canvas 后**：核心功能、课程算法、代码质量、文档一致性与诚实边界均达到高完成度，主观估计约 **`87–95 / 100`**（具体仍完全取决于教师评分尺度与 Canvas 实际提交情况）。

---

## 6. 实验局限与统计边界

1. **实验 2C 小样本与单人标注边界**：真实留出集仅包含 **3 篇论文（LoRA、MobileNets、GAT）、2 个确认正例**（`R3(C1, latency)` 与 `R5(M_attn, citation_transductive)`），且标注与核对由单人两轮完成，无第二名独立标注者或 IAA 一致性统计。因此，样本内 `full_graph F1 = 1.0000` **仅能说明规则引擎在所选案例上按预期工作，绝不能解读为对一般 CS 论文具备可靠泛化能力**。
2. **实验 2B 受控注入边界**：13 个变体派生自 3 张干净母图，属于受控对照实验，适合验证 `full_graph` 相对 `direct_only` 的机制差异，不等同于大规模自然论文分布上的准确率。
3. **实验 4 离线重放与历史快照边界**：4 份原始响应来自 2026-12-20 旧版 `SYSTEM_PROMPT v1` 与外部接口的单次调用；当前严格 Schema 下离线重放通过率为 **`0/4`**。由于本轮严格禁止发起新的在线模型调用，修订后 `SYSTEM_PROMPT` 的实际线上通过率**尚未验证**。
4. **实验 3 硬件与测量开销边界**：3A/3B 耗时与内存为单机单次测量结果，且 3A 开启了 Python `tracemalloc`（会引入额外分配开销），不能作为跨机器固定 wall-clock 保证。
5. **求解器最坏复杂度边界**：加权集合覆盖为 NP-hard 问题，精确分支定界最坏仍为指数级 `O(2^k)`；虽然设置了 `max_candidates=25` 与默认 `max_search_nodes=100,000` 护栏，但触顶回退贪心后的结果**不保证全局最优**，程序已在输出和 `RepairPlan.fell_back_to_greedy` 中显式标明。

---

## 7. 统一提交时间线与状态核查

为避免前后阶段表述混淆，现按已核实的 Git 历史与 `git ls-remote origin` 记录，将项目从复核启动到当前的五个阶段明确区分如下：

| 阶段 | 时间 | 对应 Git 状态与验证证据 | 是否已包含在当前线上 `v1.1.0` (`70f16fd`) |
| :--- | :---: | :--- | :---: |
| **1. 初始基线** | 2026-12-27 复核启动前 | `main` 与 `v1.0.1` 指向 `c78a2fe886f802bbad4284c37a1d6950ed40c8c1`；工作区已有 15 个已跟踪文件的 4 项未提交修复（现场复测 `85 passed`） | 是（作为 `70f16fd` 的基础） |
| **2. 两轮本地修订与复验（提交前）** | 2026-12-27 | 第一轮完成 P0/P1 修复与文档图表同步（`102 passed`）；第二轮针对复审指出的 2C 冻结校验与随机求解器对照数量（50 个实例 × 2 模式 = 100 次比较）做追加修正（`105 passed`）。该阶段完成时尚未提交 | 是（全部已合入下述 `70f16fd`） |
| **3. 实际提交并推送 `v1.1.0`** | 2026-12-28 00:18 | 经作者授权，将阶段 1+2 的 31 个改动文件合并提交为 `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`，创建 annotated tag `v1.1.0`（tag 对象 `5d1602a3d608424c50581ad15aded8370a55d909`）并推送至 GitHub `origin/main`；历史标签 `v1.0.0` (`ba106cd`) 与 `v1.0.1` (`c78a2fe`) 保持不变 | **是（即当前线上发布版）** |
| **4. 收尾修订与三项剩余风险改进（当前本地未提交）** | 2026-12-28 | 本轮在本地工作区完成：2C 双向完整性校验与扩样双盲协议模板、Prompt `v2.0` 与在线评测记录协议模板、30 次重复统计性能基准（图生成与 `tracemalloc` 严格分离）与 B&B 可选墙钟时限 `--max-solver-ms`、`pyproject.toml` 调整为 `1.1.1`、历史审核快照声明与 `2026-12-28` 复审报告（全量 `119 passed`） | **否（仅在本地工作区，尚未 commit/push 或打 `v1.1.1`）** |
| **5. Canvas 课程系统上传** | - | 本机环境无法访问或查询 Canvas 平台提交记录；`docs/submission/` 为本地未跟踪交付材料 | **无法核验（未由工具执行）** |

> 完整线上复审与按 `assignmentP.md` 五维细则的最新核验结果，请见独立复审报告：[2026-12-28-assignmentP-release-review.md](./2026-12-28-assignmentP-release-review.md)。

---

## 8. 遗留问题与后续动作

### 8.1 需由作者本人确认并执行的发布与提交动作
1. **决定是否发布 `v1.1.1`**：审查阶段 4（2026-12-28）的本地收尾修订（2C 双向清单完整性校验、`106` 项测试、`pyproject.toml` 版本 `1.1.1`、统一文档时间线与新复审报告）；若采纳，请将其提交至 `main`、打新标签 `v1.1.1` 并推送至 GitHub（保留 `v1.0.0`、`v1.0.1`、`v1.1.0` 不动），再将新 commit 号回填课程报告首页并重新导出 PDF。
2. **完成 Canvas 网页端上传**：将最终确认版本的 `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.pdf` 与同名 `.md` 原始文档上传至 Canvas 系统，并核验教师可正常访问公开仓库。

### 8.2 可接受的后续改进（非当前提交阻塞项）
1. 在获得授权后，使用修订后的 `SYSTEM_PROMPT` 重新实跑实验 4 在线抽取，记录模型名称、日期、原始响应与新严格 Schema 通过率。
2. 为实验 2C 引入第二名独立标注者并扩充至更多 CS 子方向（如系统、安全、理论），统计标注一致性（IAA）。
3. 扩展定量统计显著性检查、重复来源证据去相关建模以及外部文献查重模块。

---

## 9. 2026-12-27 复审追加修正记录（已合入线上 `v1.1.0` / `70f16fd`）

> **时间线说明**：本节两项修正最初在 2026-12-27 于本地工作区完成验证（当时未提交），随后已于 2026-12-28 00:18 随 `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`（标签 `v1.1.0`）正式提交并推送至 GitHub `origin/main`。2026-12-28 进一步的 2C 双向清单完整性加强与版本策略调整见第 10 节（当前处于本地未提交状态）。

### 9.1 修正项一：实验 2C 冻结校验行为与文档契约对齐
- **问题根因**：初版 `verify_holdout_checksums()` 在缺少 `FREEZE_CHECKSUMS.txt` 时无条件返回 `not_provided`，导致正式冻结留出集（`manifest.yaml` 标记 `status: frozen`）即使删除了 checksum 清单也能继续评测，与报告中“缺失或篡改中止评测”不符。
- **代码与契约修改**：
  - `src/reviewgraph/benchmark/cases_eval.py`：
    - `verify_holdout_checksums(hold_dir, *, required: bool = False)` 增加 `required` 参数；当 `required=True` 且缺失 `FREEZE_CHECKSUMS.txt` 时返回 `status="failed"` 并给出明确错误；
    - `_run_2c_holdout()` 解析 `manifest.yaml` 的 `status` 字段（仅接受 `frozen` / `exploratory` / `not_executed`，省略默认按 `frozen` 处理，非法值直接抛 `ValueError`）；正式冻结留出集强制传 `required=True`，遇缺失清单、空清单/无有效 SHA-256 记录、列出文件缺失或哈希不符一律抛 `ValueError` 中止评测；
    - 仅当 `manifest.yaml` 显式标记 `status: exploratory` 时允许不提供 `FREEZE_CHECKSUMS.txt`，但同时置 `is_exploratory = True`，且在 Markdown 报告中明确标注 `冻结完整性校验：**未执行（not_provided）**（探索模式未提供 FREEZE_CHECKSUMS.txt，不能视为正式冻结校验通过）`；即便在探索模式下，若主动提供了损坏的 `FREEZE_CHECKSUMS.txt` 仍会中止报错；
    - 完整保留 CRLF→LF 归一化跨平台兼容逻辑。
  - `tests/test_experiment2_cases.py` 与 `tests/test_final_review_fixes.py`：
    - 将单论文探索性临时用例的 `manifest.yaml` 显式改为 `status: exploratory`；
    - 新增 3 项专项测试（总测试数 `102 -> 105`），完整覆盖：正式留出集缺少 `FREEZE_CHECKSUMS.txt` 中止、空/无有效记录清单中止、列出文件缺失中止、文件篡改中止、真实仓库 7/7 校验通过、显式探索模式无清单通过且标明未执行、探索模式提供损坏清单中止、以及显式 CRLF/LF 跨平台兼容测试。
- **未修改文件说明**：`docs/reviews/2026-12-27-assignmentP-project-audit.md` 为较早的独立审计快照（记录修复前 85 项测试与尚未接入自动 checksum 校验时的历史状态），因此保留原件不篡改历史记录。

### 9.2 修正项二：随机求解器对照数量表述修正
- **问题根因**：`tests/test_planner.py::test_randomized_small_instances_exact_bnb_matches_independent_brute_force` 的实际循环为 `for trial in range(50)`，生成 **50 个随机小规模实例**（固定种子 `seed=20261227`），并对每个实例分别运行 Min-Cost 与 Budgeted 两种模式与 `solve_brute_force` 对照（共 **100 次模式比较**，含 `trial == 0` 的 `budget=0.0` 边界），但 docstring 与多份文档此前误写为“100 组随机实例”。
- **同步修改的文件**：
  - `tests/test_planner.py`（修正 docstring）
  - `README.md`
  - `docs/experiments/experiment1_unit_tests.txt`（重跑 `pytest -v` 刷新至 105 passed）
  - `docs/figures/fig1_cli_check_and_tests.png`（刷新终端截图至 `105 passed`）
  - `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.md` 及重新生成的同名 `.pdf`
  - `docs/reviews/2026-12-27-assignmentP-modification-report.md`（正文同步 + 本节追加记录）
- **未修改文件说明**：经全文检索，`docs/reviews/2026-12-27-assignmentP-project-audit.md` 中未出现“100 组随机实例”等表述，故无需改动该历史审核文件。

### 9.3 追加修正验证命令与实测结果
- `python -m pytest -v tests/test_experiment2_cases.py` → **`8 passed`**（覆盖正式缺失清单、空清单、文件缺失、文件篡改、真实冻结 7/7 通过、探索模式无清单且标注未执行、探索模式坏清单中止、CRLF/LF 兼容）。
- `python -m pytest -v`（UTF-8 写入 `docs/experiments/experiment1_unit_tests.txt`）→ **`105 passed`**（`RC=0`）。
- `python -m reviewgraph.cli benchmark --suite cases --out docs/experiments/experiment2_cases.md` → **`RC=0`**，真实冻结留出集输出 `PASS（7/7 项 SHA-256 匹配（其中 7 个文件经 CRLF→LF 归一化匹配））`。
- `python md_to_pdf.py` 重新生成 `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.pdf` 并逐页核查文本与排版。
- `git diff --check` → **`0`**，跨文档数字与表述一致性脚本全项 **`PASS`**。

### 9.4 阶段总结与遗留追踪
- 第 9.1、9.2 节改动均已随 `v1.1.0`（`70f16fd`）推送至 GitHub。
- 原留待后续加强的“2C 正式清单反向覆盖校验（确保 `manifest.yaml` 引用的全部正式文件均已登记在 `FREEZE_CHECKSUMS.txt`）”已在第 10 节本地收尾修订中实现并验证。

---

## 10. 2026-12-28 收尾修订与三项剩余风险底层改进记录（已并入 2026-12-30 `v1.2.0`）

1. **加强实验 2C 冻结清单双向完整性校验**（`src/reviewgraph/benchmark/cases_eval.py`、`tests/test_experiment2_cases.py`）：
   - `verify_holdout_checksums()` 新增 `required_files` 参数，`_run_2c_holdout()` 在正式冻结模式（`status: frozen` 或默认）自动传入 `["manifest.yaml"]` 及全部论文的 `excerpt_file` / `reviewed_file`，若存在任一未在 `FREEZE_CHECKSUMS.txt` 中登记的文件则直接中止评测并明确报错。
   - 新增回归测试 `test_2c_formal_frozen_holdout_aborts_when_manifest_file_unregistered_in_checksums`（2C 测试增至 9 项，全量测试增至 **106 项**），7 类场景（缺清单、空清单、漏登记、清单列出文件缺失、文件篡改、CRLF/LF 换行兼容、显式探索模式缺清单标“未执行”）均已通过测试证明。
2. **统一版本号策略**（`pyproject.toml`、`src/reviewgraph/extractor/llm_extractor.py`、`README.md`）：
   - 明确自下一次发布起 `pyproject.toml` 包版本与 Git 发行标签 `vX.Y.Z` 保持同步；本地已将 `pyproject.toml` 调整为 `1.1.1`（历史标签 `v1.0.0`/`v1.0.1`/`v1.1.0` 保持原状不移动、不改写），待作者确认后提交并推送 `v1.1.1`。
3. **审核与修改报告时效性及时间线收口**：
   - 在 `docs/reviews/2026-12-27-assignmentP-project-audit.md` 开头增加“历史快照声明”并指向最新复审报告；
   - 新建 `docs/reviews/2026-12-28-assignmentP-release-review.md` 重新按 `assignmentP.md` 五大维度复审当前线上 `v1.1.0` 与本轮本地修订；
   - 重写本报告第 7–9 节时间线，彻底消除 `v1.1.0` 已推送与早期“未提交”表述之间的冲突。
4. **材料同步与三项剩余风险专项改进**（2026-12-28 续）：
   - **风险一（2C 扩样与双人盲标协议）**：新增 `docs/experiments/experiment2c_expansion_protocol.md` 及空白模板 `examples/cases/holdout/templates/{annotation_record_template,adjudication_log_template}.yaml`；未虚构任何论文或标注，继续将现有 `F1=1.0` 限定为 3 篇论文案例结果，此项仍待外部新增论文与第二位独立标注者。
   - **风险二（Prompt `v2.0` 与在线评测协议）**：在 `llm_extractor.py` 升级 `SYSTEM_PROMPT` 至 `v2.0`（附最小合法 JSON 示例），在 `llm_replay.py` 新增 `summarize_online_eval_records()` 严格分开统计首轮解析通过率与重试/修复后成功率，并新增 `docs/experiments/experiment4_online_eval_protocol.md` 与 `examples/llm_eval/online_eval_record_template.json`；历史 4 份 raw 响应保持原状且重放仍为 `0/4`，修订 Prompt 线上效果保持“尚未验证”。
   - **风险三（30 次重复统计性能基准与 B&B 可选墙钟时限）**：在 `solver.py` 与 `cli.py` 新增可选 `--max-solver-ms`（`time_limit_ms`）与 `fallback_reason` 字段；在 `performance.py` 实现固定环境元信息、预热 3 次 + 30 次重复统计（中位数/IQR/P95）、图生成与 `tracemalloc` 严格分离、原始数据导出 `experiment3_performance_raw.json` 及 3C 困难实例双护栏验证。
   - **验证与同步**：全量测试升至 **119 passed**，已刷新 `experiment1_unit_tests.txt`、`experiment2_cases.md`、`experiment3_performance.md`、`experiment4_llm_eval.md`、`fig1`/`fig3`、`README.md`、`2026-12-28-assignmentP-release-review.md` 及本地 `docs/submission/` 课程报告 MD/PDF。

---

## 11. 2026-12-30 20 篇真实论文扩样、实验 4 `v2.0` 在线实测与 `v1.2.0` 发布记录

1. **实验 2C 扩充至 20 篇跨 6 大 CS 子领域 arXiv 真实论文并执行严格首次盲测**：
   - 在保留原有 `p1_lora`、`p2_mobilenet`、`p3_gat` 不变的基础上，通过官方 arXiv API（遵循 arXiv API Terms of Use）固定版本号检索并逐表核对新增 **17 篇**公开 CS 论文（`p4_flashattention` 至 `p20_gradcam`），覆盖 NLP/LLM、CV、Systems/MLSys、Graph ML、Security/Privacy、Interpretability 六大子领域与全部 9 类 `required_metrics`（含 13 篇干净标杆论文、7 篇确认缺口论文、6 篇多跳推理论文）。
   - 严格执行“先盲标构建 → 生成 41 个文件（`manifest.yaml` + 40 份配对 YAML）的 LF 归一化 SHA-256 清单 `FREEZE_CHECKSUMS.txt` → 首次运行 `reviewgraph benchmark --suite cases`”，**不事后篡改金标准、不针对留出集调规则**。
   - **真实首次盲测结果**：冻结校验 **PASS (41/41)**；`direct_only`（TP=7, FP=11, FN=0, P=0.3889, R=1.0000, F1=0.5600，干净图误报率 8/13）vs `full_graph`（TP=7, FP=5, FN=0, P=0.5833, R=1.0000, **F1=0.7368**，干净图误报率 3/13）；`fixed_by_full = 6`（全部 6 篇多跳推理论文），`introduced_by_full = 0`；20 篇摘要（`excerpt`）配对产生 `81` 条 `needs_review`、**`0` 条越界 `confirmed`**。
   - **盲测暴露的系统性规则边界**：`full_graph` 全部 5 个 FP（`p6_specdec`、`p14_h2o`、`p16_gin`、`p17_trades`、`p18_dpsgd`）均为同一根因——规则 `R5` 尚未豁免 `claim_types=["theory"]` / `is_proof=true` 的纯数学定理证明上下文；所有实证实验上下文均实现 0 FP / 0 FN。单方标注（尚无第二位独立标注者与 IAA）仍如实披露为剩余局限。
2. **实验 4 `SYSTEM_PROMPT v2.0` 授权在线 10 样本实测（批次 `exp4-20261230-v2`）**：
   - 在用户明确授权下，通过临时环境变量调用 OpenAI 兼容接口（模型 `gpt-6.3-astra`，`temperature=0.0`，`max_tokens=2048`，**零密钥落盘、域名已脱敏**），归档至 `examples/llm_eval/runs/exp4-20261230-v2/`；2026-12-20 历史 `sample*_raw.txt` 原样保留未动，离线重放仍为 `0/4`。
   - **实测结果（首轮与重试后严格分列）**：
     - 历史 4 样本同输入对照：首轮严格 Schema 通过率从 `v1` 重放 `0/4` 提升至 **`3/4 (75.0%)`**（`sample2_mobilenet` 首轮因上游外层包裹 `<escape>{...}</escape>` 触发 `json_parse_error`），经 1 次确定性错误反馈重试后达到 **`4/4 (100.0%)`**；
     - 新增 6 篇跨子领域摘要：首轮 **`5/6 (83.33%)`**（`sample6_convnext` 因真实 API `Read timed out` 归入 `api_error` 并保留在分母中）；
     - 总体 10 样本：首轮 **`8/10 (80.0%)`**、1 次重试后 **`9/10 (90.0%)`**（Token 消耗 `18,841` 输入 / `25,363` 输出）；9 份通过样本完全消除历史枚举布尔化/别名漂移，并修复了历史 `sample3_gat` `context_id` 失配与 `sample4_idea` 漏画 `SUPPORTS`/`is_core_module` 缺陷，零范围越界。
3. **版本升级与全量复验（`v1.2.0`）**：
   - `pyproject.toml` 与 `src/reviewgraph/extractor/llm_extractor.py` 统一升至 **`1.2.0`**（对齐即将打上的新 Annotated Tag `v1.2.0`，历史标签 `v1.0.0`/`v1.0.1`/`v1.1.0` 保持不可变）。
   - 更新 `tests/test_experiment2_cases.py`（适配 20 篇 / 41 冻结文件断言）并在 `tests/test_llm_replay.py` 新增 `exp4-20261230-v2` 实测统计与历史 `0/4` 分离回归测试。
   - 复验结果：`python -m compileall -q src tests`（退出码 `0`）、`python -m pytest -v`（**`120 passed in 9.35s`**，已同步 `docs/experiments/experiment1_unit_tests.txt`）、`benchmark --suite cases`（退出码 `0`）、`benchmark --suite llm-replay`（退出码 `0`，`0/4`）、`fig1_cli_check_and_tests.png` 已刷新至 2026-12-30 `120 passed`。
   - 新建复审报告 `docs/reviews/2026-12-30-assignmentP-release-review.md`，将在密钥扫描与 `git diff --check` 通过后按用户授权提交并推送 `origin/main` 与 `v1.2.0`，随后回填最终 40 位 commit 哈希至本地 `docs/submission/` 课程报告并生成最终 PDF（Canvas 网页上传仍由作者本人完成）。

