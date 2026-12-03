"""Simulation result data structures."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class SimulationResult:
    success: bool
    stage: str  # "COMPILE", "RUNTIME", or "PASSED"
    stdout: str = ""
    stderr: str = ""
    error_message: str = ""
    failed_assertion: Optional[str] = None
    duration_seconds: float = 0.0
    command_run: str = ""
    coverage: Optional[dict] = None  # toggle coverage of the DUT, when measured

    def summary(self) -> str:
        if self.success:
            return f"[PASSED] Simulation succeeded in {self.duration_seconds:.2f}s"
        return f"[FAILED ({self.stage})] {self.error_message}"
