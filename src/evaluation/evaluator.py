"""Batch evaluator for running benchmarks across RTL design files."""

from __future__ import annotations
from pathlib import Path
from typing import List, Optional
from ..feedback.feedback_loop import FeedbackLoop, VerificationOutcome
from ..generator.model_loader import BaseLLMBackend, get_model_backend
from ..simulator.iverilog_runner import IverilogRunner
from .metrics import MetricsCalculator, BenchmarkMetrics


class BenchmarkEvaluator:
    """Evaluates an RTL verification engine across an entire benchmark test suite."""

    def __init__(
        self,
        model_backend: BaseLLMBackend,
        simulator: Optional[IverilogRunner] = None,
        max_retries: int = 3,
        coverage_target: float = 0.0,
    ):
        self.feedback_loop = FeedbackLoop(
            model_backend=model_backend,
            simulator_runner=simulator,
            max_retries=max_retries,
            coverage_target=coverage_target,
        )

    def evaluate_directory(self, benchmark_dir: str | Path) -> tuple[List[VerificationOutcome], BenchmarkMetrics]:
        bench_path = Path(benchmark_dir)
        rtl_files = sorted(list(bench_path.glob("**/*.v")) + list(bench_path.glob("**/*.sv")))

        print(f"Discovered {len(rtl_files)} RTL benchmark files in {benchmark_dir}.")
        outcomes: List[VerificationOutcome] = []

        for idx, rfile in enumerate(rtl_files, 1):
            print(f"\n[{idx}/{len(rtl_files)}] Evaluating: {rfile.name}...")
            code = rfile.read_text(encoding="utf-8")
            try:
                outcome = self.feedback_loop.run(code)
            except Exception as exc:  # one bad design must not abort the whole benchmark
                from ..feedback.feedback_loop import IterationRecord
                outcome = VerificationOutcome(
                    module_name=rfile.stem, success=False, total_iterations=0, final_stage="ERROR",
                    history=[IterationRecord(0, "ERROR", False, "", str(exc))],
                )
            outcomes.append(outcome)
            print(f"  Result: {outcome.summary()}")

        metrics = MetricsCalculator.compute(outcomes)
        return outcomes, metrics
