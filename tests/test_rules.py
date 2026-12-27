from __future__ import annotations

import copy
import pytest

from reviewgraph.graph import GraphValidationError
from reviewgraph.io import load_graph_from_dict
from reviewgraph.rules.checker import check_graph


def _fast_sparse_dict() -> dict:
    return {
        "title": "FastSparseAttn: Dynamic Token Routing for Long-Context LLMs",
        "scope": "reviewed",
        "source_id": "synthetic-fast-sparse",
        "reviewed_range": "模拟案例的全部方法、实验与对照记录",
        "nodes": [
            {"id": "A1", "type": "Assumption", "text": "局部块稀疏性", "verified": False},
            {"id": "M1", "type": "Method", "text": "动态路由门控", "is_core_module": True},
            {
                "id": "C1",
                "type": "Claim",
                "text": "端到端推理延迟降低 40% 且精度无损",
                "claim_types": ["efficiency", "accuracy"],
                "required_metrics": ["latency", "accuracy"],
                "context_id": "longbench_test_v1",
                "baseline_required": "standard",
                "importance": 1.0,
            },
            {
                "id": "E1",
                "type": "Experiment",
                "text": "LongBench 基准精度对比实验",
                "status": "completed",
                "context_id": "longbench_test_v1",
                "cost": 2.0,
            },
            {"id": "MT1", "type": "Metric", "text": "EM / F1", "metric_types": ["accuracy"]},
            {"id": "B1", "type": "Baseline", "text": "FlashAttention-2", "strength": "sota"},
        ],
        "edges": [
            {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
            {"source": "M1", "target": "A1", "type": "DEPENDS_ON"},
            {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
            {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            {"source": "E1", "target": "B1", "type": "COMPARES_WITH"},
        ],
    }


def _confirmed_keys(res) -> set[tuple[str, str, str]]:
    return {f.key() for f in res.findings if f.status == "confirmed"}


def test_fast_sparse_example_matches_spec_exact_expectations() -> None:
    # Spec §4.2: R3(C1, latency), R5(M1, longbench_test_v1), R7(C1), R8(A1)
    g = load_graph_from_dict(_fast_sparse_dict())
    res = check_graph(g)
    assert _confirmed_keys(res) == {
        ("R3", "C1", "latency"),
        ("R5", "M1", "longbench_test_v1"),
        ("R7", "C1", ""),
        ("R8", "A1", ""),
    }
    # Single core module in context => R5 downgraded to Minor
    r5 = next(f for f in res.findings if f.rule == "R5")
    assert r5.severity == "Minor"
    # R6(C1, latency) suppressed because R3(C1, latency) failed; R6(C1, accuracy) passed
    assert ("R6", "C1", "latency") in {f.key() for f in res.suppressed}
    assert res.final_score is not None

    # Adding memory does NOT satisfy latency
    d_mem = _fast_sparse_dict()
    d_mem["nodes"][4]["metric_types"] = ["accuracy", "memory"]
    res_mem = check_graph(load_graph_from_dict(d_mem))
    assert ("R3", "C1", "latency") in _confirmed_keys(res_mem)

    # Adding latency clears R3 while keeping R5, R7, R8
    d_lat = _fast_sparse_dict()
    d_lat["nodes"][4]["metric_types"] = ["accuracy", "latency"]
    res_lat = check_graph(load_graph_from_dict(d_lat))
    assert _confirmed_keys(res_lat) == {
        ("R5", "M1", "longbench_test_v1"),
        ("R7", "C1", ""),
        ("R8", "A1", ""),
    }


def test_r6_baseline_not_borrowed_across_experiments_or_contexts() -> None:
    d = _fast_sparse_dict()
    d["nodes"].extend(
        [
            {
                "id": "E2",
                "type": "Experiment",
                "text": "Latency microbenchmark without baseline",
                "status": "completed",
                "context_id": "longbench_test_v1",
            },
            {"id": "MT2", "type": "Metric", "text": "Latency ms", "metric_types": ["latency"]},
        ]
    )
    d["edges"].extend(
        [
            {"source": "E2", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
            {"source": "E2", "target": "MT2", "type": "MEASURED_BY"},
        ]
    )
    res = check_graph(load_graph_from_dict(d))
    keys = _confirmed_keys(res)
    assert ("R3", "C1", "latency") not in keys
    assert ("R6", "C1", "latency") in keys
    assert ("R6", "C1", "accuracy") not in keys


def test_r1_suppresses_r2_r3_r6_r7_only_for_cycle_claims() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": True},
                {
                    "id": "C1",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                    "baseline_required": "standard",
                },
                {
                    "id": "C2",
                    "type": "Claim",
                    "required_metrics": ["accuracy"],
                    "context_id": "ctx1",
                    "baseline_required": "standard",
                },
                {"id": "E2", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "B_weak", "type": "Baseline", "strength": "weak"},
            ],
            "edges": [
                {"source": "C1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "A1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E2", "target": "C2", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E2", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E2", "target": "B_weak", "type": "COMPARES_WITH"},
            ],
        }
    )
    res = check_graph(g)
    keys = _confirmed_keys(res)
    assert keys == {("R1", '["A1","C1"]', ""), ("R6", "C2", "accuracy")}
    assert res.excluded_cycle_claims == ["C1"]
    sup_keys = {f.key() for f in res.suppressed}
    assert ("R2", "C1", "") in sup_keys


def test_r4_deduplicates_reverse_contradicts_and_requires_active_endpoints() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "C2", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "P_dead", "type": "Problem", "text": "Unconnected note"},
            ],
            "edges": [
                {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "C1", "target": "C2", "type": "CONTRADICTS"},
                {"source": "C2", "target": "C1", "type": "CONTRADICTS"},
                {"source": "C1", "target": "P_dead", "type": "CONTRADICTS"},
            ],
        }
    )
    res = check_graph(g)
    r4_items = [f for f in res.findings if f.rule == "R4"]
    assert len(r4_items) == 1
    assert r4_items[0].node_id == '["C1","C2"]'
    assert ("R2", "C2", "") in _confirmed_keys(res)
    # R2 on C2 suppresses R3/R6/R7 on C2
    assert ("R3", "C2", "accuracy") not in _confirmed_keys(res)


