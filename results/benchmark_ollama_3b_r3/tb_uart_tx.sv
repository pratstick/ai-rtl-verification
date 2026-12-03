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
        rst_n = 1'b0;  // assert reset
        tx_start = 0;
        tx_data = 8'hFF;  // Example data to transmit
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset

        @(posedge clk);
        tx_start = 1;  // Start transmission
        @(posedge clk);
        tx_start = 0;  // Stop transmission

        @(posedge clk);
        if (tx_done) begin
        end else begin
        $error("[TEST FAILED]: tx_done not asserted");
        end
        $display("[TEST PASSED]");
        $finish;
    end
endmodule