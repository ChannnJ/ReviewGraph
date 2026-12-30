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


@pytest.mark.parametrize("solver", [solve_greedy, solve_exact_bnb, solve_brute_force])
@pytest.mark.parametrize(
    "budget",
    [-1.0, float("nan"), float("inf"), float("-inf")],
    ids=["negative", "nan", "positive-infinity", "negative-infinity"],
)
def test_solvers_reject_invalid_budgets(solver, budget: float) -> None:
    key = ("R3", "C1", "latency")
    action = RepairAction("A1", "Measure latency", 1.0, frozenset({key}), "custom")
    with pytest.raises(ValueError, match="finite non-negative"):
        solver({key: 15}, [action], budget=budget)


def test_zero_budget_is_valid_and_selects_no_positive_cost_action() -> None:
    key = ("R3", "C1", "latency")
    action = RepairAction("A1", "Measure latency", 1.0, frozenset({key}), "custom")
    for solver in (solve_greedy, solve_exact_bnb, solve_brute_force):
        result = solver({key: 15}, [action], budget=0.0)
        assert result.total_cost == 0.0
        assert result.covered_weight == 0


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
            "reviewed_range": "test fixture",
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


@pytest.mark.parametrize("budget", [None, 2.0], ids=["min-cost-cover", "budgeted-coverage"])
def test_exact_falls_back_when_search_node_budget_is_reached(budget: float | None) -> None:
    keys = [("R3", f"C{i}", "latency") for i in range(3)]
    target_weights = {key: 1 for key in keys}
    actions = [
        RepairAction("a12", "Cover C0 and C1", 1.0, frozenset(keys[:2]), "auto"),
        RepairAction("a23", "Cover C1 and C2", 1.0, frozenset(keys[1:]), "auto"),
        RepairAction("a13", "Cover C0 and C2", 1.5, frozenset((keys[0], keys[2])), "auto"),
    ]

    result = solve_exact_bnb(
        target_weights,
        actions,
        budget=budget,
        max_search_nodes=1,
    )

    assert result.fell_back_to_greedy is True
    assert result.solver_used == "greedy"
    assert result.covered_weight > 0
    assert "节点上限" in result.note
    assert "不保证全局最优" in result.note


@pytest.mark.parametrize("limit", [0, -1, 1.5, True])
def test_exact_rejects_invalid_search_node_budget(limit: object) -> None:
    key = ("R3", "C1", "latency")
    action = RepairAction("a1", "Cover C1", 1.0, frozenset({key}), "auto")
    with pytest.raises(ValueError, match="max_search_nodes must be a positive integer"):
        solve_exact_bnb({key: 1}, [action], max_search_nodes=limit)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit_ms", [0, -1.5, float("nan"), float("inf"), True])
def test_exact_rejects_invalid_time_limit_ms(limit_ms: object) -> None:
    key = ("R3", "C1", "latency")
    action = RepairAction("a1", "Cover C1", 1.0, frozenset({key}), "auto")
    with pytest.raises(ValueError, match="time_limit_ms must be a finite positive"):
        solve_exact_bnb({key: 1}, [action], time_limit_ms=limit_ms)  # type: ignore[arg-type]


def test_hard_instance_triggers_both_node_limit_and_wall_clock_time_limit_fallbacks() -> None:
    from reviewgraph.benchmark.performance import make_hard_bnb_instance

    _name, target_w, actions = make_hard_bnb_instance(seed=20261228)

    res_nodes = solve_exact_bnb(target_w, actions, budget=None, max_candidates=25, max_search_nodes=200)
    assert res_nodes.fell_back_to_greedy is True
    assert res_nodes.fallback_reason == "max_search_nodes"
    assert res_nodes.solver_used == "greedy"
    assert "节点上限" in res_nodes.note
    assert "不保证全局最优" in res_nodes.note

    # Tiny positive wall-clock limit on the hard k=24 instance must trigger time_limit fallback
    res_time = solve_exact_bnb(
        target_w,
        actions,
        budget=None,
        max_candidates=25,
        max_search_nodes=10_000_000,
        time_limit_ms=0.05,
    )
    assert res_time.fell_back_to_greedy is True
    assert res_time.fallback_reason == "time_limit"
    assert res_time.solver_used == "greedy"
    assert "墙钟时限" in res_time.note
    assert "不保证全局最优" in res_time.note

    # Budgeted mode also respects wall-clock time limit
    res_time_bg = solve_exact_bnb(
        target_w,
        actions,
        budget=12.0,
        max_candidates=25,
        max_search_nodes=10_000_000,
        time_limit_ms=0.05,
    )
    assert res_time_bg.fell_back_to_greedy is True
    assert res_time_bg.fallback_reason == "time_limit"
    assert res_time_bg.solver_used == "greedy"
    assert res_time_bg.total_cost <= 12.0 + 1e-6


