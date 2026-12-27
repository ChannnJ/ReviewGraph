"""Experiment 3 benchmarks: 3A O(V+E) graph scalability & 3B Greedy vs B&B vs Brute-Force."""

from __future__ import annotations

from pathlib import Path
import random
import time
import tracemalloc
from typing import Any

from reviewgraph.algorithms.propagation import propagate_raw_dag
from reviewgraph.algorithms.structure import analyze_structure
from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import Edge, GraphMeta, Node
from reviewgraph.planner.candidates import RepairAction
from reviewgraph.planner.solver import solve_brute_force, solve_exact_bnb, solve_greedy


def generate_random_argument_graph(
    num_nodes: int,
    edge_factor: int = 2,
    seed: int = 42,
) -> ArgumentGraph:
    """Deterministically generate a realistic directed argument graph of size `num_nodes`."""
    rng = random.Random(seed)
    meta = GraphMeta(title=f"Synthetic_{num_nodes}_d{edge_factor}", case_id=f"syn_{num_nodes}_{edge_factor}", scope="reviewed")
    graph = ArgumentGraph(meta=meta)

    node_ids: list[str] = []
    for i in range(num_nodes):
        r = i / max(1, num_nodes)
        if r < 0.20:
            nid = f"E{i}"
            graph.add_node(Node(id=nid, type="Experiment", status="completed", context_id="ctx", is_proof=True))
        elif r < 0.35:
            nid = f"A{i}"
            graph.add_node(Node(id=nid, type="Assumption", verified=(i % 3 != 0)))
        elif r < 0.60:
            nid = f"M{i}"
            graph.add_node(Node(id=nid, type="Method", is_core_module=(i % 4 == 0)))
        else:
            nid = f"C{i}"
            graph.add_node(Node(id=nid, type="Claim", required_metrics=("formal_proof",), context_id="ctx"))
        node_ids.append(nid)

    target_edges = max(1, num_nodes * edge_factor)
    added = 0
    # Mostly forward edges + 2% back-edges to exercise non-trivial SCCs
    while added < target_edges and num_nodes >= 2:
        u_idx = rng.randrange(0, num_nodes - 1)
        v_idx = rng.randrange(u_idx + 1, num_nodes)
        if rng.random() < 0.02:
            u_idx, v_idx = v_idx, u_idx
        u_id = node_ids[u_idx]
        v_id = node_ids[v_idx]
        if rng.random() < 0.65:
            w = round(rng.uniform(0.5, 1.0), 2)
            graph.add_edge(Edge(source=u_id, target=v_id, type="SUPPORTS", weight=w))
        else:
            # v DEPENDS_ON u => derivation u -> v
            graph.add_edge(Edge(source=v_id, target=u_id, type="DEPENDS_ON"))
        added += 1

    return graph


