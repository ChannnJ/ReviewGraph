from __future__ import annotations

import json
from pathlib import Path

import pytest

from reviewgraph.graph import ArgumentGraph, GraphValidationError
from reviewgraph.io import dump_graph_to_dict, load_graph, load_graph_from_dict


def _fast_sparse_dict() -> dict:
    return {
        "title": "FastSparseAttn: Dynamic Token Routing for Long-Context LLMs",
        "scope": "reviewed",
        "source_id": "synthetic-fast-sparse",
        "reviewed_range": "模拟案例的全部方法、实验与对照记录",
        "nodes": [
            {
                "id": "A1",
                "type": "Assumption",
                "text": "长文本注意力矩阵具有局部块稀疏性",
                "verified": False,
            },
            {
                "id": "M1",
                "type": "Method",
                "text": "轻量动态路由门控模块",
                "is_core_module": True,
            },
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
            {
                "id": "MT1",
                "type": "Metric",
                "text": "Exact Match / F1",
                "metric_types": ["accuracy"],
            },
            {
                "id": "B1",
                "type": "Baseline",
                "text": "FlashAttention-2",
                "strength": "sota",
            },
        ],
        "edges": [
            {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
            {"source": "M1", "target": "A1", "type": "DEPENDS_ON"},
            {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
            {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
            {"source": "E1", "target": "B1", "type": "COMPARES_WITH"},
        ],
    }


def test_load_fast_sparse_example_builds_derivation_directions() -> None:
    graph = load_graph_from_dict(_fast_sparse_dict())
    assert isinstance(graph, ArgumentGraph)
    assert graph.meta.scope == "reviewed"
    assert graph.meta.source_id == "synthetic-fast-sparse"

    # SUPPORTS(E1 -> C1) => derivation E1 -> C1
    e1_deriv_targets = [dst for dst, _ in graph.derivation_out("E1")]
    assert e1_deriv_targets == ["C1"]

    # DEPENDS_ON(C1 -> M1) => derivation M1 -> C1; DEPENDS_ON(M1 -> A1) => derivation A1 -> M1
    assert [dst for dst, _ in graph.derivation_out("A1")] == ["M1"]
    assert [dst for dst, _ in graph.derivation_out("M1")] == ["C1"]
    assert {src for src, _ in graph.derivation_in("C1")} == {"E1", "M1"}

    # Non-derivation association edges stay out of derivation subgraph
    assert graph.derivation_out("MT1") == []
    assert graph.derivation_in("MT1") == []
    assert len(graph.out_edges("E1", "MEASURED_BY")) == 1
    assert len(graph.out_edges("E1", "COMPARES_WITH")) == 1


def test_default_scope_is_excerpt_and_unknown_values_not_coerced() -> None:
    data = {
        "title": "Abstract-only draft",
        "nodes": [
            {"id": "A1", "type": "Assumption", "text": "Unstated assumption"},
            {"id": "C1", "type": "Claim", "text": "Faster inference"},
            {"id": "E1", "type": "Experiment", "text": "Benchmark"},
            {"id": "B1", "type": "Baseline", "text": "Prior work"},
        ],
        "edges": [
            {"source": "E1", "target": "C1", "type": "SUPPORTS"},
            {"source": "E1", "target": "B1", "type": "COMPARES_WITH"},
        ],
    }
    graph = load_graph_from_dict(data)
    assert graph.meta.scope == "excerpt"
    assert graph.get_node("A1").verified is None
    assert graph.get_node("E1").status == "unknown"
    assert graph.get_node("E1").context_id is None
    assert graph.get_node("C1").baseline_required == "unknown"
    assert graph.get_node("C1").required_metrics == ()
    assert graph.get_node("B1").strength == "unknown"


def test_empty_claims_rejected_when_disallowed() -> None:
    with pytest.raises(GraphValidationError, match="Claim"):
        load_graph_from_dict(
            {"nodes": [{"id": "M1", "type": "Method", "text": "Only method"}], "edges": []},
            allow_empty_claims=False,
        )


def test_reviewed_claim_requires_nonempty_unique_valid_metrics() -> None:
    base = _fast_sparse_dict()
    base["nodes"][2]["required_metrics"] = []
    with pytest.raises(GraphValidationError, match="required_metrics"):
        load_graph_from_dict(base)

    dup = _fast_sparse_dict()
    dup["nodes"][2]["required_metrics"] = ["accuracy", "accuracy"]
    with pytest.raises(GraphValidationError, match="duplicate"):
        load_graph_from_dict(dup)

    bad_metric = _fast_sparse_dict()
    bad_metric["nodes"][2]["required_metrics"] = ["throughput_invalid"]
    with pytest.raises(GraphValidationError, match="metric"):
        load_graph_from_dict(bad_metric)


@pytest.mark.parametrize("reviewed_range", [None, "", "   ", 123])
def test_reviewed_scope_requires_nonempty_string_range(reviewed_range: object) -> None:
    data = _fast_sparse_dict()
    if reviewed_range is None:
        data.pop("reviewed_range")
    else:
        data["reviewed_range"] = reviewed_range
    with pytest.raises(GraphValidationError, match="reviewed_range"):
        load_graph_from_dict(data)


def test_unknown_node_field_is_rejected_with_singular_field_hint() -> None:
    data = _fast_sparse_dict()
    data["nodes"][4]["metric_type"] = "latency"
    with pytest.raises(GraphValidationError, match="metric_type.*metric_types"):
        load_graph_from_dict(data)


def test_non_string_unknown_key_is_rejected_as_schema_error() -> None:
    data = _fast_sparse_dict()
    data["nodes"][4][17] = "unexpected"
    with pytest.raises(GraphValidationError, match="unknown field"):
        load_graph_from_dict(data)


def test_invalid_inputs_raise_graph_validation_error(tmp_path: Path) -> None:
    # Broken YAML
    bad_yaml = tmp_path / "broken.yaml"
    bad_yaml.write_text("nodes: [unterminated\n", encoding="utf-8")
    with pytest.raises(GraphValidationError, match="YAML"):
        load_graph(bad_yaml)

    # Dangling edge target
    d = _fast_sparse_dict()
    d["edges"].append({"source": "E1", "target": "NO_SUCH_NODE", "type": "SUPPORTS"})
    with pytest.raises(GraphValidationError, match="NO_SUCH_NODE"):
        load_graph_from_dict(d)

    # Unknown node type
    d = _fast_sparse_dict()
    d["nodes"].append({"id": "X1", "type": "UnknownType", "text": "x"})
    with pytest.raises(GraphValidationError, match="UnknownType"):
        load_graph_from_dict(d)

    # Unknown edge type
    d = _fast_sparse_dict()
    d["edges"].append({"source": "E1", "target": "C1", "type": "PROVES_MAGICALLY"})
    with pytest.raises(GraphValidationError, match="PROVES_MAGICALLY"):
        load_graph_from_dict(d)

    # Weight out of range
    for bad_w in (0.0, -0.5, 1.5):
        d = _fast_sparse_dict()
        d["edges"][2]["weight"] = bad_w
        with pytest.raises(GraphValidationError, match="weight"):
            load_graph_from_dict(d)

    # Negative experiment cost
    d = _fast_sparse_dict()
    d["nodes"][3]["cost"] = -1.0
    with pytest.raises(GraphValidationError, match="cost"):
        load_graph_from_dict(d)

    # Non-positive claim importance
    d = _fast_sparse_dict()
    d["nodes"][2]["importance"] = 0.0
    with pytest.raises(GraphValidationError, match="importance"):
        load_graph_from_dict(d)


def test_load_graph_json_and_roundtrip_dump(tmp_path: Path) -> None:
    src_path = tmp_path / "sample.json"
    raw = _fast_sparse_dict()
    src_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    g = load_graph(src_path)
    dumped = dump_graph_to_dict(g)
    g2 = load_graph_from_dict(dumped)
    assert set(g2.nodes.keys()) == set(g.nodes.keys())
    assert len(g2.edges) == len(g.edges)


def test_unknown_field_hints_cover_description_and_required_metric() -> None:
    with pytest.raises(GraphValidationError, match="use 'text'"):
        load_graph_from_dict(
            {
                "scope": "excerpt",
                "nodes": [{"id": "P1", "type": "Problem", "description": "wrong alias"}],
                "edges": [],
            }
        )

    with pytest.raises(GraphValidationError, match="use 'required_metrics'"):
        load_graph_from_dict(
            {
                "scope": "excerpt",
                "nodes": [{"id": "C1", "type": "Claim", "required_metric": ["latency"]}],
                "edges": [],
            }
        )
