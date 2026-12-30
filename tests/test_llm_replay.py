from __future__ import annotations

from pathlib import Path

from reviewgraph.benchmark.llm_replay import (
    replay_saved_llm_responses,
    summarize_online_eval_records,
)
from reviewgraph.cli import main

LLM_EVAL_DIR = Path(__file__).resolve().parents[1] / "examples" / "llm_eval"


def test_offline_replay_of_four_saved_raw_responses_reports_zero_of_four_under_strict_schema() -> None:
    res = replay_saved_llm_responses(LLM_EVAL_DIR)
    assert res["total"] == 4
    assert res["passed"] == 0
    assert res["failed"] == 4
    errs = {r["raw_file"]: r["first_error"] for r in res["records"]}
    assert "baseline_required" in errs["sample1_lora_raw.txt"]
    assert "description" in errs["sample2_mobilenet_raw.txt"]
    assert "claim_type" in errs["sample3_gat_raw.txt"]
    assert "claim_type" in errs["sample4_idea_raw.txt"]
    assert "0/4" in res["markdown"]


def test_cli_benchmark_llm_replay_writes_report(tmp_path: Path) -> None:
    out_md = tmp_path / "replay.md"
    rc = main(["benchmark", "--suite", "llm-replay", "--out", str(out_md)])
    assert rc == 0
    assert out_md.exists()
    content = out_md.read_text(encoding="utf-8")
    assert "0/4" in content
    assert "sample1_lora_raw.txt" in content


def test_online_eval_summary_separates_first_pass_and_post_repair_rates() -> None:
    sample_records = [
        {
            "run_id": "r1",
            "eval_date_utc": "2026-12-28T00:00:00Z",
            "model_id": "mock-model",
            "prompt_version": "v2.0",
            "schema_version": "strict-v1.1",
            "parameters": {"temperature": 0.0},
            "sample_id": "s1",
            "target_scope": "excerpt",
            "raw_response_file": "s1.txt",
            "first_pass_valid": True,
            "failure_category": "none",
            "retry_or_repair_attempted": False,
            "post_repair_valid": None,
            "usage": {"input_tokens": 100, "output_tokens": 50, "estimated_cost_usd": 0.001},
        },
        {
            "run_id": "r1",
            "eval_date_utc": "2026-12-28T00:00:00Z",
            "model_id": "mock-model",
            "prompt_version": "v2.0",
            "schema_version": "strict-v1.1",
            "parameters": {"temperature": 0.0},
            "sample_id": "s2",
            "target_scope": "excerpt",
            "raw_response_file": "s2.txt",
            "first_pass_valid": False,
            "failure_category": "enum_as_bool",
            "retry_or_repair_attempted": True,
            "post_repair_valid": True,
            "usage": {"input_tokens": 120, "output_tokens": 60, "estimated_cost_usd": 0.002},
        },
        {
            "run_id": "r1",
            "eval_date_utc": "2026-12-28T00:00:00Z",
            "model_id": "mock-model",
            "prompt_version": "v2.0",
            "schema_version": "strict-v1.1",
            "parameters": {"temperature": 0.0},
            "sample_id": "s3",
            "target_scope": "idea",
            "raw_response_file": "s3.txt",
            "first_pass_valid": False,
            "failure_category": "unknown_field_alias",
            "retry_or_repair_attempted": True,
            "post_repair_valid": False,
            "usage": {"input_tokens": 130, "output_tokens": 70, "estimated_cost_usd": 0.003},
        },
    ]
    summary = summarize_online_eval_records(sample_records)
    assert summary["total"] == 3
    assert summary["first_pass_passed"] == 1
    assert summary["first_pass_rate"] == 0.3333
    assert summary["retry_or_repair_attempted"] == 2
    assert summary["post_repair_passed"] == 2
    assert summary["post_repair_rate"] == 0.6667
    assert summary["failure_categories"] == {"enum_as_bool": 1, "unknown_field_alias": 1}
    assert summary["total_input_tokens"] == 350
    assert summary["total_output_tokens"] == 180
    assert summary["total_estimated_cost_usd"] == 0.006


def test_online_eval_v2_recorded_run_statistics_and_immutable_v1_separation() -> None:
    import json

    run_file = LLM_EVAL_DIR / "runs" / "exp4-20261230-v2" / "eval_records.json"
    assert run_file.exists(), "Recorded v2.0 online evaluation run file is missing"
    payload = json.loads(run_file.read_text(encoding="utf-8"))
    records = payload["records"]
    assert len(records) == 10

    all_sum = summarize_online_eval_records(records)
    assert all_sum["total"] == 10
    assert all_sum["first_pass_passed"] == 8
    assert all_sum["first_pass_rate"] == 0.8
    assert all_sum["retry_or_repair_attempted"] == 1
    assert all_sum["post_repair_passed"] == 9
    assert all_sum["post_repair_rate"] == 0.9
    assert all_sum["failure_categories"] == {"api_error": 1, "json_parse_error": 1}

    hist_sum = summarize_online_eval_records([r for r in records if r["group"] == "historical_4"])
    assert hist_sum["total"] == 4
    assert hist_sum["first_pass_passed"] == 3
    assert hist_sum["post_repair_passed"] == 4

    new_sum = summarize_online_eval_records([r for r in records if r["group"] == "new_cross_subfield_6"])
    assert new_sum["total"] == 6
    assert new_sum["first_pass_passed"] == 5
    assert new_sum["post_repair_passed"] == 5

    # Historical 2026-12-20 v1 raw responses must remain untouched at 0/4 under strict schema
    replay = replay_saved_llm_responses(LLM_EVAL_DIR)
    assert replay["total"] == 4
    assert replay["passed"] == 0
    assert replay["failed"] == 4
