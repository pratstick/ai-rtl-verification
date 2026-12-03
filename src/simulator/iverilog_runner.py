"""Icarus Verilog simulation runner and output analyzer."""

from __future__ import annotations
import os
import re
import shutil
import subprocess
import time
import tempfile
from pathlib import Path
from typing import Optional, List
from .sim_result import SimulationResult
from .coverage import (
    build_probe_module,
    find_tb_top_and_dut_instance,
    parse_vcd_toggle_coverage,
    strip_dump_calls,
)


class IverilogRunner:
    """Manages compilation and simulation using Icarus Verilog (iverilog + vvp)."""

    def __init__(
        self,
        iverilog_path: Optional[str] = None,
        vvp_path: Optional[str] = None,
        timeout: int = 15,
        standard: str = "2012",
        measure_coverage: bool = True,
    ):
        self.timeout = timeout
        self.measure_coverage = measure_coverage
        self.standard = standard
        self.iverilog_bin = self._find_binary(iverilog_path, "iverilog")
        self.vvp_bin = self._find_binary(vvp_path, "vvp")

    def _find_binary(self, explicit_path: Optional[str], bin_name: str) -> Optional[str]:
        if explicit_path and shutil.which(explicit_path):
            return explicit_path

        # Check standard PATH
        found = shutil.which(bin_name)
        if found:
            return found

        # Check common Windows/MSYS2 locations
        candidate_dirs = [
            r"C:\msys64\ucrt64\bin",
            r"C:\msys64\mingw64\bin",
            r"C:\msys64\usr\bin",
            r"C:\iverilog\bin",
            r"C:\Program Files\iverilog\bin",
        ]
        for cdir in candidate_dirs:
            candidate = os.path.join(cdir, f"{bin_name}.exe")
            if os.path.exists(candidate):
                return candidate

        return None

    def is_available(self) -> bool:
        return self.iverilog_bin is not None and self.vvp_bin is not None

    def run_simulation(
        self,
        rtl_code: str,
        testbench_code: str,
        extra_args: Optional[List[str]] = None
    ) -> SimulationResult:
        """Writes RTL and testbench to temp files, compiles, and simulates."""
        if not self.is_available():
            return SimulationResult(
                success=False,
                stage="SETUP",
                error_message="Icarus Verilog binaries ('iverilog' / 'vvp') were not found in PATH or MSYS2.",
            )

        start_time = time.time()
        extra_args = extra_args or []

        with tempfile.TemporaryDirectory() as tmpdir:
            rtl_path = Path(tmpdir) / "dut.v"
            tb_path = Path(tmpdir) / "tb.sv"
            out_vvp = Path(tmpdir) / "sim.vvp"

            rtl_path.write_text(rtl_code, encoding="utf-8")
            tb_path.write_text(testbench_code, encoding="utf-8")

            sources = [str(rtl_path), str(tb_path)]
            probe_target = None
            if self.measure_coverage:
                from ..analyzer.rtl_parser import RTLParser
                dut_name = RTLParser().parse(rtl_code).name
                probe_target = find_tb_top_and_dut_instance(testbench_code, dut_name)
                if probe_target:
                    # The probe owns the VCD; the testbench's own dump calls
                    # are neutralised so they cannot redirect it.
                    tb_path.write_text(strip_dump_calls(testbench_code), encoding="utf-8")
                    probe_path = Path(tmpdir) / "coverage_probe.v"
                    probe_path.write_text(build_probe_module(*probe_target), encoding="utf-8")
                    sources.append(str(probe_path))

            # 1. Compile with iverilog
            compile_cmd = [
                self.iverilog_bin,
                f"-g{self.standard}",
                "-o", str(out_vvp),
            ] + sources + extra_args

            cmd_str = " ".join(compile_cmd)
            compile_proc = self._compile(compile_cmd, tmpdir)
            if probe_target and compile_proc is not None and compile_proc.returncode != 0:
                # Never let the coverage probe itself cause a failure: retry
                # with the untouched testbench so diagnostics are the model's own.
                tb_path.write_text(testbench_code, encoding="utf-8")
                compile_cmd = [c for c in compile_cmd if not c.endswith("coverage_probe.v")]
                cmd_str = " ".join(compile_cmd)
                probe_target = None
                compile_proc = self._compile(compile_cmd, tmpdir)
            if compile_proc is None:
                return SimulationResult(
                    success=False,
                    stage="COMPILE",
                    error_message=f"Compilation timed out after {self.timeout} seconds.",
                    duration_seconds=time.time() - start_time,
                    command_run=cmd_str
                )

            if compile_proc.returncode != 0:
                clean_err = self._clean_error(compile_proc.stderr or compile_proc.stdout, tmpdir)
                return SimulationResult(
                    success=False,
                    stage="COMPILE",
                    stdout=compile_proc.stdout,
                    stderr=compile_proc.stderr,
                    error_message=clean_err,
                    duration_seconds=time.time() - start_time,
                    command_run=cmd_str
                )

            # 2. Run simulation with vvp
            run_cmd = [self.vvp_bin, str(out_vvp)]
            cmd_str_vvp = " ".join(run_cmd)

            try:
                sim_proc = subprocess.run(
                    run_cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    cwd=tmpdir
                )
            except subprocess.TimeoutExpired:
                return SimulationResult(
                    success=False,
                    stage="RUNTIME",
                    error_message=f"Simulation timed out after {self.timeout}s (possible infinite loop or missing $finish).",
                    duration_seconds=time.time() - start_time,
                    command_run=cmd_str_vvp
                )

            duration = time.time() - start_time
            sim_out = sim_proc.stdout + "\n" + sim_proc.stderr
            coverage = None
            if probe_target:
                cov = parse_vcd_toggle_coverage(Path(tmpdir) / "cov.vcd")
                coverage = cov.to_dict() if cov else None

            # Check runtime success or failure
            has_error, failure_msg, failed_assertion = self._analyze_runtime_output(sim_out)

            if sim_proc.returncode != 0 or has_error:
                return SimulationResult(
                    success=False,
                    stage="RUNTIME",
                    stdout=sim_proc.stdout,
                    stderr=sim_proc.stderr,
                    error_message=failure_msg or "Simulation exited with non-zero exit code.",
                    failed_assertion=failed_assertion,
                    duration_seconds=duration,
                    command_run=cmd_str_vvp,
                    coverage=coverage,
                )

            return SimulationResult(
                success=True,
                stage="PASSED",
                stdout=sim_proc.stdout,
                stderr=sim_proc.stderr,
                error_message="",
                duration_seconds=duration,
                command_run=cmd_str_vvp,
                coverage=coverage,
            )

    def _clean_error(self, raw_err: str, tmpdir: str) -> str:
        """Removes temporary path clutter from error messages."""
        lines = []
        for line in raw_err.splitlines():
            line = line.replace(tmpdir + os.sep, "").replace(tmpdir + "/", "")
            if line.strip():
                lines.append(line)
        return "\n".join(lines)

    def _compile(self, cmd, tmpdir):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout, cwd=tmpdir)
        except subprocess.TimeoutExpired:
            return None

    _FAIL_LINE = re.compile(
        r"^\s*(?:ERROR|FATAL)\b"                 # $error / $fatal / "ERROR: ..." prints
        r"|\bassertion (?:failed|error)\b"
        r"|\btest(?:s)? failed\b"
        r"|\[\s*fail(?:ed)?\s*\]"               # [FAIL] / [FAILED]
        r"|^\s*fail(?:ed|ure)?\b"                 # FAIL: / Failed ...
        r"|\bmismatch\b",
        re.IGNORECASE,
    )
    _BENIGN_LINE = re.compile(r"\b0\s+(?:errors?|failures?|mismatch(?:es)?)\b|\bno\s+(?:errors?|failures?|mismatch(?:es)?)\b", re.IGNORECASE)

    def _analyze_runtime_output(self, output: str) -> tuple[bool, Optional[str], Optional[str]]:
        """Parses simulation output for $error/$fatal reports and self-check failures.

        Icarus prints `$error` as ``ERROR: file:line: msg`` but still exits with
        status 0, so the exit code alone is not enough to detect a failing test.
        """
        lines = output.splitlines()
        for idx, line in enumerate(lines):
            if self._BENIGN_LINE.search(line):
                continue
            if self._FAIL_LINE.search(line):
                context = "\n".join(l.strip() for l in lines[idx:idx + 3] if l.strip())
                return True, context, line.strip()

        if not output.strip():
            return True, "Simulation produced no output. Print a pass message and call $finish after the checks.", None

        return False, None, None
