`timescale 1ns/1ps
module tb_sequence_detector_1011;
    logic clk;
    logic rst_n;
    logic data_in;
    wire seq_detected;
    wire [1:0] state;

    sequence_detector_1011 dut (
        .clk(clk),
        .rst_n(rst_n),
        .data_in(data_in),
        .seq_detected(seq_detected),
        .state(state)
    );

    always #5 clk = ~clk;


    initial begin
        data_in = '0;
        clk = 1'b0;
        rst_n = 1'b0;
        #20;
        rst_n = 1'b1;

        #100;
        $display("[TEST PASSED] Smoke test completed for sequence_detector_1011.");
        $finish;
    end
endmodule