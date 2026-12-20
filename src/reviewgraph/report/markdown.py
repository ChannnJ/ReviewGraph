"""Markdown and terminal summary renderers for ReviewGraph diagnostics."""

from __future__ import annotations

from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import CheckResult, Finding
from reviewgraph.planner.solver import PlanResult
from reviewgraph.report.mermaid import render_mermaid


def _fmt_finding_key(f: Finding) -> str:
    if f.detail:
        return f"{f.rule}({f.node_id}, {f.detail})"
    return f"{f.rule}({f.node_id})"


def render_terminal_summary(
    graph: ArgumentGraph,
    check_result: CheckResult,
    plans: dict[str, PlanResult] | None = None,
) -> str:
    """Render a concise plain-text summary suitable for CLI stdout."""
    confirmed = [f for f in check_result.findings if f.status == "confirmed"]
    needs_rev = [f for f in check_result.findings if f.status == "needs_review"]
    planned = [f for f in check_result.findings if f.status == "planned_gap"]

    crit_n = sum(1 for f in confirmed if f.severity == "Critical")
    maj_n = sum(1 for f in confirmed if f.severity == "Major")
    min_n = sum(1 for f in confirmed if f.severity == "Minor")

    score_str = (
        f"{check_result.final_score:.1f} / 100 "
        f"(BaseHealth={check_result.base_health:.1f}, Penalty=-{check_result.penalty})"
        if check_result.final_score is not None and check_result.base_health is not None
        else "N/A"
    )

    lines = [
        f"=== ReviewGraph 诊断摘要: {graph.meta.title} ===",
        f"Scope: {graph.meta.scope} | Mode: {check_result.mode} | 辅助评分: {score_str}",
        f"确认告警: {len(confirmed)} (Critical={crit_n}, Major={maj_n}, Minor={min_n}) "
        f"| 待核实: {len(needs_rev)} | 计划待补: {len(planned)} | 已抑制: {len(check_result.suppressed)}",
    ]

    if check_result.score_na_reasons:
        lines.append("评分 N/A 原因: " + "；".join(check_result.score_na_reasons))

    if confirmed:
        lines.append("\n[确认告警]")
        for f in confirmed:
            lines.append(f"  - [{f.severity}] {_fmt_finding_key(f)}: {f.reason}")

    if needs_rev:
        lines.append("\n[待核实项]")
        for f in needs_rev:
            lines.append(f"  - [{f.severity}] {_fmt_finding_key(f)}: {f.reason}")

    if planned:
        lines.append("\n[计划待补项]")
        for f in planned:
            lines.append(f"  - [{f.severity}] {_fmt_finding_key(f)}: {f.reason}")

    if plans:
        lines.append("\n[修复规划]")
        for name, plan in plans.items():
            lines.append(
                f"  * {name} ({plan.solver_used}, {plan.mode}): "
                f"总成本={plan.total_cost:.2f}, 覆盖权重={plan.covered_weight}/{plan.total_target_weight}, "
                f"探索节点={plan.nodes_explored}, 耗时={plan.elapsed_ms:.3f}ms"
            )
            if plan.note:
                lines.append(f"    注: {plan.note}")
            for idx, act in enumerate(plan.selected_actions, 1):
                lines.append(f"    {idx}. [{act.id}] (cost={act.cost:.2f}) {act.description}")
            if plan.manual_refactor_items:
                manual_str = ", ".join(_fmt_finding_key(f) for f in plan.manual_refactor_items)
                lines.append(f"    需人工结构重构项: {manual_str}")

    return "\n".join(lines)


