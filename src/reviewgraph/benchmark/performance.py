"""Experiment 3 benchmarks: 3A O(V+E) graph scalability, 3B solver comparison, and 3C B&B guardrails.

Measurement protocol:
  - Fixed Python/hardware/OS environment metadata, seed, sizes, warmup, and repeat count.
  - Graph / instance construction time is strictly excluded from timed sections.
  - Runtime measurements execute WITHOUT tracemalloc; peak memory is measured in a separate pass.
  - Reports median, IQR (Q75 - Q25), and P95 across repeated runs and exports raw timing JSON.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import random
import sys
import time
import tracemalloc
from typing import Any

from reviewgraph.algorithms.propagation import propagate_raw_dag
from reviewgraph.algorithms.structure import analyze_structure
from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import Edge, GraphMeta, Node
from reviewgraph.planner.candidates import RepairAction
from reviewgraph.planner.solver import solve_brute_force, solve_exact_bnb, solve_greedy


def _percentile(sorted_vals: list[float], p: float) -> float:
    """Linear-interpolated percentile p in [0, 100] on a non-empty sorted list."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * (p / 100.0)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _summarize_samples(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    q25 = _percentile(ordered, 25.0)
    med = _percentile(ordered, 50.0)
    q75 = _percentile(ordered, 75.0)
    p95 = _percentile(ordered, 95.0)
    return {
        "median": round(med, 3),
        "q25": round(q25, 3),
        "q75": round(q75, 3),
        "iqr": round(q75 - q25, 3),
        "p95": round(p95, 3),
        "min": round(ordered[0], 3),
        "max": round(ordered[-1], 3),
    }


