"""Unit tests for feedback diagnostics and self-correction loop."""

from src.feedback.error_analyzer import ErrorAnalyzer
from src.feedback.feedback_loop import FeedbackLoop
from src.generator.model_loader import MockBackend
from src.simulator.iverilog_runner import IverilogRunner
from src.generator.code_extractor import CodeExtractor


def test_error_analyzer_syntax():
    err_text = "dut.v:14: error: undeclared_signal_err is not a valid l-value in tb_alu."
    diag = ErrorAnalyzer.diagnose("COMPILE", err_text)
    assert diag.category == "SYNTAX_ERROR"
    assert diag.line_number == 14
    assert "undeclared" in diag.actionable_advice.lower()


def test_error_analyzer_timeout():
    err_text = "Simulation timed out after 15s."
    diag = ErrorAnalyzer.diagnose("RUNTIME", err_text)
    assert diag.category == "TIMEOUT"
    assert "clock" in diag.actionable_advice.lower() or "finish" in diag.actionable_advice.lower()


def test_feedback_loop_with_simulated_repair():
    rtl_code = """
    module simple_gate (
        input wire a,
        input wire b,
        output wire y
    );
        assign y = a & b;
    endmodule
    """
    # MockBackend with simulate_repair_on_feedback=True returns buggy on iter 1 and fixes on iter 2
    mock_backend = MockBackend(simulate_repair_on_feedback=True)
    loop = FeedbackLoop(
        model_backend=mock_backend,
        simulator_runner=IverilogRunner(),
        max_retries=2
    )

    outcome = loop.run(rtl_code)
    # The deliberately broken first attempt should be repaired by feedback.
    assert outcome.module_name == "simple_gate"
    if IverilogRunner().is_available():
        assert outcome.success is True
        assert outcome.total_iterations == 2
    else:
        # The loop still returns a structured outcome on machines without Icarus.
        assert outcome.total_iterations >= 1
    assert len(outcome.history) >= 1


def test_code_extractor_preserves_verilog_directives():
    response = "```systemverilog\n`timescale 1ns/1ps\nmodule tb; endmodule\n```"
    assert CodeExtractor.extract_verilog(response).startswith("`timescale")


def test_code_extractor_removes_malformed_language_fence_and_normalizes_timescale():
    response = "`systemverilog\n`timescale 1 ns / 1 ps\nmodule tb; endmodule"
    code = CodeExtractor.extract_verilog(response)
    assert code.startswith("`timescale 1ns/1ps")
    assert "systemverilog" not in code


def test_error_analyzer_explains_icarus_markdown_and_sva_failures():
    fence = ErrorAnalyzer.diagnose("COMPILE", "tb.sv:1: warning: macro systemverilog undefined")
    assert fence.category == "MARKDOWN_FENCE"
    sva = ErrorAnalyzer.diagnose("COMPILE", "tb.sv:43: error: Error in property_spec")
    assert sva.category == "SVA_UNSUPPORTED"


def test_truncated_generation_is_detected_before_simulation():
    error = FeedbackLoop._validate_generated_testbench(
        'module tb_alu; initial begin $display("unterminated);'
    )
    assert error is not None
    assert "truncated" in error.lower() or "unterminated" in error.lower()


def test_code_extractor_normalizes_program_to_module():
    response = "```systemverilog\nprogram tb_counter;\n    reg clk;\nendprogram\n```"
    code = CodeExtractor.extract_verilog(response)
    assert "module tb_counter" in code
    assert "endmodule" in code
    assert "program" not in code


def test_error_analyzer_handles_truncated_generation():
    diag = ErrorAnalyzer.diagnose("GENERATION", "The generated response was truncated before endmodule.")
    assert diag.category == "TRUNCATED_GENERATION"
    assert "compact" in diag.actionable_advice.lower() or "truncated" in diag.actionable_advice.lower()


def test_build_initial_prompt_includes_ports():
    from src.generator.prompts import build_initial_prompt
    from src.analyzer.rtl_parser import RTLParser
    from src.analyzer.prioritizer import RTLPrioritizer

    rtl = """
    module my_fsm (input wire clk, input wire rst_n, input wire req, output reg [1:0] state);
    endmodule
    """
    mod_info = RTLParser().parse(rtl)
    spec = RTLPrioritizer().analyze(mod_info)
    prompt = build_initial_prompt(rtl, spec)
    assert "clk" in prompt
    assert "rst_n" in prompt
    assert "req" in prompt
    assert "[1:0] state" in prompt
    assert "tb_my_fsm" in prompt


def test_iverilog_runner_isolates_vcd_dumps():
    from pathlib import Path
    runner = IverilogRunner()
    if not runner.is_available():
        return

    rtl = "module d; endmodule"
    tb = """module tb;
    initial begin
        $dumpfile("leak_check.vcd");
        $dumpvars(0, tb);
        $finish;
    end
    endmodule"""
    res = runner.run_simulation(rtl, tb)
    assert res.success is True
    # The file must NOT exist in the working directory
    assert not Path("leak_check.vcd").exists()


def test_hf_backend_supports_8bit_quantization_config():
    from src.generator.model_loader import get_model_backend, HFLocalBackend
    backend = get_model_backend("hf", quantization="8bit")
    assert isinstance(backend, HFLocalBackend)
    assert backend.quantization == "8bit"


def test_validate_testbench_permits_comments_with_quotes_and_escaped_quotes():
    tb = """
    // Here is a comment with an unclosed "quote
    module tb_test;
        initial begin
            $display("Hello \\\"world\\\"");
            if (1'b0) $error("never");
            $finish;
        end
    endmodule
    """
    assert FeedbackLoop._validate_generated_testbench(tb) is None



