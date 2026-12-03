"""Extracts pure Verilog / SystemVerilog code from model markdown outputs."""

import re


class CodeExtractor:
    """Robust extractor for HDL codeblocks from LLM responses."""

    @staticmethod
    def extract_verilog(response_text: str) -> str:
        """Extracts the best Verilog / SystemVerilog code block from the response."""
        code = ""
        response_text = response_text.replace("\r\n", "\n")

        # Normalize SystemVerilog program construct to module for Icarus Verilog compatibility
        response_text = re.sub(r"\bprogram\s+(tb_[A-Za-z0-9_]*)", r"module \1", response_text)
        response_text = re.sub(r"\bendprogram\b", "endmodule", response_text)

        # 1. Try finding explicit systemverilog / verilog codeblocks
        blocks = re.findall(
            r"```(?:systemverilog|verilog|sv|v)[ \t]*\n([\s\S]*?)```",
            response_text,
            flags=re.IGNORECASE
        )
        if blocks:
            code = max(blocks, key=len).strip()

        # 2. Try generic code blocks
        if not code:
            generic_blocks = re.findall(
                r"```\s*([\s\S]*?)```",
                response_text
            )
            if generic_blocks:
                for block in sorted(generic_blocks, key=len, reverse=True):
                    if "module" in block and "endmodule" in block:
                        code = block.strip()
                        break
                if not code:
                    code = generic_blocks[0].strip()

        # 3. Unclosed code block fallback
        if not code:
            unclosed = re.search(r"```(?:systemverilog|verilog|sv|v)?[ \t]*\n([\s\S]*)$", response_text, flags=re.IGNORECASE)
            if unclosed:
                cand = unclosed.group(1).strip()
                if "module" in cand and "endmodule" in cand:
                    m = re.search(r"[\s\S]*?\bendmodule\b", cand)
                    if m:
                        code = m.group(0).strip()
                elif "module" in cand:
                    code = cand

        # 4. Fallback: check if the text itself contains a module
        if not code:
            if "module" in response_text and "endmodule" in response_text:
                match = re.search(
                    r"(?:`timescale[^\n]*\n)?\s*\bmodule\b[\s\S]*?\bendmodule\b",
                    response_text,
                )
                if match:
                    code = match.group(0).strip()
            if not code:
                code = response_text.strip()

        # Models occasionally emit an incomplete or single-backtick language
        # fence (for example, `systemverilog).  Icarus treats that as an
        # undefined macro, so remove only a language marker at a line start;
        # never remove valid directives such as `timescale.
        code = re.sub(
            r"(?im)^\s*`{1,3}\s*(?:systemverilog|verilog|sv|v)\s*(?:\n|$)",
            "",
            code,
        )
        code = re.sub(r"(?im)^\s*(?:systemverilog|verilog)\s*\n", "", code)
        code = re.sub(r"(?m)^\s*`{1,3}\s*$", "", code)

        # Normalize a common LLM formatting variant before it reaches Icarus.
        # `timescale 1 ns / 1 ps is not a legal Verilog directive, while
        # `timescale 1ns/1ps is.
        code = re.sub(
            r"(?im)^\s*`timescale\s+(\d+)\s*(s|ms|us|ns|ps|fs)\s*/\s*(\d+)\s*(s|ms|us|ns|ps|fs)\s*$",
            r"`timescale \1\2/\3\4",
            code,
        )
        return code.strip()

    @staticmethod
    def remove_module_definition(code: str, module_name: str) -> str:
        """Drop a re-definition of the DUT that a model emitted next to its testbench.

        Small models often rewrite the design before writing the testbench; the
        duplicate definition then fails to compile.  The real RTL is always
        compiled separately, so any `module <dut> ... endmodule` block is removed.
        """
        pattern = re.compile(
            rf"\bmodule\s+{re.escape(module_name)}\b[\s\S]*?\bendmodule\b[ \t]*\n?"
        )
        if not re.search(r"\bmodule\s+(?!" + re.escape(module_name) + r"\b)[A-Za-z_]\w*", code):
            return code  # nothing else to keep; let validation report it
        return pattern.sub("", code).strip()

    @staticmethod
    def fix_c_style_literals(code: str) -> str:
        """Rewrite C-style 0xFF / 0b101 literals (a frequent small-model slip) to 'hFF / 'b101."""
        code = re.sub(r"(?<![\w'])0[xX]([0-9a-fA-F_]+)\b", r"'h\1", code)
        code = re.sub(r"(?<![\w'])0[bB]([01_]+)\b", r"'b\1", code)

        # A sized binary literal with non-binary digits (3'b003) is really a decimal.
        def _bin(m):
            digits = m.group(3)
            if re.fullmatch(r"[01xXzZ_?]+", digits):
                return m.group(0)
            return f"{m.group(1)}'{m.group(2) and 's' or ''}d{int(digits.replace('_', ''))}" if digits.replace("_", "").isdigit() else m.group(0)
        return re.sub(r"\b(\d+)\s*'([sS]?)[bB]([0-9_]+)\b", _bin, code)

    @staticmethod
    def strip_line_number_prefixes(code: str) -> str:
        """Remove `  12| ` style prefixes a model copied from a numbered listing."""
        lines = code.splitlines()
        if lines and sum(bool(re.match(r"\s*\d+\s*[|:]\s?", l)) for l in lines) >= 0.6 * len(lines):
            return "\n".join(re.sub(r"^\s*\d+\s*[|:]\s?", "", l) for l in lines)
        return code

    @staticmethod
    def body_looks_truncated(body: str) -> bool:
        """Heuristic: the model's statement list was cut off mid-statement."""
        from ..analyzer.rtl_parser import RTLParser
        clean = RTLParser().clean_comments(body).replace('\\"', "")
        if clean.count('"') % 2 or clean.count("(") != clean.count(")"):
            return True
        last = next((l.strip() for l in reversed(clean.splitlines()) if l.strip()), "")
        return bool(last) and not re.search(r"(;|\bend|\bendcase|\bjoin|\bbegin)$", last)

    @staticmethod
    def splice_into_skeleton(body: str, skeleton: str, marker: str, forbidden_targets=()) -> str:
        """Insert model-written stimulus/check statements at the skeleton's TODO marker.

        Statements that cannot be legal inside the skeleton's initial block are
        dropped: a nested `initial begin`, `always` blocks, declarations, and
        procedural assignments to DUT outputs or the clock.
        """
        targets = "|".join(re.escape(t) for t in forbidden_targets if t)
        kept = []
        for line in body.strip().splitlines():
            if re.match(r"\s*(`timescale|endmodule\b|module\b|\$finish\s*;|\$display\s*\(\s*\"\[TEST PASSED\])", line):
                continue
            if re.match(r"\s*initial\s+begin\b\s*(//.*)?$", line) or re.match(r"\s*always\b", line):
                continue
            if re.match(r"\s*(reg|wire|logic|integer|bit)\b[^=;(]*;", line):
                continue
            if targets and re.match(rf"\s*({targets})\s*(\[[^\]]*\])?\s*<?=(?!=)", line):
                continue
            kept.append(line)
        # Drop surplus `end`s left behind by a removed `initial begin`.
        text = "\n".join(kept)
        from ..analyzer.rtl_parser import RTLParser
        clean = RTLParser().clean_comments(text)
        surplus = len(re.findall(r"\bend\b", clean)) - len(re.findall(r"\bbegin\b", clean))
        lines = text.rstrip().splitlines()
        while surplus > 0 and lines:
            if not lines[-1].strip():
                lines.pop()
            elif re.match(r"\s*end\s*(//.*)?$", lines[-1]):
                lines.pop()
                surplus -= 1
            else:
                break
        text = "\n".join(lines).strip()
        indented = "\n".join("        " + l.strip() if l.strip() else "" for l in text.splitlines())
        return skeleton.replace(marker, indented)