def collect_environment_metadata(*, seed: int, warmup: int, repeats: int) -> dict[str, Any]:
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "cpu_count": os.cpu_count(),
        "seed": seed,
        "warmup": warmup,
        "repeats": repeats,
        "executable": sys.executable,
    }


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
    *,
    warmup: int = 3,
    repeats: int = 30,
) -> list[dict[str, Any]]:
    """Measure Tarjan SCC + Condensation + Kahn + DAG DP runtime (separated from graph gen & tracemalloc)."""
    if warmup < 0 or repeats <= 0:
        raise ValueError("warmup must be >= 0 and repeats must be > 0.")

    rows: list[dict[str, Any]] = []
    for d in densities:
        for n in sizes:
            # 1. Pre-build graph outside timed region
            g = generate_random_argument_graph(n, edge_factor=d, seed=seed + n + d)

            # 2. Warmup passes (untimed, no tracemalloc)
            cycles_count = 0
            for _ in range(warmup):
                st_w = analyze_structure(g)
                propagate_raw_dag(g, st_w, gamma=0.85)
                cycles_count = len(st_w.cycles)

            # 3. Repeated timed passes (NO tracemalloc overhead)
            struct_samples: list[float] = []
            dp_samples: list[float] = []
            total_samples: list[float] = []
            for _ in range(repeats):
                t0 = time.perf_counter()
                st = analyze_structure(g)
                t1 = time.perf_counter()
                propagate_raw_dag(g, st, gamma=0.85)
                t2 = time.perf_counter()
                s_ms = (t1 - t0) * 1000.0
                d_ms = (t2 - t1) * 1000.0
                struct_samples.append(s_ms)
                dp_samples.append(d_ms)
                total_samples.append(s_ms + d_ms)
                cycles_count = len(st.cycles)

            # 4. Separate peak-memory pass with tracemalloc
            tracemalloc.start()
            st_mem = analyze_structure(g)
            propagate_raw_dag(g, st_mem, gamma=0.85)
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            s_stat = _summarize_samples(struct_samples)
            d_stat = _summarize_samples(dp_samples)
            t_stat = _summarize_samples(total_samples)
            ve = len(g.nodes) + len(g.edges)
            rows.append(
                {
                    "nodes": len(g.nodes),
                    "edges": len(g.edges),
                    "density": d,
                    "cycles": cycles_count,
                    "repeats": repeats,
                    "structure_ms": s_stat["median"],
                    "dp_ms": d_stat["median"],
                    "total_ms": t_stat["median"],
                    "total_iqr_ms": t_stat["iqr"],
                    "total_p95_ms": t_stat["p95"],
                    "total_min_ms": t_stat["min"],
                    "total_max_ms": t_stat["max"],
                    "us_per_ve": round((t_stat["median"] * 1000.0) / max(1, ve), 3),
                    "peak_kb": round(peak_bytes / 1024.0, 1),
                    "raw_total_ms": [round(x, 4) for x in total_samples],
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


def make_hard_bnb_instance(seed: int = 20261228) -> tuple[str, dict[tuple[str, str, str], int], list[RepairAction]]:
    """Construct a near-symmetric high-overlap k=24 instance that stresses B&B search guards."""
    rng = random.Random(seed)
    keys = [("R3", f"H{i}", f"m{i % 3}") for i in range(18)]
    target_weights = {k: 15 for k in keys}
    actions: list[RepairAction] = []
    # Near-uniform cost-per-element subsets weaken lower-bound pruning
    for i in range(24):
        subset = [keys[(i + offset) % len(keys)] for offset in (0, 3, 7, 11)]
        cost = round(4.0 + rng.uniform(0.0, 0.08), 3)
        actions.append(RepairAction(f"hard_{i}", f"Hard overlap {i}", cost, frozenset(subset), "auto"))
    return "hard_sym_U18_K24", target_weights, actions


def run_experiment_3b(
    quick: bool = False,
    seed: int = 42,
    *,
    warmup: int = 3,
    repeats: int = 30,
) -> list[dict[str, Any]]:
    """Compare Greedy, Exact Branch & Bound, and unpruned Brute-Force with repeated timing statistics."""
    if warmup < 0 or repeats <= 0:
        raise ValueError("warmup must be >= 0 and repeats must be > 0.")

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
        # Warmup outside timed loop
        for _ in range(warmup):
            solve_greedy(target_w, actions, budget=None)
            solve_exact_bnb(target_w, actions, budget=None, max_candidates=25)

        greedy_samples: list[float] = []
        bnb_samples: list[float] = []
        g_res = solve_greedy(target_w, actions, budget=None)
        e_res = solve_exact_bnb(target_w, actions, budget=None, max_candidates=25)
        for _ in range(repeats):
            g_res = solve_greedy(target_w, actions, budget=None)
            greedy_samples.append(g_res.elapsed_ms)
            e_res = solve_exact_bnb(target_w, actions, budget=None, max_candidates=25)
            bnb_samples.append(e_res.elapsed_ms)

        g_stat = _summarize_samples(greedy_samples)
        b_stat = _summarize_samples(bnb_samples)

        bf_nodes: int | None = None
        bf_ms: float | None = None
        pruning_pct: float | None = None
        exact_matches_brute: bool | None = None
        if len(actions) <= 16:
            bf_res = solve_brute_force(target_w, actions, budget=None)
            bf_nodes = bf_res.nodes_explored
            bf_ms = round(bf_res.elapsed_ms, 3)
            exact_matches_brute = abs(e_res.total_cost - bf_res.total_cost) <= 1e-6
            if not exact_matches_brute:
                raise AssertionError(
                    f"B&B cost {e_res.total_cost} diverged from brute-force {bf_res.total_cost} on {name}."
                )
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
                "repeats": repeats,
                "greedy_cost": round(g_res.total_cost, 3),
                "exact_cost": round(e_res.total_cost, 3),
                "approx_ratio": approx_ratio,
                "greedy_ms": g_stat["median"],
                "greedy_iqr_ms": g_stat["iqr"],
                "greedy_p95_ms": g_stat["p95"],
                "bnb_ms": b_stat["median"],
                "bnb_iqr_ms": b_stat["iqr"],
                "bnb_p95_ms": b_stat["p95"],
                "bnb_nodes": e_res.nodes_explored,
                "brute_nodes": bf_nodes,
                "brute_ms": bf_ms,
                "pruning_pct": pruning_pct,
                "exact_matches_brute": exact_matches_brute,
                "raw_bnb_ms": [round(x, 4) for x in bnb_samples],
            }
        )
    return rows


