from __future__ import annotations

from pathlib import Path
import yaml

import pytest

from reviewgraph.benchmark.cases_eval import (
    evaluate_predictions_against_gold,
    run_cases_benchmark,
    verify_holdout_checksums,
)
from reviewgraph.models import Finding


CASES_DIR = Path(__file__).resolve().parents[1] / "examples" / "cases"


def test_metric_counting_matches_spec_worked_example() -> None:
    # Spec §7.4 counting check:
    # Gold: C1 missing latency, C2 missing accuracy.
    # Pred: C1 missing memory (FP + FN on latency), C2 missing accuracy (TP).
    # Plus clean graph clean_1 with 0 alerts => P/R/F1 N/A on clean_1 alone, counted in clean_denom.
    gold_rows = [
        {"case_id": "p1", "rule": "R3", "node_id": "C1", "detail": "latency", "gold_status": "confirmed"},
        {"case_id": "p1", "rule": "R3", "node_id": "C2", "detail": "accuracy", "gold_status": "confirmed"},
        {"case_id": "p1", "rule": "R3", "node_id": "C3", "detail": "flops", "gold_status": "unknown"},
    ]
    preds = [
        Finding("p1", "R3", "C1", "memory", "confirmed", "Critical"),
        Finding("p1", "R3", "C2", "accuracy", "confirmed", "Critical"),
        # Duplicate prediction should only match once and be counted in duplicate_count
        Finding("p1", "R3", "C2", "accuracy", "confirmed", "Critical"),
        # Overclaim on gold unknown item
        Finding("p1", "R3", "C3", "flops", "confirmed", "Critical"),
    ]
    metrics = evaluate_predictions_against_gold(preds, gold_rows, clean_case_ids={"clean_1"})
    assert metrics["micro"]["tp"] == 1
    assert metrics["micro"]["fp"] == 1
    assert metrics["micro"]["fn"] == 1
    assert metrics["micro"]["precision"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["micro"]["recall"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["micro"]["f1"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["duplicate_count"] == 1
    assert metrics["gold_unknown_total"] == 1
    assert metrics["gold_unknown_overclaim"] == 1
    assert metrics["clean_total"] == 1
    assert metrics["clean_fp_cases"] == 0
    assert metrics["clean_fp_rate"] == pytest.approx(0.0, abs=1e-6)

    # Clean graph only -> micro P/R/F1 all None (N/A)
    clean_only = evaluate_predictions_against_gold([], [], clean_case_ids={"clean_1"})
    assert clean_only["micro"]["precision"] is None
    assert clean_only["micro"]["recall"] is None
    assert clean_only["micro"]["f1"] is None
    assert clean_only["clean_total"] == 1


def test_2a_six_regression_cases_and_seven_cross_scope_regressions_all_pass(tmp_path: Path) -> None:
    out_md = tmp_path / "cases_report.md"
    result = run_cases_benchmark(CASES_DIR, out_md=out_md)
    assert result["exp2a"]["all_passed"] is True, f"2A failures: {result['exp2a']['failures']}"
    assert result["exp2a"]["regression_count"] >= 15
    assert result["exp2a"]["cross_scope_count"] == 8
    assert out_md.exists()
    # Sibling detail export exists
    assert (tmp_path / "cases_report_details.json").exists()


def test_2b_three_mother_graphs_mutations_and_negative_controls_all_pass() -> None:
    result = run_cases_benchmark(CASES_DIR)
    exp2b = result["exp2b"]
    assert exp2b["mother_count"] >= 3
    assert exp2b["negative_controls_passed"] is True, f"Neg control issues: {exp2b['neg_failures']}"
    assert exp2b["full_graph"]["micro"]["f1"] == pytest.approx(1.0, abs=1e-6)
    # Multi-hop mother graph exposes difference between direct_only and full_graph
    assert len(exp2b["comparison"]["fixed_by_full"]) >= 1
    # Diamond path note recorded explicitly
    assert exp2b["diamond_analysis"] is not None


def test_2c_runs_frozen_twenty_paper_holdout_and_handles_empty_honestly(tmp_path: Path) -> None:
    # 1. Default repo holdout now has 20 frozen real public CS papers across 6 subfields
    result = run_cases_benchmark(CASES_DIR)
    assert result["exp2c"]["executed"] is True
    assert result["exp2c"]["paper_count"] == 20
    assert result["exp2c"]["is_exploratory"] is False
    assert result["exp2c"]["excerpt_pairing"]["paired_count"] == 20
    assert result["exp2c"]["excerpt_pairing"]["excerpt_overclaims"] == 0
    assert len(result["exp2c"]["comparison"]["fixed_by_full"]) == 6
    assert len(result["exp2c"]["comparison"]["introduced_by_full"]) == 0
    assert result["exp2c"]["full_graph"]["micro"]["recall"] == pytest.approx(1.0, abs=1e-6)
    assert result["exp2c"]["full_graph"]["micro"]["f1"] > result["exp2c"]["direct_only"]["micro"]["f1"]

    # 2. Empty holdout directory must still honestly report "2C 未执行"
    empty_root = tmp_path / "empty_cases"
    (empty_root / "regression").mkdir(parents=True)
    (empty_root / "injection").mkdir(parents=True)
    (empty_root / "holdout").mkdir(parents=True)
    res_empty = run_cases_benchmark(empty_root)
    assert res_empty["exp2c"]["executed"] is False
    assert "2C 未执行" in res_empty["markdown"]

    # 3. Single-paper holdout in tmp_path explicitly marked exploratory allows missing checksum
    hdir = tmp_path / "single_cases" / "holdout"
    hdir.mkdir(parents=True)
    paper_rev = hdir / "paper1_reviewed.yaml"
    paper_rev.write_text(
        yaml.safe_dump(
            {
                "title": "Sample Holdout Paper",
                "case_id": "h1_rev",
                "scope": "reviewed",
                "source_id": "arxiv:0000.00000",
                "reviewed_range": "Section 4 Table 1",
                "nodes": [
                    {"id": "C1", "type": "Claim", "required_metrics": ["accuracy"], "context_id": "t1", "baseline_required": "none", "source_ref": "S1"},
                    {"id": "E1", "type": "Experiment", "status": "completed", "context_id": "t1", "source_ref": "T1"},
                    {"id": "MT1", "type": "Metric", "metric_types": ["accuracy"], "source_ref": "T1"},
                ],
                "edges": [
                    {"source": "E1", "target": "C1", "type": "SUPPORTS"},
                    {"source": "E1", "target": "MT1", "type": "MEASURED_BY"},
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (hdir / "manifest.yaml").write_text(
        yaml.safe_dump(
            {
                "status": "exploratory",
                "papers": [
                    {
                        "paper_id": "h1",
                        "reviewed_file": "paper1_reviewed.yaml",
                        "is_clean": True,
                        "group": "direct",
                        "gold_rows": [
                            {"case_id": "h1_rev", "rule": "R2", "node_id": "C1", "detail": "", "gold_status": "no_gap", "source_ref": "T1", "rationale": "Table 1 present"}
                        ],
                    }
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (tmp_path / "single_cases" / "regression").mkdir()
    (tmp_path / "single_cases" / "injection").mkdir()
    res_pop = run_cases_benchmark(tmp_path / "single_cases")
    assert res_pop["exp2c"]["executed"] is True
    assert res_pop["exp2c"]["paper_count"] == 1
    assert res_pop["exp2c"]["is_exploratory"] is True
    assert res_pop["exp2c"]["manifest_status"] == "exploratory"
    assert res_pop["exp2c"]["checksum"]["status"] == "not_provided"
    assert "显式探索模式" in res_pop["markdown"]
    assert "未执行" in res_pop["markdown"]
    assert "不能视为正式冻结校验通过" in res_pop["markdown"]


def test_2c_checksum_verification_passes_on_frozen_repo_and_detects_tampering(tmp_path: Path) -> None:
    import shutil

    # 1. Real repo holdout passes all 41 frozen checksums (manifest + 40 YAMLs, CRLF/LF compatible)
    repo_chk = verify_holdout_checksums(CASES_DIR / "holdout", required=True)
    assert repo_chk["status"] == "passed"
    assert repo_chk["checked_files"] == 41
    assert repo_chk["failures"] == []

    # 2. Tampering a frozen file causes run_cases_benchmark to raise ValueError with explicit filename
    cases_copy = tmp_path / "cases_tampered"
    (cases_copy / "regression").mkdir(parents=True)
    (cases_copy / "injection").mkdir(parents=True)
    shutil.copytree(CASES_DIR / "holdout", cases_copy / "holdout")
    tampered = cases_copy / "holdout" / "p1_lora_reviewed.yaml"
    tampered.write_text(tampered.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")
    with pytest.raises(ValueError, match="p1_lora_reviewed.yaml"):
        run_cases_benchmark(cases_copy)

    # 3. Missing a frozen file listed in FREEZE_CHECKSUMS.txt aborts evaluation with explicit filename
    tampered.unlink()
    chk_missing = verify_holdout_checksums(cases_copy / "holdout", required=True)
    assert chk_missing["status"] == "failed"
    assert any("p1_lora_reviewed.yaml" in msg for msg in chk_missing["failures"])
    with pytest.raises(ValueError, match="p1_lora_reviewed.yaml"):
        run_cases_benchmark(cases_copy)


def test_2c_formal_frozen_holdout_aborts_on_missing_or_empty_checksum_file(tmp_path: Path) -> None:
    import shutil

    # 1. Formal frozen holdout (status: frozen) missing FREEZE_CHECKSUMS.txt MUST abort
    cases_no_chk = tmp_path / "cases_missing_checksum"
    (cases_no_chk / "regression").mkdir(parents=True)
    (cases_no_chk / "injection").mkdir(parents=True)
    shutil.copytree(CASES_DIR / "holdout", cases_no_chk / "holdout")
    (cases_no_chk / "holdout" / "FREEZE_CHECKSUMS.txt").unlink()
    chk_direct = verify_holdout_checksums(cases_no_chk / "holdout", required=True)
    assert chk_direct["status"] == "failed"
    with pytest.raises(ValueError, match="FREEZE_CHECKSUMS.txt"):
        run_cases_benchmark(cases_no_chk)

    # 2. Formal frozen holdout with empty / comment-only FREEZE_CHECKSUMS.txt MUST abort
    (cases_no_chk / "holdout" / "FREEZE_CHECKSUMS.txt").write_text("# header only\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未解析到有效的 SHA-256"):
        run_cases_benchmark(cases_no_chk)


def test_2c_formal_frozen_holdout_aborts_when_manifest_file_unregistered_in_checksums(tmp_path: Path) -> None:
    import shutil

    # 1. Drop one manifest-referenced paper YAML from FREEZE_CHECKSUMS.txt -> MUST abort
    cases_unreg = tmp_path / "cases_unregistered_paper"
    (cases_unreg / "regression").mkdir(parents=True)
    (cases_unreg / "injection").mkdir(parents=True)
    shutil.copytree(CASES_DIR / "holdout", cases_unreg / "holdout")

    chk_path = cases_unreg / "holdout" / "FREEZE_CHECKSUMS.txt"
    orig_lines = chk_path.read_text(encoding="utf-8").splitlines()
    filtered_paper = [ln for ln in orig_lines if "p3_gat_reviewed.yaml" not in ln]
    chk_path.write_text("\n".join(filtered_paper) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未在 FREEZE_CHECKSUMS.txt 中登记.*p3_gat_reviewed.yaml"):
        run_cases_benchmark(cases_unreg)

    # 2. Drop manifest.yaml itself from FREEZE_CHECKSUMS.txt -> MUST abort
    filtered_manifest = [ln for ln in orig_lines if "manifest.yaml" not in ln]
    chk_path.write_text("\n".join(filtered_manifest) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未在 FREEZE_CHECKSUMS.txt 中登记.*manifest.yaml"):
        run_cases_benchmark(cases_unreg)


def test_2c_exploratory_dataset_without_checksum_succeeds_and_marks_unverified(tmp_path: Path) -> None:
    import shutil

    # Exploratory dataset with 3 papers and no FREEZE_CHECKSUMS.txt succeeds but marks checksum unverified
    cases_exp = tmp_path / "cases_exploratory"
    (cases_exp / "regression").mkdir(parents=True)
    (cases_exp / "injection").mkdir(parents=True)
    shutil.copytree(CASES_DIR / "holdout", cases_exp / "holdout")
    (cases_exp / "holdout" / "FREEZE_CHECKSUMS.txt").unlink()
    manifest_path = cases_exp / "holdout" / "manifest.yaml"
    manifest_data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest_data["status"] = "exploratory"
    manifest_path.write_text(yaml.safe_dump(manifest_data, allow_unicode=True), encoding="utf-8")

    res = run_cases_benchmark(cases_exp)
    assert res["exp2c"]["executed"] is True
    assert res["exp2c"]["is_exploratory"] is True
    assert res["exp2c"]["manifest_status"] == "exploratory"
    assert res["exp2c"]["checksum"]["status"] == "not_provided"
    assert "未执行（`not_provided`）" in res["markdown"]
    assert "不能视为正式冻结校验通过" in res["markdown"]
    assert "冻结完整性校验：**PASS**" not in res["markdown"]

    # Even in exploratory mode, providing a corrupted FREEZE_CHECKSUMS.txt still aborts
    (cases_exp / "holdout" / "FREEZE_CHECKSUMS.txt").write_text(
        "0" * 64 + "  manifest.yaml\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="SHA-256 不匹配"):
        run_cases_benchmark(cases_exp)


def test_2c_checksum_crlf_and_lf_compatibility(tmp_path: Path) -> None:
    import hashlib

    hdir = tmp_path / "crlf_holdout"
    hdir.mkdir()
    lf_content = b"line1\nline2\nline3\n"
    expected_sha = hashlib.sha256(lf_content).hexdigest().upper()
    # Write file with Windows CRLF while checksum was recorded on LF
    (hdir / "sample.yaml").write_bytes(lf_content.replace(b"\n", b"\r\n"))
    (hdir / "FREEZE_CHECKSUMS.txt").write_text(f"{expected_sha}  sample.yaml\n", encoding="utf-8")

    chk = verify_holdout_checksums(hdir, required=True)
    assert chk["status"] == "passed"
    assert chk["checked_files"] == 1
    assert chk["lf_normalized_files"] == ["sample.yaml"]
