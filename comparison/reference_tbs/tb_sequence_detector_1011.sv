`timescale 1ns/1ps
module tb_sequence_detector_1011;
    reg clk = 0, rst_n = 0, data_in = 0;
    wire seq_detected;
    wire [1:0] state;
    reg [3:0] hist; integer i, errors = 0, hits = 0;

    sequence_detector_1011 dut (.clk(clk), .rst_n(rst_n), .data_in(data_in), .seq_detected(seq_detected), .state(state));
    always #5 clk = ~clk;

    initial begin
        hist = 0;
        @(negedge clk); if (state !== 2'b00) $fatal(1, "not in S0 during reset");
        rst_n = 1;
        for (i = 0; i < 1500; i = i + 1) begin
            @(negedge clk);
            data_in = (i < 12) ? ((12'b1011_1011_0110 >> (11 - i)) & 1) : $random;
            #1;
            // Mealy output: high when last 3 bits were 101 and current bit is 1
            if (seq_detected !== (hist[2:0] == 3'b101 && data_in)) errors = errors + 1;
            if (seq_detected) hits = hits + 1;
            @(posedge clk); #1;
            hist = {hist[2:0], data_in};
            if (hist == 4'b1011 && state !== 2'b01) errors = errors + 1;
        end
        rst_n = 0; #1; if (state !== 2'b00) errors = errors + 1;
        if (errors || hits == 0) $fatal(1, "seq detector: %0d mismatches, %0d hits", errors, hits);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