def test_r3_is_proof_provides_formal_proof_without_metric_node() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {
                    "id": "C1",
                    "type": "Claim",
                    "claim_types": ["theory"],
                    "required_metrics": ["formal_proof"],
                    "context_id": "thm1",
                    "baseline_required": "none",
                },
                {
                    "id": "E1",
                    "type": "Experiment",
                    "status": "completed",
                    "context_id": "thm1",
                    "is_proof": True,
                },
            ],
            "edges": [{"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 1.0}],
        }
    )
    res = check_graph(g)
    assert _confirmed_keys(res) == set()
    assert res.final_score == pytest.approx(85.0, abs=1e-6)


def test_scope_downgrades_excerpt_and_idea_and_sets_score_na() -> None:
    # Review Focus #3: excerpt -> needs_review, 0 confirmed, score=N/A
    d_exc = _fast_sparse_dict()
    d_exc["scope"] = "excerpt"
    res_exc = check_graph(load_graph_from_dict(d_exc))
    assert res_exc.final_score is None
    assert len(res_exc.score_na_reasons) >= 1
    r3_exc = next(f for f in res_exc.findings if f.rule == "R3" and f.detail == "latency")
    assert r3_exc.status == "needs_review"

    # idea with planned experiment -> planned_gap for missing latency, score=N/A
    d_idea = _fast_sparse_dict()
    d_idea["scope"] = "idea"
    d_idea["nodes"][3]["status"] = "planned"
    res_idea = check_graph(load_graph_from_dict(d_idea))
    assert res_idea.final_score is None
    r3_idea = next(f for f in res_idea.findings if f.rule == "R3" and f.detail == "latency")
    assert r3_idea.status == "planned_gap"


def test_direct_only_vs_full_graph_mode_differs_on_multihop_support_and_depends() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "M1", "type": "Method", "is_core_module": True},
                {"id": "M2", "type": "Method", "is_core_module": True},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "C_sub", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "C_main", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "C_sub", "type": "SUPPORTS", "weight": 1.0},
                {"source": "C_sub", "target": "C_main", "type": "SUPPORTS", "weight": 1.0},
                {"source": "C_main", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "M1", "target": "M2", "type": "DEPENDS_ON"},
            ],
        }
    )
    full_res = check_graph(g, mode="full_graph")
    direct_res = check_graph(g, mode="direct_only")

    # full_graph reaches E1 for C_main and M2 via M1
    assert ("R2", "C_main", "") not in _confirmed_keys(full_res)
    assert ("R5", "M2", "ctx1") in _confirmed_keys(full_res)

    # direct_only misses multi-hop E1 -> C_sub -> C_main and indirect M2
    assert ("R2", "C_main", "") in _confirmed_keys(direct_res)
    assert ("R5", "M2", "ctx1") not in _confirmed_keys(direct_res)


def test_cycle_downstream_claim_skips_cycle_nodes_without_infinite_loop() -> None:
    # Review Focus #2: E1 -> N1 <-> N2 -> C_out; C_out must skip cycle nodes and report R2
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
            "nodes": [
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
                {"id": "N1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "N2", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "C_out", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
            ],
            "edges": [
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                {"source": "E1", "target": "N1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "N1", "target": "N2", "type": "SUPPORTS", "weight": 1.0},
                {"source": "N2", "target": "N1", "type": "SUPPORTS", "weight": 1.0},
                {"source": "N2", "target": "C_out", "type": "SUPPORTS", "weight": 1.0},
            ],
        }
    )
    res = check_graph(g)
    assert ("R1", '["N1","N2"]', "") in _confirmed_keys(res)
    assert ("R2", "C_out", "") in _confirmed_keys(res)


def test_no_claims_raises_validation_error() -> None:
    g = load_graph_from_dict({"scope": "reviewed", "reviewed_range": "test fixture", "nodes": [{"id": "M1", "type": "Method"}], "edges": []})
    with pytest.raises(GraphValidationError, match="Claim"):
        check_graph(g)


@pytest.mark.parametrize("bad_tau", [float("nan"), float("inf"), -0.1, 1.1])
def test_check_graph_rejects_invalid_tau(bad_tau: float) -> None:
    g = load_graph_from_dict(_fast_sparse_dict())
    with pytest.raises(ValueError, match="tau"):
        check_graph(g, tau=bad_tau)


@pytest.mark.parametrize("bad_gamma", [float("nan"), float("inf"), 0.0, -0.5, 1.2])
def test_check_graph_rejects_invalid_gamma(bad_gamma: float) -> None:
    g = load_graph_from_dict(_fast_sparse_dict())
    with pytest.raises(ValueError, match="gamma"):
        check_graph(g, gamma=bad_gamma)
