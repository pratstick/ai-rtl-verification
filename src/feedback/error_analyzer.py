"""Error analysis and diagnosis for hardware verification feedback."""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class DiagnosticInfo:
    category: str  # "SYNTAX_ERROR", "PORT_MISMATCH", "TIMEOUT", "ASSERTION_FAILURE", "UNKNOWN"
    line_number: Optional[int]
    offending_symbol: Optional[str]
    actionable_advice: str


class ErrorAnalyzer:
    """Classifies simulator errors to guide model self-correction."""

    @staticmethod
    def diagnose(stage: str, error_text: str) -> DiagnosticInfo:
        clean = error_text.strip()
        lower = clean.lower()

        # 0. Check for truncated generation
        if "truncated" in lower or stage == "GENERATION":
            return DiagnosticInfo(
                category="TRUNCATED_GENERATION",
                line_number=None,
                offending_symbol="endmodule",
                actionable_advice="The generated testbench was truncated before completing. Write a concise, complete testbench under 70 lines: declare all DUT ports, avoid repetitive toggle loops, check outputs, and close with 'endmodule'."
            )

        # 1. Check for timeout
        if "timed out" in lower or stage == "TIMEOUT":
            return DiagnosticInfo(
                category="TIMEOUT",
                line_number=None,
                offending_symbol=None,
                actionable_advice="Ensure the clock is toggling (e.g., 'always #5 clk = ~clk;'), check for infinite loops, and ensure $finish is called."
            )

        if "program" in lower and ("syntax error" in lower or "unknown" in lower):
            return DiagnosticInfo(
                category="SYNTAX_ERROR",
                line_number=ErrorAnalyzer._extract_line_number(clean),
                offending_symbol="program",
                actionable_advice="Icarus Verilog does not support SystemVerilog 'program' blocks. Replace 'program tb_...' and 'endprogram' with 'module tb_...' and 'endmodule'."
            )

        if "macro systemverilog undefined" in lower or "macro verilog undefined" in lower:
            return DiagnosticInfo(
                category="MARKDOWN_FENCE",
                line_number=ErrorAnalyzer._extract_line_number(clean),
                offending_symbol="systemverilog",
                actionable_advice="Remove all Markdown code-fence markers. The testbench must begin directly with `timescale or module, not `systemverilog or ```systemverilog.",
            )

        if "invalid `timescale directive" in lower:
            return DiagnosticInfo(
                category="TIMESCALE_ERROR",
                line_number=ErrorAnalyzer._extract_line_number(clean),
                offending_symbol="timescale",
                actionable_advice="Use an exact timescale directive such as `timescale 1ns/1ps, with no spaces inside the time units.",
            )

        if "property_spec" in lower or "assert property" in lower:
            return DiagnosticInfo(
                category="SVA_UNSUPPORTED",
                line_number=ErrorAnalyzer._extract_line_number(clean),
                offending_symbol="property",
                actionable_advice="Icarus Verilog has limited concurrent SVA support. Replace property/assert property statements with procedural checks using if (...) $fatal(...).",
            )

        # 2. Check for undeclared identifiers
        undeclared_match = re.search(r"unable to bind (?:wire/reg/memory|parameter|wire/reg)?\s*`([A-Za-z0-9_]+)'", clean, re.IGNORECASE) or \
                           re.search(r"error:\s+([A-Za-z0-9_]+)\s+is not a valid", clean, re.IGNORECASE) or \
                           re.search(r"undefined identifier\s*[:']?\s*([A-Za-z0-9_]+)", clean, re.IGNORECASE) or \
                           re.search(r"identifier\s+([A-Za-z0-9_]+)\s+undeclared", clean, re.IGNORECASE)
        if undeclared_match:
            sym = undeclared_match.group(1)
            line_num = ErrorAnalyzer._extract_line_number(clean)
            return DiagnosticInfo(
                category="SYNTAX_ERROR",
                line_number=line_num,
                offending_symbol=sym,
                actionable_advice=f"Identifier '{sym}' is undeclared or not a valid l-value in testbench scope. Use only the signals and constants declared in the skeleton; write literal values (e.g. 4'b0000) for anything else. Never assign to a DUT output."
            )

        # 3. Check for port width mismatches
        if "port width" in lower or "width mismatch" in lower:
            line_num = ErrorAnalyzer._extract_line_number(clean)
            return DiagnosticInfo(
                category="PORT_MISMATCH",
                line_number=line_num,
                offending_symbol=None,
                actionable_advice="Check that testbench signals connected to DUT ports match the exact declared bit-widths."
            )

        # 4. Check for Assertion Failure / Fatal
        if "$fatal" in lower or "assertion failed" in lower:
            line_num = ErrorAnalyzer._extract_line_number(clean)
            return DiagnosticInfo(
                category="ASSERTION_FAILURE",
                line_number=line_num,
                offending_symbol=None,
                actionable_advice="A self-checking assertion or $fatal condition failed during simulation. Verify that your stimulus or expected condition conforms to the RTL specification."
            )

        # Default fallback
        line_num = ErrorAnalyzer._extract_line_number(clean)
        return DiagnosticInfo(
            category="SYNTAX_ERROR" if stage == "COMPILE" else "RUNTIME_ERROR",
            line_number=line_num,
            offending_symbol=None,
            actionable_advice="Review the simulator error message and ensure syntax conforms to SystemVerilog-2012 standards."
        )

    @staticmethod
    def _extract_line_number(text: str) -> Optional[int]:
        m = re.search(r":(\d+):", text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
        return None
