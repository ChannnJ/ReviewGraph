"""Algorithm 3: Eight-rule CS structural & evidence checker (Spec §5.3).

Supports both `full_graph` (multi-hop SUPPORTS and DEPENDS_ON traversal) and
`direct_only` (1-hop baseline) modes over identical graphs, vocabularies,
context matching, cascade suppression, and finding key schemas.
"""

from __future__ import annotations

from collections import deque
import json
import math

from reviewgraph.algorithms.propagation import propagate_support
from reviewgraph.algorithms.structure import analyze_structure
from reviewgraph.graph import ArgumentGraph, GraphValidationError
from reviewgraph.models import CheckResult, Finding, Node, SEVERITY_WEIGHTS


def _json_id_list(ids: list[str] | set[str]) -> str:
    return json.dumps(sorted(ids), ensure_ascii=False, separators=(",", ":"))


def _collect_refs(graph: ArgumentGraph, node_ids: list[str]) -> tuple[str, ...]:
    refs: list[str] = []
    for nid in node_ids:
        node = graph.nodes.get(nid)
        if node is not None and node.source_ref:
            refs.append(node.source_ref)
    return tuple(dict.fromkeys(refs))


def _exp_provides_metric(graph: ArgumentGraph, exp: Node, metric: str) -> bool:
    if metric == "formal_proof" and exp.is_proof:
        return True
    for edge in graph.out_edges(exp.id, "MEASURED_BY"):
        mnode = graph.nodes[edge.target]
        if metric in mnode.metric_types:
            return True
    return False


def _reachable_support_experiments(
    graph: ArgumentGraph,
    claim_id: str,
    cycle_nodes: set[str],
    mode: str,
) -> list[Node]:
    """Find Experiments supporting `claim_id` via SUPPORTS edges, skipping cycle nodes."""
    if mode == "direct_only":
        exps: list[Node] = []
        seen: set[str] = set()
        for edge in graph.in_edges(claim_id, "SUPPORTS"):
            src = edge.source
            if src in cycle_nodes or src in seen:
                continue
            node = graph.nodes[src]
            if node.type == "Experiment":
                seen.add(src)
                exps.append(node)
        return sorted(exps, key=lambda n: n.id)

    # full_graph: reverse BFS along SUPPORTS edges skipping cycle nodes
    visited: set[str] = {claim_id}
    queue: deque[str] = deque([claim_id])
    found: dict[str, Node] = {}

    while queue:
        cur = queue.popleft()
        for edge in graph.in_edges(cur, "SUPPORTS"):
            src = edge.source
            if src in cycle_nodes:
                continue
            node = graph.nodes[src]
            if node.type == "Experiment":
                found[src] = node
            if src not in visited:
                visited.add(src)
                queue.append(src)

    return [found[k] for k in sorted(found)]


def _dependent_core_methods(
    graph: ArgumentGraph,
    claim_id: str,
    cycle_nodes: set[str],
    mode: str,
) -> list[Node]:
    """Find core Method nodes depended on by `claim_id` via DEPENDS_ON edges."""
    if mode == "direct_only":
        methods: dict[str, Node] = {}
        for edge in graph.out_edges(claim_id, "DEPENDS_ON"):
            dst = edge.target
            if dst in cycle_nodes:
                continue
            node = graph.nodes[dst]
            if node.type == "Method" and node.is_core_module:
                methods[dst] = node
        return [methods[k] for k in sorted(methods)]

    visited: set[str] = {claim_id}
    queue: deque[str] = deque([claim_id])
    methods = {}
    while queue:
        cur = queue.popleft()
        for edge in graph.out_edges(cur, "DEPENDS_ON"):
            dst = edge.target
            if dst in cycle_nodes:
                continue
            node = graph.nodes[dst]
            if node.type == "Method" and node.is_core_module:
                methods[dst] = node
            if dst not in visited:
                visited.add(dst)
                queue.append(dst)
    return [methods[k] for k in sorted(methods)]


def _compute_active_nodes(graph: ArgumentGraph) -> set[str]:
    """Active nodes are Claims and all nodes that can reach at least one Claim in derivation graph."""
    claims = [c.id for c in graph.nodes_by_type("Claim")]
    active: set[str] = set(claims)
    queue: deque[str] = deque(claims)
    while queue:
        cur = queue.popleft()
        for src, _ in graph.derivation_in(cur):
            if src not in active:
                active.add(src)
                queue.append(src)
    return active


