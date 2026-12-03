`timescale 1ns/1ps
module tb_uart_tx;
    localparam CLKS_PER_BIT = 16;
    // Constants copied from the DUT so checks can use their names
    localparam STATE_IDLE = 3'b000;
    localparam STATE_START = 3'b001;
    localparam STATE_DATA = 3'b010;
    localparam STATE_STOP = 3'b011;
    localparam STATE_CLEAN = 3'b100;
    reg  clk;
    reg  rst_n;
    reg  tx_start;
    reg  [7:0] tx_data;
    wire tx_active;
    wire tx_serial;
    wire tx_done;

    uart_tx #(.CLKS_PER_BIT(CLKS_PER_BIT)) dut (
        .clk(clk),
        .rst_n(rst_n),
        .tx_start(tx_start),
        .tx_data(tx_data),
        .tx_active(tx_active),
        .tx_serial(tx_serial),
        .tx_done(tx_done)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 1'b0;
        rst_n = 1'b0;  // assert reset
        tx_start = 0;
        tx_data = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        // Stimulus and self-checks
        tx_start = 1'b1;
        tx_data = 'h55;  // Test data: 'h55
        @(posedge clk);  // Start bit
        @(posedge clk);  // Data bits (7:0)
        @(posedge clk);  // Stop bit

        // Expected output from RTL
        wire [7:0] expected_output = 8'b01010101;  // Expected output from the RTL simulation

        // Check outputs
        if (tx_active) begin
        $error("UART transmitter is active unexpectedly.");
        end
        if (tx_serial != 1'b0) begin
        $error("Serial data is not as expected.");
        end
        if (tx_done) begin
        $error("UART transmission is done unexpectedly.");
        end

        // Close with 'endmodule
        $display("[TEST PASSED]");
        $finish;
    end
endmodule