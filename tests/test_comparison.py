"""Tests for the baseline-comparison harness (comparison/)."""

import json
import shutil
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from comparison import backends  # noqa: E402
from comparison.backends import (AnthropicBackend, GeminiBackend, ManualBackend,  # noqa: E402
                                 ManualResponsePending, OpenAIBackend, OpenAICompatBackend)
from comparison.mutation import build_mutant_set, generate_candidates, score_testbench  # noqa: E402

HAS_IVERILOG = shutil.which("iverilog") is not None and shutil.which("vvp") is not None
ALU = (PROJECT_ROOT / "data" / "rtl_benchmarks" / "arithmetic" / "alu.v").read_text(encoding="utf-8")
REF_TB = (PROJECT_ROOT / "comparison" / "reference_tbs" / "tb_alu.sv").read_text(encoding="utf-8")


def test_candidates_are_single_line_changes():
    cands = generate_candidates(ALU)
    assert len(cands) > 10
    for m in cands[:20]:
        diff = [a for a, b in zip(ALU.splitlines(), m.code.splitlines()) if a != b]
        assert len(diff) == 1


@pytest.mark.skipif(not HAS_IVERILOG, reason="Icarus Verilog not installed")
def test_reference_tb_kills_all_alu_mutants():
    mutants = build_mutant_set(ALU)
    assert len(mutants) >= 5
    res = score_testbench("alu", REF_TB, mutants)
    assert res.killed == res.valid_mutants


@pytest.mark.skipif(not HAS_IVERILOG, reason="Icarus Verilog not installed")
def test_vacuous_tb_kills_nothing():
    vacuous = """`timescale 1ns/1ps
module tb_alu;
  reg [7:0] a, b; reg [3:0] opcode; wire [7:0] out; wire zero, carry, negative, overflow;
  alu dut(.a(a),.b(b),.opcode(opcode),.out(out),.zero(zero),.carry(carry),.negative(negative),.overflow(overflow));
  initial begin a = 1; b = 2; opcode = 0; #5; $display("[TEST PASSED]"); $finish; end
endmodule"""
    res = score_testbench("alu", vacuous, build_mutant_set(ALU))
    assert res.killed == 0


def test_manual_backend_waits_then_reads(tmp_path):
    mb = ManualBackend(tmp_path)
    with pytest.raises(ManualResponsePending):
        mb.generate("prompt text", system_prompt="sys")
    assert (tmp_path / "call_01_prompt.md").read_text(encoding="utf-8").startswith("sys")
    (tmp_path / "call_01_response.md").write_text("latency_s: 3.5\nanswer", encoding="utf-8")
    mb.set_workdir(tmp_path)
    assert mb.generate("prompt text", system_prompt="sys") == "answer"
    assert mb.last_reported_latency == 3.5


@pytest.fixture
def fake_post(monkeypatch):
    calls = {}

    def _fake(url, payload, headers, timeout=180):
        calls["url"], calls["payload"], calls["headers"] = url, payload, headers
        return calls["reply"]

    monkeypatch.setattr(backends, "_post_json", _fake)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("COMPAT_KEY", "x")
    return calls


def test_openai_parsing(fake_post):
    fake_post["reply"] = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "hi"}]}],
                          "usage": {"input_tokens": 5, "output_tokens": 2}}
    b = OpenAIBackend("m")
    assert b.generate("p", "s") == "hi"
    assert fake_post["payload"]["instructions"] == "s"
    assert b.last_usage == {"input_tokens": 5, "output_tokens": 2}


def test_anthropic_parsing(fake_post):
    fake_post["reply"] = {"content": [{"type": "text", "text": "hi"}], "usage": {"input_tokens": 1, "output_tokens": 1}}
    assert AnthropicBackend("m").generate("p", "s") == "hi"
    assert fake_post["payload"]["system"] == "s"


def test_gemini_parsing(fake_post):
    fake_post["reply"] = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}], "usageMetadata": {}}
    assert GeminiBackend("m").generate("p", "s") == "hi"
    assert "m:generateContent" in fake_post["url"]


def test_compat_parsing(fake_post):
    fake_post["reply"] = {"choices": [{"message": {"content": "hi"}}], "usage": {}}
    assert OpenAICompatBackend("m", base_url="http://x/v1", api_key_env="COMPAT_KEY").generate("p") == "hi"
    assert fake_post["url"] == "http://x/v1/chat/completions"


def test_missing_key_message(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        OpenAIBackend("m").generate("p")