def _reachable_claims_from(graph: ArgumentGraph, start_id: str) -> set[str]:
    """Find all distinct Claim IDs reachable forward along the derivation subgraph."""
    visited: set[str] = {start_id}
    queue: deque[str] = deque([start_id])
    claims: set[str] = set()
    while queue:
        cur = queue.popleft()
        for dst, _ in graph.derivation_out(cur):
            if dst not in visited:
                visited.add(dst)
                if graph.nodes[dst].type == "Claim":
                    claims.add(dst)
                queue.append(dst)
    return claims


def _partition_experiments_by_context_and_status(
    experiments: list[Node],
    claim_ctx: str | None,
    scope: str = "reviewed",
) -> tuple[list[Node], list[Node], list[Node]]:
    """Partition candidate experiments into (completed_compat, planned_compat, ambiguous).

    Known-incompatible experiments (`exp.context_id != claim_ctx` when both non-null)
    are strictly ignored. Under non-`idea` scopes, `status == "planned"` with unknown
    `context_id` cannot serve as completed evidence and is NOT treated as ambiguous.
    """
    completed_compat: list[Node] = []
    planned_compat: list[Node] = []
    ambiguous: list[Node] = []

    for exp in experiments:
        # Incompatible context: strictly excluded
        if claim_ctx is not None and exp.context_id is not None and exp.context_id != claim_ctx:
            continue

        if claim_ctx is None or exp.context_id is None:
            # Context is unknown; only include if status could actually change outcome
            if exp.status == "planned" and scope != "idea":
                continue
            if exp.status in ("completed", "unknown", "planned"):
                ambiguous.append(exp)
            continue

        # Context matches exactly
        if exp.status == "completed":
            completed_compat.append(exp)
        elif exp.status == "planned":
            planned_compat.append(exp)
        else:
            ambiguous.append(exp)

    return completed_compat, planned_compat, ambiguous


def _dedup_findings(items: list[Finding]) -> list[Finding]:
    seen: dict[tuple[str, str, str], Finding] = {}
    for item in items:
        k = item.key()
        if k not in seen:
            seen[k] = item
    return sorted(seen.values(), key=lambda f: (f.rule, f.node_id, f.detail))


