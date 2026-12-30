"""Offline reproducible replay of saved Experiment 4 raw LLM responses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reviewgraph.extractor.llm_extractor import (
    ExtractionError,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    extract_from_text,
)

ONLINE_EVAL_RECORD_SCHEMA_VERSION = "online-eval-v1"
REQUIRED_ONLINE_EVAL_FIELDS: tuple[str, ...] = (
    "run_id",
    "eval_date_utc",
    "model_id",
    "prompt_version",
    "schema_version",
    "parameters",
    "sample_id",
    "target_scope",
    "raw_response_file",
    "first_pass_valid",
    "failure_category",
    "retry_or_repair_attempted",
    "post_repair_valid",
    "usage",
)

DEFAULT_REPLAY_MANIFEST: tuple[tuple[str, str, str], ...] = (
    ("sample1_lora_abstract.txt", "sample1_lora_raw.txt", "excerpt"),
    ("sample2_mobilenet_abstract.txt", "sample2_mobilenet_raw.txt", "excerpt"),
    ("sample3_gat_abstract.txt", "sample3_gat_raw.txt", "excerpt"),
    ("sample4_synthetic_idea_draft.txt", "sample4_idea_raw.txt", "idea"),
)


def _inspect_raw_json_issues(raw_text: str) -> list[str]:
    """Summarize observable structural drift categories in a saved raw response without mutating it."""
    issues: list[str] = []
    try:
        parsed = json.loads(raw_text.strip())
    except json.JSONDecodeError:
        return ["json_parse_error"]

    if not isinstance(parsed, dict):
        return ["top_level_not_object"]

    nodes = parsed.get("nodes", [])
    if isinstance(nodes, list):
        has_bool_bl = False
        has_claim_alias = False
        has_metric_alias = False
        has_desc_alias = False
        has_extra_ctx = False
        for nd in nodes:
            if not isinstance(nd, dict):
                continue
            if isinstance(nd.get("baseline_required"), bool):
                has_bool_bl = True
            if "claim_type" in nd:
                has_claim_alias = True
            if "metric_type" in nd:
                has_metric_alias = True
            if "description" in nd:
                has_desc_alias = True
            if nd.get("type") in ("Problem", "Method", "Metric", "Baseline") and "context_id" in nd:
                has_extra_ctx = True
        if has_bool_bl:
            issues.append("enum_as_bool(baseline_required)")
        if has_claim_alias:
            issues.append("alias(claim_type->claim_types)")
        if has_metric_alias:
            issues.append("alias(metric_type->metric_types)")
        if has_desc_alias:
            issues.append("alias(description->text)")
        if has_extra_ctx:
            issues.append("disallowed_field(context_id_on_non_claim_exp)")
    return issues


def replay_saved_llm_responses(
    llm_eval_dir: Path,
    out_md: Path | None = None,
) -> dict[str, Any]:
    """Deterministically replay saved raw LLM responses against the current strict Schema.

    Never relaxes schema rules, mutates saved raw files, filters out failing samples,
    or makes any network call.
    """
    if not llm_eval_dir.exists():
        raise FileNotFoundError(f"LLM evaluation directory not found: '{llm_eval_dir}'.")

    records: list[dict[str, Any]] = []
    passed_count = 0

    for input_name, raw_name, target_scope in DEFAULT_REPLAY_MANIFEST:
        raw_path = llm_eval_dir / raw_name
        if not raw_path.exists():
            raise FileNotFoundError(f"Saved raw LLM snapshot missing: '{raw_path}'.")
        raw_text = raw_path.read_text(encoding="utf-8")
        observed_issues = _inspect_raw_json_issues(raw_text)

        try:
            gdict, warnings = extract_from_text(
                f"offline replay of {input_name}",
                client_fn=lambda _s, _u, payload=raw_text: payload,
                force_scope=target_scope,
            )
            passed_count += 1
            records.append(
                {
                    "sample": input_name,
                    "raw_file": raw_name,
                    "target_scope": target_scope,
                    "passed": True,
                    "node_count": len(gdict.get("nodes", [])),
                    "edge_count": len(gdict.get("edges", [])),
                    "warnings": warnings,
                    "first_error": "",
                    "observed_drift_tags": observed_issues,
                }
            )
        except ExtractionError as exc:
            records.append(
                {
                    "sample": input_name,
                    "raw_file": raw_name,
                    "target_scope": target_scope,
                    "passed": False,
                    "node_count": 0,
                    "edge_count": 0,
                    "warnings": [],
                    "first_error": str(exc),
                    "observed_drift_tags": observed_issues,
                }
            )

    total = len(records)
    lines: list[str] = [
        "# 实验 4 离线重放结果（历史 Raw 响应 × 当前严格 Schema）",
        "",
        f"- 离线重放目录：`{llm_eval_dir}`（零网络调用，不修改任何历史 raw 文件）",
        f"- 当前严格 Schema 通过率：**`{passed_count}/{total}`**",
        "",
        "| 输入样本 | 历史 Raw 文件 | 目标 `scope` | 校验结果 | 首个拦截原因 | 原始响应观察到的漂移标签 |",
        "| :--- | :--- | :---: | :---: | :--- | :--- |",
    ]
    for r in records:
        status_str = "通过 (PASS)" if r["passed"] else "拦截 (FAIL)"
        err_str = (r["first_error"] or "-").replace("|", "\\|")
        tags_str = ", ".join(r["observed_drift_tags"]) if r["observed_drift_tags"] else "-"
        lines.append(
            f"| `{r['sample']}` | `{r['raw_file']}` | `{r['target_scope']}` | {status_str} | {err_str} | `{tags_str}` |"
        )
    md = "\n".join(lines) + "\n"

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")

    return {
        "total": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "prompt_version_current": PROMPT_VERSION,
        "schema_version_current": SCHEMA_VERSION,
        "records": records,
        "markdown": md,
    }


def summarize_online_eval_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize future online LLM extraction runs with strict separation of first-pass vs post-repair rates.

    Validates that every record includes required provenance fields (model, prompt/schema version,
    date, parameters, raw response reference, failure type, and usage/cost).
    """
    if not records:
        return {
            "total": 0,
            "first_pass_passed": 0,
            "first_pass_rate": None,
            "retry_or_repair_attempted": 0,
            "post_repair_passed": 0,
            "post_repair_rate": None,
            "failure_categories": {},
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "total_estimated_cost_usd": 0.0,
        }

    first_pass = 0
    retry_attempted = 0
    post_repair_passed = 0
    failure_categories: dict[str, int] = {}
    total_in_tokens = 0
    total_out_tokens = 0
    total_cost_usd = 0.0

    for idx, rec in enumerate(records):
        missing = [f for f in REQUIRED_ONLINE_EVAL_FIELDS if f not in rec]
        if missing:
            raise ValueError(f"Online eval record #{idx} missing required field(s): {', '.join(missing)}.")
        if not isinstance(rec["first_pass_valid"], bool):
            raise ValueError(f"Online eval record #{idx} field 'first_pass_valid' must be boolean.")
        if not isinstance(rec["retry_or_repair_attempted"], bool):
            raise ValueError(f"Online eval record #{idx} field 'retry_or_repair_attempted' must be boolean.")

        fp = rec["first_pass_valid"]
        retried = rec["retry_or_repair_attempted"]
        pr = rec["post_repair_valid"]

        if fp:
            first_pass += 1
            post_repair_passed += 1
        else:
            cat = str(rec["failure_category"] or "unspecified_error")
            failure_categories[cat] = failure_categories.get(cat, 0) + 1
            if retried:
                retry_attempted += 1
                if pr is True:
                    post_repair_passed += 1

        usage = rec["usage"] if isinstance(rec["usage"], dict) else {}
        total_in_tokens += int(usage.get("input_tokens") or 0)
        total_out_tokens += int(usage.get("output_tokens") or 0)
        total_cost_usd += float(usage.get("estimated_cost_usd") or 0.0)

    total = len(records)
    return {
        "total": total,
        "first_pass_passed": first_pass,
        "first_pass_rate": round(first_pass / total, 4),
        "retry_or_repair_attempted": retry_attempted,
        "post_repair_passed": post_repair_passed,
        "post_repair_rate": round(post_repair_passed / total, 4),
        "failure_categories": dict(sorted(failure_categories.items())),
        "total_input_tokens": total_in_tokens,
        "total_output_tokens": total_out_tokens,
        "total_estimated_cost_usd": round(total_cost_usd, 6),
    }
