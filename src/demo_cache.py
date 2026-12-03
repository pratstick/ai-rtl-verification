"""Cache of real (non-mock) verification runs for instant, clearly-labelled replay.

Every live Local-LLM run from the dashboard (or scripts/prepare_demo.py) is
stored under results/demo_cache/.  For each RTL source the cache keeps the
best real outcome: a pass beats a fail, then higher toggle coverage, then
more checks.  Replays are always returned with ``cached: true`` and the time
and model of the original run, so nothing is presented as live when it isn't.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Optional

CACHE_DIR = Path(__file__).resolve().parent.parent / "results" / "demo_cache"


def rtl_key(rtl_code: str) -> str:
    normalized = "\n".join(line.rstrip() for line in rtl_code.strip().replace("\r\n", "\n").splitlines())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _path(rtl_code: str) -> Path:
    return CACHE_DIR / f"{rtl_key(rtl_code)}.json"


def _score(res: dict) -> tuple:
    cov = (res.get("coverage") or {}).get("toggle_coverage_percent") or 0.0
    checks = len(re.findall(r"\$(?:error|fatal)\b", res.get("final_code") or ""))
    return (1 if res.get("success") else 0, cov, checks)


def load(rtl_code: str) -> Optional[dict]:
    p = _path(rtl_code)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(rtl_code: str, result: dict, model: str) -> bool:
    """Store a real run if it beats the cached one. Returns True if stored."""
    entry = dict(result)
    entry.pop("cached", None)
    entry["cached_model"] = model
    entry["cached_at"] = time.strftime("%Y-%m-%d %H:%M")
    old = load(rtl_code)
    if old and _score(old) >= _score(entry):
        return False
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _path(rtl_code).write_text(json.dumps(entry, indent=1), encoding="utf-8")
    return True


def summary() -> dict:
    """module name -> {success, cached_at, model} for every cached design."""
    out = {}
    if CACHE_DIR.exists():
        for p in CACHE_DIR.glob("*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out[d.get("module_name", p.stem)] = {
                "success": d.get("success"), "cached_at": d.get("cached_at"), "model": d.get("cached_model"),
            }
    return out


def outcome_to_dict(outcome, backend_name: str, model_id: str) -> dict:
    """The JSON shape /api/verify returns for a VerificationOutcome."""
    history = []
    for h in outcome.history:
        history.append({
            "iteration": h.iteration,
            "stage": h.stage,
            "success": h.success,
            "error_message": h.error_message,
            "diagnostic": h.diagnostic.actionable_advice if h.diagnostic else None,
            "duration": round(h.duration, 3),
            "gen_duration": round(getattr(h, "gen_duration", 0.0), 3),
            "sim_duration": round(getattr(h, "sim_duration", 0.0), 3),
            "stdout": h.stdout,
            "command_run": h.command_run,
            "coverage": h.coverage,
        })
    real = backend_name != "mock"
    return {
        "module_name": outcome.module_name,
        "success": outcome.success,
        "total_iterations": outcome.total_iterations,
        "final_stage": outcome.final_stage,
        "total_duration": round(outcome.total_duration, 2),
        "is_real_neural_run": real,
        "backend": backend_name,
        "model": model_id if real else "template",
        "coverage": outcome.coverage,
        "cached": False,
        "history": history,
        "final_code": outcome.final_code,
    }
