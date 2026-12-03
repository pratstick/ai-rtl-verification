"""Static RTL Parser for Verilog/SystemVerilog designs.

Extracts module declarations, ports, clocks, resets, state machines,
counters, and protocol handshake flags.
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set


@dataclass
class PortInfo:
    name: str
    direction: str  # "input", "output", "inout"
    width: str = "1"  # e.g. "8", "DATA_WIDTH", or "1"
    is_vector: bool = False
    raw_decl: str = ""


@dataclass
class FSMInfo:
    state_reg: str
    states: Dict[str, str] = field(default_factory=dict)  # name -> encoding
    transition_triggers: List[str] = field(default_factory=list)


@dataclass
class CounterInfo:
    counter_reg: str
    direction: str  # "up", "down", "up_down"
    max_bound: Optional[str] = None


@dataclass
class ModuleInfo:
    name: str
    parameters: Dict[str, str] = field(default_factory=dict)
    ports: List[PortInfo] = field(default_factory=list)
    clk_signal: Optional[str] = None
    rst_signal: Optional[str] = None
    rst_active_low: bool = True
    fsms: List[FSMInfo] = field(default_factory=list)
    counters: List[CounterInfo] = field(default_factory=list)
    handshake_signals: List[str] = field(default_factory=list)
    boundary_signals: List[str] = field(default_factory=list)
    has_clock: bool = False
    raw_code: str = ""


class RTLParser:
    """Parses RTL Verilog/SystemVerilog source text."""

    def __init__(self):
        pass

    def clean_comments(self, code: str) -> str:
        """Strip block and line comments."""
        code = re.sub(r"/\*.*?\*/", "", code, flags=re.DOTALL)
        code = re.sub(r"//.*$", "", code, flags=re.MULTILINE)
        return code

    def parse(self, code: str) -> ModuleInfo:
        clean = self.clean_comments(code)

        # 1. Module Name
        mod_match = re.search(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_]*)", clean)
        name = mod_match.group(1) if mod_match else "unknown_module"

        # 2. Parameters
        parameters = {}
        param_matches = re.finditer(
            r"\b(?:parameter|localparam)\s+(?:\[[^\]]+\]\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([^,;)\n]+)",
            clean
        )
        for m in param_matches:
            parameters[m.group(1).strip()] = m.group(2).strip()

        # 3. Ports
        ports = self._extract_ports(clean)

        # 4. Clock and Reset Identification
        clk_sig, rst_sig, is_active_low = self._detect_clock_and_reset(ports, clean)

        # 5. FSM Detection
        fsms = self._detect_fsms(clean, parameters)

        # 6. Counter Detection
        counters = self._detect_counters(clean)

        # 7. Handshake Signals
        handshake_signals = self._detect_handshakes(ports, clean)

        # 8. Boundary Conditions
        boundary_signals = self._detect_boundaries(ports, clean)

        return ModuleInfo(
            name=name,
            parameters=parameters,
            ports=ports,
            clk_signal=clk_sig,
            rst_signal=rst_sig,
            rst_active_low=is_active_low,
            fsms=fsms,
            counters=counters,
            handshake_signals=handshake_signals,
            boundary_signals=boundary_signals,
            has_clock=clk_sig is not None,
            raw_code=code,
        )

    def _extract_ports(self, clean: str) -> List[PortInfo]:
        ports: List[PortInfo] = []
        keywords = r"(?:input|output|inout|wire|reg|logic|parameter|localparam)"
        port_pattern = re.finditer(
            rf"\b(input|output|inout)\s+(?:(?:reg|wire|logic)\s+)?(?:\[([^\]]+)\]\s+)?((?:(?!\b{keywords}\b)[A-Za-z_][A-Za-z0-9_]*\s*,\s*)*(?!\b{keywords}\b)[A-Za-z_][A-Za-z0-9_]*)",
            clean,
        )
        seen = set()
        for m in port_pattern:
            direction = m.group(1)
            width_range = m.group(2)
            names_raw = m.group(3)
            is_vector = width_range is not None
            width = width_range.strip() if width_range else "1"

            for raw_name in names_raw.split(","):
                p_name = raw_name.strip()
                if not p_name or p_name in seen:
                    continue
                seen.add(p_name)
                ports.append(PortInfo(
                    name=p_name,
                    direction=direction,
                    width=width,
                    is_vector=is_vector,
                    raw_decl=f"{direction} {f'[{width}] ' if is_vector else ''}{p_name}",
                ))
        return ports

    def _detect_clock_and_reset(
        self, ports: List[PortInfo], clean: str
    ) -> tuple[Optional[str], Optional[str], bool]:
        clk_sig = None
        rst_sig = None
        is_active_low = True

        port_names = [p.name for p in ports]

        # Clock heuristics
        for p in port_names:
            if re.match(r"^(clk|clock|sys_clk|clk_in)$", p, re.IGNORECASE):
                clk_sig = p
                break
        if not clk_sig:
            for p in port_names:
                if "clk" in p.lower():
                    clk_sig = p
                    break

        # Check always @(posedge ...)
        if not clk_sig:
            posedge_match = re.search(r"posedge\s+([A-Za-z_][A-Za-z0-9_]*)", clean)
            if posedge_match:
                clk_sig = posedge_match.group(1)

        # Reset heuristics
        for p in port_names:
            if re.match(r"^(rst_n|reset_n|aresetn|rst_b)$", p, re.IGNORECASE):
                rst_sig = p
                is_active_low = True
                break
            elif re.match(r"^(rst|reset|clear)$", p, re.IGNORECASE):
                rst_sig = p
                is_active_low = False
                break

        if not rst_sig:
            negedge_match = re.search(r"negedge\s+([A-Za-z_][A-Za-z0-9_]*)", clean)
            if negedge_match:
                rst_sig = negedge_match.group(1)
                is_active_low = True
            else:
                for p in port_names:
                    p_lower = p.lower()
                    if "rst" in p_lower or "reset" in p_lower:
                        rst_sig = p
                        is_active_low = (
                            p_lower.endswith(("_n", "_b", "_bar", "_l"))
                            or p_lower in ("rstn", "resetn", "aresetn")
                            or "_n_" in p_lower
                            or "_b_" in p_lower
                        )
                        break

        return clk_sig, rst_sig, is_active_low

    def _detect_fsms(self, clean: str, parameters: Dict[str, str]) -> List[FSMInfo]:
        fsms: List[FSMInfo] = []
        seen_states = set()
        # Find case statements operating on potential state registers
        case_matches = re.finditer(r"\bcase\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)", clean)
        for m in case_matches:
            state_var = m.group(1)
            if state_var in seen_states:
                continue
            # A case statement alone is not an FSM--ALUs commonly use one for
            # opcode decoding.  Require the case expression to be assigned by
            # the design, which filters out input-only selectors.
            if not re.search(rf"\b{re.escape(state_var)}\s*(?:<=|=)", clean):
                continue
            seen_states.add(state_var)
            # Find associated state parameters matching common state names (S_, STATE_, S0, etc.)
            detected_states = {}
            for param_name, param_val in parameters.items():
                if any(param_name.startswith(pfx) for pfx in ("S_", "STATE_", "ST_", "S0", "S1", "S2", "S3")):
                    detected_states[param_name] = param_val
                elif state_var.lower() in param_name.lower():
                    detected_states[param_name] = param_val

            fsms.append(FSMInfo(
                state_reg=state_var,
                states=detected_states,
                transition_triggers=[],
            ))
        return fsms

    def _detect_counters(self, clean: str) -> List[CounterInfo]:
        counters: List[CounterInfo] = []
        # Detect patterns like: count <= count + 1, including 1'b1 and 1'd1.
        counter_pattern = re.finditer(
            r"([A-Za-z_][A-Za-z0-9_]*)\s*<=\s*\1\s*([+-])\s*(?:\d+\s*'\s*[bBdDhHoO]\s*)?1\b",
            clean,
        )
        directions: Dict[str, set[str]] = {}
        for m in counter_pattern:
            reg_name = m.group(1)
            op = m.group(2)
            directions.setdefault(reg_name, set()).add("up" if op == "+" else "down")

        for reg_name, found_directions in directions.items():
            direction = "up_down" if len(found_directions) == 2 else next(iter(found_directions))
            counters.append(CounterInfo(counter_reg=reg_name, direction=direction))
        return counters

    def _detect_handshakes(self, ports: List[PortInfo], clean: str) -> List[str]:
        handshake_keywords = {"valid", "ready", "req", "ack", "start", "done", "busy", "en", "wr_en", "rd_en"}
        handshakes = []
        for p in ports:
            name_lower = p.name.lower()
            if any(kw in name_lower for kw in handshake_keywords):
                handshakes.append(p.name)
        return handshakes

    def _detect_boundaries(self, ports: List[PortInfo], clean: str) -> List[str]:
        boundary_keywords = {"full", "empty", "overflow", "underflow", "carry", "zero", "terminal", "tc"}
        boundaries = []
        for p in ports:
            name_lower = p.name.lower()
            if any(kw in name_lower for kw in boundary_keywords):
                boundaries.append(p.name)
        return boundaries
