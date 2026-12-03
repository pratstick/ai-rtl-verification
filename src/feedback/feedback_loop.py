"""Feedback-driven verification loop."""

from __future__ import annotations
import time
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

from ..analyzer.rtl_parser import RTLParser, ModuleInfo
from ..analyzer.prioritizer import RTLPrioritizer, VerificationSpec
from ..generator.model_loader import BaseLLMBackend
from ..generator.prompts import build_initial_prompt, build_feedback_prompt, build_coverage_prompt, build_testbench_skeleton, TODO_MARKER, SYSTEM_PROMPT
from ..generator.code_extractor import CodeExtractor
from ..simulator.sim_result import SimulationResult
from ..simulator.iverilog_runner import IverilogRunner
from .error_analyzer import ErrorAnalyzer, DiagnosticInfo


@dataclass
class IterationRecord:
    iteration: int
    stage: str
    success: bool
    generated_code: str
    error_message: str
    diagnostic: Optional[DiagnosticInfo] = None
    duration: float = 0.0
    gen_duration: float = 0.0
    sim_duration: float = 0.0
    stdout: str = ""
    command_run: str = ""
    coverage: Optional[Dict[str, Any]] = None


@dataclass
class VerificationOutcome:
    module_name: str
    success: bool
    total_iterations: int
    final_stage: str
    history: List[IterationRecord] = field(default_factory=list)
    final_code: str = ""
    verification_spec: Optional[VerificationSpec] = None
    total_duration: float = 0.0
    coverage: Optional[Dict[str, Any]] = None

    @property
    def check_count(self) -> int:
        """Number of self-checks in the final testbench (a pass with 1 check proves little)."""
        clean = RTLParser().clean_comments(self.final_code or "")
        return len(re.findall(r"\$(?:error|fatal)\b|\bassert\s*\(", clean))

    @property
    def toggle_coverage(self) -> Optional[float]:
        return self.coverage.get("toggle_coverage_percent") if self.coverage else None

    def summary(self) -> str:
        status = "PASSED" if self.success else "FAILED"
        cov = f" | Toggle coverage: {self.toggle_coverage:.1f}%" if self.toggle_coverage is not None else ""
        if self.success:
            cov += f" | Checks: {self.check_count}"
        return (
            f"Module: {self.module_name} | Status: {status} | "
            f"Iterations: {self.total_iterations} | Final Stage: {self.final_stage} | "
            f"Time: {self.total_duration:.2f}s{cov}"
        )


