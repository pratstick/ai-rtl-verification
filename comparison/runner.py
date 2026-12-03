"""Runs every contender through the project's feedback loop and scores it."""

from __future__ import annotations

import hashlib
import os
import json
import platform
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from src.analyzer.rtl_parser import RTLParser
from src.feedback.feedback_loop import FeedbackLoop, VerificationOutcome
from src.generator.model_loader import BaseLLMBackend
from src.simulator.iverilog_runner import IverilogRunner

from .backends import ManualBackend, ManualResponsePending, build_backend
from .mutation import load_or_build_mutants, score_testbench

CACHED_PROVIDERS = {"openai", "anthropic", "gemini", "compat"}


@dataclass
class CallRecord:
    call: int
    latency_s: Optional[float]
    input_tokens: int = 0
    output_tokens: int = 0
    response_chars: int = 0
    cached: bool = False


class RecordingBackend(BaseLLMBackend):
    """Wraps a backend: measures latency per call and (for paid APIs) caches
    responses on disk so re-running the report never re-bills you."""

    def __init__(self, inner: BaseLLMBackend, cache_dir: Optional[Path], use_cache: bool):
        self.inner = inner
        self.cache_dir = cache_dir
        self.use_cache = use_cache and cache_dir is not None
        self.calls: List[CallRecord] = []
        self.pending: Optional[str] = None

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        n = len(self.calls) + 1
        key = hashlib.sha256(((system_prompt or "") + "\x00" + prompt).encode()).hexdigest()[:16]
        if self.use_cache:
            meta_f = self.cache_dir / f"call_{n:02d}_meta.json"
            resp_f = self.cache_dir / f"call_{n:02d}_response.md"
            if meta_f.exists() and resp_f.exists():
                meta = json.loads(meta_f.read_text(encoding="utf-8"))
                if meta.get("prompt_key") == key:
                    text = resp_f.read_text(encoding="utf-8")
                    self.calls.append(CallRecord(n, meta.get("latency_s"), meta.get("input_tokens", 0),
                                                 meta.get("output_tokens", 0), len(text), cached=True))
                    return text
        t0 = time.perf_counter()
        try:
            text = self.inner.generate(prompt, system_prompt=system_prompt)
        except ManualResponsePending as e:
            self.pending = str(e)
            raise
        latency = time.perf_counter() - t0
        if isinstance(self.inner, ManualBackend):
            latency = self.inner.last_reported_latency  # None unless the user typed it
        usage = getattr(self.inner, "last_usage", {}) or {}
        rec = CallRecord(n, latency, usage.get("input_tokens", 0), usage.get("output_tokens", 0), len(text))
        self.calls.append(rec)
        if self.use_cache:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / f"call_{n:02d}_prompt.md").write_text(
                f"{system_prompt or ''}\n\n---\n\n{prompt}", encoding="utf-8")
            (self.cache_dir / f"call_{n:02d}_response.md").write_text(text, encoding="utf-8")
            (self.cache_dir / f"call_{n:02d}_meta.json").write_text(json.dumps(
                {"prompt_key": key, "latency_s": latency, "input_tokens": rec.input_tokens,
                 "output_tokens": rec.output_tokens}), encoding="utf-8")
        return text


@dataclass
class DesignResult:
    design: str
    status: str                      # passed | failed | pending | error
    iterations: int = 0
    first_attempt_stage: str = ""
    final_stage: str = ""
    final_error: str = ""
    calls: List[Dict] = field(default_factory=list)
    gen_latency_total_s: Optional[float] = None
    wall_time_s: float = 0.0
    mutation: Optional[Dict] = None
    mutants_total: int = 0
    testbench_file: str = ""


def _hardware_summary() -> Dict:
    info = {"os": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
            "cpu": platform.processor() or platform.machine()}
    try:
        import torch  # noqa
        if torch.cuda.is_available():
            info["gpu"] = torch.cuda.get_device_name(0)
    except Exception:
        pass
    return info


