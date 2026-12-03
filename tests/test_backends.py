"""Backend + full-loop tests using a fake local Ollama server (no model weights needed)."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.generator.model_loader import OllamaBackend, get_model_backend
from src.feedback.feedback_loop import FeedbackLoop
from src.simulator.iverilog_runner import IverilogRunner

ALU = (PROJECT_ROOT / "data" / "rtl_benchmarks" / "arithmetic" / "alu.v").read_text()

# Typical small-model mistakes: re-writes the DUT, adds a clock to combinational
# logic, and gets one expected value wrong (10 + 20 = 31).
FIRST = """Here is the testbench:
```verilog
module alu(input [7:0] a, b, input [3:0] opcode, output reg [7:0] out);
  always @(posedge clk) out <= a + b;
endmodule
```
```systemverilog
`timescale 1 ns / 1 ps
module tb_alu;
  reg clk; reg [7:0] a, b; reg [3:0] opcode;
  wire [7:0] out; wire zero, carry, negative, overflow;
  alu dut(.a(a), .b(b), .opcode(opcode), .out(out), .zero(zero), .carry(carry), .negative(negative), .overflow(overflow));
  always #5 clk = ~clk;
  initial begin
    clk = 0; a = 10; b = 20; opcode = 4'b0000; #10;
    if (out !== 8'd31) $error("ADD failed: got %0d", out);
    $display("[TEST PASSED]");
    $finish;
  end
endmodule
```"""

FIXED = FIRST.split("```systemverilog", 1)[0] + """```systemverilog
`timescale 1ns/1ps
module tb_alu;
  reg [7:0] a, b; reg [3:0] opcode;
  wire [7:0] out; wire zero, carry, negative, overflow;
  alu dut(.a(a), .b(b), .opcode(opcode), .out(out), .zero(zero), .carry(carry), .negative(negative), .overflow(overflow));
  initial begin
    a = 10; b = 20; opcode = 4'b0000; #10;
    if (out !== 8'd30) $error("ADD failed: got %0d", out);
    a = 8'hFF; b = 8'h01; opcode = 4'b0000; #10;
    if (out !== 8'h00 || !zero || !carry) $error("ADD wrap failed");
    $display("[TEST PASSED]");
    $finish;
  end
endmodule
```"""


class _FakeOllama(BaseHTTPRequestHandler):
    responses = []
    requests = []

    def log_message(self, *args):
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json({"models": [{"name": "qwen2.5-coder:1.5b"}]})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOllama.requests.append(payload)
        text = _FakeOllama.responses.pop(0) if _FakeOllama.responses else FIXED
        self._json({"message": {"role": "assistant", "content": text}})


def _serve(responses):
    _FakeOllama.responses = list(responses)
    _FakeOllama.requests = []
    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def test_ollama_backend_sends_context_and_maps_hf_id():
    server, url = _serve([FIXED])
    try:
        backend = get_model_backend("ollama", model_id="Qwen/Qwen2.5-Coder-1.5B-Instruct", base_url=url)
        assert isinstance(backend, OllamaBackend)
        assert backend.model_name == "qwen2.5-coder:1.5b"
        assert backend.is_available()
        backend.generate("hi", system_prompt="sys")
        opts = _FakeOllama.requests[0]["options"]
        assert opts["num_ctx"] >= 8192 and opts["num_predict"] == 1024 and opts["temperature"] == 0.0
        assert _FakeOllama.requests[0]["messages"][0]["role"] == "system"
    finally:
        server.shutdown()


def test_full_loop_repairs_realistic_small_model_output():
    if not IverilogRunner().is_available():
        return
    server, url = _serve([FIRST, FIXED])
    try:
        backend = get_model_backend("ollama", model_id="qwen2.5-coder:1.5b", base_url=url)
        outcome = FeedbackLoop(backend, IverilogRunner(), max_retries=2).run(ALU)
        # Attempt 1: DUT re-definition stripped, compiles, but the wrong
        # expected value is caught at runtime by the $error detector.
        assert outcome.history[0].stage == "RUNTIME"
        assert "ADD failed" in outcome.history[0].error_message
        assert outcome.success and outcome.total_iterations == 2
        assert "module alu" not in outcome.final_code
        assert outcome.coverage is not None and outcome.coverage["total_bits"] > 0
        # Repair prompt carried the simulator diagnostic back to the model.
        assert "ADD failed" in _FakeOllama.requests[1]["messages"][1]["content"]
    finally:
        server.shutdown()


def test_runtime_error_lines_are_failures():
    runner = IverilogRunner()
    assert runner._analyze_runtime_output("ERROR: tb.sv:12: mismatch\n[TEST PASSED]")[0]
    assert runner._analyze_runtime_output("FAIL: out=3 expected 4")[0]
    assert runner._analyze_runtime_output("Test failed at 40ns")[0]
    assert not runner._analyze_runtime_output("0 errors, 0 mismatches\n[TEST PASSED]")[0]
    assert not runner._analyze_runtime_output("[TEST PASSED]\ntb.sv:9: $finish called at 40 (1ps)")[0]


def test_testbench_without_checks_or_dut_is_rejected():
    no_checks = "module tb_alu; alu dut(.a(a)); initial begin $display(\"[TEST PASSED]\"); $finish; end endmodule"
    assert "no self-checks" in FeedbackLoop._validate_generated_testbench(no_checks, "alu")
    no_dut = "module tb_alu; initial begin if (1) $error(\"x\"); $finish; end endmodule"
    assert "never instantiates" in FeedbackLoop._validate_generated_testbench(no_dut, "alu")


def test_skeleton_compiles_for_every_benchmark():
    from src.generator.prompts import build_testbench_skeleton
    runner = IverilogRunner()
    if not runner.is_available():
        return
    for rtl in sorted((PROJECT_ROOT / "data" / "rtl_benchmarks").glob("**/*.v")):
        code = rtl.read_text()
        res = runner.run_simulation(code, build_testbench_skeleton(code))
        assert res.stage != "COMPILE", f"{rtl.name}: {res.error_message}"


def test_combinational_prompt_forbids_clock():
    from src.analyzer.rtl_parser import RTLParser
    from src.analyzer.prioritizer import RTLPrioritizer
    from src.generator.prompts import build_initial_prompt
    prompt = build_initial_prompt(ALU, RTLPrioritizer().analyze(RTLParser().parse(ALU)))
    assert "do NOT add a clock" in prompt
    assert "always #5" not in prompt


BODY_ONLY = """```systemverilog
a = 0x0A; b = 8'd20; opcode = OP_ADD; #10;
if (out !== 8'd30) $error("ADD: got %0d", out);
a = 8'hFF; b = 8'h01; opcode = OP_ADD; #10;
if (out !== 8'h00 || zero !== 1'b1 || carry !== 1'b1) $error("ADD wrap");
a = 8'd1; b = 8'd2; opcode = OP_SUB; #10;
if (out !== 8'hFF) $error("SUB: got %0d", out);
```"""


def test_body_only_reply_is_spliced_with_dut_constants_and_hex_fix():
    if not IverilogRunner().is_available():
        return
    server, url = _serve([BODY_ONLY])
    try:
        backend = get_model_backend("ollama", model_id="qwen2.5-coder:1.5b", base_url=url)
        outcome = FeedbackLoop(backend, IverilogRunner(), max_retries=0).run(ALU)
        assert outcome.success, outcome.history[0].error_message
        assert "localparam OP_ADD" in outcome.final_code
        assert "0x0A" not in outcome.final_code and "'h0A" in outcome.final_code
        prompt = _FakeOllama.requests[0]["messages"][1]["content"]
        assert "ONLY the stimulus" in prompt
    finally:
        server.shutdown()


def test_skeleton_copies_fsm_state_constants():
    from src.generator.prompts import build_testbench_skeleton
    tlc = (PROJECT_ROOT / "data" / "rtl_benchmarks" / "fsm" / "traffic_light_controller.v").read_text()
    sk = build_testbench_skeleton(tlc)
    assert "localparam S_RED" in sk and "localparam GREEN_TIME" in sk


def test_splice_repairs_common_small_model_slips():
    from src.generator.code_extractor import CodeExtractor
    from src.generator.prompts import build_testbench_skeleton, TODO_MARKER
    counter = (PROJECT_ROOT / "data" / "rtl_benchmarks" / "counters" / "up_down_counter.v").read_text()
    body = """// Stimulus and self-checks go here
initial begin
    reg [7:0] tmp;
    enable = 1'b1; up_down = 1'b1;
    count = 0;
    clk = 1'b1;
    repeat (3) @(posedge clk); #1;
    if (count !== 8'd3) $error("count up: got %0d", count);
end"""
    tb = CodeExtractor.splice_into_skeleton(body, build_testbench_skeleton(counter), TODO_MARKER,
                                            forbidden_targets=["count", "terminal_count", "clk"])
    assert tb.count("initial begin") == 1
    assert "count = 0;" not in tb and "clk = 1'b1;" not in tb and "reg [7:0] tmp" not in tb
    res = IverilogRunner().run_simulation(counter, tb)
    assert res.stage != "COMPILE", res.error_message


def test_truncated_body_and_numbered_reply_are_detected():
    from src.generator.code_extractor import CodeExtractor
    assert CodeExtractor.body_looks_truncated("a = 1; #10;\nif (tx_serial !== 1'b")
    assert not CodeExtractor.body_looks_truncated("a = 1; #10;\nif (y !== 1'b1) $error(\"y\");")
    numbered = "  1| `timescale 1ns/1ps\n  2| module tb_x;\n  3| endmodule"
    assert CodeExtractor.strip_line_number_prefixes(numbered).startswith("`timescale")
    loop = FeedbackLoop(get_model_backend("mock"), IverilogRunner(), max_retries=0)
    loop._rtl_code = ALU
    truncated = loop._postprocess("```systemverilog\na = 1; #10;\nif (out !== 8'h", "alu")
    assert "already" not in truncated and FeedbackLoop._validate_generated_testbench(truncated, "alu")


def test_invalid_binary_digits_and_truncation_message():
    from src.generator.code_extractor import CodeExtractor
    assert CodeExtractor.fix_c_style_literals("b = 3'b003; c = 4'b0101;") == "b = 3'd3; c = 4'b0101;"
    loop = FeedbackLoop(get_model_backend("mock"), IverilogRunner(), max_retries=0)
    loop._rtl_code = ALU
    tb = loop._postprocess("```systemverilog\na = 1; #10;\nif (out !== 8'h", "alu")
    assert "truncated" in FeedbackLoop._validate_generated_testbench(tb, "alu")
