from __future__ import annotations

import json
import pytest

from reviewgraph.extractor.llm_extractor import ExtractionError, SYSTEM_PROMPT, extract_from_text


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