def run_contender(spec: Dict, rtl_files: List[Path], out_root: Path, max_retries: int,
                  interactive: bool = False, fresh: bool = False, mutants: bool = True) -> Dict:
    name = spec["name"]
    provider = spec["provider"].lower()
    manual_root = out_root / "manual"
    backend = build_backend(spec, manual_root, interactive=interactive)
    env = spec.get("api_key_env") or {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
                                       "gemini": "GEMINI_API_KEY"}.get(provider)
    if provider in CACHED_PROVIDERS and env and not os.environ.get(env):
        cached = (out_root / "responses" / name).exists()
        if not cached:
            raise RuntimeError(f"{env} is not set. Set it in your terminal first, or use a *-web (manual) contender.")
    sim = IverilogRunner(timeout=30)
    if not sim.is_available():
        raise RuntimeError("Icarus Verilog not found. Install it first (see README).")

    results: List[DesignResult] = []
    for rtl in rtl_files:
        code = rtl.read_text(encoding="utf-8")
        mod = RTLParser().parse(code).name
        if isinstance(backend, ManualBackend):
            backend.set_workdir(manual_root / name / mod)
        cache_dir = out_root / "responses" / name / mod
        rec = RecordingBackend(backend, cache_dir, use_cache=(provider in CACHED_PROVIDERS and not fresh))
        loop = FeedbackLoop(model_backend=rec, simulator_runner=sim, max_retries=max_retries)

        print(f"  [{name}] {mod} ...", flush=True)
        t0 = time.perf_counter()
        outcome: VerificationOutcome = loop.run(code)
        wall = time.perf_counter() - t0

        dr = DesignResult(design=mod, status="passed" if outcome.success else "failed",
                          iterations=outcome.total_iterations, final_stage=outcome.final_stage,
                          wall_time_s=round(wall, 3))
        dr.calls = [asdict(c) for c in rec.calls]
        lat = [c.latency_s for c in rec.calls]
        dr.gen_latency_total_s = round(sum(lat), 3) if lat and all(x is not None for x in lat) else None
        if outcome.history:
            dr.first_attempt_stage = outcome.history[0].stage
            if not outcome.success:
                dr.final_error = (outcome.history[-1].error_message or "")[:400]

        if rec.pending:
            dr.status = "pending"
            try:
                shown = Path(rec.pending).resolve().relative_to(out_root.resolve().parent.parent)
            except ValueError:
                shown = Path(rec.pending)
            dr.final_error = f"Waiting for manual response file: {shown}"
            print(f"     -> waiting for you to save {rec.pending}")
        elif outcome.final_stage == "GENERATION" and not outcome.success and outcome.history \
                and outcome.history[-1].iteration == 0:
            dr.status = "error"   # backend could not be called at all (no key, network...)
            print(f"     -> backend error: {dr.final_error[:160]}")
        else:
            tb_dir = out_root / "testbenches" / name
            tb_dir.mkdir(parents=True, exist_ok=True)
            tb_path = tb_dir / f"tb_{mod}.sv"
            tb_path.write_text(outcome.final_code or "", encoding="utf-8")
            dr.testbench_file = str(tb_path.relative_to(out_root))
            if mutants:
                ms = load_or_build_mutants(rtl, out_root / "mutants")
                dr.mutants_total = len(ms)
            if outcome.success and mutants:
                dr.mutation = score_testbench(mod, outcome.final_code, ms).to_dict()
            m = dr.mutation
            print(f"     -> {dr.status.upper()} in {dr.iterations} iteration(s)"
                  + (f", bugs caught {m['killed']}/{m['valid_mutants']}" if m else ""))
        results.append(dr)

    payload = {
        "contender": name,
        "label": spec.get("label", name),
        "provider": provider,
        "model": spec.get("model", ""),
        "deployment": spec.get("deployment", {}),
        "max_retries": max_retries,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware": (_hardware_summary() if provider in ("hf", "ollama", "mock")
                     else {"note": "n/a (pre-written)"} if provider == "files" else {"note": "provider's servers"}),
        "designs": [asdict(r) for r in results],
    }
    runs = out_root / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{name}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload
