"""Seed the dashboard's replay cache with real local-LLM runs before a demo.

Runs every benchmark design through the full generate -> simulate -> repair
loop with a local Ollama model, several times, and keeps the best *real*
result per design in results/demo_cache/ (a pass beats a fail, then coverage,
then number of checks).  Nothing is invented: a design that never verifies is
cached as a failure and replayed as one.

    .venv\\Scripts\\python.exe scripts\\prepare_demo.py
    .venv\\Scripts\\python.exe scripts\\prepare_demo.py --attempts 5 --models qwen2.5-coder:1.5b qwen2.5-coder:3b
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src import demo_cache  # noqa: E402
from src.feedback.feedback_loop import FeedbackLoop  # noqa: E402
from src.generator.model_loader import OllamaBackend, get_model_backend  # noqa: E402
from src.simulator.iverilog_runner import IverilogRunner  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=["qwen2.5-coder:1.5b"], help="Ollama tags to try")
    ap.add_argument("--attempts", type=int, default=3, help="runs per design per model")
    ap.add_argument("--retries", type=int, default=3, help="repair iterations per run")
    ap.add_argument("--only", nargs="*", default=None, help="design names to run (default: all)")
    args = ap.parse_args()

    sim = IverilogRunner()
    if not sim.is_available():
        print("[X] iverilog not found on PATH")
        return 1

    designs = sorted((PROJECT_ROOT / "data" / "rtl_benchmarks").rglob("*.v"))
    if args.only:
        designs = [d for d in designs if d.stem in args.only]

    for model in args.models:
        if not OllamaBackend(model_name=model).is_available():
            print(f"[!] Ollama model {model} is not available (is `ollama serve` running?). Skipping.")
            continue
        for path in designs:
            rtl = path.read_text(encoding="utf-8")
            for attempt in range(1, args.attempts + 1):
                backend = get_model_backend(backend_type="ollama", model_id=model)
                loop = FeedbackLoop(model_backend=backend, simulator_runner=sim, max_retries=args.retries)
                t0 = time.time()
                try:
                    outcome = loop.run(rtl)
                except Exception as exc:  # keep going; one bad run shouldn't stop the batch
                    print(f"  {path.stem:<26} {model:<20} try {attempt}: error {exc}")
                    continue
                res = demo_cache.outcome_to_dict(outcome, "ollama", model)
                stored = demo_cache.save(rtl, res, model)
                cov = (outcome.coverage or {}).get("toggle_coverage_percent")
                print(f"  {path.stem:<26} {model:<20} try {attempt}: "
                      f"{'PASS' if outcome.success else 'fail'}  iters={outcome.total_iterations}  "
                      f"cov={cov if cov is not None else '-'}%  {time.time() - t0:.1f}s"
                      f"{'  (cached)' if stored else ''}")
                if outcome.success and attempt >= 2:
                    break  # a pass plus one more try for a better one is enough

    print("\nReplay cache now holds:")
    for name, info in sorted(demo_cache.summary().items()):
        print(f"  {name:<26} {'verified' if info['success'] else 'not verified':<13} {info['model']}  {info['cached_at']}")
    print(f"\nCache folder: {demo_cache.CACHE_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
