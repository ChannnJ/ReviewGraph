from __future__ import annotations

import math
from pathlib import Path
import yaml
import pytest

from reviewgraph.algorithms.propagation import propagate_support
from reviewgraph.algorithms.structure import analyze_structure
from reviewgraph.benchmark.cases_eval import run_cases_benchmark
from reviewgraph.graph import GraphValidationError
from reviewgraph.io import load_graph_from_dict
from reviewgraph.planner.candidates import RepairAction, generate_candidates
from reviewgraph.planner.solver import solve_exact_bnb, solve_greedy
from reviewgraph.rules.checker import check_graph


def test_fix_i1_planned_exp_with_null_context_not_ambiguous_in_reviewed() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {
                    "id": "C1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                    "baseline_required": "none",
                },
                {
                    "id": "E_plan",
                    "type": "Experiment",
                    "status": "planned",
                    "context_id": None,
                },
            ],
            "edges": [{"source": "E_plan", "target": "C1", "type": "SUPPORTS"}],
        }
    )
    res = check_graph(g)
    r2 = next(f for f in res.findings if f.rule == "R2" and f.node_id == "C1")
    assert r2.status == "confirmed"
    assert res.final_score is not None


def test_fix_i2_unknown_exp_supporting_method_does_not_taint_depends_on_claim() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "M1", "type": "Method", "is_core_module": False},
                {
                    "id": "C1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                    "baseline_required": "none",
                },
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "E_unk", "type": "Experiment", "status": "unknown", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "E_unk", "target": "M1", "type": "SUPPORTS"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    prop = propagate_support(g, analyze_structure(g))
    assert prop.claim_states["C1"].status == "computed"
    assert prop.claim_states["C1"].score == pytest.approx(0.85 * 0.9, abs=1e-6)
    res = check_graph(g)
    assert res.final_score is not None


def test_fix_i3_direct_only_propagation_does_not_leak_multihop_via_method() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "M1", "type": "Method"},
                {
                    "id": "C1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                    "baseline_required": "none",
                },
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "M1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "M1", "target": "C1", "type": "SUPPORTS", "weight": 1.0},
            ],
        }
    )
    prop = propagate_support(g, analyze_structure(g), mode="direct_only")
    # Method base_ev is 0.2 -> 0.85 * 0.2 == 0.17 (not leaked 0.85 * 0.85 == 0.7225)
    assert prop.claim_states["C1"].score == pytest.approx(0.85 * 0.2, abs=1e-6)


def test_fix_i4_multihop_exp_cost_and_tiny_positive_cost_no_zero_division() -> None:
    # Multi-hop experiment cost reference
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1", "cost": 10.0},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "C_sub", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "C_main", "type": "Claim", "required_metrics": ["accuracy", "latency"], "context_id": "ctx1", "baseline_required": "none"},
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "C_sub", "type": "SUPPORTS"},
                {"source": "C_sub", "target": "C_main", "type": "SUPPORTS"},
            ],
            "candidate_repairs": [
                {
                    "id": "tiny_fix",
                    "description": "Tiny cost fix",
                    "cost": 0.00001,
                    "fixes": [{"rule": "R3", "node_id": "C_main", "detail": "latency"}],
                }
            ],
        }
    )
    chk = check_graph(g)
    target_w, cands, _ = generate_candidates(g, chk)
    r3_auto = next(a for a in cands if a.id == "auto_r3_C_main_latency")
    assert r3_auto.cost == pytest.approx(5.0, abs=1e-6)
    tiny = next(a for a in cands if a.id == "tiny_fix")
    assert tiny.cost > 0.0
    # Must not raise ZeroDivisionError in budgeted mode
    g_plan = solve_greedy(target_w, cands, budget=1.0)
    e_plan = solve_exact_bnb(target_w, cands, budget=1.0)
    assert g_plan.total_cost > 0.0 and e_plan.total_cost > 0.0


