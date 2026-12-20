"""Candidate repair action generator with composite merging and YAML overrides."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import CheckResult, Finding, SEVERITY_WEIGHTS

DEFAULT_RULE_COSTS: dict[str, float] = {
    "R2": 3.0,
    "R3": 2.0,
    "R5": 2.0,
    "R6": 2.0,
    "R7": 2.5,
    "R8": 1.5,
}

# Structural issues that require human logical refactoring rather than incremental experiments
STRUCTURAL_MANUAL_RULES: frozenset[str] = frozenset({"R1", "R4"})


@dataclass(frozen=True)
class RepairAction:
    """A candidate repair action covering one or more confirmed findings."""

    id: str
    description: str
    cost: float
    covers: frozenset[tuple[str, str, str]]
    source: str  # "auto_atomic" | "auto_composite" | "custom"


def _existing_exp_cost_for_claim(
    graph: ArgumentGraph,
    claim_id: str,
    cycle_nodes: set[str],
    mode: str = "full_graph",
) -> float | None:
    """Return min positive cost among reachable completed compatible Experiments supporting `claim_id`."""
    claim = graph.nodes.get(claim_id)
    if claim is None:
        return None

    costs: list[float] = []
    if mode == "direct_only":
        for edge in graph.in_edges(claim_id, "SUPPORTS"):
            if edge.source in cycle_nodes:
                continue
            src = graph.nodes[edge.source]
            if (
                src.type == "Experiment"
                and src.status == "completed"
                and (claim.context_id is None or src.context_id == claim.context_id)
                and src.cost > 0
            ):
                costs.append(src.cost)
        return min(costs) if costs else None

    visited: set[str] = {claim_id}
    queue: deque[str] = deque([claim_id])
    while queue:
        cur = queue.popleft()
        for edge in graph.in_edges(cur, "SUPPORTS"):
            src_id = edge.source
            if src_id in cycle_nodes:
                continue
            src = graph.nodes[src_id]
            if (
                src.type == "Experiment"
                and src.status == "completed"
                and (claim.context_id is None or src.context_id == claim.context_id)
                and src.cost > 0
            ):
                costs.append(src.cost)
            if src_id not in visited:
                visited.add(src_id)
                queue.append(src_id)
    return min(costs) if costs else None


def _atomic_action_for_finding(
    graph: ArgumentGraph,
    finding: Finding,
    cycle_nodes: set[str],
    mode: str = "full_graph",
) -> RepairAction | None:
    if finding.rule in STRUCTURAL_MANUAL_RULES:
        return None

    rule = finding.rule
    nid = finding.node_id
    det = finding.detail
    key = finding.key()
    base_cost = DEFAULT_RULE_COSTS.get(rule, 2.0)

    if rule == "R2":
        desc = f"为主张 {nid} 新增同条件已完成支撑实验"
        cost = base_cost
        aid = f"auto_r2_{nid}"
    elif rule == "R3":
        exp_cost = _existing_exp_cost_for_claim(graph, nid, cycle_nodes, mode=mode)
        cost = max(0.5, 0.5 * exp_cost) if exp_cost is not None else base_cost
        desc = f"为主张 {nid} 补测必需指标 '{det}'"
        aid = f"auto_r3_{nid}_{det}"
    elif rule == "R5":
        desc = f"在条件 '{det}' 下为核心模块 {nid} 补充消融实验 (ABLATES)"
        cost = base_cost
        aid = f"auto_r5_{nid}_{det}"
    elif rule == "R6":
        exp_cost = _existing_exp_cost_for_claim(graph, nid, cycle_nodes, mode=mode)
        cost = max(0.5, 0.5 * exp_cost) if exp_cost is not None else base_cost
        desc = f"为主张 {nid} 测量指标 '{det}' 的实验补充合格基线对比"
        aid = f"auto_r6_{nid}_{det}"
    elif rule == "R7":
        desc = f"为主张 {nid} 增加独立高权重实验或验证其依赖假设以提升支撑度"
        cost = base_cost
        aid = f"auto_r7_{nid}"
    elif rule == "R8":
        desc = f"补充前置假设 {nid} 的理论或实证验证 (verified=true)"
        cost = base_cost
        aid = f"auto_r8_{nid}"
    else:
        return None

    return RepairAction(
        id=aid,
        description=desc,
        cost=round(cost, 4),
        covers=frozenset([key]),
        source="auto_atomic",
    )


def _finding_context(graph: ArgumentGraph, finding: Finding) -> str | None:
    if finding.rule == "R5":
        return finding.detail or None
    node = graph.nodes.get(finding.node_id)
    if node is not None and node.type == "Claim":
        return node.context_id
    return None


def generate_candidates(
    graph: ArgumentGraph,
    check_result: CheckResult,
    target: str = "all",
) -> tuple[dict[tuple[str, str, str], int], list[RepairAction], list[Finding]]:
    """Generate atomic, composite, and custom repair actions for confirmed reviewed findings.

    Returns:
        target_weights: mapping from coverable finding key -> severity weight
        candidates: list of RepairAction covering keys in target_weights
        manual_refactor_items: target findings with no covering candidate action
    """
    if target not in ("all", "critical"):
        raise ValueError(f"Unsupported repair target '{target}'. Use 'all' or 'critical'.")

    # Only confirmed findings under reviewed scope enter auto-repair planning (Spec §4.2, §5.4)
    if graph.meta.scope != "reviewed":
        return {}, [], []

    target_findings = [
        f
        for f in check_result.findings
        if f.status == "confirmed"
        and (target == "all" or f.severity == "Critical")
    ]
    if not target_findings:
        return {}, [], []

    all_target_keys = {f.key() for f in target_findings}
    actions_by_id: dict[str, RepairAction] = {}
    atomic_by_key: dict[tuple[str, str, str], RepairAction] = {}

    cycle_nodes = (
        set(check_result.structure.cycle_nodes)
        if check_result.structure is not None
        else set()
    )

    # 1. Atomic actions
    for f in target_findings:
        act = _atomic_action_for_finding(graph, f, cycle_nodes=cycle_nodes, mode=check_result.mode)
        if act is not None:
            actions_by_id[act.id] = act
            atomic_by_key[f.key()] = act

    # 2. Composite joint-experiment actions (diminishing marginal cost = 0.75 * sum of atomics)
    # Group 2a: same Claim findings (e.g., R3+R6+R7 on same claim)
    claim_groups: dict[str, list[Finding]] = {}
    ctx_groups: dict[str, list[Finding]] = {}
    for f in target_findings:
        if f.key() not in atomic_by_key:
            continue
        if f.rule in ("R2", "R3", "R6", "R7"):
            claim_groups.setdefault(f.node_id, []).append(f)
        ctx = _finding_context(graph, f)
        if ctx is not None and f.rule in ("R2", "R3", "R5", "R6"):
            ctx_groups.setdefault(ctx, []).append(f)

    for cid, flist in sorted(claim_groups.items()):
        if len(flist) >= 2:
            keys = frozenset(f.key() for f in flist)
            sum_cost = sum(atomic_by_key[k].cost for k in keys)
            joint_cost = round(sum_cost * 0.75, 4)
            aid = f"auto_joint_claim_{cid}"
            actions_by_id[aid] = RepairAction(
                id=aid,
                description=f"为主张 {cid} 设计一次综合评测实验同时解决 {len(keys)} 项缺口",
                cost=joint_cost,
                covers=keys,
                source="auto_composite",
            )

    for ctx, flist in sorted(ctx_groups.items()):
        if len(flist) >= 2:
            keys = frozenset(f.key() for f in flist)
            # Avoid exact duplicate cover with a claim-level composite
            if any(a.covers == keys for a in actions_by_id.values()):
                continue
            sum_cost = sum(atomic_by_key[k].cost for k in keys)
            joint_cost = round(sum_cost * 0.75, 4)
            aid = f"auto_joint_ctx_{ctx}"
            actions_by_id[aid] = RepairAction(
                id=aid,
                description=f"在条件 '{ctx}' 下组织综合评测+消融实验同时解决 {len(keys)} 项缺口",
                cost=joint_cost,
                covers=keys,
                source="auto_composite",
            )

    # 3. Merge user-specified candidate_repairs (override same id, append new id)
    for spec in graph.meta.candidate_repairs:
        matched_keys = frozenset(k for k in spec.fixes if k in all_target_keys)
        if not matched_keys:
            continue
        actions_by_id[spec.id] = RepairAction(
            id=spec.id,
            description=spec.description or f"自定义修复动作 {spec.id}",
            cost=float(spec.cost),
            covers=matched_keys,
            source="custom",
        )

    # Separate uncoverable findings into manual_refactor_items
    coverable_keys: set[tuple[str, str, str]] = set()
    for act in actions_by_id.values():
        coverable_keys.update(act.covers)

    target_weights: dict[tuple[str, str, str], int] = {}
    manual_refactor_items: list[Finding] = []
    for f in target_findings:
        if f.key() in coverable_keys:
            target_weights[f.key()] = SEVERITY_WEIGHTS[f.severity]
        else:
            manual_refactor_items.append(f)

    candidates = sorted(actions_by_id.values(), key=lambda a: (a.cost, a.id))
    return target_weights, candidates, manual_refactor_items
