from __future__ import annotations

import pytest

from reviewgraph.io import load_graph_from_dict
from reviewgraph.planner.candidates import RepairAction, generate_candidates
from reviewgraph.planner.solver import (
    plan_repairs,
    solve_brute_force,
    solve_exact_bnb,
    solve_greedy,
)
from reviewgraph.rules.checker import check_graph


def test_greedy_trap_exact_bnb_finds_strictly_cheaper_cover() -> None:
    # Classic set-cover trap:
    # Universe U = {f1, f2, f3, f4} each weight 15.
    # A_trap covers {f1, f2, f3} with cost 2.9 (ratio 2.9/45 = 0.0644 -> greedy picks first!)
    # A_left covers {f1, f2} with cost 2.0 (ratio 2.0/30 = 0.0667)
    # A_right covers {f3, f4} with cost 2.0 (ratio 2.0/30 = 0.0667)
    # Greedy picks A_trap + A_right = cost 4.9; Exact picks A_left + A_right = cost 4.0!
    u = {
        ("R3", "C1", "latency"): 15,
        ("R3", "C1", "memory"): 15,
        ("R3", "C2", "latency"): 15,
        ("R3", "C2", "memory"): 15,
    }
    actions = [
        RepairAction("A_trap", "Joint trap", 2.9, frozenset([("R3", "C1", "latency"), ("R3", "C1", "memory"), ("R3", "C2", "latency")]), "auto"),
        RepairAction("A_left", "Left pair", 2.0, frozenset([("R3", "C1", "latency"), ("R3", "C1", "memory")]), "auto"),
        RepairAction("A_right", "Right pair", 2.0, frozenset([("R3", "C2", "latency"), ("R3", "C2", "memory")]), "auto"),
    ]
    g_res = solve_greedy(u, actions)
    e_res = solve_exact_bnb(u, actions)
    assert g_res.total_cost == pytest.approx(4.9, abs=1e-6)
    assert e_res.total_cost == pytest.approx(4.0, abs=1e-6)
    assert e_res.covered_keys == frozenset(u.keys())
    assert e_res.total_cost < g_res.total_cost


def test_budgeted_max_weight_coverage_greedy_and_exact() -> None:
    u = {
        ("R3", "C1", "latency"): 15,
        ("R5", "M1", "ctx1"): 7,
        ("R5", "M2", "ctx1"): 7,
        ("R8", "A1", ""): 2,
    }
    actions = [
        RepairAction("A1", "Covers R3+R8", 3.0, frozenset([("R3", "C1", "latency"), ("R8", "A1", "")]), "auto"),
        RepairAction("A2", "Covers R5 M1+M2", 2.0, frozenset([("R5", "M1", "ctx1"), ("R5", "M2", "ctx1")]), "auto"),
        RepairAction("A3", "Covers R3 only", 2.0, frozenset([("R3", "C1", "latency")]), "auto"),
    ]
    # Budget 4.0: A2 + A3 gives cost 4.0 and weight 15 + 14 = 29 (beats A1 alone = 17)
    e_res = solve_exact_bnb(u, actions, budget=4.0)
    g_res = solve_greedy(u, actions, budget=4.0)
    assert e_res.mode == "budgeted_max_weight"
    assert e_res.total_cost <= 4.0
    assert e_res.covered_weight == 29
    assert g_res.total_cost <= 4.0
    assert g_res.covered_weight <= e_res.covered_weight


def test_dominance_pruning_and_bnb_explores_fewer_nodes_than_brute_force() -> None:
    u = {("R3", f"C{i}", "latency"): 15 for i in range(6)}
    keys = list(u.keys())
    actions = [
        RepairAction(f"single_{i}", f"Single {i}", 3.0, frozenset([keys[i]]), "auto")
        for i in range(6)
    ] + [
        RepairAction("dom_bad_0", "Dominated", 5.0, frozenset([keys[0]]), "auto"),
        RepairAction("pair_01", "Pair 01", 3.5, frozenset([keys[0], keys[1]]), "auto"),
        RepairAction("pair_23", "Pair 23", 3.5, frozenset([keys[2], keys[3]]), "auto"),
        RepairAction("pair_45", "Pair 45", 3.5, frozenset([keys[4], keys[5]]), "auto"),
        RepairAction("triple_012", "Triple 012", 4.5, frozenset([keys[0], keys[1], keys[2]]), "auto"),
        RepairAction("triple_345", "Triple 345", 4.5, frozenset([keys[3], keys[4], keys[5]]), "auto"),
    ]
    bf = solve_brute_force(u, actions)
    bnb = solve_exact_bnb(u, actions)
    assert bnb.total_cost == pytest.approx(bf.total_cost, abs=1e-6)
    assert bnb.total_cost == pytest.approx(9.0, abs=1e-6)
    assert bnb.nodes_explored < bf.nodes_explored


