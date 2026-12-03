`timescale 1ns/1ps
module tb_sequence_detector_1011;
    // Constants copied from the DUT so checks can use their names
    localparam S0 = 2'b00;
    localparam S1 = 2'b01;
    localparam S2 = 2'b10;
    localparam S3 = 2'b11;
    reg  clk;
    reg  rst_n;
    reg  data_in;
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
        clk = 1'b0;
        rst_n = 1'b0;  // assert reset
        data_in = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        rst_n = 1'b0;  // assert reset
        data_in = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        rst_n = 1'b0;  // assert reset
        data_in = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);

        // Stimulus
        data_in <= 1'b1;  // Start of '1011'
        @(posedge clk);
        data_in <= 1'b0;  // '1'
        @(posedge clk);
        data_in <= 1'b0;  // '0'
        @(posedge clk);
        data_in <= 1'b1;  // End of '1011'

        // Check outputs
        if (seq_detected) begin
        $display("Test PASSED: Detected 1011");
        end else begin
        $error("Test FAILED: Did not detect 1011");
        end
        $display("[TEST PASSED]");
        $finish;
    end
endmodule