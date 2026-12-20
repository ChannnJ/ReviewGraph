from __future__ import annotations

from reviewgraph.algorithms.structure import StructureAnalysis, analyze_structure
from reviewgraph.io import load_graph_from_dict


def test_acyclic_chain_topo_order_flows_premise_to_claim() -> None:
    g = load_graph_from_dict(
        {
            "scope": "idea",
            "nodes": [
                {"id": "A1", "type": "Assumption"},
                {"id": "M1", "type": "Method"},
                {"id": "E1", "type": "Experiment"},
                {"id": "C1", "type": "Claim"},
            ],
            "edges": [
                {"source": "M1", "target": "A1", "type": "DEPENDS_ON"},
                {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                {"source": "E1", "target": "C1", "type": "SUPPORTS"},
            ],
        }
    )
    res = analyze_structure(g)
    assert isinstance(res, StructureAnalysis)
    assert res.cycles == []
    assert res.cycle_nodes == set()

    pos = {scc_id: idx for idx, scc_id in enumerate(res.topo_scc_order)}
    assert pos[res.node_to_scc["A1"]] < pos[res.node_to_scc["M1"]]
    assert pos[res.node_to_scc["M1"]] < pos[res.node_to_scc["C1"]]
    assert pos[res.node_to_scc["E1"]] < pos[res.node_to_scc["C1"]]


def test_self_loop_detected_as_single_cycle() -> None:
    g = load_graph_from_dict(
        {
            "scope": "idea",
            "nodes": [{"id": "C1", "type": "Claim"}],
            "edges": [{"source": "C1", "target": "C1", "type": "SUPPORTS"}],
        }
    )
    res = analyze_structure(g)
    assert len(res.cycles) == 1
    assert res.cycles[0].members == ["C1"]
    assert res.cycles[0].sample_path == ["C1", "C1"]
    assert res.cycle_nodes == {"C1"}


def test_multi_node_scc_with_internal_self_loop_counted_once() -> None:
    # Review Focus #2: A <-> B plus A -> A produces exactly 1 cycle with sorted members ["A", "B"]
    g = load_graph_from_dict(
        {
            "scope": "idea",
            "nodes": [
                {"id": "A", "type": "Assumption"},
                {"id": "B", "type": "Claim"},
            ],
            "edges": [
                {"source": "B", "target": "A", "type": "DEPENDS_ON"},  # deriv A -> B
                {"source": "B", "target": "A", "type": "SUPPORTS"},    # deriv B -> A
                {"source": "A", "target": "A", "type": "SUPPORTS"},    # self-loop inside SCC
            ],
        }
    )
    res = analyze_structure(g)
    assert len(res.cycles) == 1
    assert res.cycles[0].members == ["A", "B"]
    assert res.cycle_nodes == {"A", "B"}
    path = res.cycles[0].sample_path
    assert len(path) >= 2 and path[0] == path[-1]


def test_nested_multiple_sccs_condensation_dag_topological_order() -> None:
    # SCC1: {N1, N2} -> SCC2: {N3, N4} -> N5
    g = load_graph_from_dict(
        {
            "scope": "idea",
            "nodes": [
                {"id": "N1", "type": "Claim"},
                {"id": "N2", "type": "Claim"},
                {"id": "N3", "type": "Claim"},
                {"id": "N4", "type": "Claim"},
                {"id": "N5", "type": "Claim"},
            ],
            "edges": [
                {"source": "N1", "target": "N2", "type": "SUPPORTS"},
                {"source": "N2", "target": "N1", "type": "SUPPORTS"},
                {"source": "N2", "target": "N3", "type": "SUPPORTS"},
                {"source": "N3", "target": "N4", "type": "SUPPORTS"},
                {"source": "N4", "target": "N3", "type": "SUPPORTS"},
                {"source": "N4", "target": "N5", "type": "SUPPORTS"},
            ],
        }
    )
    res = analyze_structure(g)
    assert len(res.cycles) == 2
    cycle_sets = [c.members for c in res.cycles]
    assert ["N1", "N2"] in cycle_sets
    assert ["N3", "N4"] in cycle_sets
    assert res.cycle_nodes == {"N1", "N2", "N3", "N4"}
    assert "N5" not in res.cycle_nodes

    pos = {scc_id: idx for idx, scc_id in enumerate(res.topo_scc_order)}
    assert pos[res.node_to_scc["N1"]] < pos[res.node_to_scc["N3"]]
    assert pos[res.node_to_scc["N3"]] < pos[res.node_to_scc["N5"]]


def test_empty_and_single_node_graphs_handled_cleanly() -> None:
    empty = load_graph_from_dict({"scope": "idea", "nodes": [], "edges": []})
    res_e = analyze_structure(empty)
    assert res_e.sccs == []
    assert res_e.cycles == []
    assert res_e.topo_scc_order == []

    single = load_graph_from_dict(
        {"scope": "idea", "nodes": [{"id": "C1", "type": "Claim"}], "edges": []}
    )
    res_s = analyze_structure(single)
    assert res_s.sccs == [["C1"]]
    assert res_s.cycles == []
    assert res_s.topo_scc_order == [0]