def run_experiment_3a(
    sizes: tuple[int, ...] = (50, 200, 500, 1000, 2500, 5000),
    densities: tuple[int, ...] = (2, 8),
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Measure Tarjan SCC + Condensation + Kahn + DAG DP runtime and peak memory."""
    rows: list[dict[str, Any]] = []
    for d in densities:
        for n in sizes:
            g = generate_random_argument_graph(n, edge_factor=d, seed=seed + n + d)
            tracemalloc.start()
            t0 = time.perf_counter()
            st = analyze_structure(g)
            t1 = time.perf_counter()
            propagate_raw_dag(g, st, gamma=0.85)
            t2 = time.perf_counter()
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            struct_ms = (t1 - t0) * 1000.0
            dp_ms = (t2 - t1) * 1000.0
            total_ms = struct_ms + dp_ms
            ve = len(g.nodes) + len(g.edges)
            rows.append(
                {
                    "nodes": len(g.nodes),
                    "edges": len(g.edges),
                    "density": d,
                    "cycles": len(st.cycles),
                    "structure_ms": round(struct_ms, 3),
                    "dp_ms": round(dp_ms, 3),
                    "total_ms": round(total_ms, 3),
                    "us_per_ve": round((total_ms * 1000.0) / max(1, ve), 3),
                    "peak_kb": round(peak_bytes / 1024.0, 1),
                }
            )
    return rows


def _make_greedy_trap_instance(blocks: int = 2) -> tuple[str, dict[tuple[str, str, str], int], list[RepairAction]]:
    """Construct a structured Weighted Set Cover instance where Greedy is strictly suboptimal."""
    target_weights: dict[tuple[str, str, str], int] = {}
    actions: list[RepairAction] = []
    for b in range(blocks):
        f1 = ("R3", f"C{b}_1", "latency")
        f2 = ("R3", f"C{b}_2", "memory")
        f3 = ("R6", f"C{b}_3", "accuracy")
        f4 = ("R5", f"M{b}_4", "ctx")
        for f in (f1, f2, f3, f4):
            target_weights[f] = 15
        # Trap action covers 3 items at cost 2.9 (unit 2.9/45=0.0644);
        # greedy picks trap_b (2.9) + single_b (1.8) = 4.7 per block vs optimal optL+optR = 4.0
        # (greedy extra cost +17.5% over optimal; exact saves 0.7/4.7 = 14.89% relative to greedy).
        actions.append(RepairAction(f"trap_{b}", f"Trap bundle {b}", 2.9, frozenset([f1, f2, f3]), "auto"))
        actions.append(RepairAction(f"optL_{b}", f"Opt left {b}", 2.0, frozenset([f1, f2]), "auto"))
        actions.append(RepairAction(f"optR_{b}", f"Opt right {b}", 2.0, frozenset([f3, f4]), "auto"))
        actions.append(RepairAction(f"single_{b}", f"Single f4 {b}", 1.8, frozenset([f4]), "auto"))
    return f"greedy_trap_b{blocks}", target_weights, actions


def _make_random_set_cover_instance(
    num_findings: int,
    num_candidates: int,
    seed: int,
) -> tuple[str, dict[tuple[str, str, str], int], list[RepairAction]]:
    rng = random.Random(seed)
    weight_choices = (15, 7, 2)
    keys = [("R3", f"C{i}", f"m{i % 4}") for i in range(num_findings)]
    target_weights = {k: rng.choice(weight_choices) for k in keys}

    actions: list[RepairAction] = []
    # Guarantee feasibility with 2-element overlapping covers + random multi-covers
    idx = 0
    for i in range(0, num_findings, 2):
        subset = keys[i : min(i + 2, num_findings)]
        cost = round(rng.uniform(1.8, 3.2), 2)
        actions.append(RepairAction(f"base_{idx}", f"Base cover {idx}", cost, frozenset(subset), "auto"))
        idx += 1

    while len(actions) < num_candidates:
        cov_size = rng.randint(2, min(5, num_findings))
        subset = rng.sample(keys, cov_size)
        cost = round(cov_size * rng.uniform(0.75, 1.35), 2)
        actions.append(RepairAction(f"cand_{len(actions)}", f"Joint exp {len(actions)}", cost, frozenset(subset), "auto"))

    return f"rand_U{num_findings}_K{num_candidates}", target_weights, actions


def run_experiment_3b(quick: bool = False, seed: int = 42) -> list[dict[str, Any]]:
    """Compare Greedy, Exact Branch & Bound, and unpruned Brute-Force across set-cover instances."""
    instances: list[tuple[str, dict[tuple[str, str, str], int], list[RepairAction]]] = [
        _make_greedy_trap_instance(blocks=2),  # |U|=8, k=8
        _make_greedy_trap_instance(blocks=3),  # |U|=12, k=12
    ]

    configs = (
        [(6, 8), (10, 12), (14, 16)]
        if quick
        else [(6, 8), (10, 12), (14, 16), (14, 20), (18, 24)]
    )
    for u_n, k_n in configs:
        instances.append(_make_random_set_cover_instance(u_n, k_n, seed=seed + u_n * 31 + k_n))

    rows: list[dict[str, Any]] = []
    for name, target_w, actions in instances:
        g_res = solve_greedy(target_w, actions, budget=None)
        e_res = solve_exact_bnb(target_w, actions, budget=None, max_candidates=25)

        bf_nodes: int | None = None
        bf_ms: float | None = None
        pruning_pct: float | None = None
        if len(actions) <= 16:
            bf_res = solve_brute_force(target_w, actions, budget=None)
            bf_nodes = bf_res.nodes_explored
            bf_ms = round(bf_res.elapsed_ms, 3)
            if bf_nodes > 0:
                pruning_pct = round((1.0 - e_res.nodes_explored / bf_nodes) * 100.0, 2)

        approx_ratio = (
            round(g_res.total_cost / e_res.total_cost, 4)
            if e_res.total_cost > 0
            else 1.0
        )
        rows.append(
            {
                "instance": name,
                "findings_u": len(target_w),
                "candidates_k": len(actions),
                "greedy_cost": round(g_res.total_cost, 3),
                "exact_cost": round(e_res.total_cost, 3),
                "approx_ratio": approx_ratio,
                "greedy_ms": round(g_res.elapsed_ms, 3),
                "bnb_ms": round(e_res.elapsed_ms, 3),
                "bnb_nodes": e_res.nodes_explored,
                "brute_nodes": bf_nodes,
                "brute_ms": bf_ms,
                "pruning_pct": pruning_pct,
            }
        )
    return rows


def _render_perf_markdown(rows_3a: list[dict[str, Any]], rows_3b: list[dict[str, Any]]) -> str:
    lines: list[str] = [
        "# 实验 3：核心算法复杂度与修复规划求解器对比基准",
        "",
        "> 说明：耗时与峰值内存反映当前本机环境下的单次复测趋势，受硬件、负载及 `tracemalloc` 追踪开销影响，不作为跨设备固定时延保证。精确分支定界最坏仍为指数级复杂度，CLI 默认受 100,000 搜索节点上限保护并在超限时回退贪心近似。",
        "",
        "## 3A 图分析引擎线性扩展性验证（Tarjan SCC + 缩点 Kahn 拓扑 + DAG DP）",
        "",
        "| 节点数 V | 边数 E | 密度 (E/V) | 检出环数 | Tarjan+拓扑 (ms) | DAG DP (ms) | 总耗时 (ms) | 单 (V+E) 均摊 (μs) | 峰值内存 (KB) |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in rows_3a:
        lines.append(
            f"| {r['nodes']} | {r['edges']} | {r['density']} | {r['cycles']} | "
            f"{r['structure_ms']:.3f} | {r['dp_ms']:.3f} | {r['total_ms']:.3f} | "
            f"{r['us_per_ve']:.3f} | {r['peak_kb']:.1f} |"
        )

    lines.extend(
        [
            "",
            "## 3B 修复规划器对比（加权贪心 vs 精确分支定界 B&B vs 无剪枝暴力回溯）",
            "",
            "| 实例 | 漏洞数 (\\|U\\|) | 候选数 k | 贪心成本 | 精确最优成本 | 近似比 (Greedy/Exact) | 相对贪心节省 | 贪心耗时 (ms) | B&B 耗时 (ms) | B&B 探索节点 | 暴力探索节点 | B&B 剪枝缩减率 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in rows_3b:
        bf_n = str(r["brute_nodes"]) if r["brute_nodes"] is not None else "Skipped (k>16)"
        pr_s = f"{r['pruning_pct']:.2f}%" if r["pruning_pct"] is not None else "-"
        save_pct = (
            (r["greedy_cost"] - r["exact_cost"]) / r["greedy_cost"] * 100.0
            if r["greedy_cost"] > 0
            else 0.0
        )
        lines.append(
            f"| `{r['instance']}` | {r['findings_u']} | {r['candidates_k']} | "
            f"{r['greedy_cost']:.2f} | {r['exact_cost']:.2f} | {r['approx_ratio']:.4f} | {save_pct:.2f}% | "
            f"{r['greedy_ms']:.3f} | {r['bnb_ms']:.3f} | {r['bnb_nodes']} | {bf_n} | {pr_s} |"
        )

    return "\n".join(lines) + "\n"


def run_performance_benchmark(
    out_md: Path | None = None,
    quick: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Run both Experiment 3A and 3B and optionally save Markdown report."""
    sizes = (50, 200, 500) if quick else (50, 200, 500, 1000, 2500, 5000)
    rows_3a = run_experiment_3a(sizes=sizes, densities=(2, 8), seed=seed)
    rows_3b = run_experiment_3b(quick=quick, seed=seed)
    md = _render_perf_markdown(rows_3a, rows_3b)

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")

    return {"exp3a": rows_3a, "exp3b": rows_3b, "markdown": md}
