"""Algorithm 2: Context-aware dual-channel DAG DP support propagation (Spec §5.2)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from reviewgraph.algorithms.structure import StructureAnalysis
from reviewgraph.graph import ArgumentGraph


@dataclass(frozen=True)
class ClaimScoreState:
    """Computed or deferred support score state for a single Claim."""

    claim_id: str
    score: float | None
    trust: float | None
    ev: float | None
    dep: float | None
    status: str  # "computed" | "needs_review" | "not_applicable" | "in_cycle"
    reason: str = ""


@dataclass
class PropagationResult:
    """Output of DAG DP support propagation."""

    node_scores: dict[str, float]
    node_trusts: dict[str, float]
    claim_states: dict[str, ClaimScoreState]
    gamma: float


def _base_values(graph: ArgumentGraph, node_id: str, excluded_exps: set[str]) -> tuple[float, float]:
    """Return (base_ev, base_trust) for a non-cycle node."""
    node = graph.nodes[node_id]
    if node.type == "Experiment":
        if node_id in excluded_exps:
            return (0.0, 1.0)
        has_metric = node.is_proof or len(graph.out_edges(node_id, "MEASURED_BY")) > 0
        return (1.0 if has_metric else 0.4, 1.0)
    if node.type == "Assumption":
        base_trust = 1.0 if node.verified is True else (0.5 if node.verified is False else 1.0)
        return (0.0, base_trust)
    if node.type in ("Method", "Problem"):
        return (0.2, 1.0)
    if node.type == "Claim":
        return (0.0, 0.0)
    return (0.0, 1.0)


def propagate_raw_dag(
    graph: ArgumentGraph,
    structure: StructureAnalysis,
    gamma: float = 0.85,
    excluded_exps: set[str] | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Run a single O(V + E) dual-channel topological DP pass over the condensation DAG.

    Returns (node_scores, node_trusts). Used directly by Experiment 3A scalability
    benchmarks and internally per context by `propagate_support`.
    """
    excluded = excluded_exps if excluded_exps is not None else set()
    scores: dict[str, float] = {}
    trusts: dict[str, float] = {}

    for scc_id in structure.topo_scc_order:
        members = structure.sccs[scc_id]
        if members[0] in structure.cycle_nodes:
            for nid in members:
                scores[nid] = 0.0
                trusts[nid] = 0.0
            continue

        nid = members[0]
        node = graph.nodes[nid]
        base_ev, base_trust = _base_values(graph, nid, excluded)

        # Gather incoming derivation edges (u -> nid)
        noisy_complement = 1.0
        has_support_edge = False
        dep = 1.0

        for src_id, edge in graph.derivation_in(nid):
            if edge.type == "SUPPORTS":
                # Skip excluded experiments directly
                if src_id in excluded:
                    continue
                has_support_edge = True
                contrib = gamma * edge.weight * scores.get(src_id, 0.0)
                if contrib > 1.0:
                    contrib = 1.0
                elif contrib < 0.0:
                    contrib = 0.0
                noisy_complement *= 1.0 - contrib
            elif edge.type == "DEPENDS_ON":
                src_trust = trusts.get(src_id, 1.0)
                if src_trust < dep:
                    dep = src_trust

        ev = (1.0 - noisy_complement) if has_support_edge else 0.0

        if node.type == "Claim":
            sc = ev * dep
            scores[nid] = sc
            trusts[nid] = sc
        else:
            if node.type == "Experiment" and nid in excluded:
                scores[nid] = 0.0
                trusts[nid] = 1.0
            else:
                scores[nid] = max(base_ev, ev) * dep
                trusts[nid] = base_trust * dep

    return scores, trusts


def _find_uncertainty_reasons_for_claim(
    graph: ArgumentGraph,
    structure: StructureAnalysis,
    claim_id: str,
    mode: str,
) -> list[str]:
    """Identify unknown assumptions or experiments that could alter `claim_id`'s score."""
    claim = graph.nodes[claim_id]
    claim_ctx = claim.context_id
    reasons: list[str] = []

    visited: set[str] = {claim_id}
    queue: deque[tuple[str, int]] = deque([(claim_id, 0)])

    while queue:
        cur_id, depth = queue.popleft()
        if mode == "direct_only" and depth >= 1:
            continue

        for src_id, edge in graph.derivation_in(cur_id):
            if src_id in structure.cycle_nodes:
                continue
            src_node = graph.nodes[src_id]

            if src_node.type == "Experiment":
                # Known-incompatible context experiments cannot affect this claim
                if (
                    claim_ctx is not None
                    and src_node.context_id is not None
                    and src_node.context_id != claim_ctx
                ):
                    continue
                # Planned experiments are known non-completed in reviewed scope
                if src_node.status == "planned":
                    continue
                if src_node.status == "unknown":
                    reasons.append(f"候选实验 {src_id} 完成状态未知 (status=unknown)")
                if claim_ctx is None:
                    reasons.append(f"主张 {claim_id} 的实验条件 context_id 未知")
                elif src_node.context_id is None:
                    reasons.append(f"候选实验 {src_id} 的实验条件 context_id 未知")
                continue

            if src_node.type == "Assumption" and edge.type == "DEPENDS_ON":
                if src_node.verified is None:
                    reasons.append(f"依赖假设 {src_id} 验证状态未知 (verified=null)")

            if src_id not in visited:
                visited.add(src_id)
                queue.append((src_id, depth + 1))

    # Deduplicate while preserving order
    return list(dict.fromkeys(reasons))