def run_experiment_3c_hard_fallbacks(seed: int = 20261228) -> list[dict[str, Any]]:
    """Verify node-limit and wall-clock time-limit fallbacks on a hard symmetric k=24 instance."""
    name, target_w, actions = make_hard_bnb_instance(seed=seed)
    res_nodes = solve_exact_bnb(
        target_w,
        actions,
        budget=None,
        max_candidates=25,
        max_search_nodes=500,
    )
    res_time = solve_exact_bnb(
        target_w,
        actions,
        budget=None,
        max_candidates=25,
        max_search_nodes=10_000_000,
        time_limit_ms=0.05,
    )
    return [
        {
            "instance": name,
            "guard": "max_search_nodes=500",
            "solver_used": res_nodes.solver_used,
            "fell_back_to_greedy": res_nodes.fell_back_to_greedy,
            "fallback_reason": res_nodes.fallback_reason,
            "nodes_explored": res_nodes.nodes_explored,
            "elapsed_ms": round(res_nodes.elapsed_ms, 3),
            "total_cost": round(res_nodes.total_cost, 3),
            "note": res_nodes.note,
        },
        {
            "instance": name,
            "guard": "time_limit_ms=0.05",
            "solver_used": res_time.solver_used,
            "fell_back_to_greedy": res_time.fell_back_to_greedy,
            "fallback_reason": res_time.fallback_reason,
            "nodes_explored": res_time.nodes_explored,
            "elapsed_ms": round(res_time.elapsed_ms, 3),
            "total_cost": round(res_time.total_cost, 3),
            "note": res_time.note,
        },
    ]


