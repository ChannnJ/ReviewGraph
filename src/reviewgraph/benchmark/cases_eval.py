"""Experiment 2 evaluation suite: 2A regression, 2B defect injection & negative controls, 2C holdout."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

import yaml

from reviewgraph.io import load_graph
from reviewgraph.models import Finding
from reviewgraph.rules.checker import check_graph

MAIN_EVAL_RULES: tuple[str, ...] = ("R2", "R3", "R5", "R6")


def _safe_div(num: int, den: int) -> float | None:
    if den == 0:
        return None
    return num / den


def _compute_prf(tp: int, fp: int, fn: int) -> dict[str, Any]:
    p = _safe_div(tp, tp + fp)
    r = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * tp, 2 * tp + fp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1}


def _fmt_ratio(val: float | None) -> str:
    return "N/A" if val is None else f"{val:.4f}"


def evaluate_predictions_against_gold(
    predictions: list[Finding],
    gold_rows: list[dict[str, Any]],
    clean_case_ids: set[str] | None = None,
    *,
    rules_filter: tuple[str, ...] | None = MAIN_EVAL_RULES,
) -> dict[str, Any]:
    """Exact 1-to-1 matching by (case_id, rule, node_id, detail) per Spec §7."""
    clean_ids = set(clean_case_ids or set())
    allowed_rules = set(rules_filter) if rules_filter is not None else None

    # Deduplicate predictions while counting duplicates
    seen_pred_keys: dict[tuple[str, str, str, str], Finding] = {}
    duplicate_count = 0
    for f in predictions:
        if allowed_rules is not None and f.rule not in allowed_rules:
            continue
        fk = f.full_key()
        if fk in seen_pred_keys:
            duplicate_count += 1
        else:
            seen_pred_keys[fk] = f

    gold_confirmed: set[tuple[str, str, str, str]] = set()
    gold_unknown: set[tuple[str, str, str, str]] = set()
    gold_known_applicable: set[tuple[str, str, str, str]] = set()

    for row in gold_rows:
        rule = str(row["rule"])
        if allowed_rules is not None and rule not in allowed_rules:
            continue
        fk = (str(row["case_id"]), rule, str(row["node_id"]), str(row.get("detail", "")))
        gstatus = str(row["gold_status"])
        if gstatus == "confirmed":
            gold_confirmed.add(fk)
            gold_known_applicable.add(fk)
        elif gstatus == "no_gap":
            gold_known_applicable.add(fk)
        elif gstatus == "unknown":
            gold_unknown.add(fk)

    pred_confirmed = {fk for fk, f in seen_pred_keys.items() if f.status == "confirmed"}
    pred_needs_review = {fk for fk, f in seen_pred_keys.items() if f.status == "needs_review"}

    # Gold unknown overclaims excluded from main FP
    overclaims = pred_confirmed & gold_unknown
    eval_pred_confirmed = pred_confirmed - gold_unknown

    tp_keys = eval_pred_confirmed & gold_confirmed
    fp_keys = eval_pred_confirmed - gold_confirmed
    fn_keys = gold_confirmed - eval_pred_confirmed

    # Per-rule breakdown
    rules_list = sorted(
        allowed_rules
        if allowed_rules is not None
        else ({k[1] for k in gold_confirmed} | {k[1] for k in eval_pred_confirmed})
    )
    per_rule: dict[str, dict[str, Any]] = {}
    for r in rules_list:
        r_tp = sum(1 for k in tp_keys if k[1] == r)
        r_fp = sum(1 for k in fp_keys if k[1] == r)
        r_fn = sum(1 for k in fn_keys if k[1] == r)
        per_rule[r] = _compute_prf(r_tp, r_fp, r_fn)

    micro = _compute_prf(len(tp_keys), len(fp_keys), len(fn_keys))

    # Clean graph false positive rate
    clean_fp_case_set = {k[0] for k in eval_pred_confirmed if k[0] in clean_ids}
    clean_fp_rate = _safe_div(len(clean_fp_case_set), len(clean_ids))

    # Needs-review rate among known applicable items
    known_nr = gold_known_applicable & pred_needs_review
    known_nr_rate = _safe_div(len(known_nr), len(gold_known_applicable))

    return {
        "micro": micro,
        "per_rule": per_rule,
        "tp_keys": sorted(tp_keys),
        "fp_keys": sorted(fp_keys),
        "fn_keys": sorted(fn_keys),
        "duplicate_count": duplicate_count,
        "clean_total": len(clean_ids),
        "clean_fp_cases": len(clean_fp_case_set),
        "clean_fp_rate": clean_fp_rate,
        "known_applicable_total": len(gold_known_applicable),
        "known_applicable_needs_review": len(known_nr),
        "known_applicable_needs_review_rate": known_nr_rate,
        "gold_unknown_total": len(gold_unknown),
        "gold_unknown_overclaim": len(overclaims),
    }


def _compare_methods(direct_eval: dict[str, Any], full_eval: dict[str, Any]) -> dict[str, list[Any]]:
    direct_errs = set(tuple(x) for x in direct_eval["fp_keys"]) | set(tuple(x) for x in direct_eval["fn_keys"])
    full_errs = set(tuple(x) for x in full_eval["fp_keys"]) | set(tuple(x) for x in full_eval["fn_keys"])
    return {
        "fixed_by_full": sorted(direct_errs - full_errs),
        "introduced_by_full": sorted(full_errs - direct_errs),
        "both_wrong": sorted(direct_errs & full_errs),
    }


def _run_2a_regression(reg_dir: Path) -> dict[str, Any]:
    exp_file = reg_dir / "expected.yaml"
    if not exp_file.exists():
        return {"all_passed": True, "regression_count": 0, "cross_scope_count": 0, "failures": [], "details": []}

    spec_data = yaml.safe_load(exp_file.read_text(encoding="utf-8")) or {}
    cases = spec_data.get("cases", [])
    failures: list[str] = []
    details: list[dict[str, Any]] = []
    reg_count = 0
    cross_count = 0

    for item in cases:
        cid = item["case_id"]
        group = item.get("group", "regression")
        if group == "cross_scope":
            cross_count += 1
        else:
            reg_count += 1

        graph = load_graph(reg_dir / item["file"], allow_empty_claims=False)
        chk = check_graph(graph, mode="full_graph")

        got_findings = {
            (f.rule, f.node_id, f.detail): (f.status, f.severity)
            for f in chk.findings
        }
        got_suppressed = {(f.rule, f.node_id, f.detail) for f in chk.suppressed}

        exp_findings = {
            (e["rule"], str(e["node_id"]), str(e.get("detail", ""))): (e["status"], e["severity"])
            for e in item.get("expected_findings", [])
        }
        exp_suppressed = {
            (e["rule"], str(e["node_id"]), str(e.get("detail", "")))
            for e in item.get("expected_suppressed", [])
        }

        case_errs: list[str] = []
        if got_findings != exp_findings:
            case_errs.append(f"findings mismatch: got={got_findings}, expected={exp_findings}")
        if "expected_suppressed" in item and got_suppressed != exp_suppressed:
            case_errs.append(f"suppressed mismatch: got={got_suppressed}, expected={exp_suppressed}")
        if "expected_score_is_na" in item:
            got_na = chk.final_score is None
            if got_na != bool(item["expected_score_is_na"]):
                case_errs.append(f"score_is_na mismatch: got={got_na}, expected={item['expected_score_is_na']}")

        if case_errs:
            failures.append(f"[{cid}] " + "; ".join(case_errs))
        details.append(
            {
                "case_id": cid,
                "group": group,
                "scope": graph.meta.scope,
                "passed": len(case_errs) == 0,
                "score": chk.final_score,
                "finding_count": len(chk.findings),
                "errors": case_errs,
            }
        )

    return {
        "all_passed": len(failures) == 0,
        "regression_count": reg_count,
        "cross_scope_count": cross_count,
        "failures": failures,
        "details": details,
    }


def _run_2b_injection(inj_dir: Path) -> dict[str, Any]:
    gt_file = inj_dir / "ground_truth.yaml"
    if not gt_file.exists():
        return {
            "mother_count": 0,
            "negative_controls_passed": True,
            "neg_failures": [],
            "full_graph": evaluate_predictions_against_gold([], []),
            "direct_only": evaluate_predictions_against_gold([], []),
            "by_group": {},
            "comparison": {"fixed_by_full": [], "introduced_by_full": [], "both_wrong": []},
            "diamond_analysis": None,
            "excluded_cycle_claims": 0,
            "case_records": [],
        }

    gt_data = yaml.safe_load(gt_file.read_text(encoding="utf-8")) or {}
    cases = gt_data.get("cases", [])

    full_preds: list[Finding] = []
    direct_preds: list[Finding] = []
    all_gold: list[dict[str, Any]] = []
    clean_ids: set[str] = set()

    group_preds_full: dict[str, list[Finding]] = {}
    group_preds_direct: dict[str, list[Finding]] = {}
    group_gold: dict[str, list[dict[str, Any]]] = {}
    group_clean: dict[str, set[str]] = {}

    mother_ids: set[str] = set()
    neg_failures: list[str] = []
    excluded_cycle_total = 0
    diamond_analysis: dict[str, Any] | None = None
    case_records: list[dict[str, Any]] = []

    # Cache confirmed main-rule findings for all cases (mothers & mutations) for negative-control invariance check
    case_confirmed_map: dict[str, set[tuple[str, str, str]]] = {}

    for item in cases:
        cid = item["case_id"]
        role = item.get("role", "mutation")
        group = item.get("group", "direct")
        is_clean = bool(item.get("is_clean", False))

        graph = load_graph(inj_dir / item["file"], allow_empty_claims=False)
        graph.meta.case_id = cid

        res_full = check_graph(graph, mode="full_graph")
        res_direct = check_graph(graph, mode="direct_only")
        excluded_cycle_total += len(res_full.excluded_cycle_claims)

        full_main_confirmed = {
            f.key() for f in res_full.findings if f.status == "confirmed" and f.rule in MAIN_EVAL_RULES
        }
        case_confirmed_map[cid] = full_main_confirmed

        if role == "mother":
            mother_ids.add(cid)

        if role == "negative_control":
            ref_id = item["reference_case_id"]
            got_keys = full_main_confirmed
            exp_keys = {
                (r["rule"], str(r["node_id"]), str(r.get("detail", "")))
                for r in item.get("gold_rows", [])
                if r["gold_status"] == "confirmed" and r["rule"] in MAIN_EVAL_RULES
            }
            if ref_id in case_confirmed_map and got_keys != case_confirmed_map[ref_id]:
                neg_failures.append(
                    f"[{cid}] diverged from reference '{ref_id}': got={got_keys}, ref={case_confirmed_map[ref_id]}"
                )
            if got_keys != exp_keys:
                neg_failures.append(f"[{cid}] expected={exp_keys}, got={got_keys}")
            if item.get("is_diamond_control"):
                mother_graph = load_graph(inj_dir / item["reference_file"], allow_empty_claims=False)
                mother_chk = check_graph(mother_graph, mode="full_graph")
                claim_id = item["diamond_claim_id"]
                diamond_analysis = {
                    "case_id": cid,
                    "claim_id": claim_id,
                    "base_score": mother_chk.propagation.claim_states[claim_id].score,
                    "diamond_score": res_full.propagation.claim_states[claim_id].score,
                    "main_alerts_unchanged": got_keys == exp_keys,
                    "note": "Noisy-OR 沿双路径聚合会抬高重复来源的启发式 score，R2/R3/R5/R6 证据覆盖告警集合保持不变。",
                }

        full_preds.extend(res_full.findings)
        direct_preds.extend(res_direct.findings)
        gold_rows = item.get("gold_rows", [])
        all_gold.extend(gold_rows)
        if is_clean:
            clean_ids.add(cid)

        group_preds_full.setdefault(group, []).extend(res_full.findings)
        group_preds_direct.setdefault(group, []).extend(res_direct.findings)
        group_gold.setdefault(group, []).extend(gold_rows)
        if is_clean:
            group_clean.setdefault(group, set()).add(cid)

        case_records.append(
            {
                "case_id": cid,
                "role": role,
                "group": group,
                "mother_id": item.get("mother_id"),
                "change_desc": item.get("change_desc", ""),
                "full_confirmed": sorted(
                    f.key() for f in res_full.findings if f.status == "confirmed" and f.rule in MAIN_EVAL_RULES
                ),
                "direct_confirmed": sorted(
                    f.key() for f in res_direct.findings if f.status == "confirmed" and f.rule in MAIN_EVAL_RULES
                ),
            }
        )

    full_eval = evaluate_predictions_against_gold(full_preds, all_gold, clean_case_ids=clean_ids)
    direct_eval = evaluate_predictions_against_gold(direct_preds, all_gold, clean_case_ids=clean_ids)

    by_group: dict[str, dict[str, Any]] = {}
    for grp in sorted(group_gold.keys()):
        g_full = evaluate_predictions_against_gold(
            group_preds_full.get(grp, []),
            group_gold[grp],
            clean_case_ids=group_clean.get(grp, set()),
        )
        g_direct = evaluate_predictions_against_gold(
            group_preds_direct.get(grp, []),
            group_gold[grp],
            clean_case_ids=group_clean.get(grp, set()),
        )
        by_group[grp] = {
            "full_graph": g_full,
            "direct_only": g_direct,
            "comparison": _compare_methods(g_direct, g_full),
        }

    return {
        "mother_count": len(mother_ids),
        "case_count": len(cases),
        "negative_controls_passed": len(neg_failures) == 0,
        "neg_failures": neg_failures,
        "full_graph": full_eval,
        "direct_only": direct_eval,
        "by_group": by_group,
        "comparison": _compare_methods(direct_eval, full_eval),
        "diamond_analysis": diamond_analysis,
        "excluded_cycle_claims": excluded_cycle_total,
        "case_records": case_records,
    }


def verify_holdout_checksums(
    hold_dir: Path,
    *,
    required: bool = False,
    required_files: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Verify SHA-256 checksums in `FREEZE_CHECKSUMS.txt` with CRLF/LF compatibility.

    Args:
        hold_dir: Directory containing the holdout manifest and frozen files.
        required: If True (formal frozen holdout), missing `FREEZE_CHECKSUMS.txt`
            returns status="failed" so evaluation aborts instead of proceeding silently.
        required_files: Optional collection of relative file paths (e.g. `manifest.yaml`
            and every `reviewed_file`/`excerpt_file` referenced by a formal frozen manifest)
            that MUST be registered in `FREEZE_CHECKSUMS.txt`.

    Returns a structured status dictionary:
      - status: "passed" | "failed" | "not_provided"
      - checked_files: number of checksum entries verified
      - lf_normalized_files: files matched after normalizing CRLF -> LF
      - failures: list of human-readable error strings (missing, unregistered, or mismatched files)
    """
    checksum_file = hold_dir / "FREEZE_CHECKSUMS.txt"
    if not checksum_file.exists():
        if required:
            return {
                "status": "failed",
                "checked_files": 0,
                "lf_normalized_files": [],
                "failures": [
                    "正式冻结留出集缺失 FREEZE_CHECKSUMS.txt，无法验证数据完整性（若为探索性试跑数据集，请在 manifest.yaml 显式标注 status: exploratory）。"
                ],
            }
        return {
            "status": "not_provided",
            "checked_files": 0,
            "lf_normalized_files": [],
            "failures": [],
        }

    checked = 0
    lf_normalized: list[str] = []
    failures: list[str] = []
    listed_files: set[str] = set()

    for line_no, raw_line in enumerate(checksum_file.read_text(encoding="utf-8").splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) == 2 and len(parts[0]) == 64 and all(c in "0123456789abcdefABCDEF" for c in parts[0]):
            expected_hash = parts[0].upper()
            rel_name = parts[1]
            norm_name = Path(rel_name).as_posix()
            listed_files.add(norm_name)
            checked += 1
            target = hold_dir / rel_name
            if not target.exists():
                failures.append(f"缺失冻结文件: {rel_name} (FREEZE_CHECKSUMS.txt 第 {line_no} 行)")
                continue
            raw_bytes = target.read_bytes()
            raw_hash = hashlib.sha256(raw_bytes).hexdigest().upper()
            if raw_hash == expected_hash:
                continue
            lf_bytes = raw_bytes.replace(b"\r\n", b"\n")
            lf_hash = hashlib.sha256(lf_bytes).hexdigest().upper()
            if lf_hash == expected_hash:
                lf_normalized.append(rel_name)
                continue
            failures.append(
                f"SHA-256 不匹配: {rel_name} (期望 {expected_hash[:12]}..., 实测 LF={lf_hash[:12]}...)"
            )

    if checked == 0:
        return {
            "status": "failed",
            "checked_files": 0,
            "lf_normalized_files": [],
            "failures": ["FREEZE_CHECKSUMS.txt 中未解析到有效的 SHA-256 校验记录。"],
        }

    if required_files is not None:
        seen_req: set[str] = set()
        for req_name in required_files:
            norm_req = Path(req_name).as_posix()
            if norm_req in seen_req:
                continue
            seen_req.add(norm_req)
            if norm_req not in listed_files:
                failures.append(f"manifest.yaml 引用的正式冻结文件未在 FREEZE_CHECKSUMS.txt 中登记: {req_name}")

    return {
        "status": "passed" if not failures else "failed",
        "checked_files": checked,
        "lf_normalized_files": lf_normalized,
        "failures": failures,
    }


