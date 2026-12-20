from __future__ import annotations

from pathlib import Path
import yaml

import pytest

from reviewgraph.benchmark.cases_eval import (
    evaluate_predictions_against_gold,
    run_cases_benchmark,
)
from reviewgraph.models import Finding


CASES_DIR = Path(__file__).resolve().parents[1] / "examples" / "cases"


def test_metric_counting_matches_spec_worked_example() -> None:
    # Spec §7.4 counting check:
    # Gold: C1 missing latency, C2 missing accuracy.
    # Pred: C1 missing memory (FP + FN on latency), C2 missing accuracy (TP).
    # Plus clean graph clean_1 with 0 alerts => P/R/F1 N/A on clean_1 alone, counted in clean_denom.
    gold_rows = [
        {"case_id": "p1", "rule": "R3", "node_id": "C1", "detail": "latency", "gold_status": "confirmed"},
        {"case_id": "p1", "rule": "R3", "node_id": "C2", "detail": "accuracy", "gold_status": "confirmed"},
        {"case_id": "p1", "rule": "R3", "node_id": "C3", "detail": "flops", "gold_status": "unknown"},
    ]
    preds = [
        Finding("p1", "R3", "C1", "memory", "confirmed", "Critical"),
        Finding("p1", "R3", "C2", "accuracy", "confirmed", "Critical"),
        # Duplicate prediction should only match once and be counted in duplicate_count
        Finding("p1", "R3", "C2", "accuracy", "confirmed", "Critical"),
        # Overclaim on gold unknown item
        Finding("p1", "R3", "C3", "flops", "confirmed", "Critical"),
    ]
    metrics = evaluate_predictions_against_gold(preds, gold_rows, clean_case_ids={"clean_1"})
    assert metrics["micro"]["tp"] == 1
    assert metrics["micro"]["fp"] == 1
    assert metrics["micro"]["fn"] == 1
    assert metrics["micro"]["precision"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["micro"]["recall"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["micro"]["f1"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["duplicate_count"] == 1
    assert metrics["gold_unknown_total"] == 1
    assert metrics["gold_unknown_overclaim"] == 1
    assert metrics["clean_total"] == 1
    assert metrics["clean_fp_cases"] == 0
    assert metrics["clean_fp_rate"] == pytest.approx(0.0, abs=1e-6)

    # Clean graph only -> micro P/R/F1 all None (N/A)
    clean_only = evaluate_predictions_against_gold([], [], clean_case_ids={"clean_1"})
    assert clean_only["micro"]["precision"] is None
    assert clean_only["micro"]["recall"] is None
    assert clean_only["micro"]["f1"] is None
    assert clean_only["clean_total"] == 1


def test_2a_six_regression_cases_and_seven_cross_scope_regressions_all_pass(tmp_path: Path) -> None:
    out_md = tmp_path / "cases_report.md"
    result = run_cases_benchmark(CASES_DIR, out_md=out_md)
    assert result["exp2a"]["all_passed"] is True, f"2A failures: {result['exp2a']['failures']}"
    assert result["exp2a"]["regression_count"] >= 15
    assert result["exp2a"]["cross_scope_count"] == 8
    assert out_md.exists()
    # Sibling detail export exists
    assert (tmp_path / "cases_report_details.json").exists()


def test_2b_three_mother_graphs_mutations_and_negative_controls_all_pass() -> None:
    result = run_cases_benchmark(CASES_DIR)
    exp2b = result["exp2b"]
    assert exp2b["mother_count"] >= 3
    assert exp2b["negative_controls_passed"] is True, f"Neg control issues: {exp2b['neg_failures']}"
    assert exp2b["full_graph"]["micro"]["f1"] == pytest.approx(1.0, abs=1e-6)
    # Multi-hop mother graph exposes difference between direct_only and full_graph
    assert len(exp2b["comparison"]["fixed_by_full"]) >= 1
    # Diamond path note recorded explicitly
    assert exp2b["diamond_analysis"] is not None


def test_2c_runs_frozen_three_paper_holdout_and_handles_empty_honestly(tmp_path: Path) -> None:
    # 1. Default repo holdout now has 3 frozen real public CS papers (LoRA, MobileNets, GAT)
    result = run_cases_benchmark(CASES_DIR)
    assert result["exp2c"]["executed"] is True
    assert result["exp2c"]["paper_count"] == 3
    assert result["exp2c"]["is_exploratory"] is False
    assert result["exp2c"]["excerpt_pairing"]["paired_count"] == 3
    assert result["exp2c"]["excerpt_pairing"]["excerpt_overclaims"] == 0
    assert len(result["exp2c"]["comparison"]["fixed_by_full"]) >= 1

    # 2. Empty holdout directory must still honestly report "2C 未执行"
    empty_root = tmp_path / "empty_cases"
    (empty_root / "regression").mkdir(parents=True)
    (empty_root / "injection").mkdir(parents=True)
    (empty_root / "holdout").mkdir(parents=True)
    res_empty = run_cases_benchmark(empty_root)
    assert res_empty["exp2c"]["executed"] is False
    assert "2C 未执行" in res_empty["markdown"]

    # 3. Single-paper holdout in tmp_path is labeled exploratory (< 3 papers)
    hdir = tmp_path / "single_cases" / "holdout"
    hdir.mkdir(parents=True)
    paper_rev = hdir / "paper1_reviewed.yaml"
    paper_rev.write_text(
        yaml.safe_dump(
            {
                "title": "Sample Holdout Paper",
                "case_id": "h1_rev",
                "scope": "reviewed",
                "source_id": "arxiv:0000.00000",
                "reviewed_range": "Section 4 Table 1",
                "nodes": [
                    {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "t1", "baseline_required": "none", "source_ref": "S1"},
                    {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "t1", "source_ref": "T1"},
                    {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"], "source_ref": "T1"},
                ],
                "edges": [
                    {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                    {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (hdir / "manifest.yaml").write_text(
        yaml.safe_dump(
            {
                "status": "frozen",
                "papers": [
                    {
                        "paper_id": "h1",
                        "reviewed_file": "paper1_reviewed.yaml",
                        "is_clean": True,
                        "group": "direct",
                        "gold_rows": [
                            {"case_id": "h1_rev", "rule": "R2", "node_id": "C1", "detail": "", "gold_status": "no_gap", "source_ref": "T1", "rationale": "Table 1 present"}
                        ],
                    }
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (tmp_path / "single_cases" / "regression").mkdir()
    (tmp_path / "single_cases" / "injection").mkdir()
    res_pop = run_cases_benchmark(tmp_path / "single_cases")
    assert res_pop["exp2c"]["executed"] is True
    assert res_pop["exp2c"]["paper_count"] == 1
    assert "探索性试跑" in res_pop["markdown"]