def _render_perf_markdown(
    env_meta: dict[str, Any],
    rows_3a: list[dict[str, Any]],
    rows_3b: list[dict[str, Any]],
    rows_3c: list[dict[str, Any]],
) -> str:
    lines: list[str] = [
        "# 实验 3：核心算法复杂度与修复规划求解器对比基准",
        "",
        "## 测量环境与可重复协议",
        "",
        f"- **Python**：`{env_meta['python_implementation']} {env_meta['python_version']}`",
        f"- **操作系统 / 硬件**：`{env_meta['os']}` | `{env_meta['machine']}` | CPU 逻辑核数 `{env_meta['cpu_count']}`",
        f"- **重复与隔离协议**：固定种子 `seed={env_meta['seed']}`；每个配置预热 `{env_meta['warmup']}` 次后重复计时 **`{env_meta['repeats']}` 次**（报告中位数、IQR 四分位距与 P95）。图/实例生成耗时完全排除在计时之外；时间测量不启用 `tracemalloc`，峰值内存单独执行一次 `tracemalloc` 采集。",
        "- **理论边界说明**：精确分支定界（B&B）最坏情况仍为指数级复杂度 `O(2^k)`。默认 `max_candidates=25`、`max_search_nodes=100,000` 及可选墙钟时限 `--max-solver-ms` 均为工程运行保护机制，触发回退贪心时明确标注不保证全局最优，**并不消除理论最坏情况**；本基准仅反映上述指定环境与输入上的实测观测。",
        "",
        "## 3A 图分析引擎扩展性验证（Tarjan SCC + 缩点 Kahn 拓扑 + DAG DP）",
        "",
        "| 节点数 V | 边数 E | 密度 (E/V) | 检出环数 | Tarjan+拓扑中位 (ms) | DAG DP 中位 (ms) | 总耗时中位 (ms) | IQR (ms) | P95 (ms) | 中位均摊 (μs/(V+E)) | 独立峰值内存 (KB) |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in rows_3a:
        lines.append(
            f"| {r['nodes']} | {r['edges']} | {r['density']} | {r['cycles']} | "
            f"{r['structure_ms']:.3f} | {r['dp_ms']:.3f} | {r['total_ms']:.3f} | "
            f"{r['total_iqr_ms']:.3f} | {r['total_p95_ms']:.3f} | "
            f"{r['us_per_ve']:.3f} | {r['peak_kb']:.1f} |"
        )

    lines.extend(
        [
            "",
            "## 3B 修复规划器对比（加权贪心 vs 精确分支定界 B&B vs 无剪枝暴力回溯）",
            "",
            "| 实例 | 漏洞数 (\\|U\\|) | 候选数 k | 贪心成本 | 精确最优成本 | 近似比 (Greedy/Exact) | 相对贪心节省 | 贪心中位 (ms) | B&B 中位 / IQR / P95 (ms) | B&B 探索节点 | 暴力探索节点 | B&B 剪枝缩减率 |",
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
        bnb_timing = f"{r['bnb_ms']:.3f} / {r['bnb_iqr_ms']:.3f} / {r['bnb_p95_ms']:.3f}"
        lines.append(
            f"| `{r['instance']}` | {r['findings_u']} | {r['candidates_k']} | "
            f"{r['greedy_cost']:.2f} | {r['exact_cost']:.2f} | {r['approx_ratio']:.4f} | {save_pct:.2f}% | "
            f"{r['greedy_ms']:.3f} | {bnb_timing} | {r['bnb_nodes']} | {bf_n} | {pr_s} |"
        )

    lines.extend(
        [
            "",
            "## 3C 困难实例 B&B 运行护栏验证（节点上限与可选墙钟时限回退）",
            "",
            "| 实例 | 触发护栏 | 实际求解器 | 是否回退贪心 | 回退原因 (`fallback_reason`) | 探索节点 | 耗时 (ms) | 备注 |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )
    for r in rows_3c:
        lines.append(
            f"| `{r['instance']}` | `{r['guard']}` | `{r['solver_used']}` | `{r['fell_back_to_greedy']}` | "
            f"`{r['fallback_reason']}` | {r['nodes_explored']} | {r['elapsed_ms']:.3f} | {r['note']} |"
        )

    return "\n".join(lines) + "\n"


def run_performance_benchmark(
    out_md: Path | None = None,
    quick: bool = False,
    seed: int = 42,
    *,
    repeats: int | None = None,
    warmup: int | None = None,
) -> dict[str, Any]:
    """Run Experiment 3A, 3B, and 3C with repeated timing statistics and optional raw JSON export."""
    resolved_repeats = repeats if repeats is not None else (3 if quick else 30)
    resolved_warmup = warmup if warmup is not None else (1 if quick else 3)
    sizes = (50, 200, 500) if quick else (50, 200, 500, 1000, 2500, 5000)

    env_meta = collect_environment_metadata(seed=seed, warmup=resolved_warmup, repeats=resolved_repeats)
    rows_3a = run_experiment_3a(
        sizes=sizes,
        densities=(2, 8),
        seed=seed,
        warmup=resolved_warmup,
        repeats=resolved_repeats,
    )
    rows_3b = run_experiment_3b(
        quick=quick,
        seed=seed,
        warmup=resolved_warmup,
        repeats=resolved_repeats,
    )
    rows_3c = run_experiment_3c_hard_fallbacks()
    md = _render_perf_markdown(env_meta, rows_3a, rows_3b, rows_3c)

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
        raw_path = out_md.with_name(out_md.stem + "_raw.json")
        raw_path.write_text(
            json.dumps(
                {
                    "environment": env_meta,
                    "exp3a": rows_3a,
                    "exp3b": rows_3b,
                    "exp3c_hard_fallbacks": rows_3c,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "environment": env_meta,
        "exp3a": rows_3a,
        "exp3b": rows_3b,
        "exp3c": rows_3c,
        "markdown": md,
    }
