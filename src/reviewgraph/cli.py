"""Command-line interface for ReviewGraph (`check`, `extract`, `benchmark`)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import yaml

from reviewgraph.extractor.llm_extractor import ExtractionError, extract_from_text
from reviewgraph.graph import GraphValidationError
from reviewgraph.io import load_graph
from reviewgraph.planner.solver import plan_repairs
from reviewgraph.report.markdown import render_markdown_report, render_terminal_summary
from reviewgraph.rules.checker import check_graph


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reviewgraph",
        description="Reviewer-oriented argument graph checker and repair planner for CS papers/ideas.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # reviewgraph check
    p_check = sub.add_parser("check", help="Run deterministic structural & evidence check on a graph file.")
    p_check.add_argument("input", help="Path to YAML or JSON argument graph file.")
    p_check.add_argument("--report", type=str, default=None, help="Optional path to save Markdown report.")
    p_check.add_argument(
        "--solver",
        choices=["greedy", "exact", "compare"],
        default="exact",
        help="Repair planning solver (default: exact).",
    )
    p_check.add_argument("--budget", type=float, default=None, help="Optional repair cost budget.")
    p_check.add_argument(
        "--max-solver-nodes",
        type=int,
        default=100_000,
        help="Maximum exact branch-and-bound search nodes before falling back to greedy (default: 100000).",
    )
    p_check.add_argument(
        "--max-solver-ms",
        type=float,
        default=None,
        help="Optional exact solver wall-clock time limit in milliseconds before falling back to greedy.",
    )
    p_check.add_argument(
        "--target",
        choices=["all", "critical"],
        default="all",
        help="Target confirmed findings for repair planning (default: all).",
    )
    p_check.add_argument(
        "--mode",
        choices=["full_graph", "direct_only"],
        default="full_graph",
        help="Graph retrieval mode (default: full_graph).",
    )
    p_check.add_argument("--tau", type=float, default=0.55, help="Fragile claim threshold (default: 0.55).")
    p_check.add_argument("--gamma", type=float, default=0.85, help="Per-hop decay factor (default: 0.85).")

    # reviewgraph extract
    p_ext = sub.add_parser("extract", help="Extract structured argument graph YAML from free text via LLM.")
    p_ext.add_argument("input", help="Path to plain-text abstract or idea file.")
    p_ext.add_argument("--out", required=True, help="Output path for extracted YAML graph.")
    p_ext.add_argument(
        "--scope",
        choices=["excerpt", "idea"],
        default="excerpt",
        help="Target scope (never 'reviewed'; default: excerpt).",
    )
    p_ext.add_argument(
        "--provider",
        default="openai-compatible",
        choices=["openai-compatible"],
        help="LLM provider protocol (default: openai-compatible).",
    )

    # reviewgraph benchmark
    p_bench = sub.add_parser("benchmark", help="Run reproducible Experiment 2 (cases), Experiment 3 (performance), and Experiment 4 (offline LLM replay).")
    p_bench.add_argument(
        "--suite",
        choices=["cases", "performance", "llm-replay", "all"],
        default="all",
        help="Benchmark suite to run (default: all).",
    )
    p_bench.add_argument("--out", type=str, default=None, help="Optional output Markdown file path.")
    p_bench.add_argument(
        "--cases-dir",
        type=str,
        default=None,
        help="Path to examples/cases directory (auto-detected by default).",
    )
    p_bench.add_argument(
        "--llm-eval-dir",
        type=str,
        default=None,
        help="Path to examples/llm_eval directory for offline LLM replay (auto-detected by default).",
    )
    p_bench.add_argument(
        "--quick",
        action="store_true",
        help="Run a faster subset of Experiment 3 sizes and repeats (for smoke tests).",
    )
    p_bench.add_argument(
        "--repeats",
        type=int,
        default=None,
        help="Timed repetitions per Experiment 3 configuration (default: 30, or 3 with --quick).",
    )
    p_bench.add_argument(
        "--warmup",
        type=int,
        default=None,
        help="Warmup runs before timed repetitions in Experiment 3 (default: 3, or 1 with --quick).",
    )
    return parser


def _find_default_cases_dir() -> Path:
    candidates = [
        Path.cwd() / "examples" / "cases",
        Path(__file__).resolve().parents[2] / "examples" / "cases",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def _find_default_llm_eval_dir() -> Path:
    candidates = [
        Path.cwd() / "examples" / "llm_eval",
        Path(__file__).resolve().parents[2] / "examples" / "llm_eval",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        try:
            graph = load_graph(args.input, allow_empty_claims=False)
            chk = check_graph(graph, mode=args.mode, tau=args.tau, gamma=args.gamma)
            plans = plan_repairs(
                graph,
                chk,
                solver=args.solver,
                target=args.target,
                budget=args.budget,
                max_search_nodes=args.max_solver_nodes,
                time_limit_ms=args.max_solver_ms,
            )
        except (GraphValidationError, ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        print(render_terminal_summary(graph, chk, plans))
        if args.report:
            report_path = Path(args.report)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(render_markdown_report(graph, chk, plans), encoding="utf-8")
            print(f"\nMarkdown report saved to: {report_path}")
        return 0

    if args.command == "extract":
        in_path = Path(args.input)
        if not in_path.exists():
            print(f"Error: Input text file not found: '{in_path}'", file=sys.stderr)
            return 1
        try:
            raw_text = in_path.read_text(encoding="utf-8")
            graph_dict, warnings = extract_from_text(raw_text, force_scope=args.scope)
        except (ExtractionError, ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            yaml.safe_dump(graph_dict, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        print(f"Extracted graph saved to: {out_path}")
        for w in warnings:
            print(f"Warning: {w}")
        return 0

    if args.command == "benchmark":
        sections: list[str] = []
        out_path = Path(args.out) if args.out else None

        try:
            if args.suite in ("cases", "all"):
                from reviewgraph.benchmark.cases_eval import run_cases_benchmark

                cases_dir = Path(args.cases_dir) if args.cases_dir else _find_default_cases_dir()
                cases_out = out_path if args.suite == "cases" else (
                    out_path.with_name(out_path.stem + "_cases.md") if out_path else None
                )
                cases_res = run_cases_benchmark(cases_dir, out_md=cases_out)
                sections.append(cases_res["markdown"])

            if args.suite in ("performance", "all"):
                from reviewgraph.benchmark.performance import run_performance_benchmark

                perf_out = out_path if args.suite == "performance" else None
                perf_res = run_performance_benchmark(
                    out_md=perf_out,
                    quick=args.quick,
                    repeats=args.repeats,
                    warmup=args.warmup,
                )
                sections.append(perf_res["markdown"])

            if args.suite in ("llm-replay", "all"):
                from reviewgraph.benchmark.llm_replay import replay_saved_llm_responses

                llm_dir = Path(args.llm_eval_dir) if args.llm_eval_dir else _find_default_llm_eval_dir()
                if args.suite == "llm-replay" or llm_dir.exists():
                    replay_out = out_path if args.suite == "llm-replay" else None
                    replay_res = replay_saved_llm_responses(llm_dir, out_md=replay_out)
                    sections.append(replay_res["markdown"])
        except (GraphValidationError, ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        combined = "\n\n---\n\n".join(sections)
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(combined, encoding="utf-8")
            print(f"Benchmark report saved to: {out_path}")
        else:
            print(combined)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
