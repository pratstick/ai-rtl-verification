"""Batch benchmarking runner across all curated RTL designs."""

from __future__ import annotations
import argparse
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.generator.model_loader import get_model_backend
from src.simulator.iverilog_runner import IverilogRunner
from src.evaluation.evaluator import BenchmarkEvaluator
from src.cli_common import add_backend_args, build_backend, build_simulator, preflight


def main():
    parser = argparse.ArgumentParser(
        description="Run batch verification benchmarks on RTL designs"
    )
    parser.add_argument(
        "--benchmarks-dir",
        type=str,
        default=str(PROJECT_ROOT / "data" / "rtl_benchmarks"),
        help="Path to directory containing RTL designs"
    )
    add_backend_args(parser)
    parser.add_argument("--report", default=None,
                        help="Write per-design results as JSON (default results/benchmark_<backend>.json)")

    args = parser.parse_args()

    print("=" * 70)
    print(" HARDWARE VERIFICATION BENCHMARK SUITE")
    print("=" * 70)
    print(f"Benchmarks Directory: {args.benchmarks_dir}")
    print(f"Model Backend:        {args.backend.upper()}")
    print(f"Max Retries:          {args.max_retries}")
    print("=" * 70)

    model_backend = build_backend(args)
    sim_runner = build_simulator(args)
    problems = preflight(args, model_backend, sim_runner)
    if problems:
        for prob in problems:
            print(f"[ERROR] {prob}")
        sys.exit(2)
    evaluator = BenchmarkEvaluator(
        model_backend=model_backend,
        simulator=sim_runner,
        max_retries=args.max_retries,
        coverage_target=args.coverage_target,
    )

    outcomes, metrics = evaluator.evaluate_directory(args.benchmarks_dir)

    print("\n" + "=" * 70)
    print(" BENCHMARK EVALUATION METRICS REPORT")
    print("=" * 70)
    print(metrics.format_table())
    print("=" * 70)

    import json
    report_path = Path(args.report) if args.report else PROJECT_ROOT / "results" / f"benchmark_{args.backend}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "backend": args.backend,
        "model": args.model_id if args.backend != "mock" else "mock",
        "simulator": args.simulator,
        "max_retries": args.max_retries,
        "metrics": metrics.to_dict(),
        "designs": [
            {
                "module": o.module_name,
                "passed": o.success,
                "iterations": o.total_iterations,
                "passed_first_try": o.success and o.total_iterations == 1,
                "final_stage": o.final_stage,
                "seconds": round(o.total_duration, 2),
                "toggle_coverage_percent": o.toggle_coverage,
                "checks_in_final_tb": o.check_count,
                "stages": [h.stage for h in o.history],
                "last_error": (o.history[-1].error_message[:800] if o.history and not o.success else ""),
            }
            for o in outcomes
        ],
    }
    tb_dir = report_path.with_suffix("")
    tb_dir.mkdir(parents=True, exist_ok=True)
    for o in outcomes:
        (tb_dir / f"tb_{o.module_name}.sv").write_text(o.final_code or "", encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved JSON report to: {report_path}")
    print(f"Saved final testbenches to: {tb_dir}")


if __name__ == "__main__":
    main()
