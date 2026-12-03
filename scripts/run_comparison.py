"""Baseline comparison: run the local model and cloud chatbots on the same RTL
benchmarks, through the same feedback loop, and write a comparison report.

Examples (Windows, from the project folder):

  # Local model (offline) + reference template generator
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --contenders local-qwen-1.5b,template-mock

  # ChatGPT / Claude / Gemini through their APIs (keys only in environment variables)
  $env:OPENAI_API_KEY = "sk-..."
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --contenders chatgpt-api

  # ChatGPT website without an API key (copy-paste; rerun after saving each answer)
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --contenders chatgpt-web
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --contenders chatgpt-web --interactive

  # Rebuild the report from saved runs only
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --report-only

  # Show the generated bug set (mutants) for each design
  .venv\\Scripts\\python.exe scripts\\run_comparison.py --list-mutants
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import yaml  # noqa: E402

from comparison.runner import run_contender  # noqa: E402
from comparison.report import write_reports  # noqa: E402
from comparison.mutation import load_or_build_mutants  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Compare the local LLM pipeline with cloud chatbots.")
    ap.add_argument("--contenders", default="template-mock",
                    help="Comma-separated names from comparison/contenders.yaml, or 'all'.")
    ap.add_argument("--config", default=str(PROJECT_ROOT / "comparison" / "contenders.yaml"))
    ap.add_argument("--benchmarks-dir", default=str(PROJECT_ROOT / "data" / "rtl_benchmarks"))
    ap.add_argument("--designs", default="", help="Optional comma-separated design file stems to run.")
    ap.add_argument("--max-retries", type=int, default=3, help="Feedback repair attempts (same for everyone).")
    ap.add_argument("--out", default=str(PROJECT_ROOT / "results" / "comparison"))
    ap.add_argument("--interactive", action="store_true", help="Manual mode: paste answers in the terminal.")
    ap.add_argument("--fresh", action="store_true", help="Ignore cached API responses and call the API again.")
    ap.add_argument("--no-mutants", action="store_true", help="Skip the bug-detection (mutation) scoring.")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--list-contenders", action="store_true")
    ap.add_argument("--list-mutants", action="store_true")
    args = ap.parse_args()

    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    specs = {c["name"]: c for c in cfg["contenders"]}

    if args.list_contenders:
        for c in cfg["contenders"]:
            print(f"{c['name']:<18} {c['provider']:<10} {c.get('model', ''):<36} {c.get('label', '')}")
        return 0

    rtl_files = sorted(list(Path(args.benchmarks_dir).glob("**/*.v")) + list(Path(args.benchmarks_dir).glob("**/*.sv")))
    if args.designs:
        wanted = {d.strip() for d in args.designs.split(",") if d.strip()}
        rtl_files = [f for f in rtl_files if f.stem in wanted]
    if not rtl_files:
        print("No RTL files found.")
        return 1

    if args.list_mutants:
        for f in rtl_files:
            ms = load_or_build_mutants(f, out_root / "mutants")
            print(f"\n{f.stem}: {len(ms)} behaviour-changing bugs")
            for m in ms:
                print(f"  {m.rule:<12} line {m.line_no:<4} {m.mutated_line}")
        return 0

    if not args.report_only:
        names = list(specs) if args.contenders == "all" else [n.strip() for n in args.contenders.split(",") if n.strip()]
        unknown = [n for n in names if n not in specs]
        if unknown:
            print(f"Unknown contender(s): {', '.join(unknown)}. Use --list-contenders.")
            return 1
        print(f"Designs: {', '.join(f.stem for f in rtl_files)}  |  retry budget: {args.max_retries}")
        for n in names:
            print(f"\n=== {specs[n].get('label', n)} ===")
            try:
                run_contender(specs[n], rtl_files, out_root, args.max_retries,
                              interactive=args.interactive, fresh=args.fresh, mutants=not args.no_mutants)
            except Exception as exc:  # keep going with the other contenders
                print(f"  ! {n} could not run: {exc}")

    md = write_reports(out_root)
    print(f"\nReport written: {md}")
    print(f"HTML version:   {out_root / 'comparison_report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