def test_candidate_repairs_yaml_override_and_append_and_experiment_cost_reference() -> None:
    g = load_graph_from_dict(
        {
            "scope": "reviewed",
            "reviewed_range": "test fixture",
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


def test_brute_force_rejects_nonpositive_action_cost() -> None:
    u = {("R3", "C1", "latency"): 15}
    bad_actions = [RepairAction("bad", "Zero cost", 0.0, frozenset(u.keys()), "auto")]
    with pytest.raises(ValueError, match="finite positive"):
        solve_brute_force(u, bad_actions)


def test_exact_bnb_handles_duplicate_action_ids_in_budgeted_mode_and_uncoverable_note() -> None:
    u = {("R3", "C1", "latency"): 15, ("R3", "C2", "memory"): 7}
    dup_actions = [
        RepairAction("same_id", "A", 2.0, frozenset([("R3", "C1", "latency")]), "auto"),
        RepairAction("same_id", "B", 1.5, frozenset([("R3", "C2", "memory")]), "auto"),
    ]
    res = solve_exact_bnb(u, dup_actions, budget=2.0)
    assert res.covered_weight == 15
    assert res.total_cost == pytest.approx(2.0, abs=1e-6)

    # Uncoverable target in min-cost mode emits explicit note
    partial = [RepairAction("only_one", "Only C1", 1.0, frozenset([("R3", "C1", "latency")]), "auto")]
    res_uncov = solve_exact_bnb(u, partial, budget=None)
    assert res_uncov.covered_keys == frozenset()
    assert "无法完全覆盖" in res_uncov.note


def test_randomized_small_instances_exact_bnb_matches_independent_brute_force() -> None:
    """50 randomized small instances x 2 modes (Min-Cost & Budgeted, 100 mode comparisons, seed=20261227) vs brute force."""
    import random

    rng = random.Random(20261227)
    weights_pool = (15, 7, 2)

    for trial in range(50):
        u_size = rng.randint(3, 6)
        k_size = rng.randint(4, 9)
        keys = [("R3", f"C{i}", f"m{i}") for i in range(u_size)]
        target_w = {k: rng.choice(weights_pool) for k in keys}
        actions: list[RepairAction] = []
        # Ensure feasibility for min-cost by covering every element at least once
        for i, k in enumerate(keys):
            extra = rng.sample(keys, rng.randint(0, min(2, u_size)))
            cov = frozenset([k] + extra)
            actions.append(RepairAction(f"a{i}", f"Act {i}", round(rng.uniform(0.5, 5.0), 2), cov, "auto"))
        while len(actions) < k_size:
            cov = frozenset(rng.sample(keys, rng.randint(1, u_size)))
            actions.append(
                RepairAction(f"a{len(actions)}", f"Act {len(actions)}", round(rng.uniform(0.5, 5.0), 2), cov, "auto")
            )

        # Min-Cost Full Cover check
        bf_mc = solve_brute_force(target_w, actions, budget=None)
        bnb_mc = solve_exact_bnb(target_w, actions, budget=None)
        greedy_mc = solve_greedy(target_w, actions, budget=None)
        assert bnb_mc.covered_keys == frozenset(keys)
        assert bnb_mc.total_cost == pytest.approx(bf_mc.total_cost, abs=1e-6)
        assert greedy_mc.total_cost >= bnb_mc.total_cost - 1e-6

        # Budgeted Max-Weight Coverage check (including 0-budget edge on trial 0)
        budget = 0.0 if trial == 0 else round(bf_mc.total_cost * rng.uniform(0.25, 0.85), 2)
        bf_bg = solve_brute_force(target_w, actions, budget=budget)
        bnb_bg = solve_exact_bnb(target_w, actions, budget=budget)
        greedy_bg = solve_greedy(target_w, actions, budget=budget)
        assert bnb_bg.total_cost <= budget + 1e-6
        assert bnb_bg.covered_weight == bf_bg.covered_weight
        assert bnb_bg.total_cost == pytest.approx(bf_bg.total_cost, abs=1e-6)
        assert greedy_bg.total_cost <= budget + 1e-6
        assert greedy_bg.covered_weight <= bnb_bg.covered_weight
