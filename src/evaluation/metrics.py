"""Verification evaluation metrics computation."""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from ..feedback.feedback_loop import VerificationOutcome


@dataclass
class BenchmarkMetrics:
    total_designs: int
    passed_designs: int
    pass_at_1: float
    pass_at_k: float
    syntax_validity_rate: float
    repair_success_rate: float
    avg_iterations_to_success: float
    total_time_seconds: float
    avg_toggle_coverage: Optional[float] = None

    def to_dict(self) -> dict:
        from dataclasses import asdict
        return asdict(self)

    def format_table(self) -> str:
        lines = [
            "+--------------------------------------+---------------+",
            "| Metric                               | Value         |",
            "+--------------------------------------+---------------+",
            f"| Total Benchmark Designs Tested       | {self.total_designs:<13} |",
            f"| Total Designs Successfully Verified  | {self.passed_designs:<13} |",
            f"| Pass@1 (Zero-Shot Initial Pass)      | {self.pass_at_1 * 100:>6.1f}%       |",
            f"| Pass@k (With Automated Feedback)     | {self.pass_at_k * 100:>6.1f}%       |",
            f"| Syntax Validity Rate (SVR)           | {self.syntax_validity_rate * 100:>6.1f}%       |",
            (f"| Feedback Repair Success Rate         | {self.repair_success_rate * 100:>6.1f}%       |"
             if self.repair_success_rate is not None else
             "| Feedback Repair Success Rate         |    n/a        |"),
            f"| Avg Iterations to Success (ITS)      | {self.avg_iterations_to_success:>6.2f}        |",
            (f"| Avg Toggle Coverage (passing TBs)    | {self.avg_toggle_coverage:>6.1f}%       |"
             if self.avg_toggle_coverage is not None else
             "| Avg Toggle Coverage (passing TBs)    |    n/a        |"),
            f"| Total Execution Time (seconds)       | {self.total_time_seconds:>6.2f}s       |",
            "+--------------------------------------+---------------+",
        ]
        return "\n".join(lines)


class MetricsCalculator:
    """Calculates verification benchmark metrics across outcomes."""

    @staticmethod
    def compute(outcomes: List[VerificationOutcome]) -> BenchmarkMetrics:
        if not outcomes:
            return BenchmarkMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        total = len(outcomes)
        passed = sum(1 for o in outcomes if o.success)

        # Pass@1: Passed on iteration 1
        pass_1_count = sum(1 for o in outcomes if o.success and o.total_iterations == 1)
        pass_at_1 = pass_1_count / total

        # Pass@k: Passed within total allowed iterations
        pass_at_k = passed / total

        # SVR: Attempt 1 compiled successfully and reached runtime simulation or passed
        valid_syntax_count = sum(
            1 for o in outcomes
            if len(o.history) > 0 and o.history[0].stage in ("RUNTIME", "PASSED")
        )
        syntax_validity_rate = valid_syntax_count / total

        # Repair success: Of those that failed iteration 1, how many ended up passing?
        initial_failed = [o for o in outcomes if len(o.history) > 0 and not o.history[0].success]
        if initial_failed:
            repaired_count = sum(1 for o in initial_failed if o.success)
            repair_success_rate = repaired_count / len(initial_failed)
        else:
            repair_success_rate = None  # nothing needed repair; 100% would be misleading

        # Avg iterations to success (only for passed designs)
        passed_outcomes = [o for o in outcomes if o.success]
        if passed_outcomes:
            avg_its = sum(o.total_iterations for o in passed_outcomes) / len(passed_outcomes)
        else:
            avg_its = 0.0

        total_time = sum(o.total_duration for o in outcomes)
        covs = [o.toggle_coverage for o in passed_outcomes if getattr(o, "toggle_coverage", None) is not None]
        avg_cov = sum(covs) / len(covs) if covs else None

        return BenchmarkMetrics(
            total_designs=total,
            passed_designs=passed,
            pass_at_1=pass_at_1,
            pass_at_k=pass_at_k,
            syntax_validity_rate=syntax_validity_rate,
            repair_success_rate=repair_success_rate,
            avg_iterations_to_success=avg_its,
            total_time_seconds=total_time,
            avg_toggle_coverage=avg_cov,
        )
