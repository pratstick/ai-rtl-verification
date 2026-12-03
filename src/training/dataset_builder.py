"""Builds instruction-tuning and feedback repair datasets for RTL verification fine-tuning."""

from __future__ import annotations
import json
from pathlib import Path
from typing import List, Dict, Any
from ..analyzer.rtl_parser import RTLParser
from ..analyzer.prioritizer import RTLPrioritizer
from ..generator.prompts import build_initial_prompt, build_feedback_prompt, SYSTEM_PROMPT


class DatasetBuilder:
    """Prepares instruction datasets for fine-tuning code models on RTL verification."""

    def __init__(self):
        self.parser = RTLParser()
        self.prioritizer = RTLPrioritizer()

    def create_generation_sample(
        self,
        rtl_code: str,
        testbench_code: str
    ) -> Dict[str, str]:
        """Creates an RTL -> SVA/Testbench training pair."""
        mod_info = self.parser.parse(rtl_code)
        spec = self.prioritizer.analyze(mod_info)
        prompt = build_initial_prompt(rtl_code, spec)

        return {
            "instruction": SYSTEM_PROMPT,
            "input": prompt,
            "output": f"```systemverilog\n{testbench_code.strip()}\n```",
            "module_name": mod_info.name,
            "task_type": "initial_verification"
        }

    def create_feedback_sample(
        self,
        rtl_code: str,
        buggy_code: str,
        fixed_code: str,
        stage: str,
        error_message: str,
        iteration: int = 1
    ) -> Dict[str, str]:
        """Creates a feedback repair training pair."""
        prompt = build_feedback_prompt(
            rtl_code=rtl_code,
            previous_code=buggy_code,
            stage=stage,
            error_message=error_message,
            iteration=iteration
        )

        return {
            "instruction": SYSTEM_PROMPT,
            "input": prompt,
            "output": f"```systemverilog\n{fixed_code.strip()}\n```",
            "task_type": "feedback_repair"
        }

    def export_jsonl(self, samples: List[Dict[str, Any]], output_path: str | Path):
        """Writes samples to JSONL format."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for s in samples:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"Exported {len(samples)} training samples to {path}")
