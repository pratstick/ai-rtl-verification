import pytest
from src.analyzer.rtl_parser import RTLParser
from src.analyzer.prioritizer import RTLPrioritizer


@pytest.fixture
def parser():
    return RTLParser()


@pytest.fixture
def prioritizer():
    return RTLPrioritizer()


def test_parse_alu(parser, prioritizer):
    code = """
    module alu (
        input wire [7:0] a,
        input wire [7:0] b,
        input wire [3:0] opcode,
        output reg [7:0] out,
        output wire zero,
        output reg carry
    );
        assign zero = (out == 8'b0);
    endmodule
    """
    mod_info = parser.parse(code)
    assert mod_info.name == "alu"
    assert len(mod_info.ports) == 6
    assert mod_info.has_clock is False

    # Check boundaries
    assert "zero" in mod_info.boundary_signals or "carry" in mod_info.boundary_signals

    spec = prioritizer.analyze(mod_info)
    assert spec.module_name == "alu"
    assert spec.overall_priority_score > 0


def test_parse_fsm(parser, prioritizer):
    code = """
    module traffic_light (
        input wire clk,
        input wire rst_n,
        input wire sensor,
        output reg [1:0] state
    );
        localparam S0 = 2'b00;
        localparam S1 = 2'b01;
        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) state <= S0;
            else begin
                case (state)
                    S0: state <= sensor ? S1 : S0;
                    S1: state <= S0;
                endcase
            end
        end
    endmodule
    """
    mod_info = parser.parse(code)
    assert mod_info.name == "traffic_light"
    assert mod_info.clk_signal == "clk"
    assert mod_info.rst_signal == "rst_n"
    assert mod_info.rst_active_low is True
    assert len(mod_info.fsms) > 0

    spec = prioritizer.analyze(mod_info)
    categories = [t.category for t in spec.targets]
    assert "RESET" in categories
    assert "FSM" in categories


def test_opcode_case_is_not_misclassified_as_fsm(parser):
    code = """
    module decoder(input wire [1:0] opcode, output reg y);
        always @(*) begin
            case (opcode)
                2'b00: y = 1'b0;
                default: y = 1'b1;
            endcase
        end
    endmodule
    """
    assert parser.parse(code).fsms == []


def test_detects_bidirectional_counter(parser):
    code = """
    module counter(input wire clk, input wire up, output reg [3:0] count);
        always @(posedge clk) begin
            if (up) count <= count + 1'b1;
            else count <= count - 1'd1;
        end
    endmodule
    """
    counters = parser.parse(code).counters
    assert len(counters) == 1
    assert counters[0].counter_reg == "count"
    assert counters[0].direction == "up_down"


def test_parse_comma_separated_ports(parser):
    code = """
    module multi_port (
        input wire [7:0] a, b,
        input wire [3:0] opcode,
        output reg [7:0] out,
        output wire zero, carry,
        input clk, rst_n
    );
    endmodule
    """
    mod_info = parser.parse(code)
    port_names = [p.name for p in mod_info.ports]
    assert port_names == ["a", "b", "opcode", "out", "zero", "carry", "clk", "rst_n"]
    assert mod_info.ports[0].width == "7:0"
    assert mod_info.ports[1].width == "7:0"
    assert mod_info.ports[4].direction == "output"
    assert mod_info.ports[5].direction == "output"


def test_active_high_reset_not_misclassified_as_active_low(parser):
    code = """
    module dut (input wire clk, input wire rst_in, output reg q);
        always @(posedge clk) begin
            if (rst_in) q <= 1'b0;
            else q <= 1'b1;
        end
    endmodule
    """
    mod_info = parser.parse(code)
    assert mod_info.rst_signal == "rst_in"
    assert mod_info.rst_active_low is False


def test_fsm_with_multiple_case_blocks_not_duplicated(parser):
    code = """
    module fsm_2always (input wire clk, input wire in, output reg out);
        reg [1:0] state;
        localparam S0 = 2'b00, S1 = 2'b01;
        always @(posedge clk) begin
            case (state)
                S0: state <= in ? S1 : S0;
                S1: state <= S0;
            endcase
        end
        always @(*) begin
            case (state)
                S0: out = 1'b0;
                S1: out = 1'b1;
            endcase
        end
    endmodule
    """
    mod_info = parser.parse(code)
    assert len(mod_info.fsms) == 1
    assert mod_info.fsms[0].state_reg == "state"