def _run_2c_holdout(hold_dir: Path, *, verify_checksums: bool = True) -> dict[str, Any]:
    manifest_file = hold_dir / "manifest.yaml"
    if not manifest_file.exists():
        return {
            "executed": False,
            "reason": "未找到 examples/cases/holdout/manifest.yaml 真实论文留出清单。",
            "paper_count": 0,
            "checksum": verify_holdout_checksums(hold_dir),
        }

    manifest = yaml.safe_load(manifest_file.read_text(encoding="utf-8")) or {}
    raw_status = manifest.get("status", "frozen")
    manifest_status = str(raw_status).strip().lower() if raw_status is not None else "frozen"
    if manifest_status not in {"frozen", "exploratory", "not_executed"}:
        raise ValueError(
            f"实验 2C manifest.yaml 包含无效 status '{raw_status}'（仅允许 'frozen'、'exploratory' 或 'not_executed'）。"
        )

    papers = manifest.get("papers", [])
    if not papers or manifest_status == "not_executed":
        return {
            "executed": False,
            "reason": manifest.get("reason", "尚未导入冻结的真实论文留出配对图与独立人工标注。"),
            "paper_count": 0,
            "manifest_status": manifest_status,
            "checksum": verify_holdout_checksums(hold_dir, required=False),
        }

    is_exploratory_manifest = manifest_status == "exploratory"
    require_checksums = not is_exploratory_manifest
    required_files: list[str] | None = None
    if require_checksums:
        required_files = ["manifest.yaml"]
        for p in papers:
            if p.get("excerpt_file"):
                required_files.append(str(p["excerpt_file"]))
            if p.get("reviewed_file"):
                required_files.append(str(p["reviewed_file"]))

    checksum_info = (
        verify_holdout_checksums(hold_dir, required=require_checksums, required_files=required_files)
        if verify_checksums
        else {"status": "skipped", "checked_files": 0, "lf_normalized_files": [], "failures": []}
    )
    if checksum_info["status"] == "failed":
        raise ValueError(
            "实验 2C 冻结文件 SHA-256 校验失败，已中止评测以防使用缺失、未登记或被改动的数据：\n- "
            + "\n- ".join(checksum_info["failures"])
        )

    full_preds: list[Finding] = []
    direct_preds: list[Finding] = []
    all_gold: list[dict[str, Any]] = []
    clean_ids: set[str] = set()
    paper_diffs: list[dict[str, Any]] = []
    valid_paper_count = 0
    paired_count = 0
    excerpt_needs_review_count = 0
    excerpt_overclaims = 0

    for p in papers:
        rev_file = p.get("reviewed_file")
        if not rev_file:
            continue
        valid_paper_count += 1
        graph = load_graph(hold_dir / rev_file, allow_empty_claims=False)
        res_full = check_graph(graph, mode="full_graph")
        res_direct = check_graph(graph, mode="direct_only")
        full_preds.extend(res_full.findings)
        direct_preds.extend(res_direct.findings)
        gold_rows = p.get("gold_rows", [])
        all_gold.extend(gold_rows)
        if p.get("is_clean"):
            clean_ids.add(graph.meta.case_id)

        p_full_ev = evaluate_predictions_against_gold(
            res_full.findings,
            gold_rows,
            clean_case_ids={graph.meta.case_id} if p.get("is_clean") else set(),
        )
        p_dir_ev = evaluate_predictions_against_gold(
            res_direct.findings,
            gold_rows,
            clean_case_ids={graph.meta.case_id} if p.get("is_clean") else set(),
        )
        pair_info: dict[str, Any] | None = None
        exc_file = p.get("excerpt_file")
        if exc_file:
            paired_count += 1
            exc_graph = load_graph(hold_dir / exc_file, allow_empty_claims=False)
            exc_chk = check_graph(exc_graph, mode="full_graph")
            nr_n = sum(1 for f in exc_chk.findings if f.status == "needs_review" and f.rule in MAIN_EVAL_RULES)
            oc_n = sum(1 for f in exc_chk.findings if f.status == "confirmed" and f.rule in MAIN_EVAL_RULES)
            excerpt_needs_review_count += nr_n
            excerpt_overclaims += oc_n
            pair_info = {
                "excerpt_case_id": exc_graph.meta.case_id,
                "excerpt_needs_review": nr_n,
                "excerpt_overclaims": oc_n,
                "excerpt_score_is_na": exc_chk.final_score is None,
            }

        paper_diffs.append(
            {
                "paper_id": p["paper_id"],
                "case_id": graph.meta.case_id,
                "comparison": _compare_methods(p_dir_ev, p_full_ev),
                "excerpt_pair": pair_info,
            }
        )

    if valid_paper_count == 0:
        return {
            "executed": False,
            "reason": "留出清单中没有包含有效 reviewed_file 的独立论文。",
            "paper_count": 0,
            "manifest_status": manifest_status,
            "checksum": checksum_info,
        }

    full_eval = evaluate_predictions_against_gold(full_preds, all_gold, clean_case_ids=clean_ids)
    direct_eval = evaluate_predictions_against_gold(direct_preds, all_gold, clean_case_ids=clean_ids)
    is_exploratory = is_exploratory_manifest or (valid_paper_count < 3)

    return {
        "executed": True,
        "paper_count": valid_paper_count,
        "manifest_status": manifest_status,
        "is_exploratory": is_exploratory,
        "checksum": checksum_info,
        "full_graph": full_eval,
        "direct_only": direct_eval,
        "comparison": _compare_methods(direct_eval, full_eval),
        "paper_diffs": paper_diffs,
        "excerpt_pairing": {
            "paired_count": paired_count,
            "excerpt_needs_review_count": excerpt_needs_review_count,
            "excerpt_overclaims": excerpt_overclaims,
        },
    }