def test_uncoverable_findings_separated_into_manual_refactor_items() -> None:
    # Review Focus #5: R1 circular reasoning & R4 contradiction have no auto-experiment repair -> manual_refactor_items
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "nodes": [
                {"id": "A1", "type": "Assumption", "verified": True},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "C2", "type": "Claim", "required_metrics": ["latency"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "E2", "type": "Experiment", "status": "completed", "context_id": "ctx1", "cost": 2.0},
                {"id": "MT_acc", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "C1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "A1", "type": "SUPPORTS"},
                {"source": "E2", "target": "C2", "type": "SUPPORTS"},
                {"source": "E2", "target": "MT_acc", "type": "MEASURED_BY"},
            ],
        }
    )
    chk = check_graph(g)
    plans = plan_repairs(g, chk, solver="exact")
    plan = plans["exact"]
    manual_rules = {f.rule for f in plan.manual_refactor_items}
    assert "R1" in manual_rules
    assert ("R3", "C2", "latency") in plan.covered_keys


def test_exact_falls_back_to_greedy_when_candidates_exceed_threshold() -> None:
    # Review Focus #5: k=26 > max_candidates=25 triggers fallback
    u = {("R3", f"C{i}", "latency"): 15 for i in range(13)}
    keys = list(u.keys())
    actions = [
        RepairAction(f"a_{i}", f"Act {i}", 2.0, frozenset([keys[i % 13]]), "auto")
        for i in range(26)
    ]
    res = solve_exact_bnb(u, actions, max_candidates=25)
    assert res.fell_back_to_greedy is True
    assert res.solver_used == "greedy"
    assert res.covered_keys == frozenset(u.keys())


def test_candidate_repairs_yaml_override_and_append_and_experiment_cost_reference() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "nodes": [
                {"id": "M1", "type": "Method", "is_core_module": True},
                {"id": "C1", "type": "Claim", "required_metrics": ["accuracy", "latency"], "context_id": "ctx1", "baseline_required": "none"},
                {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "ctx1", "cost": 4.0},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
            "candidate_repairs": [
                {
                    "id": "custom_joint_suite",
                    "description": "Single profiling + ablation run on ctx1",
                    "cost": 1.2,
                    "fixes": [
                        {"rule": "R3", "node_id": "C1", "detail": "latency"},
                        {"rule": "R5", "node_id": "M1", "detail": "ctx1"},
                    ],
                }
            ],
        }
    )
    chk = check_graph(g)
    target_w, cands, _ = generate_candidates(g, chk)
    # Atomic R3 on C1 with existing E1(cost=4.0) should reference 0.5 * 4.0 = 2.0
    r3_atomic = next(a for a in cands if a.source == "auto_atomic" and ("R3", "C1", "latency") in a.covers)
    assert r3_atomic.cost == pytest.approx(2.0, abs=1e-6)
    # Custom joint action is cheaper (1.2) and picked by exact solver
    plan = plan_repairs(g, chk, solver="exact")["exact"]
    assert [a.id for a in plan.selected_actions] == ["custom_joint_suite"]
    assert plan.total_cost == pytest.approx(1.2, abs=1e-6)
    assert set(target_w.keys()) == {("R3", "C1", "latency"), ("R5", "M1", "ctx1")}


def test_non_reviewed_scope_produces_empty_auto_repair_targets() -> None:
    g = load_graph_from_dict(
        {
            "scope": "idea",
            "nodes": [
                {"id": "C1", "type": "Claim", "required_metrics": ["latency"], "context_id": "ctx1"},
                {"id": "E1", "type": "Experiment", "status": "planned", "context_id": "ctx1"},
                {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"]},
            ],
            "edges": [
                {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            ],
        }
    )
    chk = check_graph(g)
    target_w, cands, manual = generate_candidates(g, chk)
    assert target_w == {}
    assert cands == []
    assert manual == []
