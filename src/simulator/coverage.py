"""Toggle-coverage measurement from a VCD dump of the DUT hierarchy.

Icarus Verilog has no built-in coverage, so the runner dumps every signal
under the DUT instance to a VCD file and this module counts, per bit, whether
the testbench drove it both 0->1 and 1->0.  The result is a portable,
simulator-independent toggle-coverage figure that works on Windows and Linux.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class ToggleCoverage:
    total_bits: int = 0
    toggled_bits: int = 0
    signals: Dict[str, Tuple[int, int]] = field(default_factory=dict)  # name -> (toggled, width)

    @property
    def percent(self) -> float:
        return 100.0 * self.toggled_bits / self.total_bits if self.total_bits else 0.0

    @property
    def untoggled_signals(self) -> List[str]:
        return [name for name, (hit, width) in self.signals.items() if hit < width]

    def to_dict(self) -> dict:
        return {
            "toggle_coverage_percent": round(self.percent, 1),
            "toggled_bits": self.toggled_bits,
            "total_bits": self.total_bits,
            "untoggled_signals": self.untoggled_signals,
        }


def find_tb_top_and_dut_instance(tb_code: str, dut_name: str) -> Optional[Tuple[str, str]]:
    """Return (testbench_module_name, dut_instance_name) or None."""
    top = re.search(r"\bmodule\s+([A-Za-z_]\w*)", tb_code)
    if not top:
        return None
    for m in re.finditer(rf"\b{re.escape(dut_name)}\b", tb_code):
        i = m.end()
        n = len(tb_code)
        while i < n and tb_code[i].isspace():
            i += 1
        if i < n and tb_code[i] == "#":
            i += 1
            while i < n and tb_code[i].isspace():
                i += 1
            if i >= n or tb_code[i] != "(":
                continue
            depth = 0
            while i < n:
                if tb_code[i] == "(":
                    depth += 1
                elif tb_code[i] == ")":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
        inst = re.match(r"\s*([A-Za-z_]\w*)\s*\(", tb_code[i:])
        if inst and inst.group(1) not in ("module",):
            return top.group(1), inst.group(1)
    return None


def strip_dump_calls(tb_code: str) -> str:
    """Neutralise $dumpfile/$dumpvars so the coverage probe owns the VCD."""
    return re.sub(r"\$dump(?:file|vars|on|off|all|flush|limit)\b\s*(?:\([^;]*\))?\s*;", ";", tb_code)


def build_probe_module(tb_top: str, dut_inst: str, vcd_name: str = "cov.vcd") -> str:
    return (
        "module __coverage_probe;\n"
        f"  initial begin\n    $dumpfile(\"{vcd_name}\");\n    $dumpvars(0, {tb_top}.{dut_inst});\n  end\n"
        "endmodule\n"
    )


def parse_vcd_toggle_coverage(vcd_path: Path) -> Optional[ToggleCoverage]:
    if not vcd_path.exists():
        return None
    ids: Dict[str, Tuple[str, int]] = {}  # code -> (name, width)
    scope: List[str] = []
    rise: Dict[str, List[bool]] = {}
    fall: Dict[str, List[bool]] = {}
    last: Dict[str, str] = {}

    def update(code: str, value: str):
        if code not in ids:
            return
        width = ids[code][1]
        value = value.lower()
        if len(value) < width:
            pad = value[0] if value and value[0] in "xz" else "0"
            value = pad * (width - len(value)) + value
        value = value[-width:]
        prev = last.get(code)
        if prev is not None:
            r, f = rise[code], fall[code]
            for b in range(width):
                p, c = prev[b], value[b]
                if p == "0" and c == "1":
                    r[b] = True
                elif p == "1" and c == "0":
                    f[b] = True
        last[code] = value

    in_defs = True
    with open(vcd_path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            if in_defs:
                if line.startswith("$scope"):
                    parts = line.split()
                    if len(parts) >= 3:
                        scope.append(parts[2])
                elif line.startswith("$upscope"):
                    if scope:
                        scope.pop()
                elif line.startswith("$var"):
                    parts = line.split()
                    # $var wire 8 ! out [7:0] $end
                    if len(parts) >= 5:
                        width = int(parts[2]) if parts[2].isdigit() else 1
                        code = parts[3]
                        if parts[1] in ("real", "event", "parameter", "integer"):
                            continue
                        if code not in ids:
                            name = ".".join(scope[2:] + [parts[4]])
                            ids[code] = (name, width)
                            rise[code] = [False] * width
                            fall[code] = [False] * width
                elif line.startswith("$enddefinitions"):
                    in_defs = False
                continue
            if line[0] in "#$":
                continue
            if line[0] in "bB":
                parts = line[1:].split()
                if len(parts) == 2:
                    update(parts[1], parts[0])
            elif line[0] in "rR":
                continue
            elif line[0] in "01xXzZ":
                update(line[1:], line[0])

    cov = ToggleCoverage()
    for code, (name, width) in ids.items():
        hit = sum(1 for b in range(width) if rise[code][b] and fall[code][b])
        cov.total_bits += width
        cov.toggled_bits += hit
        cov.signals[name] = (hit, width)
    return cov
