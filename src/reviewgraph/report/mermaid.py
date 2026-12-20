"""Mermaid diagram generator with severity-colored nodes for argument graphs."""

from __future__ import annotations

import json
import re

from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import CheckResult

_STATUS_PRIORITY: dict[str, int] = {
    "critical": 4,
    "major": 3,
    "minor": 2,
    "needs_review": 1,
    "healthy": 0,
}


def _safe_mermaid_id(node_id: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", node_id):
        return node_id
    return "N_" + re.sub(r"[^A-Za-z0-9_]", "_", node_id)


def _escape_label(text: str, max_len: int = 42) -> str:
    cleaned = " ".join(text.replace('"', "'").replace("\n", " ").split())
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1] + "…"
    return cleaned


def _extract_finding_node_ids(raw_node_id: str) -> list[str]:
    if raw_node_id.startswith("["):
        try:
            parsed = json.loads(raw_node_id)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            pass
    return [raw_node_id]


def render_mermaid(graph: ArgumentGraph, check_result: CheckResult) -> str:
    """Render an ArgumentGraph and its CheckResult into a color-coded Mermaid flowchart."""
    node_class: dict[str, str] = {nid: "healthy" for nid in graph.nodes}

    def upgrade(nid: str, cls: str) -> None:
        if nid not in node_class:
            return
        if _STATUS_PRIORITY[cls] > _STATUS_PRIORITY[node_class[nid]]:
            node_class[nid] = cls

    for f in check_result.findings:
        targets = _extract_finding_node_ids(f.node_id)
        if f.status == "confirmed":
            cls = f.severity.lower()  # critical / major / minor
        elif f.status in ("needs_review", "planned_gap"):
            cls = "needs_review"
        else:
            continue
        for nid in targets:
            upgrade(nid, cls)

    lines: list[str] = ["flowchart TD"]
    lines.append("    classDef critical fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d;")
    lines.append("    classDef major fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f;")
    lines.append("    classDef minor fill:#ffedd5,stroke:#ea580c,stroke-width:1.5px,color:#7c2d12;")
    lines.append("    classDef needs_review fill:#e0f2fe,stroke:#0284c7,stroke-width:1.5px,stroke-dasharray:4 2,color:#0c4a6e;")
    lines.append("    classDef healthy fill:#dcfce7,stroke:#16a34a,stroke-width:1.5px,color:#14532d;")

    for nid in sorted(graph.nodes.keys()):
        node = graph.nodes[nid]
        mid = _safe_mermaid_id(nid)
        short = _escape_label(node.text) if node.text else nid
        extra = ""
        if node.type == "Claim" and check_result.propagation is not None:
            cst = check_result.propagation.claim_states.get(nid)
            if cst is not None and cst.score is not None:
                extra = f" | score={cst.score:.2f}"
        label = f"{nid} [{node.type}] {short}{extra}"
        lines.append(f'    {mid}["{label}"]')

    for edge in graph.edges:
        src = _safe_mermaid_id(edge.source)
        dst = _safe_mermaid_id(edge.target)
        if edge.type == "SUPPORTS":
            lbl = f"SUPPORTS ({edge.weight:.2f})" if edge.weight != 1.0 else "SUPPORTS"
            lines.append(f"    {src} -->|{lbl}| {dst}")
        elif edge.type == "DEPENDS_ON":
            lines.append(f"    {src} -.->|DEPENDS_ON| {dst}")
        elif edge.type == "CONTRADICTS":
            lines.append(f"    {src} x--x|CONTRADICTS| {dst}")
        else:
            lines.append(f"    {src} -->|{edge.type}| {dst}")

    for nid in sorted(graph.nodes.keys()):
        lines.append(f"    class {_safe_mermaid_id(nid)} {node_class[nid]}")

    return "\n".join(lines)
