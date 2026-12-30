# ReviewGraph 当前线上发布版复审报告（2026-12-28）

> **历史快照声明**：本报告记录的是 2026-12-28 对 `v1.1.0` 与当时未提交工作区（119 passed、3 篇 2C 留出集、实验 4 `v2.0` 尚未线上实测）的复审快照，**已被最新 `v1.2.0` 复审报告 [2026-12-30-assignmentP-release-review.md](./2026-12-30-assignmentP-release-review.md) 取代**。

**复审日期**：2026-12-28  
**复审对象**：ReviewGraph 公开仓库（`https://github.com/ChannnJ/ReviewGraph`）、当前线上发布版 `v1.1.0` 及本机工作区收尾修订、实验材料与本地课程提交材料  
**最高评分依据**：`assignmentP.md`（《课程大作业说明及评分标准》）  
**替代说明**：本报告取代历史快照 [2026-12-27-assignmentP-project-audit.md](./2026-12-27-assignmentP-project-audit.md)，并与时间线已统一的修改报告 [2026-12-27-assignmentP-modification-report.md](./2026-12-27-assignmentP-modification-report.md) 配套阅读。

---

## 一、现场核实后的 Git 与远端发布状态

经 2026-12-28 现场执行 `git branch --show-current`、`git rev-parse HEAD`、`git show-ref --tags -d`、`git status --short` 及 `git ls-remote origin` 独立核实：

| 项目 | 核实结果 |
| :--- | :--- |
| **当前本地分支 / HEAD** | `main` / `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`（短码 `70f16fd`） |
| **GitHub 远端 `origin/main`** | `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`（与本地 HEAD 一致） |
| **远端最新标签 `v1.1.0`** | Annotated tag 对象 `5d1602a3d608424c50581ad15aded8370a55d909`，指向提交 `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3` |
| **历史标签 `v1.0.1`** | Annotated tag 对象 `a93dec525c8cb8184ad864b5644c2451ef4223f2`，指向提交 `c78a2fe886f802bbad4284c37a1d6950ed40c8c1`（未移动、未改写） |
| **历史标签 `v1.0.0`** | Annotated tag 对象 `6827361ab2861c98e24ed69db5cfc2f12b02fee8`，指向提交 `ba106cd2e500b7b0f2843ac31d3c1fd7c32421de`（未移动、未改写） |
| **本地未提交收尾修订（2026-12-28）** | 包含 2C 冻结清单双向完整性校验与扩样双盲协议模板、Prompt `v2.0` 与评测记录模板、30 次重复统计性能基准（计时与 `tracemalloc` 分离）与 B&B 可选墙钟时限 `--max-solver-ms`、`pyproject.toml` 版本对齐 `1.1.1`、历史审核快照声明、修改报告时间线统一、本复审报告与材料同步；**尚未执行 `git commit`、`git push` 或打 `v1.1.1` 标签** |
| **本地课程报告材料 (`docs/submission/`)** | 位于本地未跟踪目录（不推入公开仓库），内含 `ReviewGraph_课程大作业报告_陈晨珏.md` 与同名 `.pdf` |
| **Canvas 课程系统上传状态** | **无法核验**（本机无 Canvas 平台访问凭证或提交记录，未由工具代为上传） |

---

## 二、本次实测验证结果（2026-12-28）

**测试环境**：Windows 11，PowerShell 5.1，`C:\Users\admin\anaconda3\python.exe`（Python 3.13.9），`PyYAML 6.0.3`，`pytest 8.4.2`。

| 验证项 | 实际执行命令 | 实测结果 | 说明 |
| :--- | :--- | :--- | :--- |
| **Python 语法编译检查** | `python -m compileall -q src tests` | 退出码 `0`（零错误） | 全源码与测试目录编译通过 |
| **实验 2C 冻结校验专项测试** | `python -m pytest -v tests/test_experiment2_cases.py` | **`9 passed in 1.91s`**（退出码 `0`） | 覆盖正式集缺清单、空清单、manifest 引用文件漏登记、清单列出文件缺失、内容篡改、CRLF/LF 换行兼容、显式 `status: exploratory` 无清单标注“未执行” |
| **完整自动化测试套件** | `python -m pytest -v` | **`119 passed in 4.27s`**（退出码 `0`） | 含 5 组手算 DAG DP 解析解（`< 1e-6`）、固定种子 `seed=20261227` 下 **50 个随机小规模实例 × 2 种模式（Min-Cost 与 Budgeted，共 100 次模式比较）**暴力枚举 0 偏差、Prompt `v2.0` 离线回归与评测汇总分离测试、以及困难实例节点上限/墙钟时限回退测试；日志已同步至 `docs/experiments/experiment1_unit_tests.txt` |
| **实验 2 案例基准** | `python -m reviewgraph.cli benchmark --suite cases --out docs/experiments/experiment2_cases.md` | 退出码 `0` | 2A `16 + 8` 全通过；2B `full_graph F1=1.0000` vs `direct_only F1=0.8000`；2C 真实冻结留出集 SHA-256 双向完整性校验 **PASS（7/7 匹配，经 CRLF→LF 归一化）** |
| **实验 3 重复性能与护栏基准** | `python -m reviewgraph.cli benchmark --suite performance --out docs/experiments/experiment3_performance.md` | 退出码 `0` | 预热 3 次 + 重复 **30 次**（图生成与 `tracemalloc` 严格分离）：3A 5000 节点 `E=2V` 中位 `52.187ms`（IQR `6.100ms`，P95 `70.683ms`）、`E=8V` 中位 `73.435ms`（IQR `5.663ms`，P95 `91.375ms`）；3B `rand_U14_K16` B&B 中位 `2.079ms`（剪枝 `99.72%`）、`rand_U18_K24` 中位 `19.731ms`；3C 困难实例节点上限与墙钟时限双回退验证通过；原始数据落盘至 `experiment3_performance_raw.json` |
| **实验 4 历史 Raw 离线重放** | `python -m reviewgraph.cli benchmark --suite llm-replay` | 退出码 `0`；严格 Schema 通过率 **`0/4`** | 纯离线零网络调用，不放宽 Schema、不改写历史 raw 响应、不筛除失败样本 |
| **Git 差异与空白检查** | `git diff --check` | 退出码 `0` | 无冲突标记或源码格式问题 |

