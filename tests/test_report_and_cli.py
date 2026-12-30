from __future__ import annotations

from pathlib import Path

from reviewgraph.cli import main
from reviewgraph.io import load_graph
from reviewgraph.planner.solver import plan_repairs
from reviewgraph.report.markdown import render_markdown_report, render_terminal_summary
from reviewgraph.report.mermaid import render_mermaid
from reviewgraph.rules.checker import check_graph


EXAMPLE_YAML = Path(__file__).resolve().parents[1] / "examples" / "fast_sparse_attn.yaml"


def test_mermaid_colors_critical_red_major_yellow_healthy_green() -> None:
    g = load_graph(EXAMPLE_YAML)
    chk = check_graph(g)
    mmd = render_mermaid(g, chk)
    assert "flowchart TD" in mmd
    assert "classDef critical" in mmd
    assert "classDef major" in mmd
    assert "classDef healthy" in mmd
    # C1 has Critical R3 -> critical; A1/M1 have Minor -> minor or yellow/warning; E1 healthy
    assert "class C1 critical" in mmd
    assert "class E1 healthy" in mmd


def test_markdown_report_contains_score_breakdown_findings_suppressed_plan_and_mermaid() -> None:
    g = load_graph(EXAMPLE_YAML)
    chk = check_graph(g)
    plans = plan_repairs(g, chk, solver="compare")
    md = render_markdown_report(g, chk, plans)
    assert "FastSparseAttn" in md
    assert "BaseHealth" in md
    assert "R3" in md
    assert "R5" in md
    assert "R7" in md
    assert "R8" in md
    assert "抑制" in md
    assert "```mermaid" in md
    assert "greedy" in md.lower() and "exact" in md.lower()

    summary = render_terminal_summary(g, chk, plans)
    assert "FastSparseAttn" in summary
    assert "R3" in summary


def test_cli_check_on_fast_sparse_example_writes_markdown_report(tmp_path: Path, capsys) -> None:
    out_md = tmp_path / "report.md"
    rc = main(["check", str(EXAMPLE_YAML), "--report", str(out_md), "--solver", "exact"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "FastSparseAttn" in captured.out
    assert out_md.exists()
    content = out_md.read_text(encoding="utf-8")
    assert "```mermaid" in content
    assert "R3" in content


def test_cli_check_compare_mode_displays_greedy_vs_exact(capsys) -> None:
    rc = main(["check", str(EXAMPLE_YAML), "--solver", "compare"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "greedy" in out.lower()
    assert "exact" in out.lower()


def test_cli_reports_greedy_fallback_when_exact_search_node_limit_is_reached(capsys) -> None:
    rc = main(
        [
            "check",
            str(EXAMPLE_YAML),
            "--solver",
            "exact",
            "--max-solver-nodes",
            "1",
        ]
    )
    assert rc == 0
    output = capsys.readouterr().out
    assert "(greedy, min_cost_cover)" in output
    assert "节点上限 (1)" in output
    assert "不保证全局最优" in output


def test_cli_handles_missing_or_corrupt_file_gracefully_with_nonzero_exit(tmp_path: Path, capsys) -> None:
    rc_missing = main(["check", str(tmp_path / "nope.yaml")])
    assert rc_missing != 0
    assert "Error" in capsys.readouterr().err

    bad = tmp_path / "bad.yaml"
    bad.write_text("nodes: [broken", encoding="utf-8")
    rc_bad = main(["check", str(bad)])
    assert rc_bad != 0
    assert "Error" in capsys.readouterr().err


def test_cli_rejects_nan_budget_without_emitting_a_plan(capsys) -> None:
    rc = main(["check", str(EXAMPLE_YAML), "--budget", "nan"])
    assert rc == 1
    assert "finite non-negative" in capsys.readouterr().err


def test_cli_rejects_invalid_max_solver_ms(capsys) -> None:
    rc = main(["check", str(EXAMPLE_YAML), "--max-solver-ms", "0"])
    assert rc == 1
    assert "time_limit_ms" in capsys.readouterr().err

    rc_nan = main(["check", str(EXAMPLE_YAML), "--max-solver-ms", "nan"])
    assert rc_nan == 1
    assert "time_limit_ms" in capsys.readouterr().err
