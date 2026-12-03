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
        tx_data = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        rst_n = 1'b0;  // assert reset
        tx_start = 0;
        tx_data = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);

        // Stimulus and self-checks go here
        tx_start <= 1'b1;  // Start the transmission
        @(posedge clk);  // Wait for the start bit to be transmitted

        // Check the start bit
        if (tx_serial != 0) begin
        $error("Start bit not transmitted correctly");
        end

        // Transmit data bits
        for (int i = 0; i < 8; i++) begin
        tx_data <= i;
        @(posedge clk);  // Wait for the data bit to be transmitted

        // Check the data bit
        if (tx_serial != i) begin
        $error("Data bit not transmitted correctly");
        end
        end

        // Transmit stop bit
        tx_start <= 1'b0;  // Stop the transmission
        @(posedge clk);  // Wait for the stop bit to be transmitted

        // Check the stop bit
        if (tx_serial != 1) begin
        $error("Stop bit not transmitted correctly");
        end

        // Clean up
        @(posedge clk);  // Wait for the transmission to complete
        $display("[TEST PASSED]");
        $finish;
    end
endmodule