---

## 三、对照 `assignmentP.md` 五维评分细则的逐项自评

> **重要声明**：以下分数均为基于可核验本地与远端证据的**有依据自评估计，绝不冒充教师评分**。表内分别列示**当前已推送线上版 `v1.1.0` (`70f16fd`)** 与**合入 2026-12-28 本地收尾修订（建议发布 `v1.1.1`）且完成 Canvas 上传后**的估计值。

| 评分维度（满分） | 核心评阅证据 | 符合状态 | 线上 `v1.1.0` 自评 | 收尾发布并上传 Canvas 后自评 |
| :--- | :--- | :---: | :---: | :---: |
| **1. 核心功能与验证（30 分）** | 离线 YAML/JSON 诊断→双通道传播→8 规则检核→贪心/精确修复规划→Mermaid 报告全流程完整；当前线上 `v1.1.0` 通过 105 项测试，本地收尾版已扩展至 **119 项通过**（新增 2C 双向清单完整性校验、B&B 可选墙钟时限 `--max-solver-ms` 与困难实例回退、30 次重复统计性能基准、Prompt `v2.0` 与首轮/重试分离统计离线测试） | **符合** | **28 / 30** | **29 / 30** |
| **2. 课程知识与理解（30 分）** | 核心引擎手写实现前向/逆向邻接表、迭代 Tarjan SCC、Condensation DAG、Kahn 拓扑、双通道 DAG DP、逆向 BFS + 级联抑制、Bitmask 加权集合覆盖贪心 vs 分支定界（支配/必选/松弛界）；清晰区分 `14.89%`（精确相对贪心节省）与 `+17.5%`（贪心相对最优额外成本）不同分母，准确披露 B&B 最坏指数复杂度 `O(2^k)` | **符合** | **28 / 30** | **28 / 30** |
| **3. 代码质量（20 分）** | 核心算法模块与 I/O、CLI、LLM 适配器、Benchmark、Reporter 解耦清晰；命名规范、`compileall` 零错、三种求解器边界校验一致；本地收尾版进一步补齐 2C `manifest.yaml` 到 `FREEZE_CHECKSUMS.txt` 的双向覆盖校验与版本元数据统一 | **符合** | **18 / 20** | **19 / 20** |
| **4. 文档与工程交付（10 分）** | `README.md` 七大必选板块齐全、洁净虚拟环境复现通过、图表与测试数据同步、AI 声明如实克制。扣分/风险点：(a) 线上 `v1.1.0` 尚残留旧审核报告缺历史快照标识、修改报告时间线冲突及 `pyproject.toml` (`0.1.0`) 与标签 (`v1.1.0`) 分离（均已在本地收尾版修正，待推送 `v1.1.1`）；(b) **Canvas 上传状态无法核验** | **部分符合**（待推送 `v1.1.1` 及 Canvas 上传） | **7.5 / 10** | **9.5 / 10** |
| **5. 创新与实用价值（10 分）** | 面向 CS 论文与科研 Idea 的结构化审稿漏洞检核 + 最小成本补实验规划切入真实科研痛点，MobileNets / GAT 真实公开论文案例可核验；但缺少外部用户对照研究且真实留出集规模较小 | **符合** | **8.5 / 10** | **8.5 / 10** |
| **合计（100 分）** | - | - | **90.0 / 100**（假设 Canvas 已提交对应报告；若未提交 Canvas，文档项需进一步下调） | **94.0 / 100**（以合入本地收尾修订推送 `v1.1.1`、回填最终 commit 号生成 PDF 并成功上传 Canvas 为前提） |

---

## 四、实验局限与统计边界

