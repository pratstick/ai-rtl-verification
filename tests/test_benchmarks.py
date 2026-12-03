"""Unit tests for metrics calculation and benchmark evaluator."""

from src.feedback.feedback_loop import VerificationOutcome, IterationRecord
from src.evaluation.metrics import MetricsCalculator


def test_metrics_calculator():
    # Outcome 1: Passed on iteration 1
    o1 = VerificationOutcome(
        module_name="alu",
        success=True,
        total_iterations=1,
        final_stage="PASSED",
        history=[IterationRecord(1, "PASSED", True, "code", "", None, 0.5)],
        total_duration=0.5
    )

    # Outcome 2: Failed iter 1, passed on iter 2
    o2 = VerificationOutcome(
        module_name="fsm",
        success=True,
        total_iterations=2,
        final_stage="PASSED",
        history=[
            IterationRecord(1, "COMPILE", False, "code_bug", "syntax error", None, 0.4),
            IterationRecord(2, "PASSED", True, "code_fixed", "", None, 0.6)
        ],
        total_duration=1.0
    )

    metrics = MetricsCalculator.compute([o1, o2])
    assert metrics.total_designs == 2
    assert metrics.passed_designs == 2
    assert metrics.pass_at_1 == 0.5  # 1 of 2 passed on iter 1
    assert metrics.pass_at_k == 1.0  # 2 of 2 passed eventually
    assert metrics.repair_success_rate == 1.0  # The one that failed iter 1 was repaired
    assert metrics.avg_iterations_to_success == 1.5

    table_str = metrics.format_table()
    assert "Pass@1" in table_str
    assert "Pass@k" in table_str


def test_metrics_calculator_syntax_validity_excludes_generation_failures():
    # An outcome that failed in GENERATION stage (e.g. truncated output)
    o_gen_fail = VerificationOutcome(
        module_name="alu",
        success=False,
        total_iterations=1,
        final_stage="GENERATION",
        history=[IterationRecord(1, "GENERATION", False, "truncated", "Unterminated module", None, 0.2)],
        total_duration=0.2
    )
    metrics = MetricsCalculator.compute([o_gen_fail])
    assert metrics.syntax_validity_rate == 0.0

