"""Offline reproducible replay of saved Experiment 4 raw LLM responses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reviewgraph.extractor.llm_extractor import ExtractionError, extract_from_text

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
        "records": records,
        "markdown": md,
    }
