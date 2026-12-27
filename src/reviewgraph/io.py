"""YAML and JSON loader/serializer with strict ReviewGraph schema validation."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import yaml

from reviewgraph.graph import ArgumentGraph, GraphValidationError
from reviewgraph.models import (
    CandidateRepairSpec,
    Edge,
    GraphMeta,
    Node,
    VALID_BASELINE_REQUIRED,
    VALID_BASELINE_STRENGTH,
    VALID_CLAIM_TYPES,
    VALID_EDGE_TYPES,
    VALID_EXP_STATUS,
    VALID_METRIC_TYPES,
    VALID_NODE_TYPES,
    VALID_SCOPES,
)


_TOP_LEVEL_FIELDS = frozenset(
    {
        "title",
        "scope",
        "source_id",
        "case_id",
        "reviewed_range",
        "candidate_repairs",
        "nodes",
        "edges",
    }
)
_NODE_FIELDS_BY_TYPE: dict[str, frozenset[str]] = {
    "Problem": frozenset(),
    "Assumption": frozenset({"verified"}),
    "Method": frozenset({"is_core_module"}),
    "Claim": frozenset(
        {"claim_types", "required_metrics", "context_id", "baseline_required", "importance"}
    ),
    "Experiment": frozenset({"status", "context_id", "cost", "is_proof"}),
    "Metric": frozenset({"metric_types"}),
    "Baseline": frozenset({"strength"}),
}
_COMMON_NODE_FIELDS = frozenset({"id", "type", "text", "source_ref"})
_EDGE_FIELDS = frozenset({"source", "target", "type", "weight", "source_ref"})
_CANDIDATE_REPAIR_FIELDS = frozenset({"id", "description", "cost", "fixes"})
_CANDIDATE_FIX_FIELDS = frozenset({"rule", "node_id", "detail"})
_FIELD_HINTS = {
    "metric_type": "metric_types",
    "claim_type": "claim_types",
    "required_metric": "required_metrics",
    "description": "text",
}


def _reject_unknown_fields(raw: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = [field for field in raw if not isinstance(field, str) or field not in allowed]
    if not unknown:
        return
    unknown.sort(key=lambda field: str(field))
    details: list[str] = []
    for field in unknown:
        if isinstance(field, str) and field in _FIELD_HINTS:
            details.append(f"'{field}' (use '{_FIELD_HINTS[field]}')")
        else:
            details.append(repr(field))
    raise GraphValidationError(f"{context} contains unknown field(s): {', '.join(details)}.")


def _validate_str_list(
    raw: Any,
    field_name: str,
    node_id: str,
    allowed: frozenset[str],
    require_unique: bool = False,
) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise GraphValidationError(
            f"Node '{node_id}' field '{field_name}' must be a list of strings."
        )
    if require_unique and len(set(raw)) != len(raw):
        raise GraphValidationError(
            f"Node '{node_id}' field '{field_name}' must not contain duplicate entries."
        )
    for item in raw:
        if item not in allowed:
            raise GraphValidationError(
                f"Node '{node_id}' has invalid {field_name} value '{item}'. "
                f"Allowed: {sorted(allowed)}."
            )
    return tuple(raw)


def _parse_candidate_repairs(raw_list: Any) -> list[CandidateRepairSpec]:
    if raw_list is None:
        return []
    if not isinstance(raw_list, list):
        raise GraphValidationError("'candidate_repairs' must be a list.")
    specs: list[CandidateRepairSpec] = []
    for idx, item in enumerate(raw_list):
        if not isinstance(item, dict):
            raise GraphValidationError(f"candidate_repairs[{idx}] must be a mapping.")
        _reject_unknown_fields(item, _CANDIDATE_REPAIR_FIELDS, f"candidate_repairs[{idx}]")
        rid = item.get("id")
        desc = item.get("description", "")
        cost = item.get("cost")
        fixes_raw = item.get("fixes")
        if not isinstance(rid, str) or not rid.strip():
            raise GraphValidationError(f"candidate_repairs[{idx}] requires a non-empty string 'id'.")
        if (
            not isinstance(cost, (int, float))
            or isinstance(cost, bool)
            or not math.isfinite(cost)
            or cost <= 0
        ):
            raise GraphValidationError(f"candidate_repairs['{rid}'] 'cost' must be a finite positive number.")
        if not isinstance(fixes_raw, list) or not fixes_raw:
            raise GraphValidationError(f"candidate_repairs['{rid}'] requires a non-empty 'fixes' list.")
        fixes: list[tuple[str, str, str]] = []
        for f_idx, f in enumerate(fixes_raw):
            if not isinstance(f, dict) or "rule" not in f or "node_id" not in f:
                raise GraphValidationError(
                    f"candidate_repairs['{rid}'].fixes[{f_idx}] requires 'rule' and 'node_id'."
                )
            _reject_unknown_fields(f, _CANDIDATE_FIX_FIELDS, f"candidate_repairs['{rid}'].fixes[{f_idx}]")
            rule = str(f["rule"])
            node_id = f["node_id"]
            if isinstance(node_id, list):
                node_id_str = json.dumps(sorted(str(x) for x in node_id), ensure_ascii=False, separators=(",", ":"))
            else:
                node_id_str = str(node_id)
            detail = "" if f.get("detail") is None else str(f["detail"])
            fixes.append((rule, node_id_str, detail))
        specs.append(
            CandidateRepairSpec(
                id=rid,
                description=str(desc),
                cost=float(cost),
                fixes=tuple(fixes),
            )
        )
    return specs


def load_graph_from_dict(
    data: dict[str, Any],
    *,
    default_case_id: str = "default",
    allow_empty_claims: bool = True,
) -> ArgumentGraph:
    """Parse and strictly validate a dictionary into an ArgumentGraph."""
    if not isinstance(data, dict):
        raise GraphValidationError("Top-level graph document must be a mapping.")
    _reject_unknown_fields(data, _TOP_LEVEL_FIELDS, "Top-level graph document")

    scope = data.get("scope", "excerpt")
    if not isinstance(scope, str) or scope not in VALID_SCOPES:
        raise GraphValidationError(
            f"Invalid scope '{scope}'. Allowed: {sorted(VALID_SCOPES)}."
        )

    raw_reviewed_range = data.get("reviewed_range")
    if scope == "reviewed" and (
        not isinstance(raw_reviewed_range, str) or not raw_reviewed_range.strip()
    ):
        raise GraphValidationError(
            "A reviewed graph requires a non-empty string 'reviewed_range' describing the manually reviewed material."
        )
    if raw_reviewed_range is not None and not isinstance(raw_reviewed_range, str):
        raise GraphValidationError("'reviewed_range' must be a string when provided.")

    case_id = str(data.get("case_id") or data.get("source_id") or default_case_id)
    meta = GraphMeta(
        title=str(data.get("title", "Untitled Argument Graph")),
        case_id=case_id,
        scope=scope,
        source_id=None if data.get("source_id") is None else str(data["source_id"]),
        reviewed_range=raw_reviewed_range,
        candidate_repairs=_parse_candidate_repairs(data.get("candidate_repairs")),
    )

    graph = ArgumentGraph(meta=meta)

    raw_nodes = data.get("nodes")
    if raw_nodes is None:
        raw_nodes = []
    if not isinstance(raw_nodes, list):
        raise GraphValidationError("'nodes' must be a list.")

    for idx, nd in enumerate(raw_nodes):
        if not isinstance(nd, dict):
            raise GraphValidationError(f"nodes[{idx}] must be a mapping.")
        node_id = nd.get("id")
        node_type = nd.get("type")
        if not isinstance(node_id, str) or not node_id.strip():
            raise GraphValidationError(f"nodes[{idx}] requires a non-empty string 'id'.")
        if not isinstance(node_type, str) or node_type not in VALID_NODE_TYPES:
            raise GraphValidationError(
                f"Unknown node type '{node_type}' for node '{node_id}'."
            )

        allowed_node_fields = _COMMON_NODE_FIELDS | _NODE_FIELDS_BY_TYPE[node_type]

        verified = nd.get("verified", None)
        if verified is not None and not isinstance(verified, bool):
            raise GraphValidationError(
                f"Node '{node_id}' field 'verified' must be true, false, or null."
            )

        is_core_module = nd.get("is_core_module", False)
        if not isinstance(is_core_module, bool):
            raise GraphValidationError(
                f"Node '{node_id}' field 'is_core_module' must be boolean."
            )

        claim_types = _validate_str_list(
            nd.get("claim_types"), "claim_types", node_id, VALID_CLAIM_TYPES
        )
        required_metrics = _validate_str_list(
            nd.get("required_metrics"),
            "required_metrics",
            node_id,
            VALID_METRIC_TYPES,
            require_unique=True,
        )
        metric_types = _validate_str_list(
            nd.get("metric_types"), "metric_types", node_id, VALID_METRIC_TYPES
        )

        if node_type == "Claim" and scope == "reviewed" and len(required_metrics) == 0:
            raise GraphValidationError(
                f"Reviewed graph claim '{node_id}' must specify non-empty unique 'required_metrics'."
            )

        context_id_raw = nd.get("context_id")
        if context_id_raw is not None and (
            not isinstance(context_id_raw, str) or not context_id_raw.strip()
        ):
            raise GraphValidationError(
                f"Node '{node_id}' field 'context_id' must be a non-empty string or null."
            )

        baseline_required = nd.get("baseline_required", "unknown")
        if not isinstance(baseline_required, str) or baseline_required not in VALID_BASELINE_REQUIRED:
            raise GraphValidationError(
                f"Node '{node_id}' has invalid baseline_required '{baseline_required}'."
            )

        importance = nd.get("importance", 1.0)
        if (
            not isinstance(importance, (int, float))
            or isinstance(importance, bool)
            or not math.isfinite(importance)
            or importance <= 0
        ):
            raise GraphValidationError(
                f"Node '{node_id}' field 'importance' must be a finite positive number, got {importance}."
            )

        status = nd.get("status", "unknown")
        if not isinstance(status, str) or status not in VALID_EXP_STATUS:
            raise GraphValidationError(
                f"Node '{node_id}' has invalid experiment status '{status}'."
            )

        cost = nd.get("cost", 1.0)
        if (
            not isinstance(cost, (int, float))
            or isinstance(cost, bool)
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise GraphValidationError(
                f"Node '{node_id}' field 'cost' must be a finite non-negative number, got {cost}."
            )

        is_proof = nd.get("is_proof", False)
        if not isinstance(is_proof, bool):
            raise GraphValidationError(
                f"Node '{node_id}' field 'is_proof' must be boolean."
            )

        strength = nd.get("strength", "unknown")
        if not isinstance(strength, str) or strength not in VALID_BASELINE_STRENGTH:
            raise GraphValidationError(
                f"Node '{node_id}' has invalid baseline strength '{strength}'."
            )

        _reject_unknown_fields(nd, allowed_node_fields, f"Node '{node_id}' ({node_type})")

        source_ref = nd.get("source_ref")
        node = Node(
            id=node_id,
            type=node_type,
            text=str(nd.get("text", "")),
            source_ref=None if source_ref is None else str(source_ref),
            verified=verified,
            is_core_module=is_core_module,
            claim_types=claim_types,
            required_metrics=required_metrics,
            context_id=context_id_raw,
            baseline_required=baseline_required,
            importance=float(importance),
            status=status,
            cost=float(cost),
            is_proof=is_proof,
            metric_types=metric_types,
            strength=strength,
        )
        graph.add_node(node)

    raw_edges = data.get("edges")
    if raw_edges is None:
        raw_edges = []
    if not isinstance(raw_edges, list):
        raise GraphValidationError("'edges' must be a list.")

    for idx, ed in enumerate(raw_edges):
        if not isinstance(ed, dict):
            raise GraphValidationError(f"edges[{idx}] must be a mapping.")
        src = ed.get("source")
        dst = ed.get("target")
        etype = ed.get("type")
        if not isinstance(src, str) or not isinstance(dst, str):
            raise GraphValidationError(f"edges[{idx}] requires string 'source' and 'target'.")
        if not isinstance(etype, str) or etype not in VALID_EDGE_TYPES:
            raise GraphValidationError(f"Unknown edge type '{etype}' at edges[{idx}].")
        _reject_unknown_fields(ed, _EDGE_FIELDS, f"edges[{idx}]")
        weight = ed.get("weight", 1.0)
        if (
            not isinstance(weight, (int, float))
            or isinstance(weight, bool)
            or not math.isfinite(weight)
        ):
            raise GraphValidationError(f"edges[{idx}] field 'weight' must be a finite number.")
        if etype == "SUPPORTS" and not (0.0 < float(weight) <= 1.0):
            raise GraphValidationError(
                f"edges[{idx}] SUPPORTS weight must be in (0, 1], got {weight}."
            )
        if src in graph.nodes and dst in graph.nodes:
            src_type = graph.nodes[src].type
            dst_type = graph.nodes[dst].type
            if etype == "MEASURED_BY" and (src_type != "Experiment" or dst_type != "Metric"):
                raise GraphValidationError(
                    f"edges[{idx}] MEASURED_BY must connect Experiment -> Metric, got {src_type} -> {dst_type}."
                )
            if etype == "ABLATES" and (src_type != "Experiment" or dst_type != "Method"):
                raise GraphValidationError(
                    f"edges[{idx}] ABLATES must connect Experiment -> Method, got {src_type} -> {dst_type}."
                )
            if etype == "COMPARES_WITH" and (src_type != "Experiment" or dst_type != "Baseline"):
                raise GraphValidationError(
                    f"edges[{idx}] COMPARES_WITH must connect Experiment -> Baseline, got {src_type} -> {dst_type}."
                )
        source_ref = ed.get("source_ref")
        graph.add_edge(
            Edge(
                source=src,
                target=dst,
                type=etype,
                weight=float(weight),
                source_ref=None if source_ref is None else str(source_ref),
            )
        )

    if not allow_empty_claims and not graph.nodes_by_type("Claim"):
        raise GraphValidationError("Graph must contain at least one Claim node.")

    return graph


def load_graph(path: str | Path, *, allow_empty_claims: bool = True) -> ArgumentGraph:
    """Load an ArgumentGraph from a YAML or JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise GraphValidationError(f"Input file not found: '{file_path}'.")
    raw_text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise GraphValidationError(f"Invalid JSON in '{file_path}': {exc}") from exc
    else:
        try:
            data = yaml.safe_load(raw_text)
        except yaml.YAMLError as exc:
            raise GraphValidationError(f"Invalid YAML in '{file_path}': {exc}") from exc
    if data is None:
        raise GraphValidationError(f"Input file '{file_path}' is empty.")
    return load_graph_from_dict(
        data,
        default_case_id=file_path.stem,
        allow_empty_claims=allow_empty_claims,
    )


