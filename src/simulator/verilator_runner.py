"""Verilator simulation and linting runner."""

from __future__ import annotations
import os
import shutil
import subprocess
import time
import tempfile
from pathlib import Path
from typing import Optional, List
from .sim_result import SimulationResult


class VerilatorRunner:
    """Manages linting and assertion compilation using Verilator."""

    def __init__(
        self,
        verilator_path: Optional[str] = None,
        timeout: int = 180
    ):
        self.timeout = timeout
        self.verilator_bin = self._find_binary(verilator_path)

    def _find_binary(self, explicit_path: Optional[str]) -> Optional[str]:
        if explicit_path and shutil.which(explicit_path):
            return explicit_path

        found = shutil.which("verilator")
        if found:
            return found

        candidate_dirs = [
            r"C:\msys64\ucrt64\bin",
            r"C:\msys64\mingw64\bin",
            r"C:\msys64\usr\bin",
        ]
        for cdir in candidate_dirs:
            for bname in ["verilator_bin.exe", "verilator.exe"]:
                candidate = os.path.join(cdir, bname)
                if os.path.exists(candidate):
                    return candidate

        return None

    def is_available(self) -> bool:
        return self.verilator_bin is not None

    def lint_check(
        self,
        rtl_code: str,
        testbench_code: Optional[str] = None,
        extra_args: Optional[List[str]] = None
    ) -> SimulationResult:
        """Runs strict Verilator linting (--lint-only -Wall)."""
        if not self.is_available():
            return SimulationResult(
                success=False,
                stage="SETUP",
                error_message="Verilator binary was not found in PATH or MSYS2.",
            )

        start_time = time.time()
        extra_args = extra_args or []

        with tempfile.TemporaryDirectory() as tmpdir:
            rtl_path = Path(tmpdir) / "dut.sv"
            rtl_path.write_text(rtl_code, encoding="utf-8")
            cmd = [
                self.verilator_bin,
                "--lint-only",
                "-Wall",
                "-Wno-DECLFILENAME",
                str(rtl_path)
            ]

            if testbench_code:
                tb_path = Path(tmpdir) / "tb.sv"
                tb_path.write_text(testbench_code, encoding="utf-8")
                cmd.append(str(tb_path))

            cmd.extend(extra_args)
            cmd_str = " ".join(cmd)

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout
                )
            except subprocess.TimeoutExpired:
                return SimulationResult(
                    success=False,
                    stage="LINT",
                    error_message=f"Verilator linting timed out after {self.timeout}s.",
                    duration_seconds=time.time() - start_time,
                    command_run=cmd_str
                )

            duration = time.time() - start_time
            out = proc.stdout + "\n" + proc.stderr
            if proc.returncode != 0:
                return SimulationResult(
                    success=False,
                    stage="LINT",
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    error_message=self._clean_error(out, tmpdir),
                    duration_seconds=duration,
                    command_run=cmd_str
                )

            return SimulationResult(
                success=True,
                stage="PASSED",
                stdout=proc.stdout,
                stderr=proc.stderr,
                error_message="",
                duration_seconds=duration,
                command_run=cmd_str
            )

    def run_simulation(
        self,
        rtl_code: str,
        testbench_code: str,
        extra_args: Optional[List[str]] = None
    ) -> SimulationResult:
        """Build and run the testbench with Verilator 5 (--binary --timing).

        Same interface as IverilogRunner.run_simulation so FeedbackLoop can use
        either simulator.  Verilator is stricter than Icarus and supports more
        SystemVerilog (including concurrent assertions), at the cost of a C++
        build step (several seconds per iteration).
        """
        import re
        if not self.is_available():
            return SimulationResult(
                success=False,
                stage="SETUP",
                error_message="Verilator binary was not found in PATH or MSYS2.",
            )
        top = re.search(r"\bmodule\s+([A-Za-z_]\w*)", testbench_code)
        start_time = time.time()
        with tempfile.TemporaryDirectory() as tmpdir:
            rtl_path = Path(tmpdir) / "dut.sv"
            tb_path = Path(tmpdir) / "tb.sv"
            rtl_path.write_text(rtl_code, encoding="utf-8")
            tb_path.write_text(testbench_code, encoding="utf-8")
            obj_dir = Path(tmpdir) / "obj_dir"
            build_cmd = [
                self.verilator_bin, "--binary", "--timing", "-j", "0",
                "-Wno-fatal", "-Wno-lint", "-Wno-style",
                "-Mdir", str(obj_dir), "-o", "sim",
            ]
            if top:
                build_cmd += ["--top-module", top.group(1)]
            build_cmd += [str(rtl_path), str(tb_path)] + (extra_args or [])
            cmd_str = " ".join(build_cmd)
            try:
                build = subprocess.run(build_cmd, capture_output=True, text=True, timeout=self.timeout, cwd=tmpdir)
            except subprocess.TimeoutExpired:
                return SimulationResult(False, "COMPILE", error_message=f"Verilator build timed out after {self.timeout}s.",
                                        duration_seconds=time.time() - start_time, command_run=cmd_str)
            if build.returncode != 0:
                errors = [l for l in (build.stderr + build.stdout).splitlines() if "%Error" in l] or (build.stderr + build.stdout).splitlines()[-20:]
                return SimulationResult(False, "COMPILE", stdout=build.stdout, stderr=build.stderr,
                                        error_message=self._clean_error("\n".join(errors[:20]), tmpdir),
                                        duration_seconds=time.time() - start_time, command_run=cmd_str)
            exe = obj_dir / ("sim.exe" if os.name == "nt" else "sim")
            try:
                run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30, cwd=tmpdir)
            except subprocess.TimeoutExpired:
                return SimulationResult(False, "RUNTIME", error_message="Simulation timed out after 30s (missing $finish or a clock that never stops).",
                                        duration_seconds=time.time() - start_time, command_run=str(exe))
            out = run.stdout + "\n" + run.stderr
            from .iverilog_runner import IverilogRunner
            bad_line = next((l for l in out.splitlines() if "%Error" in l or "%Fatal" in l), None)
            if bad_line is None:
                has_err, msg, _ = IverilogRunner._analyze_runtime_output(IverilogRunner.__new__(IverilogRunner), out)
                bad_line = msg if has_err else None
            if run.returncode != 0 or bad_line:
                return SimulationResult(False, "RUNTIME", stdout=run.stdout, stderr=run.stderr,
                                        error_message=self._clean_error(bad_line or f"Simulation exited with code {run.returncode}.", tmpdir),
                                        failed_assertion=bad_line, duration_seconds=time.time() - start_time, command_run=str(exe))
            return SimulationResult(True, "PASSED", stdout=run.stdout, stderr=run.stderr,
                                    duration_seconds=time.time() - start_time, command_run=cmd_str)

    def _clean_error(self, raw_err: str, tmpdir: str) -> str:
        lines = []
        for line in raw_err.splitlines():
            line = line.replace(tmpdir + os.sep, "").replace(tmpdir + "/", "")
            if line.strip():
                lines.append(line)
        return "\n".join(lines)
