"""RTL Verification Prioritizer.

Scores critical sections (FSMs, Resets, Counters, Handshakes, Boundaries)
and synthesizes verification specifications to guide the LLM.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict, Any
from .rtl_parser import ModuleInfo


@dataclass
class PriorityTarget:
    category: str  # "FSM", "RESET", "COUNTER", "HANDSHAKE", "BOUNDARY"
    target_name: str
    priority_score: float
    description: str
    recommended_assertions: List[str] = field(default_factory=list)


@dataclass
class VerificationSpec:
    module_name: str
    overall_priority_score: float
    targets: List[PriorityTarget] = field(default_factory=list)
    guidelines: List[str] = field(default_factory=list)

    def to_prompt_context(self) -> str:
        """Formats the priority verification specification into prompt context."""
        lines = [
            f"### RTL Verification Prioritization for Module: {self.module_name}",
            f"Overall Criticality Score: {self.overall_priority_score:.1f}/10.0\n",
            "**High-Priority Verification Objectives:**",
        ]
        for idx, t in enumerate(self.targets, 1):
            lines.append(f"{idx}. [{t.category} - Priority {t.priority_score:.1f}] {t.target_name}")
            lines.append(f"   Description: {t.description}")
            if t.recommended_assertions:
                lines.append("   Checks to include:")
                for check in t.recommended_assertions:
                    lines.append(f"     - {check}")

        lines.append("\n**Testbench Stimulus Guidelines:**")
        for g in self.guidelines:
            lines.append(f"- {g}")

        return "\n".join(lines)


class RTLPrioritizer:
    """Prioritizes verification targets based on RTL structural analysis."""

    def __init__(self, weights: Dict[str, float] | None = None):
        self.weights = weights or {
            "fsm": 3.0,
            "reset": 2.5,
            "counter": 2.0,
            "handshake": 2.5,
            "boundary": 1.5,
        }

    def analyze(self, mod: ModuleInfo) -> VerificationSpec:
        targets: List[PriorityTarget] = []
        guidelines: List[str] = []

        # 1. Reset Logic Priority
        if mod.rst_signal:
            active_str = "ACTIVE-LOW (assert 0)" if mod.rst_active_low else "ACTIVE-HIGH (assert 1)"
            targets.append(PriorityTarget(
                category="RESET",
                target_name=f"Reset Signal ({mod.rst_signal})",
                priority_score=self.weights["reset"],
                description=f"Verify deterministic state initialization under {active_str} reset.",
                recommended_assertions=[
                    f"Check output and state register values immediately following {mod.rst_signal} assert",
                    f"Ensure no spurious transitions occur during reset assertion",
                ],
            ))
            guidelines.append(f"Apply {mod.rst_signal} for at least 2-3 clock cycles at simulation start.")

        # 2. FSM Logic Priority
        for fsm in mod.fsms:
            state_names = list(fsm.states.keys()) if fsm.states else [fsm.state_reg]
            targets.append(PriorityTarget(
                category="FSM",
                target_name=f"FSM State Register ({fsm.state_reg})",
                priority_score=self.weights["fsm"],
                description=f"Verify complete state transitions and deadlock freedom. States: {', '.join(state_names)}",
                recommended_assertions=[
                    f"Assert valid state encoding: state is always within defined states",
                    f"Assert expected state transition sequences according to control inputs",
                    f"Assert recovery from illegal states back to initial state",
                ],
            ))
            guidelines.append(f"Stimulate key transitions for FSM state '{fsm.state_reg}' step-by-step; advance simulation time with delays (#40; or @(posedge clk)) so timer counters reach transition thresholds.")

        # 3. Counter Logic Priority
        for cnt in mod.counters:
            targets.append(PriorityTarget(
                category="COUNTER",
                target_name=f"Counter Register ({cnt.counter_reg})",
                priority_score=self.weights["counter"],
                description=f"Verify monotonic {cnt.direction}-counting, roll-over, and bounds preservation.",
                recommended_assertions=[
                    f"Assert {cnt.counter_reg} increments/decrements by exactly 1 on active clock when enabled",
                    f"Assert wrap-around behavior at maximum/minimum terminal boundary",
                ],
            ))
            guidelines.append(f"Wait sufficient clock cycles for counter {cnt.counter_reg} to advance and trigger transitions.")

        # 4. Handshake Logic Priority
        if mod.handshake_signals:
            sig_list = ", ".join(mod.handshake_signals)
            targets.append(PriorityTarget(
                category="HANDSHAKE",
                target_name=f"Control Handshakes ({sig_list})",
                priority_score=self.weights["handshake"],
                description="Verify protocol compliance and signal handshaking.",
                recommended_assertions=[
                    "Assert handshake response within maximum expected latency cycles",
                    "Assert signals deassert cleanly after transaction completion",
                ],
            ))
            guidelines.append("Inject backpressure, staggered requests, and back-to-back transactions.")

        # 5. Boundary Condition Priority
        if mod.boundary_signals:
            sig_list = ", ".join(mod.boundary_signals)
            targets.append(PriorityTarget(
                category="BOUNDARY",
                target_name=f"Boundary Conditions ({sig_list})",
                priority_score=self.weights["boundary"],
                description="Verify extreme operational corner cases (full, empty, overflow, carry).",
                recommended_assertions=[
                    "Assert mutual exclusion (e.g., cannot be both full and empty simultaneously)",
                    "Assert boundary flags trigger at precise boundary values",
                ],
            ))
            guidelines.append("Drive design to maximum capacity and minimum exhaustion states.")

        guidelines.append("Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.")

        # Overall score normalized to 10
        raw_score = sum(t.priority_score for t in targets)
        normalized_score = min(10.0, raw_score)

        # Sort targets by descending priority score
        targets.sort(key=lambda x: x.priority_score, reverse=True)

        return VerificationSpec(
            module_name=mod.name,
            overall_priority_score=normalized_score,
            targets=targets,
            guidelines=guidelines,
        )
