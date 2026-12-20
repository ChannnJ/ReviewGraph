"""Algorithm 1: Iterative Tarjan SCC, condensation DAG, and Kahn topological sort.

All graph algorithms are hand-written in O(V + E) time and O(V + E) space without
external graph libraries, using an explicit stack to handle 5,000+ node benchmarks
without hitting Python's recursion limit.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import heapq

from reviewgraph.graph import ArgumentGraph


@dataclass(frozen=True)
class CycleInfo:
    """Strongly connected component representing a circular reasoning cycle."""

    members: list[str]
    sample_path: list[str]
    scc_id: int


@dataclass
class StructureAnalysis:
    """Output of Tarjan SCC, condensation DAG construction, and Kahn topological sort."""

    sccs: list[list[str]]
    node_to_scc: dict[str, int]
    cycle_nodes: set[str]
    cycles: list[CycleInfo]
    condensation_adj: dict[int, list[int]]
    topo_scc_order: list[int]


def _extract_sample_cycle_path(
    graph: ArgumentGraph,
    members: list[str],
) -> list[str]:
    """Find a deterministic directed cycle path inside a cyclic SCC using BFS."""
    member_set = set(members)
    start = members[0]

    # Single-node self-loop
    if len(members) == 1:
        return [start, start]

    # Multi-node SCC: prefer a non-trivial cycle of length >= 2 starting at `start`
    parent: dict[str, str | None] = {start: None}
    queue: deque[str] = deque([start])
    visited: set[str] = {start}
    fallback_self_loop = False

    while queue:
        u = queue.popleft()
        neighbors = sorted({v for v, _ in graph.derivation_out(u) if v in member_set})
        for v in neighbors:
            if v == start:
                if u == start:
                    fallback_self_loop = True
                    continue
                # Reconstruct cycle start -> ... -> u -> start
                path = [start]
                cur: str | None = u
                rev_tail: list[str] = []
                while cur is not None and cur != start:
                    rev_tail.append(cur)
                    cur = parent[cur]
                path.extend(reversed(rev_tail))
                path.append(start)
                return path
            if v not in visited:
                visited.add(v)
                parent[v] = u
                queue.append(v)

    if fallback_self_loop:
        return [start, start]
    return [start, start]


def analyze_structure(graph: ArgumentGraph) -> StructureAnalysis:
    """Run iterative Tarjan SCC, build Condensation DAG, and run Kahn topological sort."""
    node_ids = sorted(graph.nodes.keys())

    # Deduplicated sorted derivation neighbors per node for deterministic O(V + E) traversal
    deriv_neighbors: dict[str, list[str]] = {}
    has_self_loop: dict[str, bool] = {}
    for u in node_ids:
        seen: set[str] = set()
        nbrs: list[str] = []
        self_loop = False
        for v, _ in graph.derivation_out(u):
            if v == u:
                self_loop = True
            if v not in seen:
                seen.add(v)
                nbrs.append(v)
        nbrs.sort()
        deriv_neighbors[u] = nbrs
        has_self_loop[u] = self_loop

    # Iterative Tarjan SCC
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    tarjan_stack: list[str] = []
    raw_sccs: list[list[str]] = []

    for root in node_ids:
        if root in indices:
            continue
        # Call stack frames: [node, next_neighbor_idx]
        call_stack: list[list[object]] = [[root, 0]]
        indices[root] = index_counter
        lowlink[root] = index_counter
        index_counter += 1
        tarjan_stack.append(root)
        on_stack.add(root)

        while call_stack:
            frame = call_stack[-1]
            u = frame[0]  # type: ignore[assignment]
            idx = frame[1]  # type: ignore[assignment]
            nbrs = deriv_neighbors[u]  # type: ignore[index]

            if idx < len(nbrs):
                frame[1] = idx + 1
                v = nbrs[idx]
                if v not in indices:
                    indices[v] = index_counter
                    lowlink[v] = index_counter
                    index_counter += 1
                    tarjan_stack.append(v)
                    on_stack.add(v)
                    call_stack.append([v, 0])
                elif v in on_stack:
                    if indices[v] < lowlink[u]:  # type: ignore[index]
                        lowlink[u] = indices[v]  # type: ignore[index]
            else:
                call_stack.pop()
                if call_stack:
                    parent_u = call_stack[-1][0]  # type: ignore[assignment]
                    if lowlink[u] < lowlink[parent_u]:  # type: ignore[index]
                        lowlink[parent_u] = lowlink[u]  # type: ignore[index]

                if lowlink[u] == indices[u]:  # type: ignore[index]
                    comp: list[str] = []
                    while True:
                        w = tarjan_stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == u:
                            break
                    comp.sort()
                    raw_sccs.append(comp)

    # Sort SCCs deterministically by their lexicographically smallest member
    sccs = sorted(raw_sccs, key=lambda c: c[0])
    node_to_scc: dict[str, int] = {}
    for scc_id, members in enumerate(sccs):
        for nid in members:
            node_to_scc[nid] = scc_id

    # Identify cyclic SCCs (|SCC| >= 2, or single-node self-loop; multi-node SCC with
    # internal self-loop is counted exactly once)
    cycle_nodes: set[str] = set()
    cycles: list[CycleInfo] = []
    for scc_id, members in enumerate(sccs):
        is_cyclic = len(members) >= 2 or (len(members) == 1 and has_self_loop[members[0]])
        if is_cyclic:
            cycle_nodes.update(members)
            sample_path = _extract_sample_cycle_path(graph, members)
            cycles.append(CycleInfo(members=members, sample_path=sample_path, scc_id=scc_id))

    # Build deduplicated Condensation DAG
    num_sccs = len(sccs)
    cond_sets: dict[int, set[int]] = {i: set() for i in range(num_sccs)}
    in_degree: list[int] = [0] * num_sccs

    for u in node_ids:
        su = node_to_scc[u]
        for v in deriv_neighbors[u]:
            sv = node_to_scc[v]
            if su != sv and sv not in cond_sets[su]:
                cond_sets[su].add(sv)
                in_degree[sv] += 1

    condensation_adj: dict[int, list[int]] = {
        i: sorted(cond_sets[i]) for i in range(num_sccs)
    }

    # Kahn topological sort with min-heap for deterministic ordering
    heap: list[int] = [i for i in range(num_sccs) if in_degree[i] == 0]
    heapq.heapify(heap)
    topo_scc_order: list[int] = []

    while heap:
        su = heapq.heappop(heap)
        topo_scc_order.append(su)
        for sv in condensation_adj[su]:
            in_degree[sv] -= 1
            if in_degree[sv] == 0:
                heapq.heappush(heap, sv)

    return StructureAnalysis(
        sccs=sccs,
        node_to_scc=node_to_scc,
        cycle_nodes=cycle_nodes,
        cycles=cycles,
        condensation_adj=condensation_adj,
        topo_scc_order=topo_scc_order,
    )
