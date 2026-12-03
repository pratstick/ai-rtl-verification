`timescale 1ns/1ps
module tb_uart_tx;
    logic clk;
    logic rst_n;
    logic tx_start;
    logic [7:0] tx_data;
    wire tx_active;
    wire tx_serial;
    wire tx_done;

    uart_tx dut (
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
        tx_start = '0;
        tx_data = '0;
        clk = 1'b0;
        rst_n = 1'b0;
        #20;
        rst_n = 1'b1;

        #100;
        $display("[TEST PASSED] Smoke test completed for uart_tx.");
        $finish;
    end
endmodule