1. **实验 2C 真实留出集局限**：仅包含 **3 篇公开 CS 论文**（LoRA、MobileNets、GAT）、**2 个确认正例**，且由单人两轮核对标注，无第二名独立标注者与一致性指标（IAA）。样本内 `full_graph F1 = 1.0000` 仅验证规则引擎在这些案例上的行为，**不能宣称具备跨领域的可靠泛化能力**。
2. **实验 4 离线模型样本局限**：`examples/llm_eval/` 中的 4 份 raw 响应为 2026-12-20 使用历史 `SYSTEM_PROMPT v1` 采集的快照；在当前严格 Schema 下离线重放通过率为 **`0/4`**。由于未发起新的在线模型调用，**不能据此宣称修订后的 Prompt 或新模型在线上已提升通过率**。
3. **实验 3 指定环境观测边界**：实验 3 已升级为固定环境（`CPython 3.13.9`、`Windows 11 AMD64`、16 逻辑核）与固定种子下预热 3 次 + **30 次重复统计**（图生成与 `tracemalloc` 严格分离，原始数据落盘于 `experiment3_performance_raw.json`），3A 5,000 节点中位耗时 `52.187ms` (`E=2V`) / `73.435ms` (`E=8V`)、3B `rand_U18_K24` 中位 `19.731ms`。该分布统计显著缓解了单次计时噪音，但仍仅代表指定环境与输入上的观测，不构成跨设备固定墙钟承诺。
4. **分支定界最坏复杂度与回退边界**：加权集合覆盖为 NP-hard 问题，精确 B&B 最坏仍为指数级 `O(2^k)`；默认 `max_candidates=25`、`max_search_nodes=100,000` 及新增可选墙钟时限 `--max-solver-ms` 均为运行保护机制，触发回退至贪心后明确记录 `fallback_reason` 且**不保证全局最优**，并不消除理论最坏情况。
5. **版本策略边界**：历史上已发布的 `v1.0.0`、`v1.0.1`、`v1.1.0` 标签冻结不可改写，其源码中的 `pyproject.toml` 仍为早期开发号 `0.1.0`；自本轮本地收尾修订（`1.1.1`）起，包版本与 Git 语义化发行标签正式统一。

---

## 五、交付件实际状态清单

| 交付对象 | 路径 / 地址 | 当前实际状态 |
| :--- | :--- | :--- |
| **GitHub 公开仓库（线上版）** | `https://github.com/ChannnJ/ReviewGraph` | 已核实 `main` 与 `v1.1.0` 指向 `70f16fd4cc458d54dec9148ce0cbdd8b0013dcc3`；**未包含 2026-12-28 本地收尾修订** |
| **本机工作区收尾修订** | `C:\Users\admin\Desktop\数算\assignment\assignmentP` | 已完成本地代码、测试（119 项通过）、30 次重复统计性能基准与 B&B 可选时限、2C 扩样协议与模板、Prompt `v2.0` 与评测记录模板、版本策略（`1.1.1`）、审计/修改报告与文档同步；**未执行 `git commit`、`git push` 或打 `v1.1.1` 标签** |

---

## 六、三项剩余风险状态分类总览

| 风险类别 | 项 目 | 当前状态 | 依据与待外部资源 |
| :--- | :--- | :---: | :--- |
| **已用证据验证** | 实验 3 可重复 30 次重复统计基准（计时与图生成/`tracemalloc` 分离）与 B&B 可选墙钟时限 / 节点上限困难实例回退 | **已落地并实测验证** | `experiment3_performance.md`、`experiment3_performance_raw.json`、119 项 pytest 通过；需注意 B&B 理论最坏仍为 `O(2^k)`，基准仅说明指定环境观测 |
| **已缓解（离线就绪，仍待外部资源）** | 风险二：Prompt `v2.0` 与严格评测记录规范 | **离线回归已验证；线上效果仍待外部资源** | `SYSTEM_PROMPT v2.0`、4 类漂移离线拒绝与首轮/重试分离统计已通过单元测试；历史 4 份 raw 重放仍为 `0/4`；**线上效果尚未验证**，仍需用户授权与合规安全 API 凭证 |
| **仍待外部资源（协议与模板已就绪）** | 风险一：实验 2C 跨 CS 子领域扩样（20–30 篇探索性目标）与双人独立盲标仲裁 | **协议与模板已就绪；真实数据仍待外部资源** | `experiment2c_expansion_protocol.md` 与 `examples/cases/holdout/templates/` 已建立，2C 双向冻结清单校验已通过 9 项测试；**现有 F1=1.0 仍严格限定为 3 篇论文案例结果**，仍需新增 17–27 篇真实论文与第二位独立标注者 |
| **本地课程报告 Markdown / PDF** | `docs/submission/ReviewGraph_课程大作业报告_陈晨珏.md` / `.pdf` | 位于本地未跟踪目录（不推入公开库），已同步全部最新实测与版本边界说明，供作者确认最终提交号后上传 Canvas |
| **Canvas 课程平台提交** | Canvas 作业页面 | **无法核验（未执行）**，需由作者本人上传最终版 `.pdf` 主文档与 `.md` 原始文档 |
