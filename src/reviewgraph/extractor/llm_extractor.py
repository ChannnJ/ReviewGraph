"""Optional OpenAI-compatible LLM text-to-graph extractor with strict schema validation."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable
import urllib.error
import urllib.request

import yaml

from reviewgraph.graph import GraphValidationError
from reviewgraph.io import dump_graph_to_dict, load_graph_from_dict


class ExtractionError(RuntimeError):
    """Raised when LLM extraction or deterministic schema validation fails."""


PROMPT_VERSION = "v2.0"
SCHEMA_VERSION = "strict-v1.1"


SYSTEM_PROMPT = """You are a strict Computer Science research argument extractor.
Convert the given CS paper abstract or research idea draft into a single valid JSON object matching the ReviewGraph schema.

Rules:
1. Output JSON ONLY (no prose outside JSON).
2. Always set "scope" to "excerpt" (for paper abstracts/excerpts) or "idea" (for research proposals). NEVER set "scope" to "reviewed".
3. Never invent facts not present in the input text:
   - Leave Assumption.verified as null if not explicitly verified or falsified.
   - Leave Experiment.status as "unknown" unless clearly "completed" or "planned".
   - Leave Claim.baseline_required and Baseline.strength as "unknown" if unstated.
   - Leave context_id as null if task/dataset/protocol is unspecified.
4. Allowed node types: Problem, Assumption, Method, Claim, Experiment, Metric, Baseline.
5. Allowed edge types:
   - SUPPORTS (source -> target, weight in (0, 1], e.g. Experiment -> Claim; ALWAYS link supporting Experiments to the Claims they evaluate)
   - DEPENDS_ON (source -> target, e.g. Claim -> Method, Method -> Assumption)
   - MEASURED_BY (Experiment -> Metric)
   - ABLATES (Experiment -> Method)
   - COMPARES_WITH (Experiment -> Baseline)
   - CONTRADICTS (node -> node)
6. Allowed claim_types: accuracy, efficiency, generalization, robustness, interpretability, theory.
7. Allowed required_metrics and metric_types: accuracy, latency, memory, flops, cross_domain, ood_robustness, human_eval, case_study, formal_proof.
8. Include short source_ref (e.g. "S1", "S2") referencing sentences in the input where possible.
9. Use only these exact field names and value types. Every node has id, type, text, and optional source_ref. Add only the fields for its type:
   - Problem: no additional fields (NEVER add context_id or description).
   - Assumption: verified (true | false | null).
   - Method: is_core_module (boolean; mark core proposed components true).
   - Claim: claim_types (list of strings; never claim_type), required_metrics (list of strings; never required_metric), context_id (string or null; align granularity with Experiment.context_id), baseline_required (STRING enum "none" | "standard" | "sota" | "unknown"; NEVER boolean true/false), importance (number > 0).
   - Experiment: status ("completed" | "planned" | "unknown"), context_id (string or null), cost (number > 0), is_proof (boolean).
   - Metric: metric_types (always a list; never metric_type).
   - Baseline: strength ("weak" | "standard" | "sota" | "unknown").
   Edges use source, target, type, optional weight, and optional source_ref. Do not use aliases such as claim_type, metric_type, required_metric, or description for a node.

Minimal valid JSON example:
{
  "title": "Example Paper Excerpt",
  "scope": "excerpt",
  "nodes": [
    {"id": "P1", "type": "Problem", "text": "High inference memory", "source_ref": "S1"},
    {"id": "M1", "type": "Method", "text": "Sparse KV router", "is_core_module": true, "source_ref": "S2"},
    {"id": "C1", "type": "Claim", "text": "Reduces KV memory by 40%", "claim_types": ["efficiency"], "required_metrics": ["memory"], "context_id": "longbench", "baseline_required": "unknown", "source_ref": "S3"},
    {"id": "E1", "type": "Experiment", "text": "Evaluates memory on LongBench", "status": "completed", "context_id": "longbench", "source_ref": "S4"},
    {"id": "MT1", "type": "Metric", "text": "Peak VRAM", "metric_types": ["memory"], "source_ref": "S4"}
  ],
  "edges": [
    {"source": "C1", "target": "M1", "type": "DEPENDS_ON", "source_ref": "S3"},
    {"source": "E1", "target": "C1", "type": "SUPPORTS", "weight": 0.9, "source_ref": "S4"},
    {"source": "E1", "target": "MT1", "type": "MEASURED_BY", "source_ref": "S4"}
  ]
}
"""


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    fence_match = re.match(r"^```(?:json|yaml|yml)?\s*\n(.*?)\n```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def _default_openai_compatible_call(
    system_prompt: str,
    user_text: str,
    *,
    api_key: str,
    base_url: str,
    model: str,
    timeout: float = 60.0,
) -> str:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "OpenAI/Python ReviewGraph/1.2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise ExtractionError(f"LLM API HTTP error {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ExtractionError(f"LLM API connection failed: {exc.reason}") from exc

    try:
        parsed = json.loads(body)
        return str(parsed["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ExtractionError(f"Unexpected LLM API response structure: {exc}") from exc


def extract_from_text(
    text: str,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    client_fn: Callable[[str, str], str] | None = None,
    force_scope: str = "excerpt",
    timeout: float = 60.0,
) -> tuple[dict[str, Any], list[str]]:
    """Extract a validated ReviewGraph dictionary from free-text abstract or idea.

    The extractor NEVER permits automatic upgrade to `scope="reviewed"`.
    """
    if force_scope not in ("excerpt", "idea"):
        raise ValueError("Extractor force_scope must be 'excerpt' or 'idea' (never 'reviewed').")
    if not text or not text.strip():
        raise ExtractionError("Input text for extraction is empty.")

    if client_fn is not None:
        raw_output = client_fn(SYSTEM_PROMPT, text)
    else:
        resolved_key = api_key or os.environ.get("REVIEWGRAPH_API_KEY")
        if not resolved_key:
            raise ExtractionError(
                "Missing API credentials: set environment variable REVIEWGRAPH_API_KEY "
                "(and optionally REVIEWGRAPH_BASE_URL / REVIEWGRAPH_MODEL)."
            )
        resolved_url = base_url or os.environ.get("REVIEWGRAPH_BASE_URL", "https://api.openai.com/v1")
        resolved_model = model or os.environ.get("REVIEWGRAPH_MODEL", "gpt-4o-mini")
        raw_output = _default_openai_compatible_call(
            SYSTEM_PROMPT,
            text,
            api_key=resolved_key,
            base_url=resolved_url,
            model=resolved_model,
            timeout=timeout,
        )

    cleaned = _strip_code_fences(raw_output)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        try:
            parsed = yaml.safe_load(cleaned)
        except yaml.YAMLError as exc:
            raise ExtractionError(f"LLM output is neither valid JSON nor valid YAML: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ExtractionError("LLM output top-level structure must be a JSON/YAML object.")

    warnings: list[str] = []
    raw_scope = parsed.get("scope")
    if raw_scope == "reviewed":
        warnings.append(
            f"抽取器禁止自动升级 scope='reviewed'，已强制降级为 scope='{force_scope}'。"
        )
        parsed["scope"] = force_scope
    elif raw_scope not in ("excerpt", "idea"):
        parsed["scope"] = force_scope

    try:
        graph = load_graph_from_dict(parsed, allow_empty_claims=True)
    except GraphValidationError as exc:
        raise ExtractionError(f"Extracted graph failed deterministic schema validation: {exc}") from exc

    return dump_graph_to_dict(graph), warnings
