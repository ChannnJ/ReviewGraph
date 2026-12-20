"""Core data models and fixed vocabularies for ReviewGraph."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_SCOPES: frozenset[str] = frozenset({"excerpt", "idea", "reviewed"})

VALID_NODE_TYPES: frozenset[str] = frozenset(
    {
        "Problem",
        "Assumption",
        "Method",
        "Claim",
        "Experiment",
        "Metric",
        "Baseline",
    }
)

VALID_EDGE_TYPES: frozenset[str] = frozenset(
    {
        "SUPPORTS",
        "DEPENDS_ON",
        "MEASURED_BY",
        "ABLATES",
        "COMPARES_WITH",
        "CONTRADICTS",
    }
)

VALID_CLAIM_TYPES: frozenset[str] = frozenset(
    {
        "accuracy",
        "efficiency",
        "generalization",
        "robustness",
        "interpretability",
        "theory",
    }
)

VALID_METRIC_TYPES: frozenset[str] = frozenset(
    {
        "accuracy",
        "latency",
        "memory",
        "flops",
        "cross_domain",
        "ood_robustness",
        "human_eval",
        "case_study",
        "formal_proof",
    }
)

VALID_EXP_STATUS: frozenset[str] = frozenset({"planned", "completed", "unknown"})
VALID_BASELINE_REQUIRED: frozenset[str] = frozenset({"none", "standard", "sota", "unknown"})
VALID_BASELINE_STRENGTH: frozenset[str] = frozenset({"weak", "standard", "sota", "unknown"})

VALID_FINDING_STATUSES: frozenset[str] = frozenset(
    {
        "confirmed",
        "no_gap",
        "needs_review",
        "planned_gap",
        "suppressed",
        "not_applicable",
    }
)

SEVERITY_WEIGHTS: dict[str, int] = {
    "Critical": 15,
    "Major": 7,
    "Minor": 2,
}


@dataclass(frozen=True)
class Node:
    """Typed node in an argument graph."""

    id: str
    type: str
    text: str = ""
    source_ref: str | None = None
    # Assumption
    verified: bool | None = None
    # Method
    is_core_module: bool = False
    # Claim
    claim_types: tuple[str, ...] = ()
    required_metrics: tuple[str, ...] = ()
    context_id: str | None = None
    baseline_required: str = "unknown"
    importance: float = 1.0
    # Experiment
    status: str = "unknown"
    cost: float = 1.0
    is_proof: bool = False
    # Metric
    metric_types: tuple[str, ...] = ()
    # Baseline
    strength: str = "unknown"


@dataclass(frozen=True)
class Edge:
    """Typed directed edge in an argument graph."""

    source: str
    target: str
    type: str
    weight: float = 1.0
    source_ref: str | None = None


@dataclass(frozen=True)
class CandidateRepairSpec:
    """Optional user-provided repair action specification from input YAML/JSON."""

    id: str
    description: str
    cost: float
    fixes: tuple[tuple[str, str, str], ...]  # tuple of (rule, node_id, detail)


@dataclass
class GraphMeta:
    """Graph-level metadata and scope declarations."""

    title: str = "Untitled Argument Graph"
    case_id: str = "default"
    scope: str = "excerpt"
    source_id: str | None = None
    reviewed_range: str | None = None
    candidate_repairs: list[CandidateRepairSpec] = field(default_factory=list)


@dataclass(frozen=True)
class Finding:
    """Structured diagnostic item emitted by the rule checker."""

    case_id: str
    rule: str
    node_id: str
    detail: str
    status: str
    severity: str
    evidence_refs: tuple[str, ...] = ()
    reason: str = ""

    def key(self) -> tuple[str, str, str]:
        return (self.rule, self.node_id, self.detail)

    def full_key(self) -> tuple[str, str, str, str]:
        return (self.case_id, self.rule, self.node_id, self.detail)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "rule": self.rule,
            "node_id": self.node_id,
            "detail": self.detail,
            "status": self.status,
            "severity": self.severity,
            "evidence_refs": list(self.evidence_refs),
            "reason": self.reason,
        }


@dataclass
class CheckResult:
    """Complete output of running the ReviewGraph rule & scoring engine."""

    meta: GraphMeta
    mode: str
    structure: Any
    propagation: Any
    findings: list[Finding]
    suppressed: list[Finding]
    not_applicable: list[Finding]
    base_health: float | None
    penalty: int | None
    final_score: float | None
    score_na_reasons: list[str] = field(default_factory=list)
    excluded_cycle_claims: list[str] = field(default_factory=list)
    no_gap_items: list[Finding] = field(default_factory=list)
