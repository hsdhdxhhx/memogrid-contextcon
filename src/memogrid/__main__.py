"""CLI entrypoint for MemoGrid (`python -m memogrid`)."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
from pathlib import Path
from typing import List, Optional

from .benchmark import BenchmarkRunner
from .meko_client import MekoConfig
from .presentation import generate_presentation_pdf


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _cmd_benchmark(args: argparse.Namespace) -> int:
    root = _project_root()
    results_dir = Path(args.results_dir) if args.results_dir else root / "results"
    web_dir = Path(args.web_dir) if args.web_dir else root / "web"

    config = MekoConfig.from_env(root / ".env")
    runner = BenchmarkRunner(config=config)
    report = runner.run(results_dir=results_dir, web_dir=web_dir)

    b = report.baseline_summary
    m = report.meko_summary
    print("=== MemoGrid 15-Task Benchmark Complete ===")
    print(f"Engine Mode       : {report.engine_mode} (Datapack: {report.datapack_id})")
    print(f"Baseline Tokens   : {b.total_tokens:,} ({b.avg_tokens_per_task:,.1f}/task)")
    print(f"Meko Tokens       : {m.total_tokens:,} ({m.avg_tokens_per_task:,.1f}/task)")
    print(f"Token Reduction   : -{report.token_reduction_pct:.2f}% (Prompt: -{report.prompt_token_reduction_pct:.2f}%)")
    print(f"Cost Savings      : ${report.cost_savings_usd:.4f} (-{report.cost_reduction_pct:.2f}%)")
    print(f"Latency Reduction : -{report.latency_reduction_pct:.2f}%")
    print(f"Avg Quality Score : {b.avg_quality_score:.4f} -> {m.avg_quality_score:.4f} (+{report.quality_delta:.4f})")
    print(f"Learning Reuses   : {m.learning_reuse_hits} / {report.task_count} tasks")
    print(f"Reports Exported  : {results_dir / 'benchmark_report.json'}, {results_dir / 'benchmark_report.md'}")

    if not args.skip_deck:
        deck_path = root / "docs" / "MemoGrid_Presentation.pdf"
        generate_presentation_pdf(report.to_dict(), deck_path)
        print(f"Presentation PDF  : {deck_path}")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    root = _project_root()
    report_path = root / "results" / "benchmark_report.json"
    if not report_path.is_file():
        print("No benchmark report found. Run `python -m memogrid benchmark` first.", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    traces = [
        t
        for t in data["decision_traces"]
        if t["task_id"].upper() == args.task.upper() and t["mode"] == args.mode
    ]
    if not traces:
        print(f"Trace not found for task={args.task} mode={args.mode}", file=sys.stderr)
        return 1
    tr = traces[0]
    print(f"=== 60-Second Decision Trace: {tr['trace_id']} ===")
    print(f"Task    : {tr['task_id']} — {tr['task_title']}")
    print(f"Mode    : {tr['mode']} | Round {tr['round_num']} | Cluster: {tr['cluster']}")
    print(f"Tokens  : {tr['total_tokens']:,} (prompt={tr['total_prompt_tokens']:,}, completion={tr['total_completion_tokens']:,})")
    print(f"Cost    : ${tr['estimated_cost_usd']:.5f} | Latency: {tr['total_latency_ms']:.1f}ms | Quality: {tr['quality_score']:.3f}")
    print(f"Summary : {tr['explanation_60s']}\n")
    for s in tr["steps"]:
        refs = ", ".join(s["retrieved_ids"]) if s["retrieved_ids"] else "-"
        print(
            f"  [{s['step_index']}] {s['agent_name']} ({s['action']}) "
            f"| {s['total_tokens']:,} tok | {s['latency_ms']:.1f}ms | refs=[{refs}]"
        )
        print(f"      Rationale: {s['decision_rationale']}")
    return 0


def _cmd_generate_deck(args: argparse.Namespace) -> int:
    root = _project_root()
    report_path = root / "results" / "benchmark_report.json"
    if not report_path.is_file():
        print("Run `python -m memogrid benchmark` first to generate benchmark data.", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    out = Path(args.output) if args.output else root / "docs" / "MemoGrid_Presentation.pdf"
    generate_presentation_pdf(data, out)
    print(f"Generated presentation deck: {out}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    web_dir = _project_root() / "web"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"Serving MemoGrid Audit & Benchmark Dashboard at http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="memogrid",
        description="MemoGrid — Multi-Agent Token-Efficiency & Auditable Shared-Memory Benchmark Engine",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_bench = sub.add_parser("benchmark", help="Run the 15-task Baseline vs. Meko benchmark")
    p_bench.add_argument("--results-dir", default=None, help="Output directory for JSON/MD reports")
    p_bench.add_argument("--web-dir", default=None, help="Output directory for web/data.js")
    p_bench.add_argument("--skip-deck", action="store_true", help="Skip regenerating PDF deck")
    p_bench.set_defaults(func=_cmd_benchmark)

    p_insp = sub.add_parser("inspect", help="Inspect a 60-second decision trace in CLI")
    p_insp.add_argument("--task", required=True, help="Task ID, e.g. INC-201")
    p_insp.add_argument("--mode", choices=["meko", "baseline"], default="meko")
    p_insp.set_defaults(func=_cmd_inspect)

    p_deck = sub.add_parser("generate-deck", help="Generate docs/MemoGrid_Presentation.pdf")
    p_deck.add_argument("--output", default=None, help="Output PDF path")
    p_deck.set_defaults(func=_cmd_generate_deck)

    p_srv = sub.add_parser("serve", help="Serve the interactive web dashboard locally")
    p_srv.add_argument("--port", type=int, default=8080)
    p_srv.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