def render_markdown_report(
    graph: ArgumentGraph,
    check_result: CheckResult,
    plans: dict[str, PlanResult] | None = None,
) -> str:
    """Render a full Markdown diagnostic report with Mermaid argument graph."""
    confirmed = [f for f in check_result.findings if f.status == "confirmed"]
    needs_rev = [f for f in check_result.findings if f.status == "needs_review"]
    planned = [f for f in check_result.findings if f.status == "planned_gap"]

    crit_n = sum(1 for f in confirmed if f.severity == "Critical")
    maj_n = sum(1 for f in confirmed if f.severity == "Major")
    min_n = sum(1 for f in confirmed if f.severity == "Minor")

    lines: list[str] = [
        f"# ReviewGraph 诊断报告：{graph.meta.title}",
        "",
        "## 1. 核查概览",
        "",
        f"- **Case ID**：`{graph.meta.case_id}`",
        f"- **输入范围 (`scope`)**：`{graph.meta.scope}`",
        f"- **检核模式**：`{check_result.mode}`",
    ]
    if graph.meta.source_id:
        lines.append(f"- **来源标识 (`source_id`)**：`{graph.meta.source_id}`")
    if graph.meta.reviewed_range:
        lines.append(f"- **核查范围 (`reviewed_range`)**：{graph.meta.reviewed_range}")

    if check_result.final_score is not None and check_result.base_health is not None:
        lines.append(
            f"- **辅助稳健度评分**：**{check_result.final_score:.1f} / 100** "
            f"（`BaseHealth = {check_result.base_health:.2f}`，`Penalty = -{check_result.penalty}`；"
            "仅限同一核查范围内参考，不用于跨论文排名）"
        )
    else:
        lines.append("- **辅助稳健度评分**：`N/A`")
        for r in check_result.score_na_reasons:
            lines.append(f"  - 原因：{r}")

    lines.append(
        f"- **统计**：确认告警 `{len(confirmed)}`（Critical `{crit_n}` / Major `{maj_n}` / Minor `{min_n}`），"
        f"待核实 `{len(needs_rev)}`，计划待补 `{len(planned)}`，已抑制 `{len(check_result.suppressed)}`"
    )

    # Claim support table
    if check_result.propagation is not None and check_result.propagation.claim_states:
        lines.extend(
            [
                "",
                "## 2. 主张支撑度明细（DAG DP 启发式提示）",
                "",
                "| Claim | 状态 | Score | Evidence (`ev`) | Premise (`dep`) | 说明 |",
                "| :--- | :--- | :---: | :---: | :---: | :--- |",
            ]
        )
        for cid, cst in sorted(check_result.propagation.claim_states.items()):
            sc = f"{cst.score:.4f}" if cst.score is not None else "N/A"
            ev = f"{cst.ev:.4f}" if cst.ev is not None else "N/A"
            dep = f"{cst.dep:.4f}" if cst.dep is not None else "N/A"
            lines.append(f"| `{cid}` | `{cst.status}` | {sc} | {ev} | {dep} | {cst.reason or '-'} |")

    # Findings sections
    lines.extend(["", "## 3. 诊断条目"])

    def _append_finding_table(title: str, items: list[Finding]) -> None:
        lines.extend(["", f"### {title}"])
        if not items:
            lines.append("\n无。")
            return
        lines.extend(
            [
                "",
                "| 严重度 | 告警键 | 状态 | 出处 | 原因 |",
                "| :---: | :--- | :---: | :--- | :--- |",
            ]
        )
        for f in items:
            refs = ", ".join(f.evidence_refs) if f.evidence_refs else "-"
            lines.append(
                f"| `{f.severity}` | `{_fmt_finding_key(f)}` | `{f.status}` | {refs} | {f.reason} |"
            )

    _append_finding_table("3.1 确认告警（Confirmed）", confirmed)
    _append_finding_table("3.2 待核实项（Needs Review）", needs_rev)
    _append_finding_table("3.3 计划待补项（Planned Gap）", planned)
    _append_finding_table("3.4 级联抑制记录（Suppressed）", check_result.suppressed)

    # Repair plan section
    if plans:
        lines.extend(["", "## 4. 建议优先修复清单（加权集合覆盖）"])
        if len(plans) > 1:
            lines.extend(
                [
                    "",
                    "| 求解器 | 优化模式 | 总成本 | 覆盖权重 | 探索节点数 | 耗时 (ms) | 备注 |",
                    "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
                ]
            )
            for name, p in plans.items():
                lines.append(
                    f"| `{name}` (`{p.solver_used}`) | `{p.mode}` | {p.total_cost:.2f} | "
                    f"{p.covered_weight}/{p.total_target_weight} | {p.nodes_explored} | "
                    f"{p.elapsed_ms:.3f} | {p.note or '-'} |"
                )

        for name, p in plans.items():
            lines.extend(["", f"### 方案 `{name}`（{p.solver_used}，总成本 `{p.total_cost:.2f}`）"])
            if not p.selected_actions:
                lines.append("\n无可自动规划的修复动作。")
            else:
                lines.append("")
                for idx, act in enumerate(p.selected_actions, 1):
                    cov_str = ", ".join(
                        f"{r}({n}{', ' + d if d else ''})" for r, n, d in sorted(act.covers)
                    )
                    lines.append(
                        f"{idx}. **`{act.id}`**（成本 `{act.cost:.2f}`，来源 `{act.source}`）："
                        f"{act.description} → 覆盖 `{cov_str}`"
                    )
            if p.manual_refactor_items:
                lines.append("")
                lines.append("**需人工结构重构项（无自动补测候选覆盖）：**")
                for mf in p.manual_refactor_items:
                    lines.append(f"- `{_fmt_finding_key(mf)}`：{mf.reason}")

    # Mermaid section
    lines.extend(
        [
            "",
            "## 5. 论证图可视化（Mermaid）",
            "",
            "> 图例：红 = Critical，黄 = Major，橙 = Minor，蓝虚线 = 待核实/计划待补，绿 = 未发现缺口。",
            "",
            "```mermaid",
            render_mermaid(graph, check_result),
            "```",
            "",
        ]
    )

    return "\n".join(lines)
