from __future__ import annotations

from pathlib import Path

from reviewgraph.benchmark.performance import (
    generate_random_argument_graph,
    run_experiment_3a,
    run_experiment_3b,
    run_performance_benchmark,
)
from reviewgraph.cli import main


def test_random_graph_generator_respects_size_and_determinism() -> None:
    g1 = generate_random_argument_graph(num_nodes=100, edge_factor=3, seed=7)
    g2 = generate_random_argument_graph(num_nodes=100, edge_factor=3, seed=7)
    assert len(g1.nodes) == 100
    assert len(g1.edges) == len(g2.edges)
    assert [(e.source, e.target, e.type) for e in g1.edges] == [
        (e.source, e.target, e.type) for e in g2.edges
    ]


def test_experiment_3a_quick_runs_and_records_timings_and_memory() -> None:
    rows = run_experiment_3a(sizes=(50, 200), densities=(2, 8), seed=42, warmup=1, repeats=3)
    assert len(rows) == 4
    for r in rows:
        assert r["nodes"] in (50, 200)
        assert r["edges"] > 0
        assert r["repeats"] == 3
        assert len(r["raw_total_ms"]) == 3
        assert r["structure_ms"] >= 0.0
        assert r["dp_ms"] >= 0.0
        assert r["total_iqr_ms"] >= 0.0
        assert r["total_p95_ms"] >= r["total_ms"] - 1e-6
        assert r["peak_kb"] > 0.0


def test_experiment_3b_exact_never_exceeds_greedy_cost_and_bnb_prunes_brute_force() -> None:
    rows = run_experiment_3b(quick=True, seed=42, warmup=1, repeats=3)
    assert len(rows) >= 3
    trap_found = False
    pruning_checked = False
    for r in rows:
        assert r["repeats"] == 3
        assert len(r["raw_bnb_ms"]) == 3
        assert r["bnb_iqr_ms"] >= 0.0
        assert r["exact_cost"] <= r["greedy_cost"] + 1e-6
        assert r["approx_ratio"] >= 1.0 - 1e-6
        if r["approx_ratio"] > 1.05:
            trap_found = True
        if r["brute_nodes"] is not None:
            pruning_checked = True
            assert r["exact_matches_brute"] is True
            assert r["bnb_nodes"] < r["brute_nodes"]
    assert trap_found, "Expected at least one greedy-trap instance with approx_ratio > 1.05"
    assert pruning_checked


def test_cli_benchmark_all_generates_complete_markdown(tmp_path: Path) -> None:
    out_md = tmp_path / "bench_all.md"
    rc = main(["benchmark", "--suite", "all", "--quick", "--out", str(out_md)])
    assert rc == 0
    assert out_md.exists()
    content = out_md.read_text(encoding="utf-8")
    assert "实验 2" in content
    assert "实验 3" in content
    assert "3A" in content and "3B" in content and "3C" in content
    perf_out = tmp_path / "perf_only.md"
    perf = run_performance_benchmark(out_md=perf_out, quick=True)
    assert "3A" in perf["markdown"] and "3B" in perf["markdown"] and "3C" in perf["markdown"]
    assert (tmp_path / "perf_only_raw.json").exists()
    assert len(perf["exp3c"]) == 2
    assert {r["fallback_reason"] for r in perf["exp3c"]} == {"max_search_nodes", "time_limit"}


def test_experiment_3b_markdown_table_columns_align_without_unescaped_pipe() -> None:
    import re
    import markdown as md_lib

    perf = run_performance_benchmark(quick=True)
    html_out = md_lib.markdown(perf["markdown"], extensions=["tables"])
    tables = re.findall(r"<table>.*?</table>", html_out, flags=re.DOTALL)
    assert len(tables) == 3
    t3b = tables[1]
    th_count = len(re.findall(r"<th\b", t3b))
    first_row = re.search(r"<tbody>\s*<tr>(.*?)</tr>", t3b, flags=re.DOTALL)
    assert first_row is not None
    td_count = len(re.findall(r"<td\b", first_row.group(1)))
    assert th_count == td_count == 12
    assert "14.89%" in perf["markdown"]
