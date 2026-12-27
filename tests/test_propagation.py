from __future__ import annotations

import pytest

from reviewgraph.algorithms.propagation import (
    PropagationResult,
    propagate_raw_dag,
    propagate_support,
)
from reviewgraph.algorithms.structure import analyze_structure
from reviewgraph.io import load_graph_from_dict


def test_single_hop_healthy_paper_exact_score() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": True},
                {"id": "M1", "type": "Method", "is_core_module": True},
                {
                    "id": "C1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                },
                {
                    "id": "E1",
                    "type": "Experiment",
                    "status": "completed",
                    "context_id": "ctx1",
                },
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "M1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.95},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    assert isinstance(res, PropagationResult)
    st = res.claim_states["C1"]
    assert st.status == "computed"
    assert st.score == pytest.approx(0.85 * 0.95, abs=1e-6)
    assert st.dep == pytest.approx(1.0, abs=1e-6)


def test_three_hop_decay_chain_exact_score() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {
                    "id": "E1",
                    "type": "Experiment",
                    "status": "completed",
                    "context_id": "ctx1",
                },
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {
                    "id": "C_sub1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                },
                {
                    "id": "C_sub2",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                },
                {
                    "id": "C_main",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                },
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "C_sub1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "C_sub1", "target": "C_sub2", "type": "SUPPORTS", "weight": 1.0},
                {"source": "C_sub2", "target": "C_main", "type": "SUPPORTS", "weight": 1.0},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    assert res.claim_states["C_main"].score == pytest.approx(0.85**3, abs=1e-6)


def test_two_independent_experiments_noisy_or_exact_score() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "E2", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E2", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                {"source": "E2", "target": "C1", "type": "SUPPORTS", "weight": 0.8},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    expected = 1.0 - (1.0 - 0.85 * 0.9) * (1.0 - 0.85 * 0.8)
    assert res.claim_states["C1"].score == pytest.approx(expected, abs=1e-6)


def test_unverified_assumption_bottleneck_truncation_exact_score() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": False},
                {"id": "M1", "type": "Method", "is_core_module": True},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "M1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    assert res.claim_states["C1"].score == pytest.approx(0.85 * 0.9 * 0.5, abs=1e-6)
    assert res.claim_states["C1"].dep == pytest.approx(0.5, abs=1e-6)


def test_cycle_nodes_forced_to_zero() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": True},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "C1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "A1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    assert res.claim_states["C1"].status == "in_cycle"
    assert res.claim_states["C1"].score == 0.0


def test_unknown_assumption_or_unknown_experiment_marks_claim_needs_review() -> None:
    # Case A: unknown assumption verified=None
    g1 = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": None},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "C1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    r1 = propagate_support(g1, analyze_structure(g1))
    assert r1.claim_states["C1"].status == "needs_review"
    assert r1.claim_states["C1"].score is None

    # Case B: unknown experiment status on compatible context
    g2 = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
                {"id": "E1", "type": "Experiment", "status": "unknown", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    r2 = propagate_support(g2, analyze_structure(g2))
    assert r2.claim_states["C1"].status == "needs_review"
    assert r2.claim_states["C1"].score is None


def test_cross_context_experiment_excluded_from_claim_score() -> None:
    # Review Focus #1: C1(ctx_a) reaches E1(ctx_a, completed) and E2(ctx_b, unknown) via C_sub.
    # E2 is known-incompatible so it MUST NOT add score or taint C1 with needs_review.
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx_a"},
                {"id": "E2", "type": "Experiment", "status": "unknown", "context_id": "ctx_b"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "C_sub", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx_a"},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx_a"},
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E2", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "C_sub", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E2", "target": "C_sub", "type": "SUPPORTS", "weight": 1.0},
                {"source": "C_sub", "target": "C1", "type": "SUPPORTS", "weight": 1.0},
            ],
        }
    )
    res = propagate_support(g, analyze_structure(g), gamma=0.85)
    st = res.claim_states["C1"]
    assert st.status == "computed"
    assert st.score == pytest.approx(0.85 * 0.85, abs=1e-6)


def test_excerpt_and_idea_scopes_skip_numeric_scoring_and_raw_dag_runs() -> None:
    for sc in ("excerpt", "idea"):
        g = load_graph_from_dict(
            {
                "scope": sc,
                "nodes": [
                    {"id": "E1", "type": "Experiment", "status": "planned", "context_id": "ctx1"},
                    {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1"},
                ],
                "edges": [{"source": "E1", "target": "C1", "type": "SUPPORTS"}],
            }
        )
        st_an = analyze_structure(g)
        res = propagate_support(g, st_an)
        assert res.claim_states["C1"].status == "not_applicable"
        assert res.claim_states["C1"].score is None

        raw_scores, raw_trusts = propagate_raw_dag(g, st_an)
        assert "C1" in raw_scores and "C1" in raw_trusts