def test_fix_i5_2c_paired_excerpt_analysis_and_2a_exact_suppressed(tmp_path: Path) -> None:
    # Build minimal 2C holdout with paired excerpt_file + reviewed_file
    hdir = tmp_path / "holdout"
    hdir.mkdir(parents=True)
    (tmp_path / "regression").mkdir()
    (tmp_path / "injection").mkdir()

    (hdir / "p1_excerpt.yaml").write_text(
        yaml.safe_dump(
            {
                "case_id": "p1_exc",
                "scope": "excerpt",
                "nodes": [
                    {"id": "C1", "type": "Claim", "required_metrics": ["accuracy", "latency"], "context_id": "t1", "baseline_required": "none"},
                    {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "t1"},
                    {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                ],
                "edges": [
                    {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                    {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (hdir / "p1_reviewed.yaml").write_text(
        yaml.safe_dump(
            {
                "case_id": "p1_rev",
                "scope": "reviewed",
                "reviewed_range": "test fixture",
                "nodes": [
                    {"id": "C1", "type": "Claim", "required_metrics": ["accuracy", "latency"], "context_id": "t1", "baseline_required": "none"},
                    {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "t1"},
                    {"id": "MT1", "type": "Metric", "metric_types": ["accuracy", "latency"]},
                ],
                "edges": [
                    {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                    {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (hdir / "manifest.yaml").write_text(
        yaml.safe_dump(
            {
                "status": "exploratory",
                "papers": [
                    {
                        "paper_id": "p1",
                        "excerpt_file": "p1_excerpt.yaml",
                        "reviewed_file": "p1_reviewed.yaml",
                        "is_clean": True,
                        "gold_rows": [],
                    },
                    {
                        "paper_id": "p_incomplete",
                        "is_clean": True,
                        "gold_rows": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    res = run_cases_benchmark(tmp_path)
    # Incomplete paper without reviewed_file must not be counted in paper_count
    assert res["exp2c"]["paper_count"] == 1
    assert "excerpt_pairing" in res["exp2c"]
    assert res["exp2c"]["excerpt_pairing"]["paired_count"] == 1
    assert res["exp2c"]["excerpt_pairing"]["excerpt_overclaims"] == 0
    assert res["exp2c"]["excerpt_pairing"]["excerpt_needs_review_count"] >= 1


def test_fix_i6_nonfinite_numbers_and_association_edge_endpoint_types_rejected() -> None:
    # Inf importance
    with pytest.raises(GraphValidationError, match="importance"):
        load_graph_from_dict(
            {
                "scope": "idea",
                "nodes": [{"id": "C1", "type": "Claim", "importance": math.inf}],
                "edges": [],
            }
        )

    # Inf cost
    with pytest.raises(GraphValidationError, match="cost"):
        load_graph_from_dict(
            {
                "scope": "idea",
                "nodes": [
                    {"id": "C1", "type": "Claim"},
                    {"id": "E1", "type": "Experiment", "cost": math.inf},
                ],
                "edges": [],
            }
        )

    # COMPARES_WITH pointing to Method instead of Baseline
    with pytest.raises(GraphValidationError, match="COMPARES_WITH"):
        load_graph_from_dict(
            {
                "scope": "idea",
                "nodes": [
                    {"id": "C1", "type": "Claim"},
                    {"id": "E1", "type": "Experiment"},
                    {"id": "M1", "type": "Method"},
                ],
                "edges": [{"source": "E1", "target": "M1", "type": "COMPARES_WITH"}],
            }
        )

    # MEASURED_BY pointing to Claim instead of Metric
    with pytest.raises(GraphValidationError, match="MEASURED_BY"):
        load_graph_from_dict(
            {
                "scope": "idea",
                "nodes": [
                    {"id": "C1", "type": "Claim"},
                    {"id": "E1", "type": "Experiment"},
                ],
                "edges": [{"source": "E1", "target": "C1", "type": "MEASURED_BY"}],
            }
        )

    # ABLATES pointing to Baseline instead of Method
    with pytest.raises(GraphValidationError, match="ABLATES"):
        load_graph_from_dict(
            {
                "scope": "idea",
                "nodes": [
                    {"id": "C1", "type": "Claim"},
                    {"id": "E1", "type": "Experiment"},
                    {"id": "B1", "type": "Baseline"},
                ],
                "edges": [{"source": "E1", "target": "B1", "type": "ABLATES"}],
            }
        )