def propagate_support(
    graph: ArgumentGraph,
    structure: StructureAnalysis,
    gamma: float = 0.85,
    mode: str = "full_graph",
) -> PropagationResult:
    """Compute dual-channel support propagation with strict scope and context filtering."""
    claims = graph.nodes_by_type("Claim")

    if graph.meta.scope != "reviewed":
        claim_states = {
            c.id: ClaimScoreState(
                claim_id=c.id,
                score=None,
                trust=None,
                ev=None,
                dep=None,
                status="not_applicable",
                reason=f"scope={graph.meta.scope} 不计算已有证据支撑度",
            )
            for c in claims
        }
        return PropagationResult(
            node_scores={},
            node_trusts={},
            claim_states=claim_states,
            gamma=gamma,
        )

    # Group non-cycle claims by context_id so each context runs one O(V + E) DP pass
    ctx_to_claims: dict[str | None, list[str]] = {}
    claim_states: dict[str, ClaimScoreState] = {}

    for c in claims:
        if c.id in structure.cycle_nodes:
            claim_states[c.id] = ClaimScoreState(
                claim_id=c.id,
                score=0.0,
                trust=0.0,
                ev=0.0,
                dep=0.0,
                status="in_cycle",
                reason="主张位于依赖环路中，支撑度强制归零",
            )
        else:
            ctx_to_claims.setdefault(c.context_id, []).append(c.id)

    merged_scores: dict[str, float] = {}
    merged_trusts: dict[str, float] = {}

    for ctx_id, cid_list in ctx_to_claims.items():
        # Exclude experiments that are not completed OR incompatible with ctx_id
        excluded_exps: set[str] = set()
        for exp in graph.nodes_by_type("Experiment"):
            if exp.status != "completed":
                excluded_exps.add(exp.id)
            elif ctx_id is None or exp.context_id is None or exp.context_id != ctx_id:
                excluded_exps.add(exp.id)

        scores, trusts = propagate_raw_dag(
            graph, structure, gamma=gamma, excluded_exps=excluded_exps
        )

        # Keep latest non-claim scores for reference; claim states recorded per-claim
        for nid, val in scores.items():
            if graph.nodes[nid].type != "Claim":
                merged_scores[nid] = val
                merged_trusts[nid] = trusts[nid]

        for cid in cid_list:
            uncertainty_reasons = _find_uncertainty_reasons_for_claim(
                graph, structure, cid, mode=mode
            )
            if uncertainty_reasons:
                claim_states[cid] = ClaimScoreState(
                    claim_id=cid,
                    score=None,
                    trust=None,
                    ev=None,
                    dep=None,
                    status="needs_review",
                    reason="；".join(uncertainty_reasons),
                )
                continue

            # Recompute ev and dep explicitly for diagnostic transparency (and direct_only support)
            noisy_complement = 1.0
            has_support = False
            dep = 1.0
            for src_id, edge in graph.derivation_in(cid):
                if edge.type == "SUPPORTS":
                    if src_id in excluded_exps:
                        continue
                    src_node = graph.nodes[src_id]
                    if mode == "direct_only" and src_node.type == "Claim":
                        continue
                    has_support = True
                    src_sc = scores.get(src_id, 0.0)
                    contrib = min(1.0, max(0.0, gamma * edge.weight * src_sc))
                    noisy_complement *= 1.0 - contrib
                elif edge.type == "DEPENDS_ON":
                    if mode == "direct_only":
                        src_node = graph.nodes[src_id]
                        if src_node.type == "Assumption":
                            src_t = 1.0 if src_node.verified is True else 0.5
                        else:
                            src_t = 1.0
                    else:
                        src_t = trusts.get(src_id, 1.0)
                    if src_t < dep:
                        dep = src_t

            ev = (1.0 - noisy_complement) if has_support else 0.0
            final_sc = ev * dep
            merged_scores[cid] = final_sc
            merged_trusts[cid] = final_sc
            claim_states[cid] = ClaimScoreState(
                claim_id=cid,
                score=final_sc,
                trust=final_sc,
                ev=ev,
                dep=dep,
                status="computed",
                reason="",
            )

    for cid in structure.cycle_nodes:
        merged_scores[cid] = 0.0
        merged_trusts[cid] = 0.0

    return PropagationResult(
        node_scores=merged_scores,
        node_trusts=merged_trusts,
        claim_states=claim_states,
        gamma=gamma,
    )
