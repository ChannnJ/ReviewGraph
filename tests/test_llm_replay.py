from __future__ import annotations

from pathlib import Path

from reviewgraph.benchmark.llm_replay import replay_saved_llm_responses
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