def _render_cases_markdown(exp2a: dict[str, Any], exp2b: dict[str, Any], exp2c: dict[str, Any]) -> str:
    lines: list[str] = [
        "# 实验 2：证据缺口检核与对照评测报告",
        "",
        "## 2A 规则回归与跨范围测试",
        "",
        f"- 合成回归与对照改动数：`{exp2a['regression_count']}`，跨范围回归数：`{exp2a['cross_scope_count']}`",
        f"- 总体状态：**{'全部通过 (PASS)' if exp2a['all_passed'] else '存在失败 (FAIL)'}**",
    ]
    if exp2a["failures"]:
        lines.append("\n失败明细：")
        for err in exp2a["failures"]:
            lines.append(f"- {err}")

    lines.extend(
        [
            "",
            "## 2B 受控缺陷注入与负对照（`direct_only` vs `full_graph`，评测 R2/R3/R5/R6）",
            "",
            f"- 母图数量：`{exp2b['mother_count']}`，总变体/案例数：`{exp2b.get('case_count', 0)}`",
            f"- 负对照不变性检查：**{'全部通过 (PASS)' if exp2b['negative_controls_passed'] else '存在偏差'}**",
            f"- 统一排除环内主张数：`{exp2b['excluded_cycle_claims']}`",
            "",
            "| 方法 | TP | FP | FN | Precision | Recall | F1 | 干净图误报率 | 已知适用项待核实率 | 人工未知项越界 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )

    for label, ev in [("direct_only (直接检查基线)", exp2b["direct_only"]), ("full_graph (完整图方法)", exp2b["full_graph"])]:
        m = ev["micro"]
        lines.append(
            f"| {label} | {m['tp']} | {m['fp']} | {m['fn']} | "
            f"{_fmt_ratio(m['precision'])} | {_fmt_ratio(m['recall'])} | {_fmt_ratio(m['f1'])} | "
            f"{ev['clean_fp_cases']}/{ev['clean_total']} ({_fmt_ratio(ev['clean_fp_rate'])}) | "
            f"{ev['known_applicable_needs_review']}/{ev['known_applicable_total']} ({_fmt_ratio(ev['known_applicable_needs_review_rate'])}) | "
            f"{ev['gold_unknown_overclaim']}/{ev['gold_unknown_total']} |"
        )

    if exp2b["by_group"]:
        lines.extend(
            [
                "",
                "### 2B 分组对照（直接证据组 vs 多跳证据组）",
                "",
                "| 分组 | 方法 | TP | FP | FN | P | R | F1 |",
                "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        for grp, data in exp2b["by_group"].items():
            for mname in ("direct_only", "full_graph"):
                m = data[mname]["micro"]
                lines.append(
                    f"| `{grp}` | `{mname}` | {m['tp']} | {m['fp']} | {m['fn']} | "
                    f"{_fmt_ratio(m['precision'])} | {_fmt_ratio(m['recall'])} | {_fmt_ratio(m['f1'])} |"
                )

    comp = exp2b["comparison"]
    lines.extend(
        [
            "",
            "### 2B 完整图相对直接基线的逐项差异",
            f"- 完整图纠正的错误（`fixed_by_full`）：`{len(comp['fixed_by_full'])}` 项 — `{comp['fixed_by_full']}`",
            f"- 完整图引入的错误（`introduced_by_full`）：`{len(comp['introduced_by_full'])}` 项 — `{comp['introduced_by_full']}`",
            f"- 两者都错（`both_wrong`）：`{len(comp['both_wrong'])}` 项 — `{comp['both_wrong']}`",
        ]
    )

    if exp2b["diamond_analysis"] is not None:
        da = exp2b["diamond_analysis"]
        lines.extend(
            [
                "",
                "### 2B 菱形重复证据路径单列分析",
                f"- 案例 `{da['case_id']}` 主张 `{da['claim_id']}`："
                f"原单路径 score=`{da['base_score']:.4f}` → 双路径菱形 score=`{da['diamond_score']:.4f}`，"
                f"主规则告警不变=`{da['main_alerts_unchanged']}`。{da['note']}",
            ]
        )

    lines.extend(["", "## 2C 真实论文留出评测", ""])
    if not exp2c["executed"]:
        lines.append(f"- 状态：**2C 未执行**（原因：{exp2c['reason']}）。绝不用合成案例替代真实留出评测。")
    else:
        if exp2c.get("manifest_status") == "exploratory":
            tag = "（显式探索模式，非正式冻结留出评测）"
        elif exp2c["is_exploratory"]:
            tag = "（样本 < 3 篇，标为探索性试跑）"
        else:
            tag = "（满足 >= 3 篇独立留出案例数；小样本单人标注仅用于案例分析，不宣称泛化能力）"
        lines.append(f"- 状态：已执行，独立论文数 `{exp2c['paper_count']}` {tag}")
        chk_info = exp2c.get("checksum", {})
        if chk_info.get("status") == "passed":
            lf_note = (
                f"（其中 {len(chk_info['lf_normalized_files'])} 个文件经 CRLF→LF 归一化匹配）"
                if chk_info.get("lf_normalized_files")
                else ""
            )
            lines.append(f"- 冻结完整性校验：**PASS**（`{chk_info['checked_files']}/{chk_info['checked_files']}` 项 SHA-256 匹配{lf_note}）")
        elif chk_info.get("status") == "not_provided":
            lines.append("- 冻结完整性校验：**未执行（`not_provided`）**（探索模式未提供 `FREEZE_CHECKSUMS.txt`，不能视为正式冻结校验通过）")
        elif chk_info.get("status") == "skipped":
            lines.append("- 冻结完整性校验：**已跳过（`skipped`）**（不能视为正式冻结校验通过）")
        lines.extend(
            [
                "",
                "| 方法 | TP | FP | FN | Precision | Recall | F1 | 干净图误报率 |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        for label, ev in [("direct_only", exp2c["direct_only"]), ("full_graph", exp2c["full_graph"])]:
            m = ev["micro"]
            lines.append(
                f"| `{label}` | {m['tp']} | {m['fp']} | {m['fn']} | "
                f"{_fmt_ratio(m['precision'])} | {_fmt_ratio(m['recall'])} | {_fmt_ratio(m['f1'])} | "
                f"{ev['clean_fp_cases']}/{ev['clean_total']} ({_fmt_ratio(ev['clean_fp_rate'])}) |"
            )

        ep = exp2c.get("excerpt_pairing", {})
        if ep.get("paired_count", 0) > 0:
            lines.extend(
                [
                    "",
                    "### 2C 摘要 (`excerpt`) 与全文 (`reviewed`) 配对分析",
                    f"- 配对论文数：`{ep['paired_count']}`",
                    f"- 摘要模式下标记为待核实（`needs_review`）的主规则条目数：`{ep['excerpt_needs_review_count']}`",
                    f"- 摘要模式下越界断言为确认缺陷（`confirmed`）的次数：`{ep['excerpt_overclaims']}`",
                ]
            )

        if exp2c.get("paper_diffs"):
            lines.extend(
                [
                    "",
                    "### 2C 逐篇差异对照（`direct_only` vs `full_graph`）",
                    "",
                    "| 论文 | 完整图纠正 (`fixed_by_full`) | 完整图引入 (`introduced_by_full`) | 两者都错 (`both_wrong`) | 摘要待核实 / 越界 |",
                    "| :--- | :--- | :--- | :--- | :---: |",
                ]
            )
            for pd in exp2c["paper_diffs"]:
                c = pd["comparison"]
                ex = pd.get("excerpt_pair")
                ex_str = f"{ex['excerpt_needs_review']} / {ex['excerpt_overclaims']}" if ex else "-"
                lines.append(
                    f"| `{pd['paper_id']}` | `{c['fixed_by_full']}` | `{c['introduced_by_full']}` | `{c['both_wrong']}` | {ex_str} |"
                )

    return "\n".join(lines) + "\n"


def run_cases_benchmark(cases_root: Path, out_md: Path | None = None) -> dict[str, Any]:
    """Run Experiment 2 (2A/2B/2C) from frozen inputs and export grouped report + sibling details."""
    exp2a = _run_2a_regression(cases_root / "regression")
    exp2b = _run_2b_injection(cases_root / "injection")
    exp2c = _run_2c_holdout(cases_root / "holdout")
    md = _render_cases_markdown(exp2a, exp2b, exp2c)

    result = {
        "exp2a": exp2a,
        "exp2b": exp2b,
        "exp2c": exp2c,
        "markdown": md,
    }

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
        details_path = out_md.with_name(out_md.stem + "_details.json")
        details_path.write_text(
            json.dumps(
                {"exp2a": exp2a, "exp2b": exp2b, "exp2c": exp2c},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    return result