def dump_graph_to_dict(graph: ArgumentGraph) -> dict[str, Any]:
    """Serialize an ArgumentGraph back into a clean dictionary."""
    out: dict[str, Any] = {
        "title": graph.meta.title,
        "scope": graph.meta.scope,
    }
    if graph.meta.source_id is not None:
        out["source_id"] = graph.meta.source_id
    if graph.meta.reviewed_range is not None:
        out["reviewed_range"] = graph.meta.reviewed_range
    if graph.meta.case_id and graph.meta.case_id != "default":
        out["case_id"] = graph.meta.case_id

    nodes_out: list[dict[str, Any]] = []
    for n in graph.nodes.values():
        entry: dict[str, Any] = {"id": n.id, "type": n.type, "text": n.text}
        if n.source_ref is not None:
            entry["source_ref"] = n.source_ref
        if n.type == "Assumption":
            entry["verified"] = n.verified
        elif n.type == "Method":
            entry["is_core_module"] = n.is_core_module
        elif n.type == "Claim":
            if n.claim_types:
                entry["claim_types"] = list(n.claim_types)
            if n.required_metrics:
                entry["required_metrics"] = list(n.required_metrics)
            if n.context_id is not None:
                entry["context_id"] = n.context_id
            entry["baseline_required"] = n.baseline_required
            entry["importance"] = n.importance
        elif n.type == "Experiment":
            entry["status"] = n.status
            if n.context_id is not None:
                entry["context_id"] = n.context_id
            entry["cost"] = n.cost
            if n.is_proof:
                entry["is_proof"] = True
        elif n.type == "Metric":
            entry["metric_types"] = list(n.metric_types)
        elif n.type == "Baseline":
            entry["strength"] = n.strength
        nodes_out.append(entry)

    edges_out: list[dict[str, Any]] = []
    for e in graph.edges:
        entry = {"source": e.source, "target": e.target, "type": e.type}
        if e.type == "SUPPORTS" and e.weight != 1.0:
            entry["weight"] = e.weight
        if e.source_ref is not None:
            entry["source_ref"] = e.source_ref
        edges_out.append(entry)

    out["nodes"] = nodes_out
    out["edges"] = edges_out
    if graph.meta.candidate_repairs:
        out["candidate_repairs"] = [
            {
                "id": spec.id,
                "description": spec.description,
                "cost": spec.cost,
                "fixes": [
                    {"rule": r, "node_id": nid, "detail": det}
                    for r, nid, det in spec.fixes
                ],
            }
            for spec in graph.meta.candidate_repairs
        ]
    return out
