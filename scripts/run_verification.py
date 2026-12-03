"""User-facing CLI runner for AI-assisted RTL verification with automated feedback."""

from __future__ import annotations
import argparse
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.analyzer.rtl_parser import RTLParser
from src.analyzer.prioritizer import RTLPrioritizer
from src.generator.model_loader import get_model_backend
from src.simulator.iverilog_runner import IverilogRunner
from src.feedback.feedback_loop import FeedbackLoop
from src.cli_common import add_backend_args, build_backend, build_simulator, preflight


def main():
    parser = argparse.ArgumentParser(
        description="AI-Assisted RTL Verification with Automated Feedback"
    )
    parser.add_argument(
        "--rtl",
        type=str,
        required=True,
        help="Path to the RTL source file (.v or .sv)"
    )
    add_backend_args(parser)
    parser.add_argument(
        "--output-tb",
        type=str,
        default=None,
        help="Optional path to save final verified testbench"
    )

    args = parser.parse_args()

    rtl_path = Path(args.rtl)
    if not rtl_path.exists():
        print(f"[ERROR] RTL file not found: {args.rtl}")
        sys.exit(1)

    rtl_code = rtl_path.read_text(encoding="utf-8")

    print("=" * 70)
    print(" AI-ASSISTED RTL VERIFICATION SYSTEM")
    print(" Title: AI-Assisted RTL Verification Using Local LLMs with Automated Feedback")
    print("=" * 70)
    print(f"Target RTL Design: {rtl_path.name}")
    print(f"LLM Backend:       {args.backend.upper()}")
    if args.backend != "mock":
        print(f"Model:             {args.model_id}" + (f" ({args.quantization})" if args.backend == "hf" else ""))
    print(f"Simulator:         {args.simulator}")
    print(f"Max Retries:       {args.max_retries}")
    print("-" * 70)

    # 1. RTL Parsing & Prioritization
    print("\n[Step 1] Analyzing RTL Structure & Prioritizing Verification Targets...")
    parser_inst = RTLParser()
    mod_info = parser_inst.parse(rtl_code)
    prioritizer = RTLPrioritizer()
    spec = prioritizer.analyze(mod_info)

    print(f" -> Detected Module: {mod_info.name}")
    print(f" -> Clock Signal:    {mod_info.clk_signal or 'None'}")
    print(f" -> Reset Signal:    " + (f"{mod_info.rst_signal} (Active {'Low' if mod_info.rst_active_low else 'High'})" if mod_info.rst_signal else "None"))
    print(f" -> Criticality:     {spec.overall_priority_score:.1f}/10.0")
    print(f" -> Prioritized Verification Targets ({len(spec.targets)}):")
    for t in spec.targets:
        print(f"    * [{t.category}] {t.target_name} (Priority {t.priority_score:.1f})")

    # 2. Backend and simulator
    print(f"\n[Step 2] Initializing Model Backend ({args.backend})...")
    model_backend = build_backend(args)
    sim_runner = build_simulator(args)
    problems = preflight(args, model_backend, sim_runner)
    if problems:
        for prob in problems:
            print(f"[ERROR] {prob}")
        sys.exit(2)

    # 4. Feedback Loop Execution
    print(f"\n[Step 3] Running Automated Verification & Feedback Loop...")
    loop = FeedbackLoop(
        model_backend=model_backend,
        simulator_runner=sim_runner,
        max_retries=args.max_retries,
        coverage_target=args.coverage_target,
        log=lambda msg: print(f" -> {msg}", flush=True),
    )

    outcome = loop.run(rtl_code)

    # 5. Display Iteration History
    print("\n" + "=" * 70)
    print(" VERIFICATION RESULTS & ITERATION HISTORY")
    print("=" * 70)
    for record in outcome.history:
        status_tag = "[PASSED]" if record.success else f"[FAILED ({record.stage})]"
        print(f" Iteration {record.iteration}: {status_tag} in {record.duration:.2f}s")
        if not record.success:
            first_lines = "\n".join(record.error_message.strip().splitlines()[:3])
            print(f"   Error: {first_lines}")
            if record.diagnostic:
                print(f"   Hint:  {record.diagnostic.actionable_advice}")

    print("-" * 70)
    print(outcome.summary())
    if outcome.coverage and outcome.coverage.get("untoggled_signals"):
        print("Untoggled DUT signals: " + ", ".join(outcome.coverage["untoggled_signals"][:12]))
    print("=" * 70)

    # 6. Save Final Testbench
    if args.output_tb:
        out_file = Path(args.output_tb)
    else:
        out_file = PROJECT_ROOT / "results" / f"tb_{mod_info.name}.sv"

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(outcome.final_code, encoding="utf-8")
    print(f"\nSaved final generated verification testbench to: {out_file}")

    if outcome.success:
        print("\nVerification completed successfully!")
        sys.exit(0)
    else:
        print("\nVerification failed after maximum retry attempts.")
        sys.exit(1)


if __name__ == "__main__":
    main()