def check_graph(
    graph: ArgumentGraph,
    mode: str = "full_graph",
    tau: float = 0.55,
    gamma: float = 0.85,
) -> CheckResult:
    """Run all 8 ReviewGraph rules, cascade suppression, and auxiliary health scoring."""
    if mode not in ("full_graph", "direct_only"):
        raise ValueError(f"Unsupported check mode '{mode}'. Use 'full_graph' or 'direct_only'.")
    if not isinstance(tau, (int, float)) or isinstance(tau, bool) or not math.isfinite(tau) or not (0.0 <= tau <= 1.0):
        raise ValueError(f"Threshold tau must be a finite number in [0, 1], got {tau}.")
    if not isinstance(gamma, (int, float)) or isinstance(gamma, bool) or not math.isfinite(gamma) or not (0.0 < gamma <= 1.0):
        raise ValueError(f"Decay factor gamma must be a finite number in (0, 1], got {gamma}.")

    claims = sorted(graph.nodes_by_type("Claim"), key=lambda n: n.id)
    if not claims:
        raise GraphValidationError("Graph must contain at least one Claim node.")
    for c in claims:
        if c.importance <= 0:
            raise GraphValidationError(
                f"Claim '{c.id}' must have positive importance, got {c.importance}."
            )

    case_id = graph.meta.case_id
    scope = graph.meta.scope
    structure = analyze_structure(graph)
    propagation = propagate_support(graph, structure, gamma=gamma, mode=mode)

    findings: list[Finding] = []
    suppressed: list[Finding] = []
    not_applicable: list[Finding] = []
    no_gap_items: list[Finding] = []

    # --- R1: Circular Reasoning ---
    for cyc in structure.cycles:
        path_str = " -> ".join(cyc.sample_path)
        findings.append(
            Finding(
                case_id=case_id,
                rule="R1",
                node_id=_json_id_list(cyc.members),
                detail="",
                status="confirmed",
                severity="Critical",
                evidence_refs=_collect_refs(graph, cyc.members),
                reason=f"检测到推导依赖环，成员 {cyc.members}，示例路径: {path_str}",
            )
        )

    excluded_cycle_claims = sorted(c.id for c in claims if c.id in structure.cycle_nodes)

    # Suppress R2/R3/R6/R7 for claims inside cycles
    for cid in excluded_cycle_claims:
        cnode = graph.nodes[cid]
        sup_reason = "主张位于 R1 依赖环路中，抑制后续证据与支撑度检查"
        suppressed.append(
            Finding(case_id, "R2", cid, "", "suppressed", "Critical", _collect_refs(graph, [cid]), sup_reason)
        )
        for m in cnode.required_metrics:
            suppressed.append(
                Finding(case_id, "R3", cid, m, "suppressed", "Critical", _collect_refs(graph, [cid]), sup_reason)
            )
            suppressed.append(
                Finding(case_id, "R6", cid, m, "suppressed", "Major", _collect_refs(graph, [cid]), sup_reason)
            )
        suppressed.append(
            Finding(case_id, "R7", cid, "", "suppressed", "Major", _collect_refs(graph, [cid]), sup_reason)
        )

    non_cycle_claims = [c for c in claims if c.id not in structure.cycle_nodes]

    # --- R2, R3, R6, R7 per non-cycle claim ---
    for claim in non_cycle_claims:
        cid = claim.id
        candidate_exps = _reachable_support_experiments(graph, cid, structure.cycle_nodes, mode=mode)
        completed_compat, planned_compat, ambiguous = _partition_experiments_by_context_and_status(
            candidate_exps, claim.context_id, scope=scope
        )

        # Effective experiments according to scope
        if scope == "idea":
            valid_exps = completed_compat + planned_compat
        else:
            valid_exps = completed_compat

        # --- R2: Missing Evidence ---
        r2_blocked = False
        if scope == "reviewed":
            if completed_compat:
                no_gap_items.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "no_gap",
                        "Critical",
                        _collect_refs(graph, [cid] + [e.id for e in completed_compat]),
                        f"已找到同条件({claim.context_id})已完成实验: {[e.id for e in completed_compat]}",
                    )
                )
            elif ambiguous:
                r2_blocked = True
                findings.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "needs_review",
                        "Critical",
                        _collect_refs(graph, [cid] + [e.id for e in ambiguous]),
                        f"候选实验 {[e.id for e in ambiguous]} 的完成状态或实验条件不明，待核实",
                    )
                )
            else:
                r2_blocked = True
                if planned_compat:
                    reason = (
                        f"在条件 '{claim.context_id}' 下仅有计划实验 {[e.id for e in planned_compat]}，"
                        "已有计划，尚无完成记录"
                    )
                else:
                    reason = f"在条件 '{claim.context_id}' 下找不到有效的已完成实验或证明"
                findings.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "confirmed",
                        "Critical",
                        _collect_refs(graph, [cid]),
                        reason,
                    )
                )
        elif scope == "idea":
            if valid_exps:
                tag = "已完成" if completed_compat else "已规划（尚无完成记录）"
                no_gap_items.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "no_gap",
                        "Critical",
                        _collect_refs(graph, [cid] + [e.id for e in valid_exps]),
                        f"计划覆盖正常（{tag}）：{[e.id for e in valid_exps]}",
                    )
                )
            elif ambiguous:
                r2_blocked = True
                findings.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "needs_review",
                        "Critical",
                        _collect_refs(graph, [cid] + [e.id for e in ambiguous]),
                        f"候选实验 {[e.id for e in ambiguous]} 状态或条件不明，待核实",
                    )
                )
            else:
                r2_blocked = True
                findings.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "planned_gap",
                        "Critical",
                        _collect_refs(graph, [cid]),
                        "研究方案尚未为该主张规划同条件支撑实验",
                    )
                )
        else:  # excerpt
            if completed_compat:
                no_gap_items.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "no_gap",
                        "Critical",
                        _collect_refs(graph, [cid] + [e.id for e in completed_compat]),
                        f"当前材料已给出已完成实验: {[e.id for e in completed_compat]}",
                    )
                )
            else:
                r2_blocked = True
                findings.append(
                    Finding(
                        case_id,
                        "R2",
                        cid,
                        "",
                        "needs_review",
                        "Critical",
                        _collect_refs(graph, [cid]),
                        "当前材料未说明同条件已完成实验，请复核正文",
                    )
                )

        if r2_blocked:
            sup_reason = "上游 R2（缺少证据/计划待补/待核实）触发，抑制该主张的 R3/R6/R7"
            for m in claim.required_metrics:
                suppressed.append(
                    Finding(case_id, "R3", cid, m, "suppressed", "Critical", _collect_refs(graph, [cid]), sup_reason)
                )
                suppressed.append(
                    Finding(case_id, "R6", cid, m, "suppressed", "Major", _collect_refs(graph, [cid]), sup_reason)
                )
            suppressed.append(
                Finding(case_id, "R7", cid, "", "suppressed", "Major", _collect_refs(graph, [cid]), sup_reason)
            )
            continue

        # --- R3: Missing Required Metric (per metric) & R6 (per covered metric) ---
        if not claim.required_metrics:
            findings.append(
                Finding(
                    case_id,
                    "R3",
                    cid,
                    "",
                    "needs_review",
                    "Critical",
                    _collect_refs(graph, [cid]),
                    "当前材料未明确该主张所需的具体评测指标，待核实",
                )
            )
        else:
            for metric in claim.required_metrics:
                matched_valid = [e for e in valid_exps if _exp_provides_metric(graph, e, metric)]
                matched_ambig = [e for e in ambiguous if _exp_provides_metric(graph, e, metric)]
                matched_planned = [e for e in planned_compat if _exp_provides_metric(graph, e, metric)]

                r3_passed = False
                if scope == "reviewed":
                    if matched_valid:
                        r3_passed = True
                        no_gap_items.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "no_gap",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in matched_valid]),
                                f"已完成实验 {[e.id for e in matched_valid]} 覆盖必需指标 '{metric}'",
                            )
                        )
                    elif matched_ambig:
                        findings.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "needs_review",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in matched_ambig]),
                                f"实验 {[e.id for e in matched_ambig]} 涉及指标 '{metric}' 但状态或条件不明，待核实",
                            )
                        )
                    else:
                        extra = (
                            f"（仅在计划实验 {[e.id for e in matched_planned]} 中安排，尚无完成记录）"
                            if matched_planned
                            else ""
                        )
                        findings.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "confirmed",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in valid_exps]),
                                f"同条件已完成实验未测量必需指标 '{metric}'{extra}",
                            )
                        )
                elif scope == "idea":
                    if matched_valid:
                        r3_passed = True
                        has_done = any(e.status == "completed" for e in matched_valid)
                        tag = "已完成" if has_done else "已规划"
                        no_gap_items.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "no_gap",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in matched_valid]),
                                f"指标 '{metric}' 已覆盖（{tag}）：{[e.id for e in matched_valid]}",
                            )
                        )
                    elif matched_ambig:
                        findings.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "needs_review",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in matched_ambig]),
                                f"实验 {[e.id for e in matched_ambig]} 涉及指标 '{metric}' 但状态或条件不明",
                            )
                        )
                    else:
                        findings.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "planned_gap",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in valid_exps]),
                                f"研究方案尚未安排对必需指标 '{metric}' 的同条件评测",
                            )
                        )
                else:  # excerpt
                    if matched_valid:
                        r3_passed = True
                        no_gap_items.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "no_gap",
                                "Critical",
                                _collect_refs(graph, [cid] + [e.id for e in matched_valid]),
                                f"摘要材料已观察到指标 '{metric}'",
                            )
                        )
                    else:
                        findings.append(
                            Finding(
                                case_id,
                                "R3",
                                cid,
                                metric,
                                "needs_review",
                                "Critical",
                                _collect_refs(graph, [cid]),
                                f"当前材料未说明指标 '{metric}' 的测量结果，请复核正文",
                            )
                        )

                # --- R6: Insufficient Baseline (only for R3-covered metrics) ---
                if not r3_passed:
                    suppressed.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "suppressed",
                            "Major",
                            _collect_refs(graph, [cid]),
                            f"指标 '{metric}' 未通过 R3（缺失/待补/待核实），抑制对应 R6",
                        )
                    )
                    continue

                req_bl = claim.baseline_required
                if req_bl == "none":
                    not_applicable.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "not_applicable",
                            "Major",
                            _collect_refs(graph, [cid]),
                            "主张声明 baseline_required=none，不适用对照检查",
                        )
                    )
                    continue
                if req_bl == "unknown":
                    findings.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "needs_review",
                            "Major",
                            _collect_refs(graph, [cid]),
                            f"主张未明确指标 '{metric}' 所需的基线等级 (baseline_required=unknown)，待核实",
                        )
                    )
                    continue

                acceptable = {"standard", "sota"} if req_bl == "standard" else {"sota"}
                has_qualified_bl = False
                has_unknown_bl = False
                bl_ids: list[str] = []

                for exp in matched_valid:
                    for edge in graph.out_edges(exp.id, "COMPARES_WITH"):
                        bnode = graph.nodes[edge.target]
                        bl_ids.append(bnode.id)
                        if bnode.strength in acceptable:
                            has_qualified_bl = True
                        elif bnode.strength == "unknown":
                            has_unknown_bl = True

                # Check if ambiguous experiments with same metric could satisfy baseline
                ambig_could_satisfy = False
                for exp in matched_ambig:
                    for edge in graph.out_edges(exp.id, "COMPARES_WITH"):
                        bnode = graph.nodes[edge.target]
                        if bnode.strength in acceptable or bnode.strength == "unknown":
                            ambig_could_satisfy = True

                if has_qualified_bl:
                    no_gap_items.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "no_gap",
                            "Major",
                            _collect_refs(graph, [cid] + bl_ids),
                            f"测量 '{metric}' 的有效实验已包含合格({req_bl})基线对比",
                        )
                    )
                elif has_unknown_bl or ambig_could_satisfy:
                    findings.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "needs_review",
                            "Major",
                            _collect_refs(graph, [cid] + bl_ids),
                            f"测量 '{metric}' 的实验存在基线等级或实验状态/条件不明项，待核实是否满足 '{req_bl}'",
                        )
                    )
                elif scope == "reviewed":
                    findings.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "confirmed",
                            "Major",
                            _collect_refs(graph, [cid] + [e.id for e in matched_valid] + bl_ids),
                            f"测量指标 '{metric}' 的有效实验 {[e.id for e in matched_valid]} 缺少满足 '{req_bl}' 要求的同期基线对比",
                        )
                    )
                elif scope == "idea":
                    findings.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "planned_gap",
                            "Major",
                            _collect_refs(graph, [cid] + [e.id for e in matched_valid]),
                            f"计划测量指标 '{metric}' 的实验尚未安排满足 '{req_bl}' 的基线对比",
                        )
                    )
                else:  # excerpt
                    findings.append(
                        Finding(
                            case_id,
                            "R6",
                            cid,
                            metric,
                            "needs_review",
                            "Major",
                            _collect_refs(graph, [cid]),
                            f"当前材料未说明测量 '{metric}' 时是否与 '{req_bl}' 基线对比，请复核正文",
                        )
                    )

        # --- R7: Low Support Score ---
        if scope != "reviewed":
            not_applicable.append(
                Finding(
                    case_id,
                    "R7",
                    cid,
                    "",
                    "not_applicable",
                    "Major",
                    _collect_refs(graph, [cid]),
                    f"scope={scope} 不计算启发式支撑度评分",
                )
            )
        else:
            cstate = propagation.claim_states[cid]
            if cstate.status == "needs_review":
                findings.append(
                    Finding(
                        case_id,
                        "R7",
                        cid,
                        "",
                        "needs_review",
                        "Major",
                        _collect_refs(graph, [cid]),
                        f"支撑度无法确定（{cstate.reason}），待核实",
                    )
                )
            elif cstate.status == "computed" and cstate.score is not None:
                if cstate.score < tau:
                    findings.append(
                        Finding(
                            case_id,
                            "R7",
                            cid,
                            "",
                            "confirmed",
                            "Major",
                            _collect_refs(graph, [cid]),
                            f"启发式支撑度 score={cstate.score:.4f} 低于阈值 τ={tau:.2f}（ev={cstate.ev:.4f}, dep={cstate.dep:.4f}）",
                        )
                    )
                else:
                    no_gap_items.append(
                        Finding(
                            case_id,
                            "R7",
                            cid,
                            "",
                            "no_gap",
                            "Major",
                            _collect_refs(graph, [cid]),
                            f"启发式支撑度 score={cstate.score:.4f} >= τ={tau:.2f}",
                        )
                    )

    # --- R4: Explicit Contradiction (deduplicated unordered active pairs) ---
    active_nodes = _compute_active_nodes(graph)
    seen_contradict_pairs: set[tuple[str, str]] = set()
    for edge in graph.edges:
        if edge.type != "CONTRADICTS":
            continue
        if edge.source not in active_nodes or edge.target not in active_nodes:
            continue
        pair = (min(edge.source, edge.target), max(edge.source, edge.target))
        if pair in seen_contradict_pairs:
            continue
        seen_contradict_pairs.add(pair)
        findings.append(
            Finding(
                case_id=case_id,
                rule="R4",
                node_id=_json_id_list([pair[0], pair[1]]),
                detail="",
                status="confirmed",
                severity="Critical",
                evidence_refs=_collect_refs(graph, [pair[0], pair[1]]),
                reason=f"活跃节点 {pair[0]} 与 {pair[1]} 之间存在显式 CONTRADICTS 冲突标记",
            )
        )

    # --- R5: Missing Ablation per (Core Method, context_id) ---
    ctx_to_methods: dict[str | None, set[str]] = {}
    for claim in non_cycle_claims:
        core_methods = _dependent_core_methods(graph, claim.id, structure.cycle_nodes, mode=mode)
        if not core_methods:
            continue
        ctx_set = ctx_to_methods.setdefault(claim.context_id, set())
        for m in core_methods:
            ctx_set.add(m.id)

    for ctx_id, method_ids in sorted(ctx_to_methods.items(), key=lambda kv: ("" if kv[0] is None else kv[0])):
        severity = "Minor" if len(method_ids) == 1 else "Major"
        detail_str = "" if ctx_id is None else ctx_id
        for mid in sorted(method_ids):
            ablate_exps = [
                graph.nodes[e.source]
                for e in graph.in_edges(mid, "ABLATES")
                if graph.nodes[e.source].type == "Experiment" and e.source not in structure.cycle_nodes
            ]
            if ctx_id is None:
                findings.append(
                    Finding(
                        case_id,
                        "R5",
                        mid,
                        detail_str,
                        "needs_review",
                        severity,
                        _collect_refs(graph, [mid]),
                        f"依赖核心模块 '{mid}' 的主张缺少 context_id，无法确认同条件消融覆盖",
                    )
                )
                continue

            comp_ab, plan_ab, ambig_ab = _partition_experiments_by_context_and_status(
                ablate_exps, ctx_id, scope=scope
            )
            if scope == "reviewed":
                if comp_ab:
                    no_gap_items.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "no_gap",
                            severity,
                            _collect_refs(graph, [mid] + [e.id for e in comp_ab]),
                            f"已完成消融实验 {[e.id for e in comp_ab]} 覆盖模块 '{mid}' (条件 {ctx_id})",
                        )
                    )
                elif ambig_ab:
                    findings.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "needs_review",
                            severity,
                            _collect_refs(graph, [mid] + [e.id for e in ambig_ab]),
                            f"消融实验 {[e.id for e in ambig_ab]} 的状态或条件不明，待核实",
                        )
                    )
                else:
                    extra = (
                        f"（仅有计划消融 {[e.id for e in plan_ab]}，尚无完成记录）" if plan_ab else ""
                    )
                    findings.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "confirmed",
                            severity,
                            _collect_refs(graph, [mid]),
                            f"条件 '{ctx_id}' 下核心模块 '{mid}' 缺少已完成的 ABLATES 消融实验{extra}",
                        )
                    )
            elif scope == "idea":
                if comp_ab or plan_ab:
                    tag = "已完成" if comp_ab else "已规划"
                    no_gap_items.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "no_gap",
                            severity,
                            _collect_refs(graph, [mid] + [e.id for e in (comp_ab + plan_ab)]),
                            f"条件 '{ctx_id}' 下模块 '{mid}' 消融覆盖正常（{tag}）",
                        )
                    )
                elif ambig_ab:
                    findings.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "needs_review",
                            severity,
                            _collect_refs(graph, [mid] + [e.id for e in ambig_ab]),
                            f"模块 '{mid}' 的消融实验状态或条件不明",
                        )
                    )
                else:
                    findings.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "planned_gap",
                            severity,
                            _collect_refs(graph, [mid]),
                            f"研究方案尚未在条件 '{ctx_id}' 下为核心模块 '{mid}' 规划消融实验",
                        )
                    )
            else:  # excerpt
                if comp_ab:
                    no_gap_items.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "no_gap",
                            severity,
                            _collect_refs(graph, [mid] + [e.id for e in comp_ab]),
                            f"摘要材料已包含核心模块 '{mid}' 的同条件消融记录",
                        )
                    )
                else:
                    findings.append(
                        Finding(
                            case_id,
                            "R5",
                            mid,
                            detail_str,
                            "needs_review",
                            severity,
                            _collect_refs(graph, [mid]),
                            f"当前材料未说明条件 '{ctx_id}' 下核心模块 '{mid}' 是否做了消融，请复核正文",
                        )
                    )

    # --- R8: Unverified Assumption ---
    for assumption in sorted(graph.nodes_by_type("Assumption"), key=lambda n: n.id):
        affected_claims = _reachable_claims_from(graph, assumption.id)
        if not affected_claims:
            continue
        severity = "Major" if len(affected_claims) >= 2 else "Minor"
        if assumption.verified is False:
            findings.append(
                Finding(
                    case_id=case_id,
                    rule="R8",
                    node_id=assumption.id,
                    detail="",
                    status="confirmed",
                    severity=severity,
                    evidence_refs=_collect_refs(graph, [assumption.id] + sorted(affected_claims)),
                    reason=(
                        f"前置假设 '{assumption.id}' 明确未验证 (verified=false)，"
                        f"影响 {len(affected_claims)} 个主张: {sorted(affected_claims)}"
                    ),
                )
            )
        elif assumption.verified is None:
            findings.append(
                Finding(
                    case_id=case_id,
                    rule="R8",
                    node_id=assumption.id,
                    detail="",
                    status="needs_review",
                    severity=severity,
                    evidence_refs=_collect_refs(graph, [assumption.id] + sorted(affected_claims)),
                    reason=(
                        f"前置假设 '{assumption.id}' 验证状态未知 (verified=null)，"
                        f"影响主张 {sorted(affected_claims)}，待核实"
                    ),
                )
            )

    findings = _dedup_findings(findings)
    suppressed = _dedup_findings(suppressed)
    not_applicable = _dedup_findings(not_applicable)
    no_gap_items = _dedup_findings(no_gap_items)

    # --- Auxiliary Score (Spec §5.3) ---
    score_na_reasons: list[str] = []
    if scope != "reviewed":
        score_na_reasons.append(f"输入范围为 scope={scope}（仅 reviewed 范围输出辅助总分）")
    else:
        for cid, cst in sorted(propagation.claim_states.items()):
            if cst.status == "needs_review":
                score_na_reasons.append(f"主张 {cid} 支撑度待核实：{cst.reason}")
        for f in findings:
            if f.status == "needs_review":
                score_na_reasons.append(
                    f"规则 {f.rule}({f.node_id}{', ' + f.detail if f.detail else ''}) 存在待核实项：{f.reason}"
                )

    base_health: float | None = None
    penalty: int | None = None
    final_score: float | None = None

    if not score_na_reasons:
        total_imp = sum(c.importance for c in claims)
        weighted_sum = sum(
            c.importance * (propagation.claim_states[c.id].score or 0.0) for c in claims
        )
        base_health = 100.0 * (weighted_sum / total_imp)
        penalty = sum(
            SEVERITY_WEIGHTS[f.severity]
            for f in findings
            if f.status == "confirmed"
        )
        final_score = max(0.0, round(base_health - penalty, 1))

    return CheckResult(
        meta=graph.meta,
        mode=mode,
        structure=structure,
        propagation=propagation,
        findings=findings,
        suppressed=suppressed,
        not_applicable=not_applicable,
        base_health=base_health,
        penalty=penalty,
        final_score=final_score,
        score_na_reasons=score_na_reasons,
        excluded_cycle_claims=excluded_cycle_claims,
        no_gap_items=no_gap_items,
    )
