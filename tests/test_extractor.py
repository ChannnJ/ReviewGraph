from __future__ import annotations

import json
import pytest

from reviewgraph.extractor.llm_extractor import (
    ExtractionError,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    SYSTEM_PROMPT,
    extract_from_text,
)


def test_extractor_parses_valid_json_and_prevents_reviewed_scope_upgrade() -> None:
    def mock_client(system_prompt: str, user_text: str) -> str:
        assert "excerpt" in system_prompt
        assert "metric_types (always a list; never metric_type)" in system_prompt
        return json.dumps(
            {
                "title": "Extracted Draft",
                "scope": "reviewed",  # LLM illegally attempts upgrade
                "nodes": [
                    {"id": "M1", "type": "Method", "text": "Router", "is_core_module": True},
                    {
                        "id": "C1",
                        "type": "Claim",
                        "text": "Faster decoding",
                        "claim_types": ["efficiency"],
                        "required_metrics": ["latency"],
                    },
                    {"id": "E1", "type": "Experiment", "text": "Latency benchmark", "status": "completed"},
                    {"id": "MT1", "type": "Metric", "text": "ms/token", "metric_types": ["latency"]},
                ],
                "edges": [
                    {"source": "C1", "target": "M1", "type": "DEPENDS_ON"},
                    {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9},
                    {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                ],
            }
        )

    graph_dict, warnings = extract_from_text(
        "We propose a router that speeds up decoding.",
        client_fn=mock_client,
        force_scope="excerpt",
    )
    assert graph_dict["scope"] == "excerpt"
    assert any("reviewed" in w for w in warnings)
    assert len(graph_dict["nodes"]) == 4


def test_extractor_strips_markdown_fences_and_validates_schema() -> None:
    def mock_client(_sys: str, _usr: str) -> str:
        return """```json
{
  "title": "Fenced Idea",
  "scope": "idea",
  "nodes": [
    {"id": "C1", "type": "Claim", "text": "Improves accuracy", "required_metrics": ["accuracy"]}
  ],
  "edges": []
}
```"""

    graph_dict, _ = extract_from_text("Idea text", client_fn=mock_client, force_scope="idea")
    assert graph_dict["scope"] == "idea"
    assert graph_dict["nodes"][0]["id"] == "C1"


def test_extractor_detects_dangling_edges_and_raises_clear_extraction_error() -> None:
    def mock_client(_sys: str, _usr: str) -> str:
        return json.dumps(
            {
                "title": "Bad Graph",
                "scope": "excerpt",
                "nodes": [{"id": "C1", "type": "Claim", "text": "Claim"}],
                "edges": [{"source": "E_MISSING", "target": "C1", "type": "SUPPORTS"}],
            }
        )

    with pytest.raises(ExtractionError, match="E_MISSING"):
        extract_from_text("Some text", client_fn=mock_client)


def test_extractor_missing_api_key_raises_clear_error_without_network_call(monkeypatch) -> None:
    monkeypatch.delenv("REVIEWGRAPH_API_KEY", raising=False)
    with pytest.raises(ExtractionError, match="REVIEWGRAPH_API_KEY"):
        extract_from_text("Some abstract")
    assert len(SYSTEM_PROMPT) > 100


def test_prompt_v2_documents_all_four_drift_guardrails_and_valid_example() -> None:
    assert PROMPT_VERSION == "v2.0"
    assert SCHEMA_VERSION == "strict-v1.1"
    assert "NEVER boolean true/false" in SYSTEM_PROMPT
    assert "NEVER add context_id or description" in SYSTEM_PROMPT
    assert "never claim_type" in SYSTEM_PROMPT
    assert "never metric_type" in SYSTEM_PROMPT
    assert "ALWAYS link supporting Experiments to the Claims" in SYSTEM_PROMPT
    # Extract the embedded minimal JSON example from SYSTEM_PROMPT and verify it passes strict schema!
    example_start = SYSTEM_PROMPT.index("Minimal valid JSON example:")
    example_json = SYSTEM_PROMPT[SYSTEM_PROMPT.index("{", example_start) :].strip()
    gdict, warnings = extract_from_text(
        "dummy",
        client_fn=lambda _s, _u: example_json,
        force_scope="excerpt",
    )
    assert warnings == []
    assert gdict["scope"] == "excerpt"
    assert len(gdict["nodes"]) == 5
    assert len(gdict["edges"]) == 3


@pytest.mark.parametrize(
    "bad_payload,expected_msg",
    [
        (
            {
                "scope": "excerpt",
                "nodes": [{"id": "C1", "type": "Claim", "text": "x", "baseline_required": True}],
                "edges": [],
            },
            "baseline_required",
        ),
        (
            {
                "scope": "excerpt",
                "nodes": [{"id": "P1", "type": "Problem", "description": "x"}],
                "edges": [],
            },
            "description",
        ),
        (
            {
                "scope": "excerpt",
                "nodes": [{"id": "C1", "type": "Claim", "text": "x", "claim_type": ["efficiency"]}],
                "edges": [],
            },
            "claim_type",
        ),
        (
            {
                "scope": "excerpt",
                "nodes": [{"id": "MT1", "type": "Metric", "text": "lat", "metric_type": ["latency"]}],
                "edges": [],
            },
            "metric_type",
        ),
    ],
)
def test_strict_schema_rejects_all_four_historical_drift_modes_offline(
    bad_payload: dict, expected_msg: str
) -> None:
    raw = json.dumps(bad_payload)
    with pytest.raises(ExtractionError, match=expected_msg):
        extract_from_text("abstract", client_fn=lambda _s, _u: raw, force_scope="excerpt")
