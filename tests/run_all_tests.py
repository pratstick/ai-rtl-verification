"""Standard-library test runner (no pytest needed): discovers every test_* function in tests/."""

from __future__ import annotations
import importlib
import inspect
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class _Skip(Exception):
    pass


def _call(fn):
    params = inspect.signature(fn).parameters
    kwargs = {}
    if "tmp_path" in params:
        kwargs["tmp_path"] = Path(tempfile.mkdtemp())
    if "parser" in params:
        from src.analyzer.rtl_parser import RTLParser
        kwargs["parser"] = RTLParser()
    if "prioritizer" in params:
        from src.analyzer.prioritizer import RTLPrioritizer
        kwargs["prioritizer"] = RTLPrioritizer()
    for name, p in params.items():
        if name not in kwargs and p.default is inspect.Parameter.empty:
            raise _Skip(f"needs pytest fixture '{name}'")
    fn(**kwargs)


def run_tests():
    try:
        import pytest  # preferred: supports fixtures used by every test module
        sys.exit(pytest.main([str(PROJECT_ROOT / "tests"), "-q"]))
    except ImportError:
        pass
    passed = failed = skipped = 0
    print("=" * 60)
    print(" RUNNING SYSTEM TEST SUITE")
    print("=" * 60)
    for path in sorted((PROJECT_ROOT / "tests").glob("test_*.py")):
        module = importlib.import_module(f"tests.{path.stem}")
        for name, fn in inspect.getmembers(module, inspect.isfunction):
            if not name.startswith("test_") or fn.__module__ != module.__name__:
                continue
            try:
                _call(fn)
                print(f"  [PASS] {path.stem}.{name}")
                passed += 1
            except _Skip as e:
                print(f"  [SKIP] {path.stem}.{name}: {e} (install pytest)")
                skipped += 1
            except Exception as e:
                print(f"  [FAIL] {path.stem}.{name}: {e}")
                failed += 1
    print("=" * 60)
    print(f"Summary: {passed} passed, {failed} failed, {skipped} skipped.")
    print("=" * 60)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
