"""Shared CLI options and builders for the verification scripts."""

from __future__ import annotations

import argparse

DEFAULT_MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"


def add_backend_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--backend", default="mock", choices=["mock", "hf", "ollama"],
                        help="mock (offline template), hf (Transformers on your GPU/CPU) or ollama (local Ollama server)")
    parser.add_argument("--model-id", default=DEFAULT_MODEL,
                        help="HF model id / local folder, or an Ollama tag such as qwen2.5-coder:1.5b")
    parser.add_argument("--quantization", default="none", choices=["4bit", "8bit", "none"],
                        help="HF only. 'none' (float16) is fastest for 1.5B models on a 4 GB GPU")
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    parser.add_argument("--temperature", type=float, default=0.0,
                        help="0 = greedy first attempt (reproducible); repairs always sample at >= 0.3")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--simulator", default="iverilog", choices=["iverilog", "verilator"])
    parser.add_argument("--max-retries", type=int, default=3, help="Repair iterations after the first attempt")
    parser.add_argument("--coverage-target", type=float, default=0.0,
                        help="If > 0, spend one extra iteration raising toggle coverage of a passing testbench to this %%")


def build_backend(args):
    from .generator.model_loader import get_model_backend
    return get_model_backend(
        backend_type=args.backend,
        model_id=args.model_id,
        quantization=args.quantization,
        max_new_tokens=args.max_new_tokens,
        temperature=args.temperature,
        base_url=args.ollama_url,
    )


def build_simulator(args):
    if args.simulator == "verilator":
        from .simulator.verilator_runner import VerilatorRunner
        return VerilatorRunner()
    from .simulator.iverilog_runner import IverilogRunner
    return IverilogRunner()


def preflight(args, backend, simulator) -> list:
    """Return human-readable problems that would make the run fail immediately."""
    problems = []
    if not simulator.is_available():
        problems.append(
            f"{args.simulator} was not found. Install Icarus Verilog (iverilog + vvp) and put it on PATH"
            if args.simulator == "iverilog" else "Verilator was not found on PATH"
        )
    if args.backend == "ollama" and hasattr(backend, "is_available") and not backend.is_available():
        problems.append(
            f"Ollama is not running at {args.ollama_url} or the model '{backend.model_name}' is not pulled. "
            f"Start Ollama and run: ollama pull {backend.model_name}"
        )
    return problems