class FeedbackLoop:
    """Orchestrates RTL verification with automated simulator feedback."""

    def __init__(
        self,
        model_backend: BaseLLMBackend,
        simulator_runner: Optional[IverilogRunner] = None,
        max_retries: int = 3,
        coverage_target: float = 0.0,
        log=None,
    ):
        if max_retries < 0:
            raise ValueError("max_retries must be zero or greater")
        self.model = model_backend
        self.simulator = simulator_runner or IverilogRunner()
        self.max_retries = max_retries
        # When > 0, a passing testbench whose toggle coverage is below this
        # percentage is sent back once more with the untoggled signals listed.
        self.coverage_target = coverage_target
        self.log = log or (lambda msg: None)
        self.parser = RTLParser()
        self.prioritizer = RTLPrioritizer()

    def run(self, rtl_code: str) -> VerificationOutcome:
        start_total = time.time()
        self._rtl_code = rtl_code
        mod_info = self.parser.parse(rtl_code)
        spec = self.prioritizer.analyze(mod_info)

        history: List[IterationRecord] = []
        current_code = ""

        # Step 1: Initial Prompt & Generation
        initial_prompt = build_initial_prompt(rtl_code, spec)
        gen_start = time.time()
        try:
            response = self.model.generate(initial_prompt, system_prompt=SYSTEM_PROMPT)
        except Exception as exc:
            return VerificationOutcome(
                module_name=mod_info.name,
                success=False,
                total_iterations=0,
                final_stage="GENERATION",
                verification_spec=spec,
                total_duration=time.time() - start_total,
                history=[IterationRecord(
                    iteration=0,
                    stage="GENERATION",
                    success=False,
                    generated_code="",
                    error_message=str(exc),
                    duration=time.time() - start_total,
                )],
            )
        gen_duration = time.time() - gen_start
        current_code = self._postprocess(response, mod_info.name)
        self.log(f"Generated initial testbench in {gen_duration:.1f}s")
        best_pass: Optional[IterationRecord] = None
        coverage_round_used = False

        # Simulation & Feedback loop
        for iter_num in range(1, self.max_retries + 2):
            sim_start = time.time()

            generation_error = self._validate_generated_testbench(current_code, mod_info.name)
            if generation_error:
                sim_res = SimulationResult(
                    success=False,
                    stage="GENERATION",
                    error_message=generation_error,
                    command_run="[Pre-Simulation Validation]",
                )
            else:
                # Execute simulation only after the LLM output passes basic
                # completeness checks. This produces actionable feedback for
                # truncated responses instead of an opaque late-line compiler error.
                sim_res = self.simulator.run_simulation(
                    rtl_code=rtl_code,
                    testbench_code=current_code
                )

            sim_duration = time.time() - sim_start
            iter_duration = gen_duration + sim_duration

            self.log(f"Iteration {iter_num}: {'PASSED' if sim_res.success else 'FAILED at ' + sim_res.stage}")
            if sim_res.success:
                # Simulation Passed!
                record = IterationRecord(
                    iteration=iter_num,
                    stage=sim_res.stage,
                    success=True,
                    generated_code=current_code,
                    error_message="",
                    diagnostic=None,
                    duration=iter_duration,
                    gen_duration=gen_duration,
                    sim_duration=sim_duration,
                    stdout=sim_res.stdout,
                    command_run=sim_res.command_run,
                    coverage=sim_res.coverage,
                )
                history.append(record)
                if best_pass is None or self._cov(record) > self._cov(best_pass):
                    best_pass = record

                cov = self._cov(record)
                wants_more = (
                    self.coverage_target > 0
                    and not coverage_round_used
                    and sim_res.coverage is not None
                    and cov < self.coverage_target
                    and iter_num < self.max_retries + 1
                )
                if not wants_more:
                    return self._passed_outcome(mod_info.name, history, best_pass, spec, start_total)

                # One coverage-closure round: ask for extra stimulus, keep the
                # better of the two passing testbenches.
                coverage_round_used = True
                prompt = build_coverage_prompt(rtl_code, current_code, sim_res.coverage, self.coverage_target)
                gen_start = time.time()
                try:
                    response = self.model.generate(prompt, system_prompt=SYSTEM_PROMPT)
                except Exception:
                    return self._passed_outcome(mod_info.name, history, best_pass, spec, start_total)
                gen_duration = time.time() - gen_start
                current_code = self._postprocess(response, mod_info.name)
                continue

            # Failure occurred: diagnose error
            diagnostic = ErrorAnalyzer.diagnose(sim_res.stage, sim_res.error_message)
            history.append(IterationRecord(
                iteration=iter_num,
                stage=sim_res.stage,
                success=False,
                generated_code=current_code,
                error_message=sim_res.error_message,
                diagnostic=diagnostic,
                duration=iter_duration,
                gen_duration=gen_duration,
                sim_duration=sim_duration,
                stdout=sim_res.stdout,
                command_run=sim_res.command_run
            ))

            # If we've exhausted all retries, terminate loop
            if iter_num >= self.max_retries + 1:
                break
            if best_pass is not None:
                # A coverage-closure attempt broke a testbench that already
                # passed; keep the passing one instead of repairing the new one.
                return self._passed_outcome(mod_info.name, history, best_pass, spec, start_total)

            # Build feedback prompt with diagnostic and simulator error
            feedback_prompt = build_feedback_prompt(
                rtl_code=rtl_code,
                previous_code=current_code,
                stage=sim_res.stage,
                error_message=f"{sim_res.error_message}\n\n[Actionable Advice]: {diagnostic.actionable_advice}",
                iteration=iter_num
            )

            # Regenerate improved verification code
            gen_start = time.time()
            try:
                response = self.model.generate(feedback_prompt, system_prompt=SYSTEM_PROMPT)
            except Exception as exc:
                history.append(IterationRecord(
                    iteration=iter_num + 1,
                    stage="GENERATION",
                    success=False,
                    generated_code=current_code,
                    error_message=str(exc),
                    duration=time.time() - start_total,
                ))
                break
            gen_duration = time.time() - gen_start
            current_code = self._postprocess(response, mod_info.name)

        if best_pass is not None:
            return self._passed_outcome(mod_info.name, history, best_pass, spec, start_total)

        # Retries exhausted without pass
        return VerificationOutcome(
            module_name=mod_info.name,
            success=False,
            total_iterations=len(history),
            final_stage=history[-1].stage if history else "UNKNOWN",
            history=history,
            final_code=current_code,
            verification_spec=spec,
            total_duration=time.time() - start_total
        )

    @staticmethod
    def _cov(record: IterationRecord) -> float:
        return float(record.coverage.get("toggle_coverage_percent", 0.0)) if record.coverage else 0.0

    @staticmethod
    def _passed_outcome(name, history, best, spec, start_total) -> "VerificationOutcome":
        first_pass = next(r.iteration for r in history if r.success)
        return VerificationOutcome(
            module_name=name,
            success=True,
            total_iterations=first_pass,
            final_stage="PASSED",
            history=history,
            final_code=best.generated_code,
            verification_spec=spec,
            total_duration=time.time() - start_total,
            coverage=best.coverage,
        )

    def _postprocess(self, response: str, dut_name: str) -> str:
        """Turn a model reply into a full testbench.

        The model is asked for stimulus/check statements only; they are spliced
        into the deterministic skeleton.  A reply that is a whole module is
        still accepted (minus any re-definition of the DUT).
        """
        unclosed_fence = response.count("```") % 2 == 1
        code = CodeExtractor.extract_verilog(response)
        code = CodeExtractor.fix_c_style_literals(CodeExtractor.strip_line_number_prefixes(code))
        if re.search(r"\bmodule\s+(?:tb_\w+|\w+_tb)\b", code):
            return CodeExtractor.remove_module_definition(code, dut_name)
        if re.search(r"\bmodule\b", code):
            stripped = CodeExtractor.remove_module_definition(code, dut_name)
            code = re.sub(rf"\bmodule\s+{re.escape(dut_name)}\b[\s\S]*?\bendmodule\b", "", stripped).strip()
        if not code.strip():
            return ""
        if unclosed_fence or CodeExtractor.body_looks_truncated(code):
            # Splicing would hide the truncation behind the skeleton's own
            # `$finish ... endmodule`; return it unspliced so validation
            # reports it as a truncated generation.
            return "// [TRUNCATED REPLY]\n" + code
        mod = self.parser.parse(self._rtl_code)
        forbidden = [p.name for p in mod.ports if p.direction != "input"] + ([mod.clk_signal] if mod.clk_signal else [])
        return CodeExtractor.splice_into_skeleton(
            code, build_testbench_skeleton(self._rtl_code), TODO_MARKER, forbidden_targets=forbidden
        )

    @staticmethod
    def _validate_generated_testbench(code: str, dut_name: Optional[str] = None) -> Optional[str]:
        """Catch incomplete or vacuous LLM output before passing it to a simulator."""
        stripped = code.strip()
        if not stripped:
            return "The model returned no testbench code. Generate a complete standalone testbench."
        if stripped.startswith("// [TRUNCATED REPLY]"):
            return "The reply was truncated (cut off mid-statement or before the code block closed). Write fewer, shorter test cases: at most 30 lines of statements."
        if not re.search(r"\bmodule\s+(?:tb_[A-Za-z0-9_]+|[A-Za-z0-9_]+_tb)\b", stripped):
            return "The generated code does not contain a testbench module named tb_<dut>. Return a complete standalone testbench."
        if not re.search(r"\bendmodule\b", stripped):
            return "The generated response was truncated before `endmodule`. Regenerate a compact complete testbench under 75 lines without repetitive loops."
        clean_code = RTLParser().clean_comments(stripped).replace(r'\"', '')
        if clean_code.count('"') % 2:
            return "The generated testbench has an unterminated string literal, likely from truncated output. Regenerate a complete compact testbench."
        if dut_name and not re.search(rf"\b{re.escape(dut_name)}\b\s*(?:#\s*\([\s\S]*?\)\s*)?[A-Za-z_]\w*\s*\(", clean_code):
            return f"The testbench never instantiates the DUT `{dut_name}`. Instantiate it as `{dut_name} dut (...)` with every port connected by name."
        if not re.search(r"\$(?:error|fatal)\b|\bassert\s*\(|\$display\s*\([^;]*(?:FAIL|ERROR|MISMATCH)", clean_code, re.IGNORECASE):
            return "The testbench contains no self-checks, so it cannot detect a bug. Add checks such as `if (out !== expected) $error(\"...\");` with expected values derived from the RTL."
        return